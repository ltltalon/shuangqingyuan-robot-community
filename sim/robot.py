"""机器人：五态状态机 + 沿路径匀速移动 + 途中可打断/改道。

状态：
  IDLE       空闲（在某个节点待命）
  TO_GATE    空驶去大门取餐（可被再平衡改道打断）
  PICKUP     门口取餐中（倒计时，餐厅交接）
  DELIVERING 送餐中（门→楼）
  UNLOAD     楼下交付中（倒计时）
  REBALANCE  调度移动（去待命大门/区域）

改道规则：不在节点上时，先沿当前边走到下一个节点（anchor），再从该节点
重新规划路径——不瞬移，保证动画与里程统计连续。
"""
from __future__ import annotations

import math

from . import config as C
from .world import NODES


class Robot:
    __slots__ = ("id", "state", "node", "x", "y", "path", "seg", "remain",
                 "order", "timer", "dest", "goal")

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
        self.dest = None      # 再平衡目标：大门 id 或 区域 id（仅用于展示/统计）
        self.goal = node      # 当前移动目标节点

    # ---------- 路径 ----------
    def start_path(self, path: list[str]):
        self.path = path
        self.seg = 0
        self.remain = 0.0
        self._begin_seg()

    def _begin_seg(self):
        if self.seg < len(self.path) - 1:
            (x1, y1), (x2, y2) = NODES[self.path[self.seg]], NODES[self.path[self.seg + 1]]
            self.remain = math.hypot(x2 - x1, y2 - y1)

    def anchor_node(self) -> str:
        """改道的锚点：移动中取当前边的下一个节点，静止时取当前节点。"""
        if self.seg < len(self.path) - 1:
            return self.path[self.seg + 1]
        return self.node

    def reroute(self, path: list[str]):
        """从 anchor 节点重新规划路径（不瞬移，本 tick 继续走到 anchor）。"""
        anchor = self.anchor_node()
        self.goal = path[-1] if path else anchor
        if self.at_end() or self.remain <= 0:
            self.start_path(path)
            return
        # 保留当前边到 anchor 的剩余路程（不能重置，否则会倒退），然后接上新路径
        tail = path[1:] if path and path[0] == anchor else path
        self.path = [self.path[self.seg], anchor] + tail
        self.seg = 0

    def at_end(self) -> bool:
        return self.seg >= len(self.path) - 1 and self.remain <= 0

    def dist_to_next_node(self) -> float:
        return self.remain if self.seg < len(self.path) - 1 else 0.0

    def remaining_distance(self) -> float:
        """剩余路径总长（用于里程统计与推进上限）。"""
        if not self.path or self.seg >= len(self.path) - 1:
            return 0.0
        total = self.remain
        for i in range(self.seg + 1, len(self.path) - 1):
            (x1, y1), (x2, y2) = NODES[self.path[i]], NODES[self.path[i + 1]]
            total += math.hypot(x2 - x1, y2 - y1)
        return total

    def advance(self, d: float):
        """沿路径前进 d 距离（越过节点时更新 node/x/y）。"""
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

    # ---------- 状态 ----------
    def carrying(self) -> bool:
        return self.order is not None and self.state in ("PICKUP", "DELIVERING", "UNLOAD")

    def busy(self) -> bool:
        return self.state in ("TO_GATE", "PICKUP", "DELIVERING", "UNLOAD")

    def available(self) -> bool:
        """可接单：空闲，或正在调度途中（可被打断）。"""
        return self.state in ("IDLE", "REBALANCE")

    def idle_at(self, node: str):
        self.state = "IDLE"
        self.node = node
        self.x, self.y = NODES[node]
        self.path = []
        self.seg = 0
        self.remain = 0.0
        self.order = None
        self.timer = 0.0
        self.dest = None
        self.goal = node

    def goal_xy(self) -> tuple[float, float]:
        return NODES.get(self.goal, (self.x, self.y))
