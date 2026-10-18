"""样本统计：滑动窗口计数 + 完成/等待/响应指标。

- 楼栋窗口计数：驱动需求预测（热度学习）
- 大门窗口计数：驱动"常用大门"榜单
- 配送事件表：窗口化平均等待/响应时间（对比再平衡开关效果）
"""
from __future__ import annotations

from . import config as C
from .world import BUILDINGS


class Stats:
    def __init__(self):
        self.reset()

    def reset(self):
        self.created = 0
        self.completed = 0
        self.bld_events: dict[int, list[float]] = {b["id"]: [] for b in BUILDINGS}
        self.gate_events: dict[str, list[float]] = {"A": [], "B": [], "C": []}
        self.deliv_events: list[tuple[float, float, float]] = []  # (created, assigned, delivered)

    # ---- 事件流入 ----
    def on_created(self, t: float, building: int, gate: str):
        self.created += 1
        self.bld_events[building].append(t)
        self.gate_events[gate].append(t)

    def on_assigned(self, created_t: float, t: float):
        # 等待时间在派单时即可结算，但响应需要送达；统一记入事件表
        pass

    def on_delivered(self, o: dict):
        self.completed += 1
        self.deliv_events.append((o["created"], o["assigned"], o["delivered"]))

    # ---- 窗口查询 ----
    def _prune(self, t: float):
        cut = t - C.STATS_WINDOW
        for lst in self.bld_events.values():
            while lst and lst[0] < cut:
                lst.pop(0)
        for lst in self.gate_events.values():
            while lst and lst[0] < cut:
                lst.pop(0)
        while self.deliv_events and self.deliv_events[0][0] < cut:
            self.deliv_events.pop(0)

    def building_counts(self, t: float) -> dict[int, int]:
        self._prune(t)
        return {b: len(lst) for b, lst in self.bld_events.items()}

    def gate_counts(self, t: float) -> dict[str, int]:
        self._prune(t)
        return {g: len(lst) for g, lst in self.gate_events.items()}

    def windowed_metrics(self, t: float) -> dict:
        """近窗口期平均等待 / 平均响应（秒）；样本不足返回 None。"""
        self._prune(t)
        waits, resps = [], []
        for cr, asg, dlv in self.deliv_events:
            waits.append(asg - cr)
            resps.append(dlv - cr)
        return dict(
            avg_wait=(sum(waits) / len(waits)) if waits else None,
            avg_resp=(sum(resps) / len(resps)) if resps else None,
            n=len(waits),
        )
