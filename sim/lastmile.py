"""最后一公里配送耗时模拟（批量）：真实小区 + 门站制，晚餐高峰 17:30–20:00。

用法：
    .venv/bin/python -X utf8 -m sim.lastmile                      # 三档 × 对应车队，10 个种子
    .venv/bin/python -X utf8 -m sim.lastmile --seeds 1,2,3 --workers 1 --no-sweep
    .venv/bin/python -X utf8 -m sim.lastmile --out /某个临时目录/results.json   # 不覆盖正式输出
    .venv/bin/python -X utf8 -m sim.lastmile --no-scan            # 跳过「需求—车数」扫描
    .venv/bin/python -X utf8 -m sim.lastmile --scan-demands 60,120,180

内容：
  base     低 / 中 / 高三档需求 × 队友给的对应车队（备用车不上线）
  sens     中位需求下的敏感性：备用车上线、三舱、候梯时间
  sweep    每个门「运营车数 1..N」逐一试，找出刚好够用的车数
  fitted   按 sweep 得到的车数（+1 备用）再跑一遍三档
  whatif   行驶速度敏感性 0.56 / 0.8 / 1.2 m/s（文献低值 / 汇报稿取值 / 默认；主路和宅前路一起变）
           及各自够用的车数、默认速度下「三舱 + 备用车上线」组合方案及其所需车数、
           25 台能稳定接住的需求
  demand_scan        需求 50–300 单/h（每 25 一档）× 行驶速度 0.56 / 0.8 / 1.2 m/s，外加 1.2 m/s 三舱：
                     每个点用 sim.sizing.size_fleet 算出各门所需车数，再按这个车队跑一遍取耗时、周转、单车运力
  seed_ci            各方案的均值在种子之间的波动：每个种子（每一晚）各算一个均值，取这些均值的 95% 置信区间（t 分布）
  fleet_robustness   所需车数稳不稳：默认需求和低 / 中 / 高三档，用前一半种子、后一半种子、去掉任意一个种子分别重算
  criterion          「够用」判据的数值和白话说明

统计口径：只统计 18:00–19:30 到站的订单 / 发车的车次；多种子合并后取分位数。
总时长 = 骑手把外卖交到门站 → 机器人到达入户门外。
同一 seed 下所有方案的订单流完全相同（配对）。

地图取自 CAD 总图（单位米，是量出来的），所以这里没有「比例尺」敏感性；楼层用各单元的实际层数，
也没有「楼层数」敏感性。四个门的到站份额按片区户数占比；低 / 中 / 高三档车队是队友按另一套
规划权重（35% / 13% / 22% / 30%）分到各门的，两者不一致，三档只作对照。

输出：默认 机器人设计/期中后深化/沙盘/results.json（stdout 打印 PROGRESS n/total；扫描阶段打印 SCAN n/total）。
需求—车数扫描的每个点在一个子进程里串行跑完 size_fleet（workers=1），不嵌套进程池。
保留 __main__ 保护以支持 Windows ProcessPool。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics as st
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from . import config as C
from . import world
from .sizing import (OK_QUEUE_END, OK_QUEUE_P90, aggregate, first_adequate, is_adequate, run_one, size_fleet,
                     sweep_point)
from .station import summarize
from .stats import pct

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "机器人设计" / "期中后深化" / "沙盘"
SWEEP_MAX = 30
DEFAULT_SPEED = C.StationParams().road_speed          # 1.2 m/s（用户设定，在文献范围内）
# 行驶速度敏感性（主路、宅前路一起变）：文献低值 / 汇报稿取值 / 默认。依据见 assumptions()["basis"]
WHATIF_SPEEDS = ((0.56, "文献低值"), (0.8, "汇报稿取值"), (DEFAULT_SPEED, "默认"))
COMBO = dict(cap=3, spare_active=True)                # 组合方案：默认速度 + 三舱 + 备用车上线
DEMAND_GRID = tuple(range(50, 201, 10))   # 反推 25 台能接住的需求
# 需求—车数扫描：真实需求未知，所以把「需求 → 所需车数」整条线算出来。50–300 单/h 盖住队友的三档（110 / 200 / 290）。
SCAN_DEMANDS = tuple(range(50, 301, 25))
SCAN_CAP3 = 3                             # 扫描里另算一条「三个舱都装外卖」的线（默认速度，备用车仍不上线）
HEADLINE = (("total_mean", 1), ("total_p90", 1), ("turn_mean", 1), ("cap_cycle", 2))   # 做种子间置信区间的指标
# 「够用」判据（OK_QUEUE_P90 / OK_QUEUE_END）、单次仿真 run_one 与汇总 aggregate 在 sim/sizing.py，
# 与页面的车队测算共用同一份定义。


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


# ---------- 种子之间的波动 ----------
# 双侧 95% 的 t 临界值，自由度 1–30；更大的自由度用正态分位数加修正项（标准库没有 t 分布）
_T975 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
         2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
         2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def t_crit95(df: int) -> float:
    if df <= len(_T975):
        return _T975[max(1, df) - 1]
    z = st.NormalDist().inv_cdf(0.975)
    return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df * df)


def mean_ci(values: list, nd: int = 1) -> dict:
    """一组「每个种子一个值」→ 均值、标准差、均值的 95% 置信区间（t 分布，自由度 = 个数 − 1）。
    per_seed 与种子一一对应（没有数据的种子为 None）；不足 2 个值时没有区间。"""
    v = [x for x in values if x is not None]
    out = dict(n=len(v), per_seed=[None if x is None else round(x, nd) for x in values],
               mean=None, sd=None, half=None, ci95=None, min=None, max=None)
    if v:
        mu = st.mean(v)
        out.update(mean=round(mu, nd), min=round(min(v), nd), max=round(max(v), nd))
        if len(v) > 1:
            sd = st.stdev(v)
            half = t_crit95(len(v) - 1) * sd / math.sqrt(len(v))
            out.update(sd=round(sd, nd + 1), half=round(half, nd + 1),
                       ci95=[round(mu - half, nd), round(mu + half, nd)])
    return out


def seed_ci(runs: list[dict]) -> dict:
    """一个方案的各种子原始结果 → HEADLINE 里每个指标在种子之间的波动（时间单位秒）。"""
    per = [summarize(r["rows"], r["trips"]) for r in sorted(runs, key=lambda r: r["seed"])]
    return {k: mean_ci([s[k] for s in per], nd) for k, nd in HEADLINE}


def fleet_by_seed_subsets(res: dict, prefix: str, seeds: list[int], expect: dict | None = None) -> dict:
    """所需车数稳不稳：同一批逐台扫描的结果（{prefix}_{n}，备用车上线，n = 运营车数），
    换一组种子合并统计，看「第一个够用的车数」变不变。不用再跑仿真。

    三种取法：全部种子；前一半 / 后一半；去掉任意一个（留一法）。判据与 sizing.aggregate 完全相同
    （排队 P90 与 19:30 积压都先四舍五入到 0.1 再判）；expect = 全部种子时按 aggregate 得到的各门车数，
    对不上就报错，避免两处口径悄悄走样。
    """
    gates = list(C.SITE_GATES)
    queue: dict[int, dict[int, dict[str, list[float]]]] = {}
    end: dict[int, dict[int, dict[str, float]]] = {}
    for n in range(1, SWEEP_MAX + 1):
        queue[n], end[n] = {}, {}
        for run in res[f"{prefix}_{n}"]:
            q = {g: [] for g in gates}
            for r in run["rows"]:
                q[r["gate"]].append(r["queue"])
            queue[n][run["seed"]] = q
            end[n][run["seed"]] = {g: run["gates"][g]["queue_at_peak_end"] for g in gates}

    def need(keep: list[int]) -> dict:
        op = {}
        for g in gates:
            op[g] = None
            for n in range(1, SWEEP_MAX + 1):
                v = [x for s in keep for x in queue[n][s][g]]
                p90 = round(pct(v, 0.9), 1) if v else None
                if is_adequate(p90, round(st.mean(end[n][s][g] for s in keep), 1)):
                    op[g] = n
                    break
        ok = all(op[g] is not None for g in gates)
        return dict(seeds=list(keep), operating=op, operating_total=sum(op.values()) if ok else None,
                    total=sum(op.values()) + len(gates) if ok else None)

    full = need(seeds)
    if expect is not None and full["operating"] != expect:
        raise RuntimeError(f"{prefix}：按种子子集重算的车数 {full['operating']} 与 aggregate 的 {expect} 不一致")
    out = dict(all=full, halves=[], leave_one_out=None)
    if len(seeds) >= 4:
        h = len(seeds) // 2
        out["halves"] = [need(seeds[:h]), need(seeds[h:])]
    if len(seeds) >= 3:
        loo = [dict(need([s for s in seeds if s != drop]), dropped=drop) for drop in seeds]
        tot = [x["total"] for x in loo]
        known = [t for t in tot if t is not None]
        out["leave_one_out"] = dict(
            totals=tot, dropped=[x["dropped"] for x in loo],
            total_min=min(known) if known else None, total_max=max(known) if known else None,
            same_as_all=sum(1 for t in tot if t == full["total"]),
            operating_min={g: min((x["operating"][g] for x in loo if x["operating"][g] is not None), default=None)
                           for g in gates},
            operating_max={g: max((x["operating"][g] for x in loo if x["operating"][g] is not None), default=None)
                           for g in gates})
    cand = [x["total"] for x in [full] + out["halves"]] + (out["leave_one_out"]["totals"] if out["leave_one_out"] else [])
    known = [t for t in cand if t is not None]
    out["range"] = [min(known), max(known)] if known else None
    return out


# ---------- 需求—车数扫描 ----------
def scan_point(task: tuple) -> dict:
    """扫描的一个点：task = (序列 key, 需求, 覆盖的参数, 种子)。在一个子进程里串行算完：
    size_fleet(workers=1) 给出各门所需车数，再按这个车队（备用车不上线）把各种子重跑一遍，
    取每个种子自己的均值做置信区间。重跑的合并结果应与 size_fleet 的整体复跑一致（记在 verified 里）。"""
    key, demand, over, seeds = task
    t0 = time.perf_counter()
    res = size_fleet(dict(over, demand=demand), seeds=seeds, workers=1)
    ov = res["overall"]
    fleet = {g["id"]: res["live_params"][f"fleet_{g['id'].lower()}"] for g in res["gates"]}
    runs = [run_one((key, dict(res["live_params"], seed=s, fleet_exact=fleet))) for s in seeds]
    o = aggregate(runs, "", by_building=False)["overall"]
    same = (o["total_mean"], o["total_p90"], o["turn_mean"], o["cap_cycle"]) == \
        (ov["delivery"]["mean"], ov["delivery"]["p90"], ov["turnaround"]["mean"], ov["capacity_per_robot_h"])
    return dict(
        key=key, demand=demand, operating=ov["operating"], spare=ov["spare"], total=ov["total"],
        hit_limit=ov["hit_limit"], undelivered=ov["undelivered"],
        total_mean=ov["delivery"]["mean"], total_p50=ov["delivery"]["p50"], total_p90=ov["delivery"]["p90"],
        turn_mean=ov["turnaround"]["mean"], turn_p90=ov["turnaround"]["p90"],
        cap_cycle=ov["capacity_per_robot_h"], per_trip=ov["per_trip"], util=ov["util"],
        queue_p90=ov["queue_p90"], n_orders=ov["n_orders"], n_trips=ov["n_trips"],
        trip_dist_m=o["trip_dist_m"],
        turnaround=ov["turnaround"], delivery=ov["delivery"],
        gates={g["id"]: dict(
            operating=g["operating"], total=g["total"], orders_per_h=g["orders_per_h"],
            lower_bound=g["lower_bound"], total_mean=g["delivery"]["mean"], total_p90=g["delivery"]["p90"],
            turn_mean=g["turnaround"]["mean"], cap_cycle=g["capacity_per_robot_h"],
            queue_p90=g["queue_p90"], queue_at_peak_end=g["queue_at_peak_end"]) for g in res["gates"]},
        seed_ci=seed_ci(runs),
        simulations=res["simulations"] + len(runs), verified=bool(res["verified"] and same),
        elapsed_s=round(time.perf_counter() - t0, 1))


def linfit(xs: list[float], ys: list[float]) -> dict | None:
    """所需车数对需求的直线拟合（最小二乘）：车数 ≈ intercept + slope × 需求。
    per_50 = 每多 50 单/h 多几台；per_50_ci95 = 斜率的 95% 置信区间（t，自由度 n − 2）× 50；
    step_50 = 网格上每隔 50 单/h 实际多出来的台数的最小 / 最大值；resid_max = 拟合线与各点最大相差几台。"""
    pts = [(x, y) for x, y in zip(xs, ys) if y is not None]
    if len(pts) < 3:
        return None
    n = len(pts)
    mx, my = st.mean(x for x, _ in pts), st.mean(y for _, y in pts)
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    slope = sum((x - mx) * (y - my) for x, y in pts) / sxx
    icpt = my - slope * mx
    resid = [y - (icpt + slope * x) for x, y in pts]
    sse, sst = sum(r * r for r in resid), sum((y - my) ** 2 for _, y in pts)
    se = math.sqrt(sse / (n - 2) / sxx)
    half = t_crit95(n - 2) * se
    by_x = dict(pts)
    steps = [by_x[x + 50] - y for x, y in pts if x + 50 in by_x]
    return dict(n=n, x_min=min(by_x), x_max=max(by_x), slope=round(slope, 4), intercept=round(icpt, 2),
                per_50=round(slope * 50, 1), per_50_ci95=[round((slope - half) * 50, 1), round((slope + half) * 50, 1)],
                r2=round(1 - sse / sst, 4) if sst else None, resid_max=round(max(abs(r) for r in resid), 1),
                step_50=[min(steps), max(steps)] if steps else None)


def scan_series(seeds: list[int], demands: list[float]) -> list[dict]:
    """扫描的几条线：三档行驶速度（两舱）+ 默认速度三舱。每条线上备用车都不上线，所需车数 = 运营 + 每站 1 台备用。"""
    cap = C.StationParams().cap
    series = [dict(key=f"v{v}_cap{cap}", label=f"{v} m/s（{role}）", role=role, road_speed=v, path_speed=v, cap=cap,
                   default=v == DEFAULT_SPEED) for v, role in WHATIF_SPEEDS]
    series.append(dict(key=f"v{DEFAULT_SPEED}_cap{SCAN_CAP3}", label=f"{DEFAULT_SPEED} m/s · 每趟最多 {SCAN_CAP3} 单",
                       role="三舱", road_speed=DEFAULT_SPEED, path_speed=DEFAULT_SPEED, cap=SCAN_CAP3, default=False))
    for s in series:
        s["tasks"] = [(s["key"], float(d), dict(road_speed=s["road_speed"], path_speed=s["path_speed"], cap=s["cap"]),
                       seeds) for d in demands]
    return series


def run_scan(seeds: list[int], demands: list[float], workers: int) -> dict:
    t0 = time.time()
    series = scan_series(seeds, demands)
    # 慢速、高需求的点最费时，先交给进程池，收尾时各进程不至于闲着
    tasks = sorted((t for s in series for t in s["tasks"]), key=lambda t: -t[1] / t[2]["road_speed"])
    pts: dict[tuple, dict] = {}

    def take(r):
        pts[(r["key"], r["demand"])] = r
        print(f"SCAN {len(pts)}/{len(tasks)}", flush=True)

    if workers <= 1:
        for t in tasks:
            take(scan_point(t))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for fut in as_completed([ex.submit(scan_point, t) for t in tasks]):
                take(fut.result())
    gates = list(C.SITE_GATES)
    out_series = []
    for s in series:
        ps = [pts[(s["key"], t[1])] for t in s.pop("tasks")]
        col = lambda k: [p[k] for p in ps]
        ci = lambda k: [p["seed_ci"][k]["ci95"] for p in ps]
        out_series.append(dict(
            s, demand=col("demand"), operating=col("operating"), total=col("total"),
            operating_by_gate={g: [p["gates"][g]["operating"] for p in ps] for g in gates},
            total_by_gate={g: [p["gates"][g]["total"] for p in ps] for g in gates},
            total_mean=col("total_mean"), total_p90=col("total_p90"), turn_mean=col("turn_mean"),
            cap_cycle=col("cap_cycle"), total_mean_ci95=ci("total_mean"), total_p90_ci95=ci("total_p90"),
            turn_mean_ci95=ci("turn_mean"), cap_cycle_ci95=ci("cap_cycle"),
            fit=linfit(col("demand"), col("total")), points=ps))
    d = C.StationParams()
    return dict(
        note="每个点：给定全社区晚高峰需求，用 sim.sizing.size_fleet 算出四个门各要几台运营车（判据见 criterion），"
             "所需车数 = 运营 + 每个门 1 台备用（备用车不出车）。耗时、周转、单车运力是按这个车队再跑一遍得到的。"
             "各条线上主路和宅前路速度一起变；其余参数取默认值。",
        seeds=seeds, demands=[float(x) for x in demands], gates=gates, default_demand=d.demand,
        default_key=f"v{DEFAULT_SPEED}_cap{d.cap}", series=out_series,
        simulations=sum(p["simulations"] for p in pts.values()),
        verified=all(p["verified"] for p in pts.values()),
        elapsed_s=round(time.time() - t0, 1))


def site_meta() -> dict:
    """地图的基本事实（全部来自 sim/maps/shuangqingyuan.json，即 CAD 总图）。"""
    site = world.load_site()
    order_units = [u for b in site.buildings if b["orders"] for u in b["units"]]
    hh = sum(u["households"] for u in order_units)
    wmean = lambda key: sum(key(u) * u["households"] for u in order_units) / hh
    return dict(
        name=site.name, units="m", source=site.source, scale_note=site.scale_note,
        scale_measured=True,
        extent_m=dict(east_west=round(site.extent[0]), north_south=round(site.extent[1])),
        gate_to_building_m={g["id"]: {str(b): round(site.dist(g["node"], site.building_by_id[b]["node"]))
                                      for b in g["buildings"]} for g in site.gates},
        gate_share={g["id"]: g["share"] for g in site.gates},
        gate_share_planned={g["id"]: g["share_planned"] for g in site.gates},
        gate_households={g["id"]: g["households"] for g in site.gates},
        gate_buildings={g["id"]: list(g["buildings"]) for g in site.gates},
        gate_name={g["id"]: g["name"] for g in site.gates},
        households_total=hh,
        buildings={str(b["id"]): dict(gate=b["gate"], orders=b["orders"], households=b["households"],
                                      floors=b["floors"], floors_inferred=b["floors_inferred"],
                                      unit_floors=[u["floors"] for u in b["units"]],
                                      unit_households=[u["households"] for u in b["units"]])
                   for b in site.buildings},
        no_order_buildings=[b["id"] for b in site.buildings if not b["orders"]],
        floors_inferred=[b["id"] for b in site.buildings if b["floors_inferred"]],
        unit_stats=dict(n=len(order_units),
                        setback_mean_m=round(wmean(lambda u: u["setback"]), 1),
                        setback_range_m=[round(min(u["setback"] for u in order_units), 1),
                                         round(max(u["setback"] for u in order_units), 1)],
                        off_abs_mean_m=round(wmean(lambda u: abs(u["off"])), 1),
                        off_abs_max_m=round(max(abs(u["off"]) for u in order_units), 1),
                        floors_mean=round(wmean(lambda u: u["floors"]), 1),
                        order_floor_mean=round(wmean(lambda u: (u["floors"] + 1) / 2), 1)),
    )


def assumptions() -> dict:
    d = C.StationParams()
    site = world.load_site()
    names = {g["id"]: g["name"] for g in site.gates}
    no_order = [b["id"] for b in site.buildings if not b["orders"]]
    inferred = [b["id"] for b in site.buildings if b["floors_inferred"]]
    ids = lambda xs: "、".join(str(x) for x in xs)
    return dict(
        window="17:30 开局预热；统计 18:00–19:30 到站的订单；20:00 停止来单，送完为止",
        demand_profile="17:30–18:00 由 50% 升到 100%，18:00–19:30 满档，19:30–20:00 降到 40%",
        speeds_mps=dict(C.SITE_SPEEDS, road=d.road_speed, path=d.path_speed, unit=C.SITE_UNIT_SPEED),
        crowd_zone="四个门内约 25 m 的门区按 0.3 m/s",
        load_s=C.SITE_LOAD_S, slots=d.slots, max_wait_s=d.max_wait_s, cap=d.cap, berths=C.SITE_BERTHS,
        map_source="楼栋轮廓、内部道路、四个门和每个单元门的位置取自 CAD 总图《双清苑总平面图.dwg》，单位米，没有缩放；"
                   "层数、单元数、户数取自图上的标注",
        floors_inferred=f"{ids(inferred)} 号楼（共 {len(inferred)} 栋）图上没有层数标注，层数是用户数和建筑面积推算的",
        gate_share="四个门的到站份额按片区户数占比："
                   + "、".join(f"{names[g['id']]} {g['share'] * 100:.1f}%" for g in site.gates)
                   + "；队友做规划时用的权重（"
                   + "、".join(f"{names[g['id']]} {g['share_planned'] * 100:.0f}%" for g in site.gates)
                   + "）只作对照，沙盘不用",
        building_demand="门内各楼栋的订单量按户数分配，楼内各单元也按户数分配",
        no_order=f"{ids(no_order)} 号楼不接外卖订单（14 号楼图上没有户数，推测是配套用房；24 号楼是幼儿园）",
        unit_access="每栋楼取一个上路点；机器人到上路点后沿路走到单元门正对的位置，再穿过退距到单元门。"
                    "每个单元沿路的偏移和退距都是图上量的实际数值",
        floors_rule="订单楼层在所在单元的实际层数内均匀抽取（每层户数相同）；1 层不乘梯",
        door_s=C.SITE_DOOR_S, lobby_m=C.SITE_LOBBY_M, corridor_m=C.SITE_CORRIDOR_M,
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
                     "0.3 沿用汇报稿，比「减半」更慢；门区范围（门内约 25 m）也是假设。",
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
    ap.add_argument("--no-scan", action="store_true", help="跳过「需求—车数」扫描（demand_scan）")
    ap.add_argument("--scan-demands", default=",".join(str(x) for x in SCAN_DEMANDS),
                    help="「需求—车数」扫描的需求网格（单/h，逗号分隔）")
    ap.add_argument("--out", default=str(OUT_DIR / "results.json"))
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",") if s.strip()]
    scan_demands = sorted({float(x) for x in a.scan_demands.split(",") if x.strip()})
    t0 = time.time()

    scen: dict[str, tuple[str, dict]] = {}
    for lv, info in C.SITE_LEVELS.items():
        scen[f"base_{lv}"] = (f"{info['name']}需求 {info['demand']:.0f} 单/h × 存量车队 "
                              f"{sum(info['fleet'].values())} 台", dict(level=lv))
    d = C.StationParams()
    scen["sens_spare"] = ("中位 · 备用车上线（25 台全运营）", dict(level="mid", spare_active=True))
    scen["sens_cap3"] = ("中位 · 大舱也装外卖（3 单/趟）", dict(level="mid", cap=3))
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
        # 默认需求也逐台扫一遍：只用来看「所需车数」换一组种子变不变（fleet_robustness），不进 sweep
        if d.demand not in [i["demand"] for i in C.SITE_LEVELS.values()]:
            for n in range(1, SWEEP_MAX + 1):
                pd = dict(level="custom", demand=d.demand, spare_active=True,
                          fleet_ne=n, fleet_nw=n, fleet_sw=n, fleet_se=n)
                sweep_tasks += [(f"sweep_default_{n}", dict(pd, seed=s)) for s in seeds]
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
    ci = {k: seed_ci(res[k]) for k in scen_keys}
    n_sims = 0

    if not a.no_sweep:
        sweep, fitted_fleet = {}, {}
        for lv, info in C.SITE_LEVELS.items():
            sweep[lv] = {g: [] for g in C.SITE_GATES}
            fitted_fleet[lv] = {}
            for n in range(1, SWEEP_MAX + 1):
                agg = aggregate(res[f"sweep_{lv}_{n}"], "", by_building=False)
                for g in C.SITE_GATES:
                    sweep[lv][g].append(sweep_point(agg["gates"][g], n))
            for g in C.SITE_GATES:
                n_ok = first_adequate(sweep[lv][g])
                fitted_fleet[lv][g] = dict(operating=n_ok, with_spare=n_ok + 1 if n_ok else None,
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
            ci[f"fitted_{lv}"] = seed_ci(fres[f"fitted_{lv}"])

        def need_from(prefix: str) -> dict:
            """各门刚好够用的运营车数（扫描里备用车上线，所以 n = 运营车数）。扫到 SWEEP_MAX 仍不够则为 None。"""
            aggs = {n: aggregate(res[f"{prefix}_{n}"], "", by_building=False)["gates"]
                    for n in range(1, SWEEP_MAX + 1)}
            need = {}
            for g in C.SITE_GATES:
                n = first_adequate(sweep_point(gs[g], k) for k, gs in aggs.items())
                b = aggs[n][g] if n else None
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

    # ---- 「够用」判据（数值 + 白话）、种子间波动、所需车数稳不稳、需求—车数扫描 ----
    out["criterion"] = dict(
        queue_p90_max_s=OK_QUEUE_P90, queue_at_peak_end_max=OK_QUEUE_END, window=list(C.SITE_PEAK),
        spare_per_gate=1,
        text=f"一个门的车「够用」= 高峰期九成订单交到门站后等车位不超过 {OK_QUEUE_P90 / 60:.0f} 分钟，"
             f"而且 19:30 高峰结束时平均积压不超过 {OK_QUEUE_END:.0f} 单。"
             "所需车数 = 从 1 台往上数第一个够用的台数，每个门另加 1 台备用（不出车，留给故障和充电）。")
    out["seed_ci"] = dict(
        note="每个方案里，每个种子（每一晚）各算一个值，对这些值取均值的 95% 置信区间（t 分布，自由度 = 种子数 − 1）。"
             "时间单位秒；cap_cycle 是单/车·小时。它只反映订单随机性，不含参数假设不准带来的误差。"
             "注意 scenarios 里的均值是全部订单合并后算的，和这里「各种子均值的平均」会差一点。",
        seeds=seeds, scenarios=ci)
    if not a.no_sweep:
        rows = []
        targets = [("default", "默认", d.demand)] + [(lv, i["name"], i["demand"]) for lv, i in C.SITE_LEVELS.items()]
        for key, name, dem in targets:
            lv = next((k for k, i in C.SITE_LEVELS.items() if i["demand"] == dem), None)
            prefix = f"sweep_{lv}" if lv else "sweep_default"
            expect = {g: out["fitted_fleet"][lv][g]["operating"] for g in C.SITE_GATES} if lv else None
            rows.append(dict(key=key, name=name, demand=dem,
                             **fleet_by_seed_subsets(res, prefix, seeds, expect)))
        out["fleet_robustness"] = dict(
            note="同一批逐台扫描的仿真结果，换一组种子合并统计后重新找「第一个够用的车数」："
                 "全部种子、前一半、后一半、去掉任意一个种子（留一法）。total 含每个门 1 台备用。"
                 "默认行驶速度、两舱。",
            seeds=seeds, rows=rows)
    if not a.no_scan and scan_demands:
        scan = run_scan(seeds, scan_demands, a.workers)
        n_sims += scan["simulations"]
        # 与逐台扫描对照：同一条件下 size_fleet 的答案应当和 1..N 逐台试的一样
        checks = []

        def check(what, skey, dem, sweep_need):
            ser = next((x for x in scan["series"] if x["key"] == skey), None)
            if ser and dem in ser["demand"] and sweep_need is not None:
                got = {g: ser["operating_by_gate"][g][ser["demand"].index(dem)] for g in C.SITE_GATES}
                checks.append(dict(what=what, series=skey, demand=dem, scan=got, sweep=sweep_need,
                                   same=got == sweep_need))

        if not a.no_sweep:
            mid_d = C.SITE_LEVELS["mid"]["demand"]
            for lv, info in C.SITE_LEVELS.items():
                check(f"{info['name']}需求 · 默认速度", scan["default_key"], info["demand"],
                      {g: out["fitted_fleet"][lv][g]["operating"] for g in C.SITE_GATES})
            for r in out["fleet_robustness"]["rows"]:
                if r["key"] == "default":
                    check("默认需求 · 默认速度", scan["default_key"], r["demand"], r["all"]["operating"])
            for x in out["whatif"]["speeds"]:
                if x["road_speed"] != DEFAULT_SPEED:
                    check(f"中位需求 · {x['road_speed']} m/s", f"v{x['road_speed']}_cap{d.cap}", mid_d,
                          {g: x["need"][g]["fleet"] for g in C.SITE_GATES})
            if COMBO["cap"] == SCAN_CAP3:      # 逐台扫描里备用车都上线，所以组合方案的运营车数 = 三舱这条线的运营车数
                check("中位需求 · 三舱", f"v{DEFAULT_SPEED}_cap{SCAN_CAP3}", mid_d,
                      {g: out["whatif"]["combo"]["need"][g]["fleet"] for g in C.SITE_GATES})
        scan["checks"] = checks
        out["demand_scan"] = scan

    out["meta"]["elapsed_s"] = round(time.time() - t0, 1)
    path = Path(a.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"\n完成：{progress[0] + n_sims} 次仿真，用时 {out['meta']['elapsed_s']}s → {path}")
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
        for r in out["fleet_robustness"]["rows"]:
            loo = r["leave_one_out"]
            print(f"[{r['name']} {r['demand']:.0f} 单/h] 含备用 {r['all']['total']} 台；"
                  f"前一半 / 后一半种子 {' / '.join(str(h['total']) for h in r['halves']) or '—'}；"
                  + (f"留一法 {loo['total_min']}–{loo['total_max']}" if loo else "留一法 —"))
    if "demand_scan" in out:
        sc = out["demand_scan"]
        print(f"\n需求—车数扫描（含每站 1 台备用；{sc['simulations']} 次仿真，{sc['elapsed_s']}s，"
              f"{'与整体复跑一致' if sc['verified'] else '有的点与整体复跑不一致！'}）")
        print(f"{'需求 单/h':<12}" + "".join(f"{x['key']:>14}" for x in sc["series"]))
        for i, dem in enumerate(sc["demands"]):
            print(f"{dem:<14.0f}" + "".join(f"{x['total'][i] if x['total'][i] is not None else '超上限':>14}"
                                             for x in sc["series"]))
        for x in sc["series"]:
            f = x["fit"]
            if f:
                print(f"  {x['key']}: 车数 ≈ {f['intercept']} + {f['slope']} × 需求；每多 50 单/h 约多 {f['per_50']} 台"
                      + (f"（逐段 {f['step_50'][0]}–{f['step_50'][1]}）" if f["step_50"] else "")
                      + f"，与各点最多差 {f['resid_max']} 台")
        for c in sc["checks"]:
            print(f"  对照逐台扫描 · {c['what']}：{'一致' if c['same'] else '不一致 ' + str(c['scan']) + ' vs ' + str(c['sweep'])}")


if __name__ == "__main__":
    sys.exit(main())
