"""门站制仿真：真实小区（双清苑）晚餐高峰的最后一公里配送。

规则（来源见 sim/config.py 的标注）：
  骑手把外卖交到所属门站 → 站内最多 2 台车「接单中」，其余待命 →
  一单一舱，舱满或收到第一单满 5 分钟即发车 → 一台离站，待命车补位 →
  多单按顺路排序 → 宅前路 → 单元门 → 候梯 / 乘梯 → 入户门外交付
  （无人应答则机械臂放门口，不带回）→ 下楼 → 返站。

订单落在哪（地图数据来自 CAD 总图，见 sim/world.py 的 SiteMap）：
  门：按到站份额（= 片区户数 ÷ 全小区户数）；楼：门内按各楼户数；单元：楼内按各单元户数；
  楼层：在该单元的实际层数内均匀抽取。14、24 号楼不接单。

院内行驶时间（_leg / _depart）：
  门站 ↔ 楼：路网上「门节点 ↔ 该楼上路点」的最快行驶时间 + (|off| + setback) ÷ 宅前路速度；
  不同楼之间：两楼上路点之间的最快行驶时间 + 两端各自的 (|off| + setback) ÷ 宅前路速度；
  同一栋楼的两个单元之间：|off 之差| ÷ 宅前路速度。
  off = 从上路点沿道路中心线到该单元垂足的里程（带正负号），setback = 单元门到垂足的距离，
  两者都是地图里每个单元的实际数值（算法见 tools/build_site_map.py 的文件头）。
  每栋楼只有一个上路点，朝门一侧的单元会被算成先到上路点再折回，行驶时间偏长（核对表第八节有逐单元的数）。

与旧的抽象沙盘（sim/sim.py）互不依赖。订单流只由 seed 与需求参数决定，
换车队 / 舱数 / 速度 / 备用车策略时订单完全相同（配对比较）。

无头自检：
    .venv/bin/python -X utf8 -m sim.station
"""
from __future__ import annotations

import itertools
import math
import random

from . import config as C
from . import world
from .stats import pct

STATES = ("SPARE", "IDLE", "LOADING", "OUT", "INDOOR", "BACK")


def _poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


class Order:
    __slots__ = ("id", "t", "gate", "building", "unit", "off", "setback", "pos", "foot", "floor", "absent",
                 "wait_up", "ride", "wait_down", "hand_s", "up_s", "down_s",
                 "loaded", "depart", "enter", "door", "done", "robot",
                 "trip_size", "stop_idx", "pre_indoor")

    def __init__(self):
        self.loaded = self.depart = self.enter = self.door = self.done = None
        self.robot = None
        self.trip_size = 0
        self.stop_idx = 0
        self.pre_indoor = 0.0


class Bot:
    __slots__ = ("id", "gate", "spare", "state", "x", "y", "node", "orders",
                 "first_load", "ready_at", "steps", "step_i", "rem", "path", "seg",
                 "erem", "acc", "dist", "depart_t", "trip_orders", "idle_since")

    def __init__(self, bid: int, gate: str, node: str, xy: tuple[float, float], spare: bool):
        self.id = bid
        self.gate = gate
        self.spare = spare
        self.state = "SPARE" if spare else "IDLE"
        self.node = node
        self.x, self.y = xy
        self.orders: list[Order] = []
        self.first_load = None
        self.ready_at = 0.0
        self.steps = None
        self.step_i = 0
        self.rem = None
        self.path = None
        self.seg = 0
        self.erem = None
        self.acc = None
        self.dist = 0.0
        self.depart_t = None
        self.trip_orders: list[Order] = []
        self.idle_since = C.SITE_T0


