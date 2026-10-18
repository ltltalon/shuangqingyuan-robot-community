"""仿真核心：时钟、订单生命周期、闭环调度、快照。

闭环（docs/PLAN.md §2）：
  订单生成 → 样本统计 → 热度预测 → 区域供需 → 再平衡
  → 任务分配 → 路径执行 → 送达回流 → 循环

Simulation 不依赖任何 Web 库，可无头运行：
    py -m sim.sim   # 跑 6 仿真小时并打印指标
"""
from __future__ import annotations

import random

from . import config as C
from . import report
from . import world
from .orders import OrderSource
from .stats import Stats
from .forecast import Forecaster
from .dispatch import Dispatcher
from .rebalance import Rebalancer, allocate
from .robot import Robot


class Simulation:
    def __init__(self, robot_count: int | None = None, seed: int = C.SEED):
        self.seed = seed
        self.robot_count = robot_count or C.ROBOT_COUNT
        self._reset(seed)

    # ---------- 初始化 ----------
    def _reset(self, seed: int):
        self.rng = random.Random(seed)
        self.t = (C.START_DAY - 1) * 86400 + C.START_HOUR * 3600 + C.START_MIN * 60
        self.order_seq = 0
        self.stats = Stats()
        self.forecaster = Forecaster()
        self.dispatcher = Dispatcher()
        self.rebalancer = Rebalancer()
        self.source = OrderSource(self.rng)
        self.queue: list[dict] = []
        self.active: list[dict] = []
        # 机器人在三个大门均匀出生
        gates = [g["node"] for g in world.GATES]
        self.robots = [Robot(i + 1, gates[i % len(gates)]) for i in range(self.robot_count)]
        # 运行参数
        self.paused = False
        self.speed = C.DEFAULT_SPEED
        self.rebalance_on = C.DEFAULT_REBALANCE
        self.skip_idle = C.DEFAULT_SKIP_IDLE
        self.baseline: dict | None = None  # 再平衡开关切换时的指标快照（对比用）
        # 数据历史（导出与分析）
        self.orders_log: list[dict] = []    # 每条订单全生命周期一行
        self.metrics_log: list[dict] = []   # 每 60 仿真秒一行指标
        self.last_metric_t = -1e9
        # 再平衡开/关分段累计（结论对比：开 vs 关的效果）
        self.seg = {
            "on":  dict(wait_sum=0.0, wait_n=0, resp_sum=0.0, resp_n=0),
            "off": dict(wait_sum=0.0, wait_n=0, resp_sum=0.0, resp_n=0),
        }

    def world_path(self, a: str, b: str) -> list[str]:
        return world.path(a, b)

    # ---------- 时间 ----------
    @property
    def day(self) -> int:
        return int(self.t // 86400) + 1

    @property
    def hour(self) -> float:
        return (self.t % 86400) / 3600.0

    def advance(self, dt_sim: float):
        """推进 dt_sim 仿真秒（按 TICK_DT 分块）。"""
        while dt_sim > 0:
            step = min(dt_sim, C.TICK_DT)
            self.tick(step)
            dt_sim -= step

    # ---------- 单步 ----------
    def tick(self, dt: float):
        # 0) 推进时钟；跳过闲时：跳转到下一个高峰窗口
        self.t += dt
        if self.skip_idle:
            self._maybe_jump()
        h = self.hour

        # 1) 订单生成
        for raw in self.source.sample(dt, h):
            o = dict(
                id=self.order_seq,
                building=raw["building"],
                gate=raw["gate"],
                door=world.BUILDING_BY_ID[raw["building"]]["door"],
                created=self.t,
                assigned=None,
                delivered=None,
                robot_id=None,
            )
            self.order_seq += 1
            self.stats.on_created(self.t, o["building"], o["gate"])
            self.queue.append(o)
            self.active.append(o)

        # 2) 移动 + 到达判定 + 计时器
        d = C.ROBOT_SPEED * dt
        for r in self.robots:
            if r.state in ("TO_GATE", "DELIVERING", "REBALANCE"):
                r.advance(d)
            if r.state == "TO_GATE" and r.node == world.gate_node(r.order["gate"]):
                r.state = "PICKUP"
                r.timer = C.PICKUP_TIME
            elif r.state == "PICKUP":
                r.timer -= dt
                if r.timer <= 0:
                    r.state = "DELIVERING"  # 同一路径继续（门→楼段）
            elif r.state == "DELIVERING" and r.node == r.order["door"]:
                r.state = "UNLOAD"
                r.timer = C.UNLOAD_TIME
            elif r.state == "UNLOAD":
                r.timer -= dt
                if r.timer <= 0:
                    self._complete(r)
            elif r.state == "REBALANCE" and r.at_end():
                r.dest_zone = None
                r.state = "IDLE"

        # 3) 排队订单派发（贪心最小服务时间）
        while self.queue:
            idle = [r for r in self.robots if r.state == "IDLE"]
            if not idle:
                break
            o = self.queue.pop(0)
            best = min(idle, key=lambda r: self.dispatcher.cost(r, o))
            self.dispatcher.assign(best, o)
            o["assigned"] = self.t
            o["robot_id"] = best.id

        # 4) 再平衡（空闲机器人 → 缺人区域待命点）
        self.rebalancer.tick(self)

        # 5) 热度学习（窗口计数 + 先验）
        self.forecaster.update(self.t, self.stats.building_counts(self.t))

        # 6) 指标时序采样（导出与分析用）
        if self.t - self.last_metric_t >= C.REBALANCE_INTERVAL:
            self.last_metric_t = self.t
            self._record_metrics()

    def _complete(self, r: Robot):
        o = r.order
        o["delivered"] = self.t
        o["resolved_by"] = "dispatch"
        self._record_delivery(o)
        if o in self.active:
            self.active.remove(o)
        r.idle_at(r.node)

    def _record_delivery(self, o: dict):
        """送达/结算统一入口：统计 + 订单明细 + 开/关分段累计。"""
        self.stats.on_delivered(o)
        wait = (o["assigned"] - o["created"]) if o["assigned"] is not None else 0.0
        resp = o["delivered"] - o["created"]
        self.orders_log.append(dict(
            id=o["id"], building=o["building"], gate=o["gate"], robot_id=o["robot_id"],
            created=round(o["created"], 1),
            assigned=round(o["assigned"], 1) if o["assigned"] is not None else "",
            delivered=round(o["delivered"], 1),
            wait_s=round(wait, 1), response_s=round(resp, 1),
            resolved_by=o.get("resolved_by", "dispatch"),
        ))
        seg = self.seg["on" if self.rebalance_on else "off"]
        seg["wait_sum"] += wait
        seg["wait_n"] += 1
        seg["resp_sum"] += resp
        seg["resp_n"] += 1

    def _record_metrics(self):
        m = self.stats.windowed_metrics(self.t)
        bc = self.stats.building_counts(self.t)
        learned = [str(b) for b, _ in sorted(bc.items(), key=lambda kv: kv[1], reverse=True)[:4]]
        supply, target = self._zone_supply_target()
        self.metrics_log.append(dict(
            t=round(self.t, 1), day=self.day, hour=hms(self.t),
            rebalance_on=int(self.rebalance_on),
            created=self.stats.created, completed=self.stats.completed,
            queue=len(self.queue),
            avg_wait_s=(round(m["avg_wait"], 1) if m["avg_wait"] is not None else ""),
            avg_resp_s=(round(m["avg_resp"], 1) if m["avg_resp"] is not None else ""),
            z1_supply=supply[1], z1_target=target[1],
            z2_supply=supply[2], z2_target=target[2],
            z3_supply=supply[3], z3_target=target[3],
            top4_learned=",".join(learned),
        ))

    def _zone_supply_target(self):
        """展示口径：全队机器人按当前位置（再平衡按目的地）计供给，目标按热度份额分配。"""
        shares = self.forecaster.zone_shares()
        supply = {z: 0 for z in (1, 2, 3)}
        for r in self.robots:
            z = r.dest_zone if (r.state == "REBALANCE" and r.dest_zone) else world.zone_of(r.x, r.y)
            supply[z] += 1
        target = allocate(shares, self.robot_count)
        return supply, target

    # ---------- 闲时跳转 ----------
    def _maybe_jump(self):
        h = self.hour
        if C.LUNCH_WINDOW[0] <= h < C.LUNCH_WINDOW[1]:
            return
        if C.DINNER_WINDOW[0] <= h < C.DINNER_WINDOW[1]:
            return
        if h < C.LUNCH_WINDOW[0]:
            target = C.LUNCH_WINDOW[0] * 3600
        elif h < C.DINNER_WINDOW[0]:
            target = C.DINNER_WINDOW[0] * 3600
        else:
            # 跳到次日 10:30
            sod = self.t % 86400
            target = 24 * 3600 + 10.5 * 3600
            delta = (target - sod)
            self._jump(delta)
            return
        sod = self.t % 86400
        self._jump(target - sod)

    def _jump(self, delta: float):
        """时间跳跃（跳过闲时）：在途与排队订单就地结算，避免虚增响应时间。"""
        for r in self.robots:
            if r.carrying():
                o = r.order
                o["delivered"] = self.t
                o["resolved_by"] = "timejump"
                self._record_delivery(o)
                if o in self.active:
                    self.active.remove(o)
                r.idle_at(o["door"])
            elif r.state == "REBALANCE":
                r.idle_at(world.STAGING_BY_ZONE[r.dest_zone or 3])
        while self.queue:
            o = self.queue.pop(0)
            o["assigned"] = o["assigned"] or self.t
            o["delivered"] = self.t
            o["resolved_by"] = "timejump"
            self._record_delivery(o)
            if o in self.active:
                self.active.remove(o)
        self.t += delta

    # ---------- 控制 ----------
    def set_speed(self, v: int):
        self.speed = v if v in C.SPEEDS else C.DEFAULT_SPEED

    def toggle_pause(self):
        self.paused = not self.paused

    def toggle_rebalance(self):
        self.rebalance_on = not self.rebalance_on
        m = self.stats.windowed_metrics(self.t)
        self.baseline = dict(
            t=self.t,
            created=self.stats.created,
            completed=self.stats.completed,
            avg_wait=m["avg_wait"],
            avg_resp=m["avg_resp"],
        )

    def toggle_skip(self):
        self.skip_idle = not self.skip_idle

    def reset(self):
        self._reset(self.seed)

    def export_zip(self) -> bytes:
        """导出 zip：订单明细 CSV + 指标时序 CSV + 自动结论分析（json/md）。"""
        return report.export_zip(self)

    # ---------- 实时结论（洞察） ----------
    def _kendall_tau(self, bc: dict[int, int]) -> float:
        """学习到的楼栋热度排序 vs 真实热度排序 的 Kendall τ 相关度（-1~1）。"""
        pairs = conc = 0
        ids = list(C.BUILDING_RATES)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                x = bc[a] - bc[b]
                y = C.BUILDING_RATES[a] - C.BUILDING_RATES[b]
                if x == 0 or y == 0:
                    continue
                pairs += 1
                if (x > 0) == (y > 0):
                    conc += 1
        return (conc - (pairs - conc)) / pairs if pairs else 0.0

    def insight(self) -> dict:
        """实时结论：识别命中、排序相关、供需偏差、再平衡开/关对比。"""
        bc = self.stats.building_counts(self.t)
        learned = [b for b, _ in sorted(bc.items(), key=lambda kv: kv[1], reverse=True)]
        truth = sorted(C.BUILDING_RATES, key=C.BUILDING_RATES.get, reverse=True)
        k = 4
        supply, target = self._zone_supply_target()
        mae = round(sum(abs(supply[z] - target[z]) for z in supply) / 3, 2)
        on, off = self.seg["on"], self.seg["off"]
        cmp = None
        if on["resp_n"] >= 5 and off["resp_n"] >= 5:
            on_resp, off_resp = on["resp_sum"] / on["resp_n"], off["resp_sum"] / off["resp_n"]
            on_wait, off_wait = on["wait_sum"] / on["wait_n"], off["wait_sum"] / off["wait_n"]
            cmp = dict(
                on_wait=round(on_wait, 1), off_wait=round(off_wait, 1),
                on_resp=round(on_resp, 1), off_resp=round(off_resp, 1),
                resp_gain=round((off_resp - on_resp) / off_resp * 100, 1) if off_resp else 0.0,
                wait_gain=round((off_wait - on_wait) / off_wait * 100, 1) if off_wait else 0.0,
                on_n=on["resp_n"], off_n=off["resp_n"],
            )
        return dict(
            learned_top=learned[:k],
            true_top=truth[:k],
            match=len(set(learned[:k]) & set(truth[:k])),
            tau=round(self._kendall_tau(bc), 2),
            supply_mae=mae,
            rebalance_cmp=cmp,
            samples=self.stats.created,
        )

    # ---------- 快照 ----------
    def snapshot(self) -> dict:
        t = self.t
        bc = self.stats.building_counts(t)
        gc = self.stats.gate_counts(t)
        metrics = self.stats.windowed_metrics(t)

        # 热度（预测 / 实际）
        heat_f = self.forecaster.heat()
        mx = max(bc.values()) or 1.0
        heat_a = {b: bc[b] / mx for b in bc}

        # 区域供需（展示口径：全队机器人；再平衡控制仍按空闲池分配）
        shares = self.forecaster.zone_shares()
        supply, target = self._zone_supply_target()

        # 榜单
        top_b = sorted(bc.items(), key=lambda kv: kv[1], reverse=True)[:3]
        top_g = sorted(gc.items(), key=lambda kv: kv[1], reverse=True)[:3]

        # 再平衡开关对比增量
        delta = None
        if self.baseline is not None:
            delta = dict(
                created=self.stats.created - self.baseline["created"],
                completed=self.stats.completed - self.baseline["completed"],
                avg_wait=(metrics["avg_wait"] - self.baseline["avg_wait"])
                          if (metrics["avg_wait"] is not None and self.baseline["avg_wait"] is not None) else None,
                avg_resp=(metrics["avg_resp"] - self.baseline["avg_resp"])
                         if (metrics["avg_resp"] is not None and self.baseline["avg_resp"] is not None) else None,
            )

        return dict(
            t=t,
            day=self.day,
            hour=hms(t),
            paused=self.paused,
            speed=self.speed,
            rebalance_on=self.rebalance_on,
            skip_idle=self.skip_idle,
            created=self.stats.created,
            completed=self.stats.completed,
            queue_len=len(self.queue),
            avg_wait=(round(metrics["avg_wait"], 1) if metrics["avg_wait"] is not None else None),
            avg_resp=(round(metrics["avg_resp"], 1) if metrics["avg_resp"] is not None else None),
            window_n=metrics["n"],
            delta=delta,
            insight=self.insight(),
            robots=[dict(id=r.id, x=round(r.x, 1), y=round(r.y, 1), state=r.state,
                         dest_zone=r.dest_zone,
                         order=(dict(building=r.order["building"], gate=r.order["gate"])
                                if r.order else None))
                    for r in self.robots],
            orders=[dict(id=o["id"], building=o["building"], gate=o["gate"],
                         queued=o["robot_id"] is None) for o in self.active],
            heat_forecast=heat_f,
            heat_actual=heat_a,
            shares=shares,
            zone_supply=supply,
            zone_target=target,
            top_buildings=top_b,
            top_gates=top_g,
        )


def hms(t: float) -> str:
    sod = int(t % 86400)
    return f"{sod // 3600:02d}:{(sod % 3600) // 60:02d}:{sod % 60:02d}"


def fmt(v) -> str:
    return f"{v:.0f}s" if v is not None else "n/a"


# ---------- 无头自检 ----------
if __name__ == "__main__":
    sim = Simulation()
    print(f"无头运行：{sim.robot_count} 台机器人，推进 6 仿真小时")
    for _ in range(6 * 3600 // 30):
        sim.advance(30)
    s = sim.snapshot()
    print(f"时间：第{s['day']}天 {s['hour']} | 总订单 {s['created']} | 完成 {s['completed']}")
    print(f"排队中 {s['queue_len']} | 近2h平均等待 {fmt(s['avg_wait'])} | 平均响应 {fmt(s['avg_resp'])}")
    print("区域份额:", {k: round(v, 2) for k, v in s["shares"].items()},
          "| 供给:", s["zone_supply"], "| 目标:", s["zone_target"])
    print("热门楼宇:", s["top_buildings"], "| 常用大门:", s["top_gates"])
    states = {}
    for r in sim.robots:
        states[r.state] = states.get(r.state, 0) + 1
    print("机器人状态分布:", states)
    ins = s["insight"]
    print("实时结论：识别命中", f"{ins['match']}/4", "| 排序相关 τ =", ins["tau"],
          "| 供需偏差", ins["supply_mae"], "台")
    if ins["rebalance_cmp"]:
        c = ins["rebalance_cmp"]
        print(f"再平衡对比：响应 开{c['on_resp']}s / 关{c['off_resp']}s ({c['resp_gain']:+}%)")
    else:
        print("再平衡对比：样本不足（需分别开启/关闭运行一段时间）")
    z = sim.export_zip()
    print(f"导出 zip：{len(z)} 字节 | 订单明细 {len(sim.orders_log)} 行 | 指标时序 {len(sim.metrics_log)} 行")
