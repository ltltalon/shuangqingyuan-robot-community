"""调度策略：空闲机器人的待命分布（实验对照用）。

策略：
  off      不调度：送完就停在楼下（基线）
  nearest  回最近大门
  zone     区域份额（旧版做法：区域中心待命，保留作对照）
  gate     大门份额（新）：按学到的大门需求份额把空闲机器人布在三个大门，
           送完餐后综合「需求份额 / 距离」选择回哪个门

真实版升级方向：优化 / 强化学习（i-Rebalance、DeepPool、MFRL）。
"""
from __future__ import annotations

from . import config as C
from .world import GATES, STAGING_BY_ZONE, ZONES, dist, gate_node, path, zone_of

GATE_IDS = [g["id"] for g in GATES]
GATE_NODE = {g["id"]: g["node"] for g in GATES}
ZONE_IDS = [z["id"] for z in ZONES]

REBALANCE_DIST_BIAS = 300.0   # 距离惩罚尺度（单位）：越大越不介意跑远


def _thresholds(pool_size: int) -> tuple[int, int, int]:
    """动态阈值：(供过于求阈值, 缺口触发阈值, 每轮最大移动数)。

    规模越大阈值越高——避免在小幅波动上反复搬机器人（距离代价很贵）。
    """
    surplus_need = max(4, int(0.08 * pool_size))
    deficit_need = max(3, int(0.05 * pool_size))
    budget = max(1, pool_size // 100)
    return surplus_need, deficit_need, budget


def allocate(shares: dict, n: int) -> dict:
    """按份额把 n 个名额分配到各键（最大余数法取整）。"""
    alloc = {k: int(shares[k] * n) for k in shares}
    rem = n - sum(alloc.values())
    for k in sorted(shares, key=lambda k: shares[k] * n - alloc[k], reverse=True):
        if rem <= 0:
            break
        alloc[k] += 1
        rem -= 1
    return alloc


def gate_home(robot) -> str:
    """机器人归属的大门：调度途中按目的地；其余按最近大门。"""
    if robot.state == "REBALANCE" and isinstance(robot.dest, str) and robot.dest in GATE_NODE:
        return robot.dest
    return min(GATE_IDS, key=lambda g: dist(robot.node, GATE_NODE[g]))


def gate_supply_target(sim):
    """供 UI/报告展示：三个待命大门的当前机器人 / 目标数（按预测份额）。"""
    pool = [r for r in sim.robots if r.available()]
    supply = {g: 0 for g in GATE_IDS}
    for r in pool:
        supply[gate_home(r)] += 1
    shares = _gate_shares(sim)
    target = allocate(shares, len(pool)) if pool else {g: 0 for g in GATE_IDS}
    return supply, target


def _gate_shares(sim) -> dict:
    rates = sim.forecaster.gate_rates(sim.t)
    tot = sum(rates.values()) or 1.0
    return {g: rates[g] / tot for g in GATE_IDS}


def _zone_shares(sim) -> dict:
    rates = sim.forecaster.building_rates(sim.t)
    zsum = {z: 0.0 for z in ZONE_IDS}
    for b, r in rates.items():
        zsum[sim.building_zone[b]] += r
    tot = sum(zsum.values()) or 1.0
    return {z: zsum[z] / tot for z in ZONE_IDS}


class Policy:
    name = "off"

    def on_idle(self, robot, sim):
        """机器人送达后变为空闲时调用（决定去哪待命）。"""

    def tick(self, sim):
        """周期性再平衡。"""


class OffPolicy(Policy):
    name = "off"


class NearestPolicy(Policy):
    name = "nearest"

    def on_idle(self, robot, sim):
        g = min(GATE_IDS, key=lambda x: dist(robot.node, GATE_NODE[x]))
        if robot.node != GATE_NODE[g]:
            robot.reroute(path(robot.anchor_node(), GATE_NODE[g]))
            robot.state = "REBALANCE"
            robot.dest = g
            robot.goal = GATE_NODE[g]


class ZonePolicy(Policy):
    """旧版：按区域份额在区域中心待命（对照用）。"""

    name = "zone"

    def __init__(self):
        self.last = -1e9

    def tick(self, sim):
        if sim.t - self.last < C.REBALANCE_INTERVAL:
            return
        self.last = sim.t
        pool = [r for r in sim.robots if r.available()]
        if not pool:
            return
        shares = _zone_shares(sim)
        target = allocate(shares, len(pool))
        supply = {z: 0 for z in ZONE_IDS}
        for r in pool:
            z = r.dest if (r.state == "REBALANCE" and isinstance(r.dest, int)) else zone_of(r.x, r.y)
            supply[z] += 1
        surplus_need, deficit_need, budget = _thresholds(len(pool))
        blocked: set[int] = set()
        while budget > 0:
            deficits = [z for z in ZONE_IDS
                        if target[z] - supply[z] >= deficit_need and z not in blocked]
            if not deficits:
                break
            z = max(deficits, key=lambda x: target[x] - supply[x])
            donors = [d for d in ZONE_IDS
                      if supply[d] - target[d] >= surplus_need and d not in blocked]
            if not donors:
                break
            d = max(donors, key=lambda x: supply[x] - target[x])
            cand = [r for r in pool if r.state == "IDLE"
                    and zone_of(r.x, r.y) == d]
            if not cand:
                blocked.add(d)
                continue
            r = cand[0]
            staging = STAGING_BY_ZONE[z]
            r.reroute(path(r.anchor_node(), staging))
            r.state = "REBALANCE"
            r.dest = z
            r.goal = staging
            supply[d] -= 1
            supply[z] += 1
            budget -= 1


class GatePolicy(Policy):
    """新：按大门需求份额布点，送完餐后按『份额/距离』回门。"""

    name = "gate"

    def __init__(self):
        self.last = -1e9

    def on_idle(self, robot, sim):
        rates = sim.forecaster.gate_rates(sim.t)
        shares = _gate_shares(sim)
        best = max(GATE_IDS, key=lambda g: shares[g] / (
            1.0 + dist(robot.node, GATE_NODE[g]) / REBALANCE_DIST_BIAS))
        if dist(robot.node, GATE_NODE[best]) <= 1.0:
            return
        robot.reroute(path(robot.anchor_node(), GATE_NODE[best]))
        robot.state = "REBALANCE"
        robot.dest = best
        robot.goal = GATE_NODE[best]

    def tick(self, sim):
        if sim.t - self.last < C.REBALANCE_INTERVAL:
            return
        self.last = sim.t
        pool = [r for r in sim.robots if r.available()]
        if not pool:
            return
        shares = _gate_shares(sim)
        target = allocate(shares, len(pool))
        supply = {g: 0 for g in GATE_IDS}
        for r in pool:
            supply[gate_home(r)] += 1
        surplus_need, deficit_need, budget = _thresholds(len(pool))
        blocked: set[str] = set()
        while budget > 0:
            deficits = [g for g in GATE_IDS
                        if target[g] - supply[g] >= deficit_need and g not in blocked]
            if not deficits:
                break
            g = max(deficits, key=lambda x: target[x] - supply[x])
            donors = [d for d in GATE_IDS
                      if supply[d] - target[d] >= surplus_need and d not in blocked]
            if not donors:
                break
            d = max(donors, key=lambda x: supply[x] - target[x])
            cand = [r for r in pool if r.state == "IDLE"
                    and gate_home(r) == d and r.node != GATE_NODE[g]]
            if not cand:
                blocked.add(d)
                continue
            r = min(cand, key=lambda r: dist(r.anchor_node(), GATE_NODE[g]))
            r.reroute(path(r.anchor_node(), GATE_NODE[g]))
            r.state = "REBALANCE"
            r.dest = g
            r.goal = GATE_NODE[g]
            supply[d] -= 1
            supply[g] += 1
            budget -= 1


def make_policy(name: str) -> Policy:
    return {
        "off": OffPolicy,
        "nearest": NearestPolicy,
        "zone": ZonePolicy,
        "gate": GatePolicy,
    }.get(name, GatePolicy)()