class StationSim:
    def __init__(self, params: C.StationParams, site: world.SiteMap | None = None):
        self.params = params
        speeds = dict(C.SITE_SPEEDS, road=params.road_speed, path=params.path_speed)   # 门区速度不变
        self.site = site or world.load_site(speeds=speeds, scale_factor=params.scale)
        self._reset()

    # ---------- 初始化 ----------
    def _reset(self):
        p, site = self.params, self.site
        self.t = C.SITE_T0
        self.paused = False
        self.speed = C.DEFAULT_SPEED
        self.finished = False
        self.v_path = p.path_speed               # 宅前路：退距 + 沿楼找单元的那一段
        self.gate_ids = [g["id"] for g in site.gates]
        self.robots: list[Bot] = []
        self.by_gate: dict[str, list[Bot]] = {}
        fleet = p.fleet()
        for g in site.gates:
            n = fleet[g["id"]]
            n_spare = 0 if (p.spare_active or n < 2) else 1
            bots = []
            for i in range(n):
                b = Bot(len(self.robots) + 1, g["id"], g["node"], g["pos"], spare=i >= n - n_spare)
                self.robots.append(b)
                bots.append(b)
            self.by_gate[g["id"]] = bots
        self.queue: dict[str, list[Order]] = {g: [] for g in self.gate_ids}
        self.gstat = {g: dict(vacant_s=0.0, starve_s=0.0, busy_s=0.0, queue_peak=0, queue_peak_t=None,
                              queue_at_peak_end=None) for g in self.gate_ids}
        self.pending = self._generate()          # 未到站的订单（按时间升序）
        self.pending_i = 0
        self.created = 0
        self.orders_log: list[Order] = []        # 已送达
        self.trips_log: list[dict] = []
        self.series: list[dict] = []
        self._last_series = -1e9
        self._tour_cache: dict = {}

    def _generate(self) -> list[Order]:
        """预生成整晚订单。两个独立的随机数发生器，各管各的，互不影响：

          rng_a（种子 seed）：每分钟来几单、到站时刻、门（按到站份额 = 片区户数占比）、
                              楼栋（门内按各楼户数；不接单的楼不在候选里）。
          rng_b（种子 seed × 7919 + 13）：单元（楼内按各单元户数）、楼层（该单元实际层数内均匀）、
                              是否无人在家、上行 / 下行候梯、中途停靠次数、交付时长。每单固定按这个顺序抽。

        订单流只由 seed、需求（demand）、楼内参数（lift_wait_s、absent_p）和地图决定，
        与车队、舱数、行驶速度、备用车策略无关 —— 换这些条件时订单完全相同（配对比较）。
        """
        p, site = self.params, self.site
        rng_a = random.Random(p.seed)
        rng_b = random.Random(p.seed * 7919 + 13)
        shares = [g["share"] for g in site.gates]
        by_id = site.building_by_id
        # 门内的候选楼栋与权重：只有接单的楼，按户数
        weights = {g["id"]: [(b, by_id[b]["households"]) for b in g["buildings"] if by_id[b]["orders"]]
                   for g in site.gates}
        unit_w = {b["id"]: [u["households"] for u in b["units"]] for b in site.buildings if b["orders"]}
        lo, mode, hi = C.SITE_LIFT_WAIT_SHAPE
        out: list[Order] = []
        m = C.SITE_T0
        while m < C.SITE_ARRIVAL_END:
            lam = p.demand * C.site_demand_factor(m + 30.0) / 60.0
            for _ in range(_poisson(rng_a, lam)):
                o = Order()
                o.t = m + rng_a.random() * 60.0
                o.gate = rng_a.choices(self.gate_ids, shares)[0]
                bw = weights[o.gate]
                o.building = rng_a.choices([b for b, _ in bw], [w for _, w in bw])[0]
                units = by_id[o.building]["units"]
                o.unit = rng_b.choices(range(len(units)), unit_w[o.building])[0]
                u = units[o.unit]
                o.off, o.setback, o.pos, o.foot = u["off"], u["setback"], u["pos"], u["foot"]
                # p.floors 只是备用值：地图里每个接单的单元都有层数，这里的 or 不会走到
                o.floor = rng_b.randint(1, u["floors"] or p.floors)
                o.absent = rng_b.random() < p.absent_p
                w = p.lift_wait_s
                o.wait_up = rng_b.triangular(lo * w, hi * w, mode * w)
                o.wait_down = C.SITE_LIFT_DOWN_RATIO * rng_b.triangular(lo * w, hi * w, mode * w)
                stops = sum(1 for _ in range(o.floor - 1) if rng_b.random() < C.SITE_LIFT_STOP_P)
                hand = rng_b.triangular(C.SITE_HANDOVER[0], C.SITE_HANDOVER[2], C.SITE_HANDOVER[1])
                if o.floor == 1:
                    o.wait_up = o.wait_down = o.ride = 0.0
                else:
                    o.ride = (C.SITE_LIFT_DOOR_S + C.SITE_LIFT_FLOOR_S * (o.floor - 1)
                              + C.SITE_LIFT_STOP_S * stops)
                o.hand_s = (C.SITE_ABSENT_WAIT_S + C.SITE_ARM_PLACE_S) if o.absent else hand
                walk = (C.SITE_LOBBY_M + C.SITE_CORRIDOR_M) / C.SITE_UNIT_SPEED
                o.up_s = C.SITE_DOOR_S + walk + o.wait_up + o.ride
                o.down_s = walk + o.wait_down + o.ride
                out.append(o)
            m += 60.0
        out.sort(key=lambda o: o.t)
        for i, o in enumerate(out):
            o.id = i
        return out

    # ---------- 时间 ----------
    @property
    def hour(self) -> float:
        return self.t / 3600.0

    def phase(self) -> str:
        if self.finished:
            return "结束"
        if self.t < C.SITE_PEAK[0]:
            return "预热"
        if self.t < C.SITE_PEAK[1]:
            return "高峰"
        return "收尾"

    def advance(self, dt_sim: float):
        while dt_sim > 1e-9 and not self.finished:
            step = min(C.SITE_TICK, dt_sim)
            self.tick(step)
            dt_sim -= step

    def run(self):
        """跑完整个晚高峰（批量实验用）。"""
        while not self.finished:
            self.tick(C.SITE_TICK)
        return self

    # ---------- 路线 ----------
    def _leg(self, a_node: str, a: Order | None, b_node: str, b: Order | None,
             same_building: bool) -> float:
        """两个停靠点之间的行驶秒数（含宅前路）。a / b 是该停靠点的订单（取它所在单元的 off 与 setback），
        None 表示门站。same_building = 两单在同一栋楼：只算沿楼从一个单元到另一个单元。"""
        if same_building:
            return abs(a.off - b.off) / self.v_path
        t = self.site.travel_time(a_node, b_node)
        for o in (a, b):
            if o is not None:
                t += (o.setback + abs(o.off)) / self.v_path
        return t

    def _plan(self, gate_node: str, orders: list[Order]) -> tuple[float, list[Order]]:
        """顺路排序：总行驶时间最短；并列时让各单更早到门（近的先送）。"""
        if not orders:
            return 0.0, []
        key = (gate_node, tuple(o.id for o in orders))
        hit = self._tour_cache.get(key)
        if hit is not None:
            return hit[0], [self.pending[i] for i in hit[1]]
        bld = self.site.building_by_id
        best = None
        for perm in itertools.permutations(orders):
            drive = arrive_sum = clock = 0.0
            node, prev, cur_b = gate_node, None, None
            for o in perm:
                leg = self._leg(node, prev, bld[o.building]["node"], o, cur_b == o.building)
                drive += leg
                clock += leg + o.up_s
                arrive_sum += clock
                clock += o.hand_s + o.down_s
                node, prev, cur_b = bld[o.building]["node"], o, o.building
            drive += self._leg(node, prev, gate_node, None, False)
            score = (round(drive / 10.0), arrive_sum)
            if best is None or score < best[0]:
                best = (score, drive, perm)
        self._tour_cache[key] = (best[1], tuple(o.id for o in best[2]))
        return best[1], list(best[2])

    # ---------- 单步 ----------
    def tick(self, dt: float):
        self.t += dt
        t = self.t
        in_peak = C.SITE_PEAK[0] <= t < C.SITE_PEAK[1]

        # 1) 骑手到站
        while self.pending_i < len(self.pending) and self.pending[self.pending_i].t <= t:
            o = self.pending[self.pending_i]
            self.pending_i += 1
            self.created += 1
            self.queue[o.gate].append(o)

        # 2) 在途机器人推进
        for r in self.robots:
            if r.steps is not None:
                self._advance(r, dt)

        # 3) 各门站：补位 → 装舱 → 发车
        p = self.params
        for g in self.site.gates:
            gid, bots, q = g["id"], self.by_gate[g["id"]], self.queue[g["id"]]
            loading = [r for r in bots if r.state == "LOADING"]
            if len(loading) < p.slots:
                idle = sorted((r for r in bots if r.state == "IDLE"), key=lambda r: r.idle_since)
                for r in idle[:p.slots - len(loading)]:
                    r.state = "LOADING"
                    r.first_load = None
                    r.ready_at = t
                    loading.append(r)
            while q:
                cand = [r for r in loading if len(r.orders) < p.cap]
                if not cand:
                    break
                o = q[0]

                def extra(r, o=o):
                    base, _ = self._plan(g["node"], r.orders)
                    new, _ = self._plan(g["node"], r.orders + [o])
                    return (round((new - base) / 10.0), r.first_load if r.first_load is not None else math.inf)

                r = min(cand, key=extra)
                q.pop(0)
                if r.first_load is None:
                    r.first_load = t
                r.ready_at = max(r.ready_at, t) + C.SITE_LOAD_S
                o.loaded = r.ready_at
                o.robot = r.id
                r.orders.append(o)
            for r in loading:
                if r.orders and t >= r.ready_at and (
                        len(r.orders) >= p.cap or t - r.first_load >= p.max_wait_s):
                    self._depart(r, g)
            st = self.gstat[gid]
            if in_peak:
                st["vacant_s"] += (p.slots - sum(1 for r in bots if r.state == "LOADING")) * dt
                st["busy_s"] += sum(1 for r in bots if r.state in ("LOADING", "OUT", "INDOOR", "BACK")) * dt
                if q:
                    st["starve_s"] += dt
            if len(q) > st["queue_peak"]:
                st["queue_peak"], st["queue_peak_t"] = len(q), t
            if st["queue_at_peak_end"] is None and t >= C.SITE_PEAK[1]:
                st["queue_at_peak_end"] = len(q)

        # 4) 时序采样（每分钟）
        if t - self._last_series >= 60.0:
            self._last_series = t
            self.series.append(dict(
                t=round(t), queue={g: len(self.queue[g]) for g in self.gate_ids},
                out=sum(1 for r in self.robots if r.steps is not None),
                delivered=len(self.orders_log)))

        # 5) 结束判定
        if t >= C.SITE_ARRIVAL_END and self.pending_i >= len(self.pending):
            busy = any(self.queue[g] for g in self.gate_ids) or any(r.orders or r.steps for r in self.robots)
            if not busy or t >= C.SITE_HARD_END:
                self.finished = True

    def _depart(self, r: Bot, g: dict):
        bld = self.site.building_by_id
        _, seq = self._plan(g["node"], r.orders)
        steps = []
        cur_b, prev_off = None, 0.0
        for i, o in enumerate(seq):
            b = bld[o.building]
            o.depart, o.trip_size, o.stop_idx = self.t, len(seq), i
            # 宅前路那一段（沿路找单元 + 穿过退距）不在路网上，按时间停留；画面上把车放在该单元的垂足处
            if cur_b == o.building:
                steps.append(("dwell", abs(o.off - prev_off) / self.v_path, "drive", "OUT", o.foot))
            else:
                steps.append(("move", b["node"], "drive", "OUT"))
                steps.append(("dwell", (o.setback + abs(o.off)) / self.v_path, "drive", "OUT", o.foot))
            steps.append(("ev", "enter", o))
            steps.append(("dwell", o.up_s, "indoor", "INDOOR", o.pos))      # 楼内：画在单元门处
            steps.append(("ev", "door", o))
            steps.append(("dwell", o.hand_s, "handover", "INDOOR", o.pos))
            steps.append(("ev", "done", o))
            steps.append(("dwell", o.down_s, "indoor", "INDOOR", o.pos))
            last = i == len(seq) - 1
            if last or seq[i + 1].building != o.building:
                steps.append(("dwell", (o.setback + abs(o.off)) / self.v_path,
                              "return" if last else "drive", "BACK" if last else "OUT", o.foot))
            cur_b, prev_off = o.building, o.off
        steps.append(("move", g["node"], "return", "BACK"))
        r.steps, r.step_i, r.rem, r.path, r.erem = steps, 0, None, None, None
        r.acc = dict(drive=0.0, indoor=0.0, handover=0.0, **{"return": 0.0})
        r.dist = 0.0
        r.depart_t = self.t
        r.trip_orders = seq
        r.orders = list(seq)
        r.state = "OUT"

    def _advance(self, r: Bot, dt: float):
        budget = dt
        site = self.site
        while budget > 1e-9:
            if r.step_i >= len(r.steps):
                self._arrive(r, self.t - budget)
                return
            st = r.steps[r.step_i]
            kind = st[0]
            if kind == "ev":
                now, o = self.t - budget, st[2]
                if st[1] == "enter":
                    o.enter = now
                    o.pre_indoor = r.acc["indoor"] + r.acc["handover"]
                elif st[1] == "door":
                    o.door = now
                else:
                    o.done = now
                    self.orders_log.append(o)
                    r.orders.remove(o)
                r.step_i += 1
            elif kind == "dwell":
                if r.rem is None:
                    r.rem = st[1]
                    r.state = st[3]
                    if st[4] is not None:
                        r.x, r.y = st[4]
                    else:
                        r.x, r.y = site.nodes[r.node]
                use = min(budget, r.rem)
                r.rem -= use
                budget -= use
                r.acc[st[2]] += use
                if r.rem <= 1e-9:
                    r.rem = None
                    r.step_i += 1
            else:  # move
                if r.path is None:
                    r.path = site.path(r.node, st[1])
                    r.seg = 0
                    r.erem = None
                    r.state = st[3]
                    r.x, r.y = site.nodes[r.node]
                if r.seg >= len(r.path) - 1:
                    r.path = None
                    r.step_i += 1
                    continue
                a, b = r.path[r.seg], r.path[r.seg + 1]
                length, speed = site.edge_info[(a, b)]
                if r.erem is None:
                    r.erem = length
                can = budget * speed
                if can >= r.erem:
                    used = r.erem / speed
                    budget -= used
                    r.acc[st[2]] += used
                    r.dist += r.erem
                    r.erem = None
                    r.seg += 1
                    r.node = b
                    r.x, r.y = site.nodes[b]
                else:
                    r.erem -= can
                    r.dist += can
                    r.acc[st[2]] += budget
                    budget = 0.0
                    (x1, y1), (x2, y2) = site.nodes[a], site.nodes[b]
                    f = 1.0 - r.erem / (length or 1.0)
                    r.x, r.y = x1 + (x2 - x1) * f, y1 + (y2 - y1) * f
        if r.step_i >= len(r.steps):
            self._arrive(r, self.t)

    def _arrive(self, r: Bot, now: float):
        acc = r.acc
        self.trips_log.append(dict(
            robot=r.id, gate=r.gate, first_load=r.first_load, depart=r.depart_t, back=now,
            n=len(r.trip_orders), load_wait=r.depart_t - r.first_load,
            drive=acc["drive"], indoor=acc["indoor"], handover=acc["handover"], ret=acc["return"],
            turnaround=now - r.first_load, dist=r.dist,
            buildings=[o.building for o in r.trip_orders]))
        r.steps, r.path, r.rem, r.erem = None, None, None, None
        r.orders, r.trip_orders = [], []
        r.first_load = None
        r.state = "IDLE"
        r.idle_since = now
        r.x, r.y = self.site.nodes[r.node]

    # ---------- KPI ----------
    def order_rows(self, peak_only: bool = True) -> list[dict]:
        """已送达订单的分段耗时（秒）。总时长 = 骑手到站 → 机器人到入户门外。"""
        rows = []
        for o in self.orders_log:
            if peak_only and not (C.SITE_PEAK[0] <= o.t < C.SITE_PEAK[1]):
                continue
            rows.append(dict(
                id=o.id, gate=o.gate, building=o.building, unit=o.unit, floor=o.floor, absent=o.absent,
                created=o.t, total=o.door - o.t, to_done=o.done - o.t,
                queue=o.loaded - C.SITE_LOAD_S - o.t, cabin=o.depart - (o.loaded - C.SITE_LOAD_S),
                drive=o.enter - o.depart - o.pre_indoor, pre_indoor=o.pre_indoor,
                indoor_up=o.door - o.enter, lift_wait=o.wait_up, lift_ride=o.ride,
                handover=o.hand_s, trip_size=o.trip_size, stop_idx=o.stop_idx))
        return rows

    def trip_rows(self, peak_only: bool = True) -> list[dict]:
        return [tr for tr in self.trips_log
                if not peak_only or C.SITE_PEAK[0] <= tr["depart"] < C.SITE_PEAK[1]]

    def undelivered(self, peak_only: bool = True) -> int:
        done = {o.id for o in self.orders_log}
        return sum(1 for o in self.pending[:self.pending_i]
                   if o.id not in done and (not peak_only or C.SITE_PEAK[0] <= o.t < C.SITE_PEAK[1]))

    def gate_summary(self) -> dict:
        peak_s = min(max(self.t, C.SITE_PEAK[0]), C.SITE_PEAK[1]) - C.SITE_PEAK[0]
        out = {}
        for g in self.gate_ids:
            st, bots = self.gstat[g], self.by_gate[g]
            n_op = sum(1 for r in bots if not r.spare)
            out[g] = dict(
                fleet=len(bots), operating=n_op,
                vacant_share=st["vacant_s"] / (self.params.slots * peak_s) if peak_s else 0.0,
                starve_min=st["starve_s"] / 60.0,
                util=st["busy_s"] / (n_op * peak_s) if peak_s and n_op else 0.0,
                queue_peak=st["queue_peak"], queue_peak_t=st["queue_peak_t"],
                queue_at_peak_end=st["queue_at_peak_end"] if st["queue_at_peak_end"] is not None
                else len(self.queue[g]))
        return out

    def kpi(self) -> dict:
        """页面用的实时 KPI：优先统计高峰订单，高峰前用全部已送达订单。"""
        rows = self.order_rows(True) or self.order_rows(False)
        trips = self.trip_rows(True) or self.trip_rows(False)
        return summarize(rows, trips)

    # ---------- 控制 ----------
    def set_speed(self, v: int):
        self.speed = v if v in C.SPEEDS else C.DEFAULT_SPEED

    def reset(self):
        self._reset()

    # ---------- 快照 ----------
    def snapshot(self) -> dict:
        t = self.t
        idx = self.site.idx
        robots = []
        counts = {s: 0 for s in STATES}
        for r in self.robots:
            counts[r.state] += 1
            pth = [idx[n] for n in r.path[r.seg + 1:]] if r.path else []
            robots.append([r.id, round(r.x, 1), round(r.y, 1), r.state,
                           self.gate_ids.index(r.gate), len(r.orders), pth])
        rows = self.order_rows(True) or self.order_rows(False)
        trips = self.trip_rows(True) or self.trip_rows(False)
        gsum = self.gate_summary()
        gates = []
        for g in self.site.gates:
            gid = g["id"]
            bots = self.by_gate[gid]
            grow = [x for x in rows if x["gate"] == gid]
            gtr = [x for x in trips if x["gate"] == gid]
            s = summarize(grow, gtr)
            gates.append(dict(
                id=gid, name=g["name"], queue=len(self.queue[gid]),
                loading=[[r.id, len(r.orders),
                          round(t - r.first_load) if r.first_load is not None else None]
                         for r in bots if r.state == "LOADING"],
                idle=sum(1 for r in bots if r.state == "IDLE"),
                out=sum(1 for r in bots if r.steps is not None),
                spare=sum(1 for r in bots if r.state == "SPARE"),
                n=s["n"], total_mean=s["total_mean"], total_p90=s["total_p90"],
                queue_p90=s["queue_p90"], turn_mean=s["turn_mean"], cap_cycle=s["cap_cycle"],
                **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in gsum[gid].items()}))
        bld = {}
        for o in self.pending[:self.pending_i]:
            e = bld.setdefault(o.building, [0, 0])
            e[1 if o.done is not None else 0] += 1
        return dict(
            t=round(t, 1), hour=hms(t), phase=self.phase(), finished=self.finished,
            paused=self.paused, speed=self.speed, params=self.params.to_dict(),
            created=self.created, delivered=len(self.orders_log),
            waiting=sum(len(q) for q in self.queue.values()),
            kpi=summarize(rows, trips), kpi_scope="高峰订单" if self.order_rows(True) else "全部订单",
            assumed=dict(turnaround=C.SITE_ASSUMED_TURNAROUND, capacity=C.SITE_ASSUMED_CAPACITY),
            state_counts=counts, robots=robots, gates=gates, buildings=bld)


