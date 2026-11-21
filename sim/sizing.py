"""车队测算：给定需求和条件，算出四个门站各要几台车。

用法：
    .venv/bin/python -X utf8 -m sim.sizing --demand 150
    .venv/bin/python -X utf8 -m sim.sizing --demand 100 --set cap=3 --set road_speed=0.8 --json

「够用」只有这一处定义（批量模拟 sim.lastmile 也用它）：
    每个门、多种子合并后，订单到站后排队等车位 P90 ≤ 120 秒，且 19:30 时积压平均 ≤ 2 单。
所需运营车数 = 从 1 台往上数，第一个「够用」的车数；每站另加 1 台备用（备用车上线时不另加）。

四个门不共用车，订单流也不随车队变，所以一次仿真给四个门各设一个车数，就同时试了四个门。
size_fleet() 先用「每门 1 台」跑一轮量出单车最大运力，从需求 ÷ 运力附近开始，各门独立向上 / 向下试，
直到答案下方连续几档都确认不够（见 _wanted），结果与从 1 台逐一扫描一致（tests/ws_smoke.py 有对照）。

这里也放批量模拟共用的单次仿真与汇总函数（run_one / aggregate）。
保留 __main__ 保护以支持 macOS spawn 和 Windows 的 ProcessPool。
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
from dataclasses import fields, replace

from . import config as C
from . import world
from .station import StationSim, summarize
from .stats import pct

PEAK_H = (C.SITE_PEAK[1] - C.SITE_PEAK[0]) / 3600.0
# 「够用」判据：订单到站后排队等车位 P90 ≤ 2 分钟，且 19:30 时积压平均 ≤ 2 单
OK_QUEUE_P90 = 120.0
OK_QUEUE_END = 2.0

SIZE_SEEDS = tuple(range(1, 11))   # 与批量模拟相同的 10 个种子：同样的条件得到同样的车数
SIZE_MAX = 60                      # 每个门最多试到多少台运营车；还不够就报 hit_limit
SIZE_MAX_SEEDS = 20
_GUARD = 2                         # 答案下方至少确认 2 档不够（曲线也要画到 n−2）
_SPAN = 2                          # 答案上方多算 2 档，给曲线用
_STEP = 3                          # 还没找到够用的车数时，一轮往上试 3 档（n、n+1、n+2 反正都要算）
_CLEAR = 2.0                       # 「明显不够」= 任一指标超过判据的 2 倍，到这里才停止向下确认


def is_adequate(queue_p90: float | None, queue_at_peak_end: float) -> bool:
    """一个门的车够不够用。全仓库只在这里判断。"""
    return bool(queue_p90 is not None and queue_p90 <= OK_QUEUE_P90 and queue_at_peak_end <= OK_QUEUE_END)


def first_adequate(points) -> int | None:
    """从小到大数，第一个够用的运营车数；都不够返回 None。points 是 sweep_point() 的列表。"""
    return next((x["operating"] for x in sorted(points, key=lambda x: x["operating"]) if x["adequate"]), None)


def sweep_point(block: dict, n: int) -> dict:
    """某个门在「运营 n 台」下的一行结果（block 是 aggregate()["gates"][门]）。"""
    return dict(operating=n, queue_p90=block["queue_p90"], queue_mean=block["queue_mean"],
                total_mean=block["total_mean"], total_p90=block["total_p90"],
                queue_at_peak_end=block["queue_at_peak_end"], util=block["util"],
                throughput=block["throughput"], adequate=block["adequate"])


# ---------- 单次仿真与多种子汇总（批量模拟共用） ----------
def run_one(task: tuple) -> dict:
    """跑一晚。task = (key, 参数字典)。参数字典里的 fleet_exact = {门: 台数} 直接指定各门车数，
    不受 StationParams.from_dict 的车数上限（config.SITE_FLEET_MAX）限制（车队测算用）。"""
    key, pdict = task
    p = C.StationParams.from_dict(pdict)
    exact = pdict.get("fleet_exact")
    if exact:
        p = replace(p, level="custom", **{f"fleet_{g.lower()}": int(n) for g, n in exact.items()})
    sim = StationSim(p).run()
    rows, trips = sim.order_rows(), sim.trip_rows()
    thru = {g: 0 for g in sim.gate_ids}
    for o in sim.orders_log:
        if C.SITE_PEAK[0] <= o.done < C.SITE_PEAK[1]:
            thru[o.gate] += 1
    arrived = {g: 0 for g in sim.gate_ids}
    for o in sim.pending:
        if C.SITE_PEAK[0] <= o.t < C.SITE_PEAK[1]:
            arrived[o.gate] += 1
    return dict(key=key, seed=p.seed, rows=rows, trips=trips, gates=sim.gate_summary(),
                thru=thru, arrived=arrived, undelivered=sim.undelivered(), end_t=sim.t, params=p.to_dict())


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
        # 高峰到站的单量（含到 23:00 仍未送达的；严重过载时它比已送达的 rows 多）
        orders_per_h=round(sum(run["arrived"][g] for run in runs for g in gids) / len(runs) / PEAK_H, 1),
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
        s["adequate"] = is_adequate(s["queue_p90"], s["queue_at_peak_end"])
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


def default_workers() -> int:
    return max(1, min(8, (os.cpu_count() or 2) - 1))


# ---------- 车队测算 ----------
def _clearly_short(pt: dict) -> bool:
    """明显不够：没有一单送到，或任一指标超过判据的 _CLEAR 倍。"""
    return (pt["queue_p90"] is None or pt["queue_p90"] > _CLEAR * OK_QUEUE_P90
            or pt["queue_at_peak_end"] > _CLEAR * OK_QUEUE_END)


def _wanted(tried: dict[int, dict], n_max: int) -> list[int]:
    """一个门下一轮还要试哪些运营车数；空列表 = 这个门定了。tried = {车数: sweep_point}，车数连续。

    够用与否在判据附近偶尔不单调（少一台反而刚好过线），所以不能只看 n−1：
    从当前最小的够用车数往下，一直试到至少 _GUARD 档、并且碰到「明显不够」的一档（或到 1 台）才停；
    途中若又出现够用的，答案改成它，继续往下。
    """
    lo, hi = min(tried), max(tried)
    a = first_adequate(tried.values())
    if a is None:                                     # 试过的都不够：往上
        return list(range(hi + 1, min(n_max, hi + _STEP) + 1))
    want: list[int] = []
    settled = lo == 1 or any(a - m >= _GUARD and _clearly_short(tried[m]) for m in range(lo, a))
    if not settled:
        k = max(1, _GUARD - (a - lo))
        want += range(lo - 1, max(0, lo - 1 - k), -1)
    want += [n for n in range(a + 1, min(n_max, a + _SPAN) + 1) if n not in tried]
    return want


def _view(b: dict) -> dict:
    """aggregate() 的一个块 → 页面用的字段（秒）。"""
    return dict(
        n_orders=b["n"], n_trips=b["trips"], per_trip=b["per_trip"], capacity_per_robot_h=b["cap_cycle"],
        turnaround=dict(mean=b["turn_mean"], p50=b["turn_p50"], p90=b["turn_p90"],
                        load_wait=b["cyc_load"], drive_out=b["cyc_drive"], indoor=b["cyc_indoor"],
                        handover=b["cyc_handover"], drive_back=b["cyc_return"]),
        delivery=dict(mean=b["total_mean"], p50=b["total_p50"], p90=b["total_p90"],
                      queue=b["seg_queue"], cabin=b["seg_cabin"], drive=b["seg_drive"],
                      pre_indoor=b["seg_pre_indoor"], indoor_up=b["seg_indoor_up"]),
        queue_mean=b["queue_mean"], queue_p90=b["queue_p90"], queue_at_peak_end=b["queue_at_peak_end"],
        util=b["util"])


def size_fleet(params: dict | None = None, seeds=SIZE_SEEDS, workers: int | None = None,
               max_operating: int = SIZE_MAX, time_limit_s: float | None = None) -> dict:
    """算出四个门各要几台车。返回可直接转 JSON 的字典（字段说明见 docs/GUIDE.md A8 与 AGENTS.md）。

    params 用 StationParams 的字段名，夹取规则同 StationParams.from_dict；其中的 fleet_* 和 seed 不参与测算。
    workers > 1 时用进程池，调用方的主脚本要有 __main__ 保护；workers=1 串行。
    time_limit_s：超过就在两轮之间停下并抛 TimeoutError。
    """
    t0 = time.perf_counter()
    base = C.StationParams.from_dict(params or {})
    seeds = [int(s) for s in seeds]
    if not seeds:
        raise ValueError("seeds 不能为空")
    n_max = max(1, int(max_operating))
    workers = default_workers() if workers is None else max(1, int(workers))
    pd = {k: v for k, v in base.to_dict().items() if k != "seed" and not k.startswith("fleet_")}
    pd["level"] = "custom"                          # 需求已经定了，仿真里不要再被档位覆盖
    site = world.load_site(speeds=C.SITE_SPEEDS)    # 门的编号 / 名称 / 份额以地图为准
    gids = [g["id"] for g in site.gates]
    spare = 0 if base.spare_active else 1
    stat = dict(sims=0, rounds=0)
    pool = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None

    def run(vectors: list[dict], spare_active: bool = True) -> list[tuple[dict, list[dict]]]:
        """每个 vector = {门: 车数}，各跑全部种子 → [(汇总, 各种子原始结果)]。"""
        if time_limit_s is not None and time.perf_counter() - t0 > time_limit_s:
            raise TimeoutError(f"车队测算超过 {time_limit_s:g} 秒，已放弃")
        tasks = [(i, dict(pd, spare_active=spare_active, seed=s, fleet_exact=v))
                 for i, v in enumerate(vectors) for s in seeds]
        res: dict[int, list[dict]] = {}
        done = (f.result() for f in as_completed([pool.submit(run_one, t) for t in tasks])) if pool \
            else map(run_one, tasks)
        for r in done:
            res.setdefault(r["key"], []).append(r)
        stat["sims"] += len(tasks)
        stat["rounds"] += 1
        return [(aggregate(res[i], "", by_building=False), res[i]) for i in range(len(vectors))]

    try:
        # 1) 每门 1 台：车一刻不停时的单车最大运力 → 搜索起点
        agg, raw = run([{g: 1 for g in gids}])[0]
        arrived = {g: sum(r["arrived"][g] for r in raw) / len(raw) / PEAK_H for g in gids}
        tried: dict[str, dict[int, dict]] = {g: {} for g in gids}
        probe = {g: sweep_point(agg["gates"][g], 1) for g in gids}
        want: dict[str, list[int]] = {}
        for g in gids:
            if arrived[g] <= 0:                     # 高峰一单都没有（需求极低 + 种子极少）：按最少 1 台
                want[g] = []
                continue
            if probe[g]["adequate"]:                # 1 台就够：只补曲线上方两档
                tried[g][1] = probe[g]
                want[g] = _wanted(tried[g], n_max)
                continue
            cap1 = max(probe[g]["throughput"], 0.1)
            low = math.ceil(arrived[g] / cap1 - 1e-9)             # 运力下限
            guess = min(n_max, low + round(math.sqrt(low)))       # 随机到达要留余量，经验上约多 √n 台
            lo = max(1, guess - _GUARD)
            if lo <= 2:
                tried[g][1] = probe[g]
            want[g] = [n for n in range(lo, min(n_max, guess + _SPAN) + 1) if n not in tried[g]]
        # 2) 各门独立向上 / 向下，直到都定了
        while any(want.values()):
            k = max(len(w) for w in want.values())
            filler = {g: (want[g] or sorted(tried[g]) or [1])[-1] for g in gids}
            vectors = [{g: (want[g][i] if i < len(want[g]) else filler[g]) for g in gids} for i in range(k)]
            for v, (agg, _) in zip(vectors, run(vectors)):
                for g in gids:
                    if v[g] in want[g]:
                        tried[g][v[g]] = sweep_point(agg["gates"][g], v[g])
            want = {g: (_wanted(tried[g], n_max) if tried[g] else []) for g in gids}
        need = {g: (first_adequate(tried[g].values()) if tried[g] else 1) for g in gids}
        # 3) 按测算结果（备用车照页面的设置）整体再跑一遍，取各门与全社区的分段耗时
        final_fleet = {g: (need[g] or n_max) + spare for g in gids}
        final, _ = run([final_fleet], spare_active=base.spare_active)[0]
    finally:
        if pool:
            pool.shutdown(wait=True, cancel_futures=True)

    gates_out, verified = [], True
    for g in site.gates:
        gid = g["id"]
        b, n = final["gates"][gid], need[gid]
        hit = n is None
        if n is not None and tried[gid]:
            pt = tried[gid][n]                      # 搜索时（备用车上线、恰好 n 台）与整体复跑应当一致
            verified &= (b["operating"], b["queue_p90"], b["queue_at_peak_end"], b["total_mean"]) == \
                (n, pt["queue_p90"], pt["queue_at_peak_end"], pt["total_mean"])
        nominal = base.demand * g["share"]
        cap = b["cap_cycle"]
        gates_out.append(dict(
            id=gid, name=g["name"], no=g.get("no"), share=g["share"],
            orders_per_h=round(nominal, 1), orders_per_h_sim=round(arrived[gid], 1),
            operating=n, spare=spare, total=None if hit else n + spare,
            hit_limit=hit, no_orders=not tried[gid],
            adequate=bool(b.get("adequate")) or not tried[gid],
            # 运力下限：仿真里这个门实际到站的单量 ÷ 单车运力（按一趟周转算），向上取整
            lower_bound=math.ceil(arrived[gid] / cap - 1e-9) if cap else None,
            **_view(b),
            curve=[dict(operating=x["operating"], queue_p90=x["queue_p90"],
                        queue_at_peak_end=x["queue_at_peak_end"], total_mean=x["total_mean"],
                        total_p90=x["total_p90"], adequate=x["adequate"])
                   for _, x in sorted(tried[gid].items())]))
    hit_any = any(x["hit_limit"] for x in gates_out)
    n_op = None if hit_any else sum(x["operating"] for x in gates_out)
    overall = dict(
        orders_per_h=base.demand, operating=n_op, spare=spare * len(gates_out),
        total=None if hit_any else n_op + spare * len(gates_out), hit_limit=hit_any,
        undelivered=final["undelivered"], **_view(final["overall"]))
    live = dict(pd, **{f"fleet_{g.lower()}": n for g, n in final_fleet.items()})
    return dict(
        ok=True,
        params=dict(pd, level=base.level),
        seeds=seeds,
        elapsed_s=round(time.perf_counter() - t0, 2),
        simulations=stat["sims"], rounds=stat["rounds"], workers=workers,
        criterion=dict(
            queue_p90_max_s=OK_QUEUE_P90, queue_at_peak_end_max=OK_QUEUE_END,
            window=[C.SITE_PEAK[0], C.SITE_PEAK[1]],
            text=f"够用 = 高峰期（18:00–19:30）九成订单到站后等车位不超过 {OK_QUEUE_P90 / 60:.0f} 分钟，"
                 f"且 19:30 高峰结束时平均积压不超过 {OK_QUEUE_END:.0f} 单；"
                 f"{len(seeds)} 个随机种子的订单合并统计。所需车数 = 从 1 台往上数第一个够用的车数。"),
        spare_policy=dict(
            spare_active=base.spare_active, per_gate=spare,
            text="备用车也上线：下面的车数全部出车，没有另留备用。" if base.spare_active else
                 "每个门站在运营车之外另加 1 台备用车（不出车，留给故障 / 充电）。"),
        max_operating=n_max,
        gates=gates_out, overall=overall,
        verified=bool(verified),
        live_params=live,
    )


# ---------- 请求校验（/site/size 与命令行共用） ----------
_FIELDS = {f.name for f in fields(C.StationParams)}
_TRUE, _FALSE = ("1", "true", "on", "yes"), ("0", "false", "off", "no")


def parse_request(body) -> tuple[dict, list[int]]:
    """检查请求体 → (参数字典, 种子列表)。字段名同 StationParams，另可带 seeds（个数或列表）。

    只检查「看不懂」的输入（不认识的字段、不是数字、不是有限值）并抛 ValueError；
    数值超出范围不算错，由 StationParams.from_dict 夹到允许范围，结果里的 params 会回显夹取后的值。
    """
    if body is None:
        body = {}
    if not isinstance(body, dict):
        raise ValueError("请求体应为 JSON 对象")
    unknown = sorted(k for k in body if k not in _FIELDS and k != "seeds")
    if unknown:
        raise ValueError("不认识的参数：" + "、".join(map(str, unknown)))
    base, out = C.StationParams(), {}
    for k, v in body.items():
        if k == "seeds" or v is None:
            continue
        d = getattr(base, k)
        if isinstance(d, bool):
            s = str(v).lower()
            if not isinstance(v, (bool, int, str)) or s not in _TRUE + _FALSE:
                raise ValueError(f"{k} 应为 true / false")
            out[k] = s in _TRUE
        elif isinstance(d, str):
            if not isinstance(v, str) or (v not in C.SITE_LEVELS and v != "custom"):
                raise ValueError(f"{k} 应为 {' / '.join(C.SITE_LEVELS)} / custom")
            out[k] = v
        else:
            try:
                x = float(v) if not isinstance(v, bool) else math.nan
            except (TypeError, ValueError):
                x = math.nan
            if not math.isfinite(x) or (isinstance(d, int) and x != int(x)):
                raise ValueError(f"{k} 应为{'整数' if isinstance(d, int) else '数字'}")
            out[k] = int(x) if isinstance(d, int) else x
    sd = body.get("seeds")
    if sd is None:
        seeds = list(SIZE_SEEDS)
    elif isinstance(sd, int) and not isinstance(sd, bool) and 1 <= sd <= SIZE_MAX_SEEDS:
        seeds = list(range(1, sd + 1))
    elif (isinstance(sd, list) and 1 <= len(sd) <= SIZE_MAX_SEEDS
          and all(isinstance(s, int) and not isinstance(s, bool) and 0 <= s < 2 ** 31 for s in sd)
          and len(set(sd)) == len(sd)):
        seeds = list(sd)
    else:
        raise ValueError(f"seeds 应为 1–{SIZE_MAX_SEEDS} 的个数，或不超过 {SIZE_MAX_SEEDS} 个互不相同的非负整数")
    return out, seeds


def main():
    ap = argparse.ArgumentParser(description="双清苑车队测算：给定需求，算出四个门各要几台车")
    ap.add_argument("--demand", type=float, help="全社区晚高峰需求（单/h），默认 100")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="其它 StationParams 字段，可重复，例如 --set cap=3 --set road_speed=0.8")
    ap.add_argument("--seeds", help="种子个数或逗号分隔的列表，默认 10 个（1–10）")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--time-limit", type=float, default=None, help="超过多少秒就放弃")
    ap.add_argument("--json", action="store_true", help="输出完整 JSON")
    ap.add_argument("--stdin", action="store_true", help="从标准输入读 JSON 请求体（服务端用），隐含 --json")
    a = ap.parse_args()
    try:
        if a.stdin:
            body = json.loads(sys.stdin.read() or "{}")
        else:
            body = dict(kv.split("=", 1) for kv in a.set)
            if a.demand is not None:
                body["demand"] = a.demand
            if a.seeds:
                sd = [int(s) for s in a.seeds.split(",") if s.strip()]
                body["seeds"] = sd[0] if len(sd) == 1 and "," not in a.seeds else sd
        params, seeds = parse_request(body)
        res = size_fleet(params, seeds=seeds, workers=a.workers, time_limit_s=a.time_limit)
    except (ValueError, TimeoutError) as e:
        if a.stdin or a.json:
            print(json.dumps(dict(ok=False, error=str(e), timeout=isinstance(e, TimeoutError)), ensure_ascii=False))
        else:
            print("错误：", e, file=sys.stderr)
        return 3 if isinstance(e, TimeoutError) else 2
    if a.stdin or a.json:
        print(json.dumps(res, ensure_ascii=False))
        return 0
    p, o = res["params"], res["overall"]
    m = lambda v: "—" if v is None else f"{v / 60:.1f}"
    print(f"需求 {p['demand']:.0f} 单/h · 每趟最多 {p['cap']} 单 · 主路 {p['road_speed']} / 宅前路 {p['path_speed']} m/s"
          f" · {len(res['seeds'])} 个种子 · {res['simulations']} 次仿真 · {res['elapsed_s']} 秒")
    print(res["criterion"]["text"])
    print(res["spare_policy"]["text"])
    print(f"{'门':<6}{'单/h':>7}{'运力下限':>6}{'运营':>5}{'备用':>5}{'合计':>5}{'单车运力':>7}{'周转':>7}{'送达均值':>7}{'P90':>7}{'排队P90(秒)':>10}")
    for g in res["gates"]:
        n = "超上限" if g["hit_limit"] else g["operating"]
        print(f"{g['name']:<6}{g['orders_per_h']:>8}{g['lower_bound'] or '—':>9}{n:>7}{g['spare']:>7}"
              f"{g['total'] or '—':>7}{g['capacity_per_robot_h'] or '—':>10}{m(g['turnaround']['mean']):>9}"
              f"{m(g['delivery']['mean']):>10}{m(g['delivery']['p90']):>8}{g['queue_p90'] if g['queue_p90'] is not None else '—':>11}")
    print(f"全社区：运营 {o['operating'] if not o['hit_limit'] else '超上限'} 台，备用 {o['spare']} 台，"
          f"合计 {o['total'] or '—'} 台；周转 {m(o['turnaround']['mean'])} 分钟，"
          f"送达均值 {m(o['delivery']['mean'])} / P90 {m(o['delivery']['p90'])} 分钟")
    return 0


if __name__ == "__main__":
    sys.exit(main())
