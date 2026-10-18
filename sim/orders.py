"""合成订单流：泊松到达 × 楼栋热度真值 × 时段强度 × 门偏好。

真实版升级方向：OrderSource 抽象替换为真实订单文件/API 流
（见 docs/PLAN.md §8）。
"""
from __future__ import annotations

import random

from . import config as C
from .world import BUILDINGS, GATE_PREFS


class OrderSource:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.base = {b["id"]: C.BUILDING_RATES[b["id"]] for b in BUILDINGS}

    def sample(self, dt: float, hour: float) -> list[dict]:
        """返回本时间片新生成的订单列表 [{building, gate}]。"""
        f = C.time_factor(hour)
        out = []
        for b in BUILDINGS:
            p = self.base[b["id"]] * f * dt / 3600.0
            if p > 0 and self.rng.random() < p:
                out.append(dict(building=b["id"], gate=self._pick_gate(b["id"])))
        return out

    def _pick_gate(self, bid: int) -> str:
        prefs = GATE_PREFS[bid]
        r = self.rng.random()
        acc = 0.0
        for g, w in prefs.items():
            acc += w
            if r <= acc:
                return g
        return list(prefs)[-1]