def summarize(rows: list[dict], trips: list[dict]) -> dict:
    """订单 + 车次 → 指标字典（秒）。空集合返回 None 值。"""
    def stat(key, src=rows):
        v = [x[key] for x in src]
        return v

    def mean(v):
        return round(sum(v) / len(v), 1) if v else None

    def q(v, p):
        return round(pct(v, p), 1) if v else None

    tot, que = stat("total"), stat("queue")
    turn = stat("turnaround", trips)
    n_trip = len(trips)
    per_trip = sum(tr["n"] for tr in trips) / n_trip if n_trip else None
    turn_mean = sum(turn) / n_trip if n_trip else None
    return dict(
        n=len(rows),
        total_mean=mean(tot), total_p50=q(tot, 0.5), total_p90=q(tot, 0.9),
        done_mean=mean(stat("to_done")),
        queue_mean=mean(que), queue_p90=q(que, 0.9),
        seg_queue=mean(que), seg_cabin=mean(stat("cabin")), seg_drive=mean(stat("drive")),
        seg_pre_indoor=mean(stat("pre_indoor")), seg_indoor_up=mean(stat("indoor_up")),
        trips=n_trip, per_trip=round(per_trip, 2) if per_trip else None,
        turn_mean=round(turn_mean, 1) if turn_mean else None,
        turn_p50=q(turn, 0.5), turn_p90=q(turn, 0.9),
        cyc_load=mean(stat("load_wait", trips)), cyc_drive=mean(stat("drive", trips)),
        cyc_indoor=mean(stat("indoor", trips)), cyc_handover=mean(stat("handover", trips)),
        cyc_return=mean(stat("ret", trips)),
        cap_cycle=round(per_trip * 3600.0 / turn_mean, 2) if turn_mean else None,
    )


