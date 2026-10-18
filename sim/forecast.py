"""需求预测：滑动窗口计数 + 冷启动均匀先验。

- 每栋楼热度 = 近 2 小时窗口订单数 + 幻影先验（各 1 单，均匀）
- 区域需求份额 = 区域内楼栋热度之和 / 总热度
- 样本越多，先验占比越小 → 热度自然收敛到真值（"样本数动态调整"）

真实版升级方向：时段序列模型（Prophet/ARIMA/LSTM）等。
"""
from __future__ import annotations

from . import config as C
from .world import BUILDINGS


class Forecaster:
    def __init__(self):
        self.reset()

    def reset(self):
        self.rates = {b["id"]: C.PRIOR_ORDERS for b in BUILDINGS}

    def update(self, t: float, building_counts: dict[int, int]):
        for b in BUILDINGS:
            self.rates[b["id"]] = building_counts[b["id"]] + C.PRIOR_ORDERS

    def zone_shares(self) -> dict[int, float]:
        zsum = {z: 0.0 for z in (1, 2, 3)}
        for b in BUILDINGS:
            zsum[b["zone"]] += self.rates[b["id"]]
        tot = sum(zsum.values()) or 1.0
        return {z: zsum[z] / tot for z in zsum}

    def heat(self) -> dict[int, float]:
        """归一化热度（0~1，相对最大楼栋），供热力图着色。"""
        mx = max(self.rates.values()) or 1.0
        return {b: self.rates[b] / mx for b in self.rates}
