"""最后一公里配送耗时模拟（批量）：真实小区 + 门站制，晚餐高峰 17:30–20:00。

用法：
    .venv/bin/python -X utf8 -m sim.lastmile                      # 三档 × 对应车队，10 个种子
    .venv/bin/python -X utf8 -m sim.lastmile --seeds 1,2,3 --workers 1 --no-sweep
    .venv/bin/python -X utf8 -m sim.lastmile --out /某个临时目录/results.json   # 不覆盖正式输出

内容：
  base     低 / 中 / 高三档需求 × 队友给的对应车队（备用车不上线）
  sens     中位需求下的敏感性：备用车上线、三舱、比例尺、候梯时间
  sweep    每个门「运营车数 1..N」逐一试，找出刚好够用的车数
  fitted   按 sweep 得到的车数（+1 备用）再跑一遍三档
  whatif   行驶速度敏感性 0.56 / 0.8 / 1.2 m/s（文献低值 / 汇报稿取值 / 默认；主路和宅前路一起变）
           及各自够用的车数、默认速度下「三舱 + 备用车上线」组合方案及其所需车数、
           25 台能稳定接住的需求

统计口径：只统计 18:00–19:30 到站的订单 / 发车的车次；多种子合并后取分位数。
总时长 = 骑手把外卖交到门站 → 机器人到达入户门外。
同一 seed 下所有方案的订单流完全相同（配对）。

输出：默认 机器人设计/期中后深化/沙盘/results.json（stdout 打印 PROGRESS n/total）。
保留 __main__ 保护以支持 Windows ProcessPool。
"""
from __future__ import annotations

import argparse
import json
import os
import statistics as st
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from . import config as C
from . import world
from .station import StationSim, summarize
from .stats import pct

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "机器人设计" / "期中后深化" / "沙盘"
PEAK_H = (C.SITE_PEAK[1] - C.SITE_PEAK[0]) / 3600.0
SWEEP_MAX = 30
DEFAULT_SPEED = C.StationParams().road_speed          # 1.2 m/s（用户设定，在文献范围内）
# 行驶速度敏感性（主路、宅前路一起变）：文献低值 / 汇报稿取值 / 默认。依据见 assumptions()["basis"]
WHATIF_SPEEDS = ((0.56, "文献低值"), (0.8, "汇报稿取值"), (DEFAULT_SPEED, "默认"))
COMBO = dict(cap=3, spare_active=True)                # 组合方案：默认速度 + 三舱 + 备用车上线
DEMAND_GRID = tuple(range(50, 201, 10))   # 反推 25 台能接住的需求
# 「够用」判据：订单到站后排队等车位 P90 ≤ 2 分钟，且 19:30 时积压平均 ≤ 2 单
OK_QUEUE_P90 = 120.0
OK_QUEUE_END = 2.0


def run_one(task: tuple) -> dict:
    key, pdict = task
    p = C.StationParams.from_dict(pdict)
    sim = StationSim(p).run()
    rows, trips = sim.order_rows(), sim.trip_rows()
    thru = {g: 0 for g in sim.gate_ids}
    for o in sim.orders_log:
        if C.SITE_PEAK[0] <= o.done < C.SITE_PEAK[1]:
            thru[o.gate] += 1
    return dict(key=key, seed=p.seed, rows=rows, trips=trips, gates=sim.gate_summary(),
                thru=thru, undelivered=sim.undelivered(), end_t=sim.t, params=p.to_dict())


def _box(v: list[float]) -> dict | None:
    if not v:
        return None
    return dict(p5=round(pct(v, 0.05), 1), p25=round(pct(v, 0.25), 1), p50=round(pct(v, 0.5), 1),
                p75=round(pct(v, 0.75), 1), p95=round(pct(v, 0.95), 1), mean=round(sum(v) / len(v), 1))


