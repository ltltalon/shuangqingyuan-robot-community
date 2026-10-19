"""样本统计与 KPI：滑动窗口 + 分位数。

窗口：
  KPI_WINDOW（近 30 分钟）用于实时指标
  RECENT_WINDOW（近 2 小时）用于热度识别与榜单
所有事件用 deque 保存，按时间从左侧淘汰（O(1)）。
"""
from __future__ import annotations

from collections import deque

from . import config as C
from .world import BUILDINGS


def pct(values: list[float], q: float):
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, int(q * (len(s) - 1) + 0.5))
    return s[idx]


def mean(values: list[float]):
    return sum(values) / len(values) if values else None


class Stats:
    def __init__(self):
        self.reset()

    def reset(self):
        self.created = 0
        self.bld_events: deque = deque()      # (t, building)
        self.gate_events: deque = deque()     # (t, gate)
        self.deliveries: deque = deque()      # (t, wait, to_gate, service, response)

    # ---- 事件流入 ----
    def on_created(self, t: float, building: int, gate: str):
        self.created += 1
        self.bld_events.append((t, building))
        self.gate_events.append((t, gate))

    def on_delivered(self, t: float, wait: float, to_gate: float, service: float, response: float):
        self.deliveries.append((t, wait, to_gate, service, response))

    # ---- 窗口查询 ----
    def _prune(self, t: float):
        for dq in (self.bld_events, self.gate_events):
            while dq and dq[0][0] < t - C.RECENT_WINDOW:
                dq.popleft()
        while self.deliveries and self.deliveries[0][0] < t - C.RECENT_WINDOW:
            self.deliveries.popleft()

    def building_counts(self, t: float) -> dict[int, int]:
        self._prune(t)
        out = {b["id"]: 0 for b in BUILDINGS}
        for _, b in self.bld_events:
            out[b] += 1
        return out

    def gate_counts(self, t: float) -> dict[str, int]:
        self._prune(t)
        out = {"A": 0, "B": 0, "C": 0}
        for _, g in self.gate_events:
            out[g] += 1
        return out

    def recent_metrics(self, t: float) -> dict:
        """近 KPI_WINDOW 的实时指标（含分位数）。"""
        vals = [d for d in self.deliveries if d[0] >= t - C.KPI_WINDOW]
        waits = [d[1] for d in vals]
        arrives = [d[2] for d in vals]
        resps = [d[4] for d in vals]
        return dict(
            n=len(vals),
            wait_p50=pct(waits, 0.5),
            to_gate_p50=pct(arrives, 0.5),
            to_gate_p90=pct(arrives, 0.9),
            resp_p50=pct(resps, 0.5),
            resp_p90=pct(resps, 0.9),
        )

    def window_metrics(self, t: float) -> dict:
        """近 RECENT_WINDOW 的窗口指标（导出/报告用）。"""
        vals = [d for d in self.deliveries if d[0] >= t - C.RECENT_WINDOW]
        return dict(
            n=len(vals),
            wait_avg=mean([d[1] for d in vals]),
            to_gate_p50=pct([d[2] for d in vals], 0.5),
            to_gate_p90=pct([d[2] for d in vals], 0.9),
            resp_avg=mean([d[4] for d in vals]),
        )
