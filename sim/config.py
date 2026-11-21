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


# =====================================================================
# 真实小区 · 门站制沙盘（双清苑，sim/station.py 使用）
# =====================================================================
# 来源标注：〔存量〕= 队友《Delivery_Robot_Scenarios_Rev2》；〔汇报〕= 最终汇报稿规则；
# 〔假设〕= 没有实测，本沙盘自行设定，可在页面或 CLI 改。
# 不在这里的数据〔CAD〕：楼栋轮廓、路网、门的位置、每个单元门的位置 / 层数 / 户数、四门到站份额（= 片区户数占比），
# 都在地图文件 sim/maps/shuangqingyuan.json 里，由 tools/build_site_map.py 从 CAD 总图生成。

# ---- 晚餐高峰时间轴 ----
SITE_T0 = 17.5 * 3600            # 17:30 开局（预热）
SITE_PEAK = (18.0 * 3600, 19.5 * 3600)   # 统计窗口：18:00–19:30 到站的订单
SITE_ARRIVAL_END = 20.0 * 3600   # 20:00 后不再来单
SITE_HARD_END = 23.0 * 3600      # 兜底结束时刻（严重过载时订单仍未送完）
SITE_TICK = 1.0                  # 仿真步长（秒）


def site_demand_factor(t: float) -> float:
    """需求强度：17:30–18:00 由 50% 爬到 100%，18:00–19:30 满档，19:30–20:00 降到 40%。〔假设〕"""
    if t < SITE_T0 or t >= SITE_ARRIVAL_END:
        return 0.0
    if t < SITE_PEAK[0]:
        return 0.5 + 0.5 * (t - SITE_T0) / (SITE_PEAK[0] - SITE_T0)
    if t < SITE_PEAK[1]:
        return 1.0
    return 1.0 - 0.6 * (t - SITE_PEAK[1]) / (SITE_ARRIVAL_END - SITE_PEAK[1])


# ---- 需求与车队三档〔存量〕：全社区单/h；各门车队含 1 台备用 ----
# 这三档车队是队友按 35% / 30% / 22% / 13%（东北 / 东南 / 西南 / 西北）的规划权重分到各门的；
# 沙盘里各门的到站份额现在按户数算（见地图的 share），两者不一致，三档只作对照。
SITE_GATES = ("NE", "NW", "SW", "SE")
SITE_LEVELS = {
    "low": dict(name="低位", demand=110.0, fleet=dict(NE=5, SE=5, SW=4, NW=3)),
    "mid": dict(name="中位", demand=200.0, fleet=dict(NE=8, SE=7, SW=6, NW=4)),
    "high": dict(name="高位", demand=290.0, fleet=dict(NE=12, SE=10, SW=8, NW=5)),
}
SITE_ASSUMED_TURNAROUND = 720.0   # 〔存量〕待验证假设：完整周转 12 分钟
SITE_ASSUMED_CAPACITY = 10.0      # 〔存量〕待验证假设：10 单/车·小时

# ---- 行驶速度 ----
# 主路 / 宅前路 1.2 m/s：用户设定，在文献范围内（含停让的有效速度约 0.56–1.25 m/s，1.2 在上沿；
# 依据见 lastmile.assumptions() 的 basis 与 docs/GUIDE.md A6 参数依据表）。
# 汇报稿 v9 写的是 0.8 / 0.5 / 0.3 m/s，汇报稿不改；0.8 在批量模拟里作为敏感性情景保留。
# 门区 0.3、单元内 0.5 沿用〔汇报〕。
SITE_SPEEDS = dict(road=1.2, path=1.2, crowd=0.3)   # 主路 / 宅前路 1.2；四个门区（人多处）0.3
SITE_UNIT_SPEED = 0.5                               # 单元内（门厅、楼层走道）

# ---- 门站〔汇报〕----
SITE_BERTHS = 6                  # 每站泊位（只影响画面，不限制数量）
SITE_FLEET_MAX = 61              # 每个门站最多几台车（含备用）= 车队测算的上限 sizing.SIZE_MAX（60 台出车）+ 1 台备用，
                                 # 这样测算出的车队总能原样放进实时演示；改 SIZE_MAX 要同步改这里（ws_smoke 有断言）
SITE_LOAD_S = 20.0               # 骑手选门牌 + 放入舱格，每单〔假设〕
# 单元门到道路的退距、单元沿路的位置不再是假设：每个单元的实际数值在地图的 units 里〔CAD〕

