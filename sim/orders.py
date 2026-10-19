"""合成订单流：非齐次泊松到达 × 楼栋热度真值 × 时段强度 × 门偏好。

- 订单流按「逐分钟泊松抽样」预生成，与 tick 步长无关；相同种子在不同策略/
  规模下得到完全相同的订单流（配对实验的前提）。
- 需求总量按目标负载率 ρ 和机器人数量 N 自动缩放（晚高峰为基准）。
- 支持三种需求场景：平稳 / 第 2 天热门楼突变 / 第 2 天晚高峰激增。

真实版升级方向：OrderSource 抽象替换为真实订单文件/API 流。
"""
from __future__ import annotations

import heapq
import math
import random

from . import config as C
from .world import BUILDINGS, GATES, GATE_PREFS, dist, gate_node


def _poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(rng.gauss(lam, math.sqrt(lam)) + 0.5))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def service_seconds() -> float:
    """单均占用时长估计（空驶去门 + 送餐 + 两次交接），用于负载定标。"""
    legs = [dist(gate_node(g["id"]), b["door"]) for b in BUILDINGS for g in GATES]
    mean_leg = sum(legs) / len(legs)
    return 2 * mean_leg / C.ROBOT_SPEED + C.PICKUP_TIME + C.UNLOAD_TIME


class OrderStream:
    def __init__(self, params, rng: random.Random):
        self.p = params
        self.rng = rng
        w_sum = sum(C.BUILDING_WEIGHTS.values())
        capacity_hr = 3600.0 / service_seconds()
        peak_demand = params.load * params.robots * capacity_hr
        self.scale = peak_demand / (w_sum * C.PEAK_FACTOR_MAX)  # 单/小时/权重
        self.heap: list[tuple[float, int, int, str]] = []
        self.seq = 0
        self.next_minute = C.T0

    # ---- 查询 ----
    def pull(self, t: float) -> list[dict]:
        self._fill(t)
        out = []
        while self.heap and self.heap[0][0] <= t:
            ev_t, _, b, g = heapq.heappop(self.heap)
            out.append(dict(t=ev_t, building=b, gate=g))
        return out

    # ---- 场景 ----
    def _weights(self, t: float) -> dict[int, float]:
        if self.p.scenario == "shift" and int(t // 86400) + 1 >= C.SHIFT_DAY:
            return C.SHIFT_WEIGHTS
        return C.BUILDING_WEIGHTS

    def _surge(self, t: float) -> float:
        if self.p.scenario == "surge" and int(t // 86400) + 1 >= C.SURGE_DAY:
            h = (t % 86400) / 3600.0
            if C.DINNER_WINDOW[0] <= h < C.DINNER_WINDOW[1]:
                return C.SURGE_FACTOR
        return 1.0

    # ---- 生成 ----
    def _fill(self, until: float):
        while self.next_minute <= until:
            m = self.next_minute
            hour = (m % 86400) / 3600.0
            weights = self._weights(m)
            rate = self.scale * sum(weights.values()) * C.time_factor(hour) * self._surge(m)
            for _ in range(_poisson(self.rng, rate / 60.0)):
                ev_t = m + self.rng.random() * 60.0
                b = self._pick(weights)
                gate = self._pick_gate(b)
                heapq.heappush(self.heap, (ev_t, self.seq, b, gate))
                self.seq += 1
            self.next_minute += 60.0

    def _pick(self, weights: dict[int, float]) -> int:
        total = sum(weights.values())
        r = self.rng.random() * total
        acc = 0.0
        for b, w in weights.items():
            acc += w
            if r <= acc:
                return b
        return BUILDINGS[-1]["id"]

    def _pick_gate(self, building: int) -> str:
        prefs = GATE_PREFS[building]
        r = self.rng.random()
        acc = 0.0
        for g, w in prefs.items():
            acc += w
            if r <= acc:
                return g
        return list(prefs)[-1]
