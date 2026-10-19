"""所有可调参数集中管理。

- 物理常量（地图定标、速度、交接耗时）：模块级常量
- 实验变量（规模、负载、策略、场景、预测参数、种子）：`Params`，可在页面或批量实验中切换
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields

# ---------- 地图与物理定标 ----------
MAP_W, MAP_H = 1000, 700
METERS_PER_UNIT = 0.5                 # 1 地图单位 = 0.5 米，小区约 500m × 350m
ROBOT_SPEED = 1.2 / METERS_PER_UNIT   # 1.2 m/s → 2.4 单位/秒
PICKUP_TIME = 30.0                    # 大门交接取餐（秒）
UNLOAD_TIME = 60.0                    # 楼下交付（秒）

# ---------- 需求真值（ground truth，仅用于生成订单与评估，调度系统不可见） ----------
# 相对热度权重；实际单量 = 权重 × 负载缩放 × 时段因子
BUILDING_WEIGHTS = {
    1: 7, 2: 18, 3: 4, 4: 9,
    5: 5, 6: 9, 7: 19, 8: 6,
    9: 4, 10: 8, 11: 17, 12: 5,
}
# 「热门楼突变」场景：第 SHIFT_DAY 天起，2/11 号楼降温，9/12 号楼升温
SHIFT_DAY = 2
SHIFT_WEIGHTS = {**BUILDING_WEIGHTS, 2: 5, 11: 6, 9: 18, 12: 17}
# 「晚高峰激增」场景：第 SURGE_DAY 天晚高峰需求 × SURGE_FACTOR
SURGE_DAY = 2
SURGE_FACTOR = 1.5

LUNCH_WINDOW = (11.0, 13.0)
DINNER_WINDOW = (17.0, 19.0)
RAMP_HOURS = 0.5                      # 高峰前 30 分钟需求爬坡
PEAK_FACTOR_MAX = 1.2                 # 负载率 ρ 以晚高峰为基准


def time_factor(hour: float) -> float:
    """时段强度因子：午/晚双高峰 + 高峰前爬坡 + 闲时低谷。"""
    if LUNCH_WINDOW[0] <= hour < LUNCH_WINDOW[1]:
        return 1.0
    if DINNER_WINDOW[0] <= hour < DINNER_WINDOW[1]:
        return 1.2
    if LUNCH_WINDOW[0] - RAMP_HOURS <= hour < LUNCH_WINDOW[0]:
        return 0.35
    if DINNER_WINDOW[0] - RAMP_HOURS <= hour < DINNER_WINDOW[0]:
        return 0.35
    return 0.12


def is_peak(hour: float) -> bool:
    """高峰（含爬坡）时段：用细步长仿真并计入利用率。"""
    return time_factor(hour) >= 0.3


START_DAY, START_HOUR, START_MIN = 1, 10, 30          # 第 1 天 10:30 开局
T0 = (START_DAY - 1) * 86400 + START_HOUR * 3600 + START_MIN * 60
WARMUP_END = LUNCH_WINDOW[1] * 3600                   # 第 1 天午高峰为冷启动期，不计入策略对比

# ---------- 统计 ----------
KPI_WINDOW = 1800.0        # 实时 KPI 窗口：近 30 仿真分钟
RECENT_WINDOW = 7200.0     # 观测热度窗口：近 2 仿真小时
METRIC_INTERVAL = 60.0     # 指标时序采样间隔

# ---------- 调度 ----------
REBALANCE_INTERVAL = 30.0  # 周期性再平衡评估间隔
LOOKAHEAD = 900.0          # 预测前瞻：15 分钟后的需求

# ---------- 仿真步长 ----------
TICK_DT_PEAK = 0.5         # 高峰步长（秒）
TICK_DT_IDLE = 2.0         # 闲时步长（秒），快进时减少计算
LOOP_HZ = 50
SPEEDS = [1, 5, 20, 60]
DEFAULT_SPEED = 20
FAST_FORWARD_SPEED = 600   # 「跳过闲时」：闲时以 600x 快进（真实仿真，不再瞬移结算）
DEFAULT_SKIP_IDLE = True

# ---------- 实验变量 ----------
POLICIES = {
    "off": "不调度（基线）",
    "nearest": "回最近大门",
    "zone": "区域份额（旧）",
    "gate": "大门份额（新）",
}
SCENARIOS = {
    "stationary": "平稳需求",
    "shift": "第2天热门楼突变",
    "surge": "第2天晚高峰激增",
}


@dataclass
class Params:
    robots: int = 100            # 机器人数量 N
    load: float = 0.8            # 目标负载率 ρ（晚高峰），需求随 N 自动缩放
    policy: str = "gate"         # 实验组策略
    compare: str = "off"         # 对照组策略（同一订单流配对运行）
    scenario: str = "shift"      # 需求场景
    seed: int = 42               # 随机种子（决定订单流）
    half_life_min: float = 20.0  # 近期观测的衰减半衰期（分钟）
    profile_weight: float = 0.5  # 历史时段曲线在预测中的权重（0~1）

    @classmethod
    def from_dict(cls, d: dict | None) -> "Params":
        base = cls()
        if not d:
            return base
        kw = asdict(base)
        for f in fields(cls):
            if f.name in d and d[f.name] is not None:
                try:
                    kw[f.name] = type(getattr(base, f.name))(d[f.name])
                except (TypeError, ValueError):
                    pass
        kw["robots"] = max(5, min(300, kw["robots"]))
        kw["load"] = max(0.2, min(1.3, kw["load"]))
        kw["half_life_min"] = max(2.0, min(240.0, kw["half_life_min"]))
        kw["profile_weight"] = max(0.0, min(1.0, kw["profile_weight"]))
        if kw["policy"] not in POLICIES:
            kw["policy"] = base.policy
        if kw["compare"] not in POLICIES:
            kw["compare"] = base.compare
        if kw["scenario"] not in SCENARIOS:
            kw["scenario"] = base.scenario
        return cls(**kw)

    def to_dict(self) -> dict:
        return asdict(self)