# ---- 楼内〔假设〕----
SITE_DOOR_S = 10.0               # 单元门禁联动开门
SITE_LOBBY_M = 8.0               # 单元门 → 电梯厅
SITE_CORRIDOR_M = 6.0            # 电梯厅 → 入户门
SITE_LIFT_DOOR_S = 8.0           # 电梯开关门
SITE_LIFT_FLOOR_S = 2.5          # 每层运行
SITE_LIFT_STOP_S = 8.0           # 中途每停一次
SITE_LIFT_STOP_P = 1 / 6         # 每经过一层中途停靠的概率
SITE_LIFT_WAIT_SHAPE = (0.18, 0.70, 2.10)   # 候梯三角分布（最短/众数/最长，相对均值的倍数）
SITE_LIFT_DOWN_RATIO = 0.75      # 下行候梯均值 = 上行 × 0.75
SITE_HANDOVER = (10.0, 25.0, 60.0)          # 住户在家：输码取件，三角分布（秒）
SITE_ABSENT_WAIT_S = 45.0        # 无人应答的等待上限
SITE_ARM_PLACE_S = 30.0          # 机械臂把外卖放到门口


@dataclass
class StationParams:
    # 默认 = 自定义、100 单/h（用户设定；真实需求未知，由使用者自己填）。level 取 low / mid / high 时，
    # from_dict 会用队友那一档的需求和车队覆盖 demand 与 fleet_*；其它取值一律当作 custom。
    level: str = "custom"        # low / mid / high / custom
    demand: float = 100.0        # 全社区晚高峰需求（单/h）
    fleet_ne: int = 8            # 各门车队总数（含备用 1 台）。默认值只是实时画面的起始车队，
                                 # 不代表 100 单/h 需要这么多；要几台用 sim.sizing 算
    fleet_nw: int = 4
    fleet_sw: int = 6
    fleet_se: int = 7
    spare_active: bool = False   # 备用车是否投入高峰运营（默认不投入，留给故障/充电）
    cap: int = 2                 # 每趟最多几单（2 = 两个小舱；3 = 大舱也装外卖）
    slots: int = 2               # 每站同时「接单中」的车数
    max_wait_s: float = 300.0    # 收到第一单后最多等多久发车
    floors: int = 18             # 备用值：只在地图里某个单元没有层数时才用。现在每个接单的单元都有
                                 # 层数〔CAD〕，所以它不起作用；订单楼层在所在单元的实际层数内均匀抽取
    lift_wait_s: float = 55.0    # 上行候梯均值（秒）〔假设〕
    absent_p: float = 0.15       # 无人在家比例〔假设〕
    scale: float = 1.0           # 地图整体缩放倍率，后台用。1.0 = CAD 的真实尺寸（单位米，是量出来的）；
                                 # 页面不提供这个输入，改它只用于做对照试验
    road_speed: float = 1.2      # 主路行驶速度（m/s）。用户设定，在文献范围内；汇报稿 v9 写 0.8，未改
    path_speed: float = 1.2      # 宅前路（含沿楼找单元的那一段）行驶速度（m/s），与主路分开设置
    seed: int = 1

    @classmethod
    def from_dict(cls, d: dict | None) -> "StationParams":
        base = cls()
        kw = asdict(base)
        for f in fields(cls):
            if d and f.name in d and d[f.name] is not None:
                try:
                    v = d[f.name]
                    if isinstance(getattr(base, f.name), bool):
                        v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes")
                    else:
                        v = type(getattr(base, f.name))(v)
                    kw[f.name] = v
                except (TypeError, ValueError):
                    pass
        if kw["level"] in SITE_LEVELS:
            lv = SITE_LEVELS[kw["level"]]
            kw["demand"] = lv["demand"]
            for g in SITE_GATES:
                kw[f"fleet_{g.lower()}"] = lv["fleet"][g]
        else:
            kw["level"] = "custom"
        kw["demand"] = max(10.0, min(800.0, kw["demand"]))
        for g in SITE_GATES:
            kw[f"fleet_{g.lower()}"] = max(1, min(SITE_FLEET_MAX, kw[f"fleet_{g.lower()}"]))
        kw["cap"] = max(1, min(3, kw["cap"]))
        kw["slots"] = max(1, min(4, kw["slots"]))
        kw["max_wait_s"] = max(0.0, min(1800.0, kw["max_wait_s"]))
        kw["floors"] = max(1, min(40, kw["floors"]))
        kw["lift_wait_s"] = max(0.0, min(600.0, kw["lift_wait_s"]))
        kw["absent_p"] = max(0.0, min(1.0, kw["absent_p"]))
        kw["scale"] = max(0.5, min(2.0, kw["scale"]))
        kw["road_speed"] = max(0.3, min(3.0, kw["road_speed"]))
        kw["path_speed"] = max(0.3, min(3.0, kw["path_speed"]))
        return cls(**kw)

    def fleet(self) -> dict[str, int]:
        return {g: getattr(self, f"fleet_{g.lower()}") for g in SITE_GATES}

    def to_dict(self) -> dict:
        return asdict(self)
