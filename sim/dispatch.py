"""任务分配：贪心最小空驶时间（CBBA 评分函数的退化版）。

候选 = 空闲机器人 + 再平衡途中机器人（可打断）。
成本 = 从 anchor 节点到订单大门的路径距离 / 速度。
真实版升级方向：拍卖机制 / 匈牙利全局指派 / CBBA 一致性协商。
"""
from __future__ import annotations

from . import config as C
from .world import BUILDING_BY_ID, dist, gate_node, path


class Dispatcher:
    def cost(self, robot, order: dict) -> float:
        g = gate_node(order["gate"])
        return dist(robot.anchor_node(), g) / C.ROBOT_SPEED

    def assign(self, robot, order: dict, t: float):
        g = gate_node(order["gate"])
        robot.order = order
        robot.state = "TO_GATE"
        robot.dest = None
        robot.reroute(path(robot.anchor_node(), g))
        robot.goal = g
        order["assigned"] = t
        order["robot_id"] = robot.id