def _gate_block(runs: list[dict], gid: str | None) -> dict:
    rows = [r for run in runs for r in run["rows"] if gid is None or r["gate"] == gid]
    trips = [t for run in runs for t in run["trips"] if gid is None or t["gate"] == gid]
    s = summarize(rows, trips)
    gids = [gid] if gid else list(runs[0]["gates"])
    n_op = sum(runs[0]["gates"][g]["operating"] for g in gids)
    n_fleet = sum(runs[0]["gates"][g]["fleet"] for g in gids)
    thru = [sum(run["thru"][g] for g in gids) / (n_op * PEAK_H) for run in runs]
    s.update(
        fleet=n_fleet, operating=n_op,
        orders_per_h=round(len(rows) / len(runs) / PEAK_H, 1),
        throughput=round(st.mean(thru), 2),
        total_box=_box([r["total"] for r in rows]),
        lift_wait_mean=round(st.mean(r["lift_wait"] for r in rows), 1) if rows else None,
        lift_ride_mean=round(st.mean(r["lift_ride"] for r in rows), 1) if rows else None,
        handover_mean=round(st.mean(r["handover"] for r in rows), 1) if rows else None,
        trip_dist_m=round(st.mean(t["dist"] for t in trips), 1) if trips else None,
        vacant_share=round(st.mean(st.mean(run["gates"][g]["vacant_share"] for g in gids) for run in runs), 3),
        starve_min=round(st.mean(sum(run["gates"][g]["starve_min"] for g in gids) for run in runs), 1),
        util=round(st.mean(sum(run["gates"][g]["util"] * run["gates"][g]["operating"] for g in gids) / n_op
                           for run in runs), 3),
        queue_peak_mean=round(st.mean(sum(run["gates"][g]["queue_peak"] for g in gids) for run in runs), 1),
        queue_peak_max=max(sum(run["gates"][g]["queue_peak"] for g in gids) for run in runs),
        queue_at_peak_end=round(st.mean(sum(run["gates"][g]["queue_at_peak_end"] for g in gids)
                                        for run in runs), 1),
    )
    if gid:
        s["adequate"] = bool(s["queue_p90"] is not None and s["queue_p90"] <= OK_QUEUE_P90
                             and s["queue_at_peak_end"] <= OK_QUEUE_END)
    return s


def aggregate(runs: list[dict], label: str, by_building: bool = True) -> dict:
    runs = sorted(runs, key=lambda r: r["seed"])
    gids = list(runs[0]["gates"])
    out = dict(
        label=label, params={k: v for k, v in runs[0]["params"].items() if k != "seed"},
        seeds=[r["seed"] for r in runs],
        undelivered=round(st.mean(r["undelivered"] for r in runs), 1),
        end_clock=round(st.mean(r["end_t"] for r in runs) / 3600.0, 2),
        overall=_gate_block(runs, None),
        gates={g: _gate_block(runs, g) for g in gids},
    )
    per_seed = [summarize(r["rows"], r["trips"])["total_mean"] for r in runs]
    per_seed = [v for v in per_seed if v is not None]
    out["overall"]["total_mean_seed_sd"] = round(st.stdev(per_seed), 1) if len(per_seed) > 1 else None
    if by_building:
        blds = {}
        for r in (x for run in runs for x in run["rows"]):
            blds.setdefault(r["building"], []).append(r)
        out["buildings"] = {
            str(b): dict(gate=v[0]["gate"], n=len(v),
                         total_mean=round(st.mean(x["total"] for x in v), 1),
                         total_p50=round(pct([x["total"] for x in v], 0.5), 1),
                         total_p90=round(pct([x["total"] for x in v], 0.9), 1),
                         drive_mean=round(st.mean(x["drive"] for x in v), 1),
                         indoor_up_mean=round(st.mean(x["indoor_up"] for x in v), 1))
            for b, v in sorted(blds.items())}
    return out


def _pool(tasks: list[tuple], workers: int, progress: list[int]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}

    def take(res):
        out.setdefault(res["key"], []).append(res)
        progress[0] += 1
        print(f"PROGRESS {progress[0]}/{progress[1]}", flush=True)

    if workers <= 1:
        for task in tasks:
            take(run_one(task))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for fut in as_completed([ex.submit(run_one, task) for task in tasks]):
                take(fut.result())
    return out


