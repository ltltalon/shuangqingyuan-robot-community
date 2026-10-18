"""所有可调参数集中管理。改这里即可调整 Demo 行为。"""

# ---------- 地图 ----------
MAP_W, MAP_H = 1000, 700

# ---------- 机器人 ----------
ROBOT_COUNT = 20          # Demo 默认 20 台，可调至 100
ROBOT_SPEED = 2.5         # 世界单位(≈米)/仿真秒
PICKUP_TIME = 15.0        # 门口取餐耗时（仿真秒）
UNLOAD_TIME = 10.0        # 楼下卸货耗时（仿真秒）

# ---------- 订单（合成流） ----------
SEED = 42
# 每栋楼在高峰时段的订单强度（单/小时）——热度真值，仅用于生成订单，调度系统不可见
# （按 20 台机器人的运力校准：午餐略有余量以展示再平衡，晚餐接近饱和以展示排队）
BUILDING_RATES = {
    1: 5, 2: 16, 3: 4, 4: 7,
    5: 14, 6: 6, 7: 18, 8: 5,
    9: 16, 10: 7, 11: 4, 12: 12,
}
LUNCH_WINDOW = (11.0, 13.0)
DINNER_WINDOW = (17.0, 19.0)


def time_factor(hour: float) -> float:
    """时段强度因子：午餐/晚餐双高峰。"""
    if LUNCH_WINDOW[0] <= hour < LUNCH_WINDOW[1]:
        return 1.0
    if DINNER_WINDOW[0] <= hour < DINNER_WINDOW[1]:
        return 1.2
    return 0.12


START_DAY, START_HOUR, START_MIN = 1, 10, 30   # 第 1 天 10:30 开局

# ---------- 统计 / 预测 ----------
STATS_WINDOW = 7200.0      # 滑动统计窗口：2 仿真小时
PRIOR_ORDERS = 1.0         # 冷启动先验：每栋楼 1 个幻影订单（均匀分布）

# ---------- 再平衡 ----------
REBALANCE_INTERVAL = 60.0  # 每 60 仿真秒评估一次区域供需

# ---------- 仿真循环 ----------
TICK_DT = 0.2              # 单步最大推进（仿真秒），advance 内部按此分块
LOOP_HZ = 50               # 后台线程循环频率
SPEEDS = [1, 5, 20, 60]
DEFAULT_SPEED = 20
DEFAULT_REBALANCE = True
DEFAULT_SKIP_IDLE = True
