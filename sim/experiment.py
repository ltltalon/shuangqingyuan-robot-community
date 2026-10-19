"""批量对照实验：同种子配对 + 多种子置信区间。

用法（默认：100 台 / ρ=0.8 / 4 种策略 / 3 个种子 / 热门楼突变场景）：
    py -X utf8 -m sim.experiment
    py -X utf8 -m sim.experiment --policies off,gate --seeds 5 --out data/experiment_results.json

输出 JSON：
    runs    每次运行的 KPI / 学习指标 / 自适应时间
    summary 按策略聚合的均值、95% 置信区间、与 off 基线的配对改善

同一随机种子下所有策略共享完全相同的订单流；仿真到第 3 天 13:00 结束，
第 1 天午高峰（冷启动）不计入 KPI（config.WARMUP_END）。
"""
from __future__ import annotations

import argparse
import json
import os
import statistics as st
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from . import config as C
from .report import adaptation_seconds, learning_series
from .sim import Simulation

HORIZON = 2 * 86400 + 13 * 3600     # 第 3 天 13:00
T95 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571,
       7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262}


def ci95(vals: list[float]) -> float | None:
    n = len(vals)
    if n < 2:
        return None
    crit = T95.get(n, 1.96)
    return crit * st.stdev(vals) / (n ** 0.5)


def run_one(task: tuple) -> dict:
    robots, load, policy, seed, scenario, horizon = task
    p = C.Params(robots=robots, load=load, policy=policy, compare="off",
                 scenario=scenario, seed=seed)
    sim = Simulation(p)
    sim.run_until(horizon)
    k = sim.kpi(exclude_warmup=True)
    series = learning_series(sim)
    adapt = None
    if scenario == "shift":
        shift_t = (C.SHIFT_DAY - 1) * 86400 + C.LUNCH_WINDOW[0] * 3600
        adapt = adaptation_seconds(series, shift_t)
    ins = sim.insight()
    return dict(robots=robots, load=load, policy=policy, seed=seed, scenario=scenario,
                kpi=k, learning=dict(match=ins["match"], tau=ins["tau"],
                                     gate_mae=ins["gate_mae"]),
                adaptation_min=adapt)


def summarize(runs: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for r in runs:
        groups.setdefault((r["robots"], r["load"], r["policy"]), []).append(r)
    by_key = {}
    for (robots, load, policy), rs in groups.items():
        metrics = ["to_gate_p50", "to_gate_p90", "wait_p50", "wait_avg", "resp_p50",
                   "util", "deadhead_m", "reposition_m"]
        mean = {}
        ci = {}
        for m in metrics:
            vals = [r["kpi"][m] for r in rs if r["kpi"][m] is not None]
            mean[m] = round(st.mean(vals), 2) if vals else None
            ci[m] = round(ci95(vals), 2) if len(vals) >= 2 else None
        by_key[(robots, load, policy)] = dict(
            robots=robots, load=load, policy=policy, n_seeds=len(rs),
            mean=mean, ci95=ci,
            learning=dict(
                match=round(st.mean([r["learning"]["match"] for r in rs]), 2),
                tau=round(st.mean([r["learning"]["tau"] for r in rs]), 2),
                gate_mae=round(st.mean([r["learning"]["gate_mae"] for r in rs]), 3),
            ),
            adaptation_min=round(st.mean([r["adaptation_min"] for r in rs
                                          if r["adaptation_min"] is not None]), 1)
            if any(r["adaptation_min"] is not None for r in rs) else None,
        )

    out = []
    for key, summ in by_key.items():
        robots, load, policy = key
        base = by_key.get((robots, load, "off"))
        if base and policy != "off":
            pairs = {}
            for m in ("to_gate_p50", "to_gate_p90", "wait_p50", "util", "deadhead_m"):
                deltas = []
                for r in runs:
                    if (r["robots"], r["load"], r["policy"]) != key:
                        continue
                    b = next((x for x in runs
                              if (x["robots"], x["load"], x["policy"]) == (robots, load, "off")
                              and x["seed"] == r["seed"]), None)
                    if b is None:
                        continue
                    a_val, b_val = r["kpi"].get(m), b["kpi"].get(m)
                    if a_val is None or not b_val:
                        continue
                    deltas.append((b_val - a_val) / b_val * 100)
                if deltas:
                    pairs[m] = dict(mean_pct=round(st.mean(deltas), 1),
                                    ci95_pct=round(ci95(deltas), 1) if len(deltas) >= 2 else None,
                                    n=len(deltas))
            summ["paired_vs_off"] = pairs
        out.append(summ)
    out.sort(key=lambda x: (x["robots"], x["load"], x["policy"]))
    return out


def main():
    ap = argparse.ArgumentParser(description="批量对照实验")
    ap.add_argument("--robots", type=int, default=100)
    ap.add_argument("--loads", default="0.8", help="逗号分隔，如 0.6,0.8,0.95")
    ap.add_argument("--policies", default="off,nearest,zone,gate")
    ap.add_argument("--seeds", default="1,2,3", help="逗号分隔种子")
    ap.add_argument("--scenario", default="shift", choices=list(C.SCENARIOS))
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--out", default=os.path.join("data", "experiment_results.json"))
    args = ap.parse_args()

    loads = [float(x) for x in args.loads.split(",") if x]
    policies = [x for x in args.policies.split(",") if x in C.POLICIES]
    seeds = [int(x) for x in args.seeds.split(",") if x]

    tasks = [(args.robots, load, pol, seed, args.scenario, HORIZON)
             for load in loads for pol in policies for seed in seeds]
    total = len(tasks)
    print(f"实验任务 {total} 个：N={args.robots} ρ={loads} 策略={policies} 种子={seeds} 场景={args.scenario}",
          flush=True)

    workers = args.workers or min(os.cpu_count() or 4, total)
    runs = []
    t0 = time.time()
    if workers <= 1:
        for i, task in enumerate(tasks, 1):
            runs.append(run_one(task))
            print(f"PROGRESS {i}/{total}", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(run_one, t): t for t in tasks}
            done = 0
            for f in as_completed(futs):
                runs.append(f.result())
                done += 1
                print(f"PROGRESS {done}/{total}", flush=True)

    result = dict(
        generated_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        config=dict(robots=args.robots, loads=loads, policies=policies, seeds=seeds,
                    scenario=args.scenario, horizon_hours=round((HORIZON - C.T0) / 3600, 1)),
        elapsed_s=round(time.time() - t0, 1),
        runs=sorted(runs, key=lambda r: (r["policy"], r["seed"])),
        summary=summarize(runs),
    )
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    print(f"DONE {os.path.abspath(args.out)}", flush=True)
    print(f"耗时 {result['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