def site_meta() -> dict:
    site = world.load_site(speeds=C.SITE_SPEEDS)
    xs = [p[0] for p in site.raw["boundary"]]
    ys = [p[1] for p in site.raw["boundary"]]
    return dict(
        name=site.name, meters_per_px=site.m_per_px, scale_note=site.scale_note,
        scale_measured=False,
        extent_m=dict(north_edge=round((max(xs) - min(xs)) * site.m_per_px),
                      north_south=round((max(ys) - min(ys)) * site.m_per_px)),
        gate_to_building_m={g["id"]: {str(b): round(site.dist(g["node"], site.building_by_id[b]["node"]))
                                      for b in g["buildings"]} for g in site.gates},
        gate_share={g["id"]: g["share"] for g in site.gates},
        gate_name={g["id"]: g["name"] for g in site.gates},
        building_length_m={str(b["id"]): round(b["length"]) for b in site.buildings},
    )


def assumptions() -> dict:
    d = C.StationParams()
    return dict(
        window="17:30 开局预热；统计 18:00–19:30 到站的订单；20:00 停止来单，送完为止",
        demand_profile="17:30–18:00 由 50% 升到 100%，18:00–19:30 满档，19:30–20:00 降到 40%",
        speeds_mps=dict(C.SITE_SPEEDS, road=d.road_speed, path=d.path_speed, unit=C.SITE_UNIT_SPEED),
        crowd_zone="四个门内约 23–27 m 的门区按 0.3 m/s",
        load_s=C.SITE_LOAD_S, slots=d.slots, max_wait_s=d.max_wait_s, cap=d.cap, berths=C.SITE_BERTHS,
        building_demand="门内各楼栋订单量按楼栋长度（≈户数）分配",
        setback_m=C.SITE_SETBACK_M, unit_spacing_m=25,
        floors=d.floors, door_s=C.SITE_DOOR_S, lobby_m=C.SITE_LOBBY_M, corridor_m=C.SITE_CORRIDOR_M,
        lift=dict(wait_up_mean_s=d.lift_wait_s, wait_shape=C.SITE_LIFT_WAIT_SHAPE,
                  wait_down_ratio=C.SITE_LIFT_DOWN_RATIO, door_s=C.SITE_LIFT_DOOR_S,
                  per_floor_s=C.SITE_LIFT_FLOOR_S, stop_s=C.SITE_LIFT_STOP_S, stop_p=C.SITE_LIFT_STOP_P),
        handover_s=C.SITE_HANDOVER, absent_p=d.absent_p,
        absent_s=C.SITE_ABSENT_WAIT_S + C.SITE_ARM_PLACE_S,
        spare="每站 1 台备用车默认不上线（留给故障 / 充电），另做「备用车上线」敏感性",
        not_modeled="充电、故障、机器人之间会车避让、电梯同乘上限、跨门支援、订单取消",
        adequate=f"够用 = 排队等车位 P90 ≤ {OK_QUEUE_P90:.0f} 秒 且 19:30 积压平均 ≤ {OK_QUEUE_END:.0f} 单",
        teammate=dict(turnaround_s=C.SITE_ASSUMED_TURNAROUND, capacity_per_h=C.SITE_ASSUMED_CAPACITY),
        basis=parameter_basis(),
    )


