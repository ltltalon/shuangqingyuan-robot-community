"""机器人：五态状态机 + 沿路径匀速移动。

状态：
  IDLE       空闲（等在某个节点）
  TO_GATE    去大门取餐（沿 当前位置→门→楼 的完整路径前半段）
  PICKUP     门口取餐中（倒计时）
  DELIVERING 送餐中（门→楼）
  UNLOAD     楼下卸货中（倒计时）
  REBALANCE  再平衡移动（去目标区域待命点）
"""
from __future__ import annotations

import math

from . import config as C
from .world import NODES


class Robot:
    __slots__ = ("id", "state", "node", "x", "y", "path", "seg", "remain",
                 "order", "timer", "dest_zone")

    def __init__(self, rid: int, node: str):
        self.id = rid
        self.state = "IDLE"
        self.node = node
        self.x, self.y = NODES[node]
        self.path: list[str] = []
        self.seg = 0
        self.remain = 0.0
        self.order: dict | None = None
        self.timer = 0.0
        self.dest_zone: int | None = None

    # ---- 移动 ----
    def start_path(self, path: list[str]):
        self.path = path
        self.seg = 0
        self.remain = 0.0
        self._begin_seg()

    def _begin_seg(self):
        if self.seg < len(self.path) - 1:
            (x1, y1), (x2, y2) = NODES[self.path[self.seg]], NODES[self.path[self.seg + 1]]
            self.remain = math.hypot(x2 - x1, y2 - y1)

    def at_end(self) -> bool:
        return self.seg >= len(self.path) - 1 and self.remain <= 0

    def advance(self, d: float):
        """沿路径前进 d 距离；越过节点时更新 node/x/y。"""
        while d > 0 and not self.at_end():
            if self.remain <= 0:
                self._begin_seg()
                continue
            if self.remain <= d:
                d -= self.remain
                self.remain = 0.0
                self.seg += 1
                self.node = self.path[self.seg]
                self.x, self.y = NODES[self.node]
            else:
                self.remain -= d
                d = 0.0
                (x1, y1), (x2, y2) = NODES[self.path[self.seg]], NODES[self.path[self.seg + 1]]
                total = math.hypot(x2 - x1, y2 - y1) or 1.0
                f = 1.0 - self.remain / total
                self.x = x1 + (x2 - x1) * f
                self.y = y1 + (y2 - y1) * f

    # ---- 便捷 ----
    def carrying(self) -> bool:
        return self.order is not None and self.state in ("TO_GATE", "PICKUP", "DELIVERING", "UNLOAD")

    def busy(self) -> bool:
        return self.state != "IDLE"

    def idle_at(self, node: str):
        self.state = "IDLE"
        self.node = node
        self.x, self.y = NODES[node]
        self.path = []
        self.seg = 0
        self.remain = 0.0
        self.order = None
        self.timer = 0.0
        self.dest_zone = None
