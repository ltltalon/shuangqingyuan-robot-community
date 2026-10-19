"""仿真核心：时钟、订单生命周期、闭环调度、快照、KPI。

闭环（docs/PLAN.md §2）：
  订单到达 → 样本统计 → 需求预测 → 待命分布 → 派单
  → 取餐/送达 → KPI 回流 → 循环

时间步长随需求阶段自适应：高峰 0.5s / 闲时 2.0s（真实仿真，不做瞬移结算）。

无头自检：
    py -X utf8 -m sim.sim
"""
from __future__ import annotations

import math
import random

from . import config as C
from . import report
from . import world
from .dispatch import Dispatcher
from .forecast import Forecaster
from .orders import OrderStream
from .rebalance import (GATE_IDS, GATE_NODE, allocate, gate_home,
                        gate_supply_target, make_policy)
from .robot import Robot
from .stats import Stats, pct


class Simulation:
    def __init__(self, params: C.Params):
        self.params = params
        self._reset()

    # ---------- 初始化 ----------
    def _reset(self):
        p = self.params
        self.t = C.T0
        self.order_seq = 0
        self.stats = Stats()
        self.forecaster = Forecaster(p)
        self.dispatcher = Dispatcher()
        self.policy = make_policy(p.policy)
        self.stream = OrderStream(p, random.Random(p.seed))
        self.queue: list[dict] = []
        self.active: list[dict] = []
        gates = [g["node"] for g in world.GATES]
        self.robots = [Robot(i + 1, gates[i % len(gates)]) for i in range(p.robots)]
        self.building_zone = {b["id"]: b["zone"] for b in world.BUILDINGS}
        self.paused = False
        self.speed = C.DEFAULT_SPEED
        self.skip_idle = C.DEFAULT_SKIP_IDLE
        # 数据历史
        self.orders_log: list[dict] = []
        self.metrics_log: list[dict] = []
        self.last_metric_t = -1e9
        # 累计里程 / 利用率
        self.deadhead_dist = 0.0     # 空驶：去取餐 + 调度
        self.reposition_dist = 0.0   # 其中：调度移动
        self.loaded_dist = 0.0       # 载货行驶
        self.busy_seconds = 0.0
        self.reposition_seconds = 0.0
        self.peak_seconds = 0.0
        self._node_ids = sorted(world.NODES)
        self._node_idx = {nid: i for i, nid in enumerate(self._node_ids)}

    # ---------- 时间 ----------
    @property
    def day(self) -> int:
        return int(self.t // 86400) + 1

    @property
    def hour(self) -> float:
        return (self.t % 86400) / 3600.0

    def advance(self, dt_sim: float):
        while dt_sim > 0:
            step = min(C.TICK_DT_PEAK if C.is_peak(self.hour) else C.TICK_DT_IDLE, dt_sim)
            self.tick(step)
            dt_sim -= step

    def run_until(self, t_end: float):
        """推进到指定仿真时刻（批量实验用）。"""
        while self.t < t_end:
            self.advance(min(1800.0, t_end - self.t))

    # ---------- 单步 ----------
    def tick(self, dt: float):
        self.t += dt
        phase_peak = C.is_peak(self.hour)
        if phase_peak:
            self.peak_seconds += dt

        # 1) 订单到达
        arrivals = self.stream.pull(self.t)
        for raw in arrivals:
            self.order_seq += 1
            o = dict(
                id=self.order_seq - 1,
                building=raw["building"],
                gate=raw["gate"],
                door=world.BUILDING_BY_ID[raw["building"]]["door"],
                created=raw["t"],
                assigned=None, at_gate=None, picked=None, delivered=None,
                robot_id=None,
            )
            self.stats.on_created(raw["t"], o["building"], o["gate"])
            self.queue.append(o)
            self.active.append(o)
        self.forecaster.observe(self.t, arrivals)

        # 2) 移动 + 到达 + 定时器 + 里程
        d = C.ROBOT_SPEED * dt
        for r in self.robots:
            if phase_peak:
                if r.busy():
                    self.busy_seconds += dt
                elif r.state == "REBALANCE":
                    self.reposition_seconds += dt
            if r.state in ("TO_GATE", "DELIVERING", "REBALANCE"):
                moved = min(d, r.remaining_distance())
                r.advance(moved)
                if r.state == "TO_GATE":
                    self.deadhead_dist += moved
                elif r.state == "REBALANCE":
                    self.deadhead_dist += moved
                    self.reposition_dist += moved
                else:
                    self.loaded_dist += moved

            if r.state == "TO_GATE" and r.at_end():
                r.order["at_gate"] = self.t
                r.state = "PICKUP"
                r.timer = C.PICKUP_TIME
            elif r.state == "PICKUP":
                r.timer -= dt
                if r.timer <= 0:
                    r.order["picked"] = self.t
                    r.state = "DELIVERING"
                    r.reroute(world.path(r.anchor_node(), r.order["door"]))
                    r.goal = r.order["door"]
            elif r.state == "DELIVERING" and r.at_end():
                r.state = "UNLOAD"
                r.timer = C.UNLOAD_TIME
            elif r.state == "UNLOAD":
                r.timer -= dt
                if r.timer <= 0:
                    self._complete(r)
            elif r.state == "REBALANCE" and r.at_end():
                r.idle_at(r.node)

        # 3) 派单：FIFO，空闲 + 调度途中（可打断）都可接单
        while self.queue:
            cand = [r for r in self.robots if r.available()]
            if not cand:
                break
            o = self.queue.pop(0)
            best = min(cand, key=lambda r: self.dispatcher.cost(r, o))
            o["approach_m"] = round(
                world.dist(best.anchor_node(), world.gate_node(o["gate"])) * C.METERS_PER_UNIT, 1)
            self.dispatcher.assign(best, o, self.t)

        # 4) 周期性再平衡
        self.policy.tick(self)

        # 5) 指标时序
        if self.t - self.last_metric_t >= C.METRIC_INTERVAL:
            self.last_metric_t = self.t
            self._record_metrics()

    def _complete(self, r: Robot):
        o = r.order
        o["delivered"] = self.t
        o["resolved_by"] = "dispatch"
        self._record_delivery(o)
        if o in self.active:
            self.active.remove(o)
        r.idle_at(o["door"])
        self.policy.on_idle(r, self)

    def _record_delivery(self, o: dict):
        wait = o["assigned"] - o["created"]
        to_gate = o["at_gate"] - o["created"]
        service = o["delivered"] - o["at_gate"]
        resp = o["delivered"] - o["created"]
        self.stats.on_delivered(self.t, wait, to_gate, service, resp)
        self.orders_log.append(dict(
            id=o["id"], building=o["building"], gate=o["gate"], robot_id=o["robot_id"],
            created=round(o["created"], 1), assigned=round(o["assigned"], 1),
            at_gate=round(o["at_gate"], 1),
            picked=round(o["picked"], 1) if o["picked"] is not None else "",
            delivered=round(o["delivered"], 1),
            wait_s=round(wait, 1), to_gate_s=round(to_gate, 1),
            service_s=round(service, 1), response_s=round(resp, 1),
            approach_m=o.get("approach_m"), resolved_by=o.get("resolved_by", "dispatch"),
        ))

    def _record_metrics(self):
        k = self.stats.recent_metrics(self.t)
        rates = self.forecaster.building_rates(self.t)
        learned = [b for b, _ in sorted(rates.items(), key=lambda kv: kv[1], reverse=True)[:4]]
        gs, gt = gate_supply_target(self)
        self.metrics_log.append(dict(
            t=round(self.t, 1), day=self.day, hour=hms(self.t),
            policy=self.params.policy, scenario=self.params.scenario,
            created=self.stats.created, completed=len(self.orders_log),
            queue=len(self.queue),
            wait_p50=k["wait_p50"], to_gate_p50=k["to_gate_p50"], to_gate_p90=k["to_gate_p90"],
            util=round(self.utilization(), 3),
            gA_supply=gs["A"], gA_target=gt["A"],
            gB_supply=gs["B"], gB_target=gt["B"],
            gC_supply=gs["C"], gC_target=gt["C"],
            top4=",".join(map(str, learned)),
        ))

    # ---------- KPI ----------
    def utilization(self) -> float:
        """占用率：执行订单 + 回场调度的时间占高峰总时长（与负载率 ρ 同口径）。"""
        denom = len(self.robots) * self.peak_seconds
        return (self.busy_seconds + self.reposition_seconds) / denom if denom > 0 else 0.0

    def kpi(self, exclude_warmup: bool = False) -> dict:
        rows = [o for o in self.orders_log
                if o["resolved_by"] == "dispatch"
                and (not exclude_warmup or o["created"] >= C.WARMUP_END)]
        n = len(rows)
        if not n:
            return dict(n=0, wait_p50=None, wait_avg=None, to_gate_p50=None,
                        to_gate_p90=None, resp_p50=None, resp_p90=None,
                        util=round(self.utilization(), 3),
                        deadhead_m=None, reposition_m=None, created=self.stats.created)
        waits = [o["wait_s"] for o in rows]
        tg = [o["to_gate_s"] for o in rows]
        resp = [o["response_s"] for o in rows]
        return dict(
            n=n,
            wait_p50=round(pct(waits, 0.5), 1),
            wait_avg=round(sum(waits) / n, 1),
            to_gate_p50=round(pct(tg, 0.5), 1),
            to_gate_p90=round(pct(tg, 0.9), 1),
            resp_p50=round(pct(resp, 0.5), 1),
            resp_p90=round(pct(resp, 0.9), 1),
            util=round(self.utilization(), 3),
            deadhead_m=round(self.deadhead_dist * C.METERS_PER_UNIT / n, 1),
            reposition_m=round(self.reposition_dist * C.METERS_PER_UNIT / n, 1),
            created=self.stats.created,
        )

    # ---------- 真值（评估用） ----------
    def truth_weights(self, t: float | None = None) -> dict[int, float]:
        t = self.t if t is None else t
        if self.params.scenario == "shift" and int(t // 86400) + 1 >= C.SHIFT_DAY:
            return C.SHIFT_WEIGHTS
        return C.BUILDING_WEIGHTS

    def true_gate_share(self, t: float | None = None) -> dict[str, float]:
        t = self.t if t is None else t
        w = self.truth_weights(t)
        out = {g["id"]: 0.0 for g in world.GATES}
        for b, wb in w.items():
            for g, pref in world.GATE_PREFS[b].items():
                out[g] += wb * pref
        tot = sum(out.values()) or 1.0
        return {g: out[g] / tot for g in out}

    def _tau(self, rates: dict[int, float]) -> float:
        truth = self.truth_weights()
        pairs = conc = 0
        ids = list(truth)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                x = rates[a] - rates[b]
                y = truth[a] - truth[b]
                if x == 0 or y == 0:
                    continue
                pairs += 1
                if (x > 0) == (y > 0):
                    conc += 1
        return (conc - (pairs - conc)) / pairs if pairs else 0.0

    # ---------- 控制 ----------
    def set_speed(self, v: int):
        self.speed = v if v in C.SPEEDS else C.DEFAULT_SPEED

    def toggle_pause(self):
        self.paused = not self.paused

    def toggle_skip(self):
        self.skip_idle = not self.skip_idle

    def reset(self):
        self._reset()

    def export_zip(self, twin=None) -> bytes:
        """导出 zip：订单明细 / 指标时序 / analysis.json / 结论分析.md / report.html。"""
        return report.export_zip(self, twin)

    def insight(self) -> dict:
        rates = self.forecaster.building_rates(self.t)
        learned = [b for b, _ in sorted(rates.items(), key=lambda kv: kv[1], reverse=True)]
        truth = [b for b, _ in sorted(self.truth_weights().items(), key=lambda kv: kv[1], reverse=True)]
        k = 4
        share = self.forecaster.gate_share(self.t)
        true_share = self.true_gate_share()
        gate_mae = sum(abs(share[g] - true_share[g]) for g in share) / len(share)
        return dict(
            learned_top=learned[:k], true_top=truth[:k],
            match=len(set(learned[:k]) & set(truth[:k])),
            tau=round(self._tau(rates), 2),
            gate_mae=round(gate_mae, 3),
            samples=self.stats.created,
        )

    # ---------- 快照 ----------
    def snapshot(self) -> dict:
        t = self.t
        k = self.stats.recent_metrics(t)
        rates = self.forecaster.building_rates(t)
        heat_f = self.forecaster.heat(t)
        obs = self.forecaster.observed_rate(t)
        mx = max(obs.values()) or 1.0
        heat_o = {b: obs[b] / mx for b in obs}
        gs, gt = gate_supply_target(self)
        share = self.forecaster.gate_share(t)
        true_share = self.true_gate_share(t)
        counts = self.stats.building_counts(t)
        top_b = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:3]
        state_counts: dict[str, int] = {}
        for r in self.robots:
            state_counts[r.state] = state_counts.get(r.state, 0) + 1
        robots = []
        for r in self.robots:
            path_idx = ([self._node_idx[n] for n in r.path[r.seg + 1:]]
                        if r.state != "IDLE" and len(r.path) > 1 else [])
            gx, gy = r.goal_xy()
            robots.append([r.id, round(r.x, 1), round(r.y, 1), r.state,
                           r.dest, round(gx, 1), round(gy, 1), path_idx])
        orders = [[o["id"], o["building"], o["gate"], 1 if o["robot_id"] is None else 0]
                  for o in self.active]
        return dict(
            t=round(t, 1), day=self.day, hour=hms(t),
            phase="高峰" if C.is_peak(self.hour) else "闲时",
            warmup=t < C.WARMUP_END,
            paused=self.paused, speed=self.speed, skip_idle=self.skip_idle,
            params=self.params.to_dict(),
            created=self.stats.created, completed=len(self.orders_log),
            queue_len=len(self.queue),
            kpi_window=dict(n=k["n"], wait_p50=k["wait_p50"],
                            to_gate_p50=k["to_gate_p50"], to_gate_p90=k["to_gate_p90"],
                            resp_p50=k["resp_p50"], resp_p90=k["resp_p90"]),
            kpi=self.kpi(),
            state_counts=state_counts,
            robots=robots, orders=orders,
            heat_forecast=heat_f, heat_observed=heat_o,
            rates={b: round(v, 1) for b, v in rates.items()},
            zone_shares=None,
            gate_supply=gs, gate_target=gt,
            gate_share=share, gate_true_share=true_share,
            gate_rates={g: round(v, 1) for g, v in self.forecaster.gate_rates(t).items()},
            top_buildings=top_b,
            insight=self.insight(),
        )


def hms(t: float) -> str:
    sod = int(t % 86400)
    return f"{sod // 3600:02d}:{(sod % 3600) // 60:02d}:{sod % 60:02d}"


# ---------- 无头自检 ----------
if __name__ == "__main__":
    p = C.Params(robots=100, load=0.8, policy="gate", compare="off", scenario="shift")
    print(f"无头运行：N={p.robots} ρ={p.load} 策略={p.policy} 场景={p.scenario}")
    sim = Simulation(p)
    sim.run_until(86400 + 19.5 * 3600)      # 跑到第 2 天 19:30（覆盖突变后的两个高峰）
    s = sim.snapshot()
    k = sim.kpi(exclude_warmup=True)
    print(f"时间：第{s['day']}天 {s['hour']} | 订单 {s['created']} | 完成 {s['completed']}")
    print(f"到门 P50 {k['to_gate_p50']}s / P90 {k['to_gate_p90']}s | 等待 P50 {k['wait_p50']}s"
          f" | 利用率 {k['util']:.0%} | 空驶 {k['deadhead_m']}m/单（调度 {k['reposition_m']}m）")
    ins = s["insight"]
    print(f"学习：Top4 命中 {ins['match']}/4 | τ={ins['tau']} | 门份额 MAE={ins['gate_mae']}")
    z = sim.export_zip()
    print(f"导出 zip：{len(z)} 字节 | 订单 {len(sim.orders_log)} 行 | 指标 {len(sim.metrics_log)} 行")