def parameter_basis() -> list[dict]:
    """参数依据表：每个参数标一类依据（文献 / 厂商参数 / 假设·需实测），并列出出处。

    出处的 status：「已核对」= 原文核对过；「待核对」= 还没核对原文，不能当定论引用。
    docs/GUIDE.md A6 有同一张表，改这里要同步改那边。不要添加没有核对过的引用。
    """
    d = C.StationParams()
    lf = (C.SITE_LIFT_FLOOR_S, C.SITE_LIFT_DOOR_S, C.SITE_LIFT_STOP_S)
    ho = C.SITE_HANDOVER

    def src(kind, ref, finding, status="已核对"):
        return dict(kind=kind, ref=ref, finding=finding, status=status)

    return [
        dict(param="院内行驶速度（主路、宅前路）",
             value=f"主路 {d.road_speed} m/s、宅前路 {d.path_speed} m/s（可分开调）", tag="文献",
             reading="1.2 m/s 是用户设定，处在文献里有效速度（含停让）约 0.56–1.25 m/s 的上沿；"
                     "相当于最高约 1.7 m/s、约 30% 的时间在让行或停着。汇报稿 v9 写的是 0.8 m/s，没有改。"
                     "批量模拟另算 0.8 和 0.56 m/s 两档作对照。",
             sources=[
                 src("文献", "Jennings & Figliozzi (2019), Study of Sidewalk Autonomous Delivery Robots and Their "
                     "Potential Impacts on Freight Efficiency and Travel, Transportation Research Record "
                     "2673(6):317–326, doi:10.1177/0361198119849398",
                     "机器人最高 4 mph（1.79 m/s）；模型取最高速 × 0.7 = 2.8 mph ≈ 1.25 m/s，即 30% 的时间停着。"
                     "0.7 是作者的假设，不是实测。"),
                 src("文献", "Figliozzi (2020), Carbon emissions reductions in last mile and grocery deliveries "
                     "utilizing air and ground autonomous vehicles, Transportation Research Part D, 102443, "
                     "doi:10.1016/j.trd.2020.102443",
                     "人行道机器人在配送区内的平均速度取 2 km/h ≈ 0.56 m/s。"),
                 src("文献", "Poeting, Schaudt & Clausen (2019), A Comprehensive Case Study in Last-Mile Delivery "
                     "Concepts for Parcel Robots, Winter Simulation Conference 2019, pp. 1779–1788",
                     "机器人按步行速度约 2.2 mph ≈ 0.98 m/s。"),
                 src("厂商参数", "Starship 官网常见问题", "最高约 6.4 km/h（约 1.78 m/s）。这是上限，不是有效速度。"),
                 src("法规（新闻报道）", "日本 2023-04-01 起施行的远程操作小型车规定",
                     "最高 6 km/h（1.67 m/s）。这是上限，不是有效速度。上限经新闻报道确认；"
                     "经济产业省文件的细节待核对。", "上限已核对，文件细节待核对"),
                 src("文献", "Crabtree, Lodge & Emmerson (2014), TRL report PPR700",
                     "行人对照：英国过街设施按 1.2 m/s 的步速设计；老年人平均约 0.9 m/s（男）/ 0.8 m/s（女）。"
                     "机器人和行人共用宅前路时，1.2 m/s 比老年人走得快。"),
             ]),
        dict(param="门区（人多处）行驶速度", value=f"{C.SITE_SPEEDS['crowd']} m/s", tag="假设·需实测",
             reading="文献说明人多时机器人要明显减速（约减半），但没有给出 0.3 m/s 这个值。"
                     "0.3 沿用汇报稿，比「减半」更慢；门区范围（门内约 23–27 m）也是假设。",
             sources=[
                 src("文献", "Li, Ghizzawi, Le & Roorda (2025), Behavior of a Person-Following Robot in Pedestrian "
                     "Environments, Transportation Research Record 2679(8):66–87, doi:10.1177/03611981251332248",
                     "机器人平均速度：空走廊 1.44 m/s，0.40 人/m² 时 1.09 m/s，0.70 人/m² 时 0.66 m/s（约一半）。"
                     "对象是实验室里的跟随式机器人，不是自主配送机器人。"),
                 src("文献", "Yang, Du, Le & Chow (2023), arXiv:2310.17475",
                     "行人服务水平从 A 级降到 D 级时，机器人速度下降约 50%。"),
             ]),
        dict(param="单元内行驶速度（门厅、楼层走道）", value=f"{C.SITE_UNIT_SPEED} m/s", tag="厂商参数",
             reading="0.5 m/s 沿用汇报稿，处在室内配送机器人产品速度范围的下沿。",
             sources=[
                 src("厂商参数", "擎朗 Keenon W3", "最高 0.8 m/s。"),
                 src("厂商参数", "普渡 Pudu FlashBot", "速度可调 0.5–1.5 m/s。"),
             ]),
        dict(param="上行候梯时间", value=f"均值 {d.lift_wait_s:.0f} 秒", tag="假设·需实测",
             reading="没有找到住宅楼里机器人候梯、进梯时间的公开实测。理想系统的平均候梯约 30 秒（待核对），"
                     "这里取 55 秒，比理想值长；要到现场测。",
             sources=[
                 src("行业资料", "CIBSE Lifts Group 研讨会 (2023)", "理想系统里，平均候梯时间 ≈ 发梯间隔 ÷ 2。"),
                 src("标准", "ISO 8100-32:2020 / CIBSE Guide D",
                     "住宅上行高峰发梯间隔 ≤ 60 秒，对应理想平均候梯约 30 秒。", "待核对"),
                 src("文献", "Han et al. (2025), Sensors 25(6):1783",
                     "一个酒店机器人模型把候梯取 30 秒；这是该文的假设，没有给出处。"),
             ]),
        dict(param="门站装舱、入户交付", tag="假设·需实测",
             value=f"骑手交件每单 {C.SITE_LOAD_S:.0f} 秒；住户取件 {ho[0]:.0f}–{ho[2]:.0f} 秒（众数 {ho[1]:.0f}）",
             reading="没有实测。媒体报道只能作旁证，量级相符。",
             sources=[
                 src("媒体报道", "四川在线 (2026)，成都住宅小区配送机器人报道",
                     "骑手放件「不到半分钟」，住户取件「30 秒内」。"),
             ]),
        dict(param="其余楼内参数", tag="假设·需实测",
             value=f"单元门禁 {C.SITE_DOOR_S:.0f} 秒；电梯每层 {lf[0]} 秒、开关门 {lf[1]:.0f} 秒、中途每停一次 {lf[2]:.0f} 秒；"
                   f"无人应答等 {C.SITE_ABSENT_WAIT_S:.0f} 秒 + 机械臂放置 {C.SITE_ARM_PLACE_S:.0f} 秒；"
                   f"无人在家 {d.absent_p * 100:.0f}%",
             reading="没有任何出处，全部要到现场测。", sources=[]),
    ]