def hms(t: float) -> str:
    sod = int(t % 86400)
    return f"{sod // 3600:02d}:{(sod % 3600) // 60:02d}:{sod % 60:02d}"


# ---------- 无头自检 ----------
if __name__ == "__main__":
    import time
    for level in C.SITE_LEVELS:
        p = C.StationParams.from_dict(dict(level=level, seed=1))
        t0 = time.time()
        sim = StationSim(p).run()
        k = sim.kpi()
        gs = sim.gate_summary()
        print(f"[{C.SITE_LEVELS[level]['name']}] 需求 {p.demand:.0f} 单/h | 车队 {sum(p.fleet().values())} 台"
              f" | 结束于 {hms(sim.t)} | 高峰订单 {k['n']}（未送达 {sim.undelivered()}）| {time.time() - t0:.1f}s")
        print(f"   总时长 均值 {k['total_mean'] / 60:.1f} / P50 {k['total_p50'] / 60:.1f} / P90 {k['total_p90'] / 60:.1f} 分钟"
              f" | 周转 {k['turn_mean'] / 60:.1f} 分钟 | {k['per_trip']} 单/趟 | 周期运力 {k['cap_cycle']} 单/车·h")
        print("   " + " | ".join(
            f"{g} 运营{v['operating']} 积压峰值{v['queue_peak']} 空缺{v['vacant_share']:.0%}" for g, v in gs.items()))
    assert sim.snapshot()["robots"], "快照应包含机器人"
