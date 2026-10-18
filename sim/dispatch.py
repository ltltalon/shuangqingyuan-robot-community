"""任务分配：贪心最小服务时间。

成本 = (机器人当前位置→门 的最短距离 + 门→楼 的最短距离) / 速度
在空闲机器人中选成本最小者。排队订单在每 tick 结算后轮询派发。

真实版升级方向：拍卖机制 / 匈牙利全局指派 / CBBA 一致性协商。
"""
from __future__ import annotations

from . import config as C
from .world import BUILDING_BY_ID, gate_node, dist, path


class Dispatcher:
    def __init__(self):
        pass

    def cost(self, robot, order: dict) -> float:
        g = gate_node(order["gate"])
        door = BUILDING_BY_ID[order["building"]]["door"]
        return (dist(robot.node, g) + dist(g, door)) / C.ROBOT_SPEED

    def assign(self, robot, order: dict):
        """把订单派给机器人：构建 当前位置→门→楼 的完整路径。"""
        g = gate_node(order["gate"])
        door = BUILDING_BY_ID[order["building"]]["door"]
        full = path(robot.node, g) + path(g, door)[1:]
        robot.start_path(full)
        robot.state = "TO_GATE"
        robot.order = order