def main():
    ap = argparse.ArgumentParser(description="双清苑最后一公里配送耗时模拟")
    ap.add_argument("--seeds", default="1,2,3,4,5,6,7,8,9,10")
    ap.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--no-sweep", action="store_true", help="跳过车队规模扫描与 fitted 方案")
    ap.add_argument("--out", default=str(OUT_DIR / "results.json"))
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",") if s.strip()]
    t0 = time.time()

    scen: dict[str, tuple[str, dict]] = {}
    for lv, info in C.SITE_LEVELS.items():
        scen[f"base_{lv}"] = (f"{info['name']}需求 {info['demand']:.0f} 单/h × 存量车队 "
                              f"{sum(info['fleet'].values())} 台", dict(level=lv))
    d = C.StationParams()
    scen["sens_spare"] = ("中位 · 备用车上线（25 台全运营）", dict(level="mid", spare_active=True))
    scen["sens_cap3"] = ("中位 · 大舱也装外卖（3 单/趟）", dict(level="mid", cap=3))
    scen["sens_scale08"] = ("中位 · 比例尺 ×0.8", dict(level="mid", scale=0.8))
    scen["sens_scale12"] = ("中位 · 比例尺 ×1.2", dict(level="mid", scale=1.2))
    scen["sens_scale063"] = ("中位 · 比例尺按总图比例尺读作 50 m（×0.63）", dict(level="mid", scale=0.63))
    scen["sens_lift05"] = ("中位 · 候梯时间减半", dict(level="mid", lift_wait_s=d.lift_wait_s / 2))
    scen["sens_lift20"] = ("中位 · 候梯时间加倍", dict(level="mid", lift_wait_s=d.lift_wait_s * 2))

    # ---- 行驶速度敏感性 / 组合方案 / 25 台能接住多少 ----
    slow = [(v, role) for v, role in WHATIF_SPEEDS if v != DEFAULT_SPEED]
    for v, role in slow:
        scen[f"speed_{v}"] = (f"中位 · 假如行驶速度只有 {v} m/s（{role}）",
                              dict(level="mid", road_speed=v, path_speed=v))
    scen["combo"] = ("中位 · 组合：三舱 + 备用车上线（25 台全运营）", dict(level="mid", **COMBO))

    tasks = [(k, dict(v[1], seed=s)) for k, v in scen.items() for s in seeds]
    sweep_tasks = []
    if not a.no_sweep:
        for n in range(1, SWEEP_MAX + 1):
            pd = dict(level="custom", demand=C.SITE_LEVELS["mid"]["demand"],
                      fleet_ne=n, fleet_nw=n, fleet_sw=n, fleet_se=n)
            sweep_tasks += [(f"csweep_{n}", dict(pd, seed=s, **COMBO)) for s in seeds]
            for v, _ in slow:      # 较慢速度下各门要几台（默认速度的就是下面的 sweep_mid）
                sweep_tasks += [(f"ssweep_{v}_{n}", dict(pd, seed=s, spare_active=True, road_speed=v, path_speed=v))
                                for s in seeds]
        mid_fleet = {f"fleet_{g.lower()}": n for g, n in C.SITE_LEVELS["mid"]["fleet"].items()}
        for dem in DEMAND_GRID:
            sweep_tasks += [(f"dsearch_{dem}", dict(level="custom", demand=float(dem), seed=s, **mid_fleet))
                            for s in seeds]
        for lv, info in C.SITE_LEVELS.items():
            for n in range(1, SWEEP_MAX + 1):
                pd = dict(level="custom", demand=info["demand"], spare_active=True,
                          fleet_ne=n, fleet_nw=n, fleet_sw=n, fleet_se=n)
                sweep_tasks += [(f"sweep_{lv}_{n}", dict(pd, seed=s)) for s in seeds]
    progress = [0, len(tasks) + len(sweep_tasks) + (0 if a.no_sweep else 3 * len(seeds))]
    scen_keys = list(scen)
    res = _pool(tasks + sweep_tasks, a.workers, progress)

    out = dict(
        meta=dict(generated=time.strftime("%Y-%m-%d %H:%M:%S"), seeds=seeds, site=site_meta(),
                  assumptions=assumptions(),
                  levels={lv: dict(name=i["name"], demand=i["demand"], fleet=i["fleet"])
                          for lv, i in C.SITE_LEVELS.items()}),
        scenarios={k: aggregate(res[k], scen[k][0]) for k in scen_keys},
    )

    if not a.no_sweep:
        sweep, fitted_fleet = {}, {}
        for lv, info in C.SITE_LEVELS.items():
            sweep[lv] = {g: [] for g in C.SITE_GATES}
            fitted_fleet[lv] = {}
            for n in range(1, SWEEP_MAX + 1):
                agg = aggregate(res[f"sweep_{lv}_{n}"], "", by_building=False)
                for g in C.SITE_GATES:
                    b = agg["gates"][g]
                    sweep[lv][g].append(dict(
                        operating=n, queue_p90=b["queue_p90"], queue_mean=b["queue_mean"],
                        total_mean=b["total_mean"], total_p90=b["total_p90"],
                        queue_at_peak_end=b["queue_at_peak_end"], util=b["util"],
                        throughput=b["throughput"], adequate=b["adequate"]))
            for g in C.SITE_GATES:
                ok = [x["operating"] for x in sweep[lv][g] if x["adequate"]]
                fitted_fleet[lv][g] = dict(operating=min(ok) if ok else None,
                                           with_spare=min(ok) + 1 if ok else None,
                                           teammate=info["fleet"][g])
        out["sweep"] = sweep
        out["fitted_fleet"] = fitted_fleet
        ftasks = []
        for lv, info in C.SITE_LEVELS.items():
            pd = dict(level="custom", demand=info["demand"],
                      **{f"fleet_{g.lower()}": (fitted_fleet[lv][g]["with_spare"] or SWEEP_MAX + 1)
                         for g in C.SITE_GATES})
            total = sum(pd[f"fleet_{g.lower()}"] for g in C.SITE_GATES)
            scen[f"fitted_{lv}"] = (f"{info['name']}需求 {info['demand']:.0f} 单/h × 沙盘测算车队 {total} 台", pd)
            ftasks += [(f"fitted_{lv}", dict(pd, seed=s)) for s in seeds]
        fres = _pool(ftasks, a.workers, progress)
        for lv in C.SITE_LEVELS:
            out["scenarios"][f"fitted_{lv}"] = aggregate(fres[f"fitted_{lv}"], scen[f"fitted_{lv}"][0])

        def need_from(prefix: str) -> dict:
            """各门刚好够用的运营车数（扫描里备用车上线，所以 n = 运营车数）。扫到 SWEEP_MAX 仍不够则为 None。"""
            aggs = [(n, aggregate(res[f"{prefix}_{n}"], "", by_building=False)["gates"])
                    for n in range(1, SWEEP_MAX + 1)]
            need = {}
            for g in C.SITE_GATES:
                n, b = next(((n, gs[g]) for n, gs in aggs if gs[g]["adequate"]), (None, None))
                need[g] = dict(fleet=n, total_mean=b and b["total_mean"], total_p90=b and b["total_p90"],
                               queue_p90=b and b["queue_p90"], teammate=C.SITE_LEVELS["mid"]["fleet"][g])
            return need

        def total(need: dict, extra: int = 0) -> int | None:
            return sum(x["fleet"] + extra for x in need.values()) if all(x["fleet"] for x in need.values()) else None

        # 组合方案：备用车也上线，所以够用车数 = 运营车数，不另含备用
        cneed = need_from("csweep")
        combo = dict(label="三舱 + 备用车上线", road_speed=DEFAULT_SPEED, path_speed=DEFAULT_SPEED, **COMBO,
                     need=cneed, need_total=total(cneed), at_25="combo")
        # 行驶速度敏感性：各档速度下够用的车数（运营 + 每站 1 台备用，口径同 fitted_fleet）
        speeds = []
        for v, role in WHATIF_SPEEDS:
            if v == DEFAULT_SPEED:
                need = {g: dict(fleet=fitted_fleet["mid"][g]["operating"]) for g in C.SITE_GATES}
                key = "base_mid"
            else:
                need, key = need_from(f"ssweep_{v}"), f"speed_{v}"
            speeds.append(dict(road_speed=v, path_speed=v, role=role, key=key, need=need,
                               need_total_with_spare=total(need, 1)))
        # 25 台（运营 21）在基准参数下能稳定接住多少需求
        search = []
        for dem in DEMAND_GRID:
            agg = aggregate(res[f"dsearch_{dem}"], "", by_building=False)
            o = agg["overall"]
            search.append(dict(
                demand=dem, total_mean=o["total_mean"], total_p90=o["total_p90"], queue_p90=o["queue_p90"],
                queue_peak_mean=o["queue_peak_mean"], queue_at_peak_end=o["queue_at_peak_end"], util=o["util"],
                gates_adequate={g: agg["gates"][g]["adequate"] for g in C.SITE_GATES},
                all_adequate=all(agg["gates"][g]["adequate"] for g in C.SITE_GATES)))
        stable = [x["demand"] for x in search if x["all_adequate"]]
        out["whatif"] = dict(
            note=f"默认行驶速度 {DEFAULT_SPEED} m/s 处在文献有效速度范围的上沿；0.8 m/s 是汇报稿的取值，"
                 "0.56 m/s 是文献低值。各档里主路和宅前路一起变；"
                 f"单元内 {C.SITE_UNIT_SPEED} m/s、门区 {C.SITE_SPEEDS['crowd']} m/s 不变。",
            default_speed=DEFAULT_SPEED, speeds=speeds, combo=combo,
            capacity_search=dict(
                fleet=C.SITE_LEVELS["mid"]["fleet"], operating=sum(C.SITE_LEVELS["mid"]["fleet"].values()) - 4,
                rows=search, stable_demand=max(stable) if stable else None,
                first_overload=min((x["demand"] for x in search if not x["all_adequate"]), default=None)))

    out["meta"]["elapsed_s"] = round(time.time() - t0, 1)
    path = Path(a.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"\n完成：{progress[0]} 次仿真，用时 {out['meta']['elapsed_s']}s → {path}")
    print(f"{'方案':<44}{'单数':>6}{'均值':>7}{'P50':>7}{'P90':>7}{'周转':>7}{'单/车h':>8}{'积压峰值':>8}")
    for k, s in out["scenarios"].items():
        o = s["overall"]
        f = lambda v: f"{v / 60:.1f}" if v is not None else "—"
        print(f"{s['label']:<44}{o['n']:>6}{f(o['total_mean']):>7}{f(o['total_p50']):>7}"
              f"{f(o['total_p90']):>7}{f(o['turn_mean']):>7}{o['cap_cycle']:>8}{o['queue_peak_mean']:>8}")
    if not a.no_sweep:
        for lv, fl in out["fitted_fleet"].items():
            print(f"[{lv}] 刚好够用的运营车数：",
                  " ".join(f"{g}={v['operating']}(存量含备用 {v['teammate']})" for g, v in fl.items()))


if __name__ == "__main__":
    sys.exit(main())
