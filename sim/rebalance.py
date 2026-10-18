"""再平衡：区域供需评估 → 空闲机器人重新布点。

每 REBALANCE_INTERVAL 仿真秒评估一次：
  1. 需求侧：区域份额 = 预测热度份额（forecaster.zone_shares）
  2. 供给侧：可再平衡池 = IDLE + REBALANCE 机器人
     （REBALANCE 按目的地计，IDLE 按当前位置计）
  3. 目标数 = 份额 × 池大小（最大余数法取整）
  4. 供过于求区的空闲机器人 → 供不应求区的待命点（staging）

真实版升级方向：优化 / 强化学习（i-Rebalance、DeepPool、MFRL）。
"""
from __future__ import annotations

from . import config as C
from .world import ZONES, STAGING_BY_ZONE, zone_of


def allocate(shares: dict[int, float], n: int) -> dict[int, int]:
    """按份额把 n 个机器人分配到各区域（最大余数法取整）。"""
    alloc = {z: int(shares[z] * n) for z in shares}
    rem = n - sum(alloc.values())
    for z in sorted(shares, key=lambda z: shares[z] * n - alloc[z], reverse=True):
        if rem <= 0:
            break
        alloc[z] += 1
        rem -= 1
    return alloc


class Rebalancer:
    def __init__(self):
        self.last = -1e9

    def tick(self, sim):
        if not sim.rebalance_on:
            return
        if sim.t - self.last < C.REBALANCE_INTERVAL:
            return
        self.last = sim.t

        pool = [r for r in sim.robots if r.state in ("IDLE", "REBALANCE")]
        if not pool:
            return
        n = len(pool)

        shares = sim.forecaster.zone_shares()
        alloc = allocate(shares, n)

        supply = {z["id"]: 0 for z in ZONES}
        for r in pool:
            z = r.dest_zone if (r.state == "REBALANCE" and r.dest_zone) else zone_of(r.x, r.y)
            supply[z] += 1

        deficits = {z: alloc[z] - supply[z] for z in alloc if alloc[z] > supply[z]}
        surplus = {z: supply[z] - alloc[z] for z in alloc if supply[z] > alloc[z]}

        for z, need in deficits.items():
            while need > 0:
                if not surplus:
                    break
                sz = max(surplus, key=surplus.get)
                cand = next((r for r in pool
                             if r.state == "IDLE" and zone_of(r.x, r.y) == sz), None)
                if cand is None:
                    del surplus[sz]  # 该区没有可调出的空闲机器人
                    continue
                self._send(cand, z, sim)
                surplus[sz] -= 1
                need -= 1
                if surplus[sz] <= 0:
                    del surplus[sz]

    def _send(self, r, zone_id: int, sim):
        staging = STAGING_BY_ZONE[zone_id]
        r.start_path(sim.world_path(r.node, staging))
        r.state = "REBALANCE"
        r.dest_zone = zone_id
        r.order = None
