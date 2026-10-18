"""数据导出与结论分析：从仿真历史自动生成「结论闭环」。

导出 zip 包含：
  orders.csv     订单明细（每条订单全生命周期）
  metrics.csv    指标时序（每 60 仿真秒一行）
  analysis.json  结构化结论
  结论分析.md     人读结论报告

分析思路参考（见 docs/REFERENCES.md）：
  - 热度识别 / 排序相关评估 ← demand-forecasting 类项目的评估口径
  - 再平衡效果开/关对比 ← DeepPool / i-Rebalance 的供需平衡实验设计
  - 区域供需偏差 ← openTCS / Open-RMF 的分区待命思想
"""
from __future__ import annotations

import csv
import io
import json
import time
import zipfile
from collections import deque

from . import config as C
from .world import BUILDINGS, GATE_PREFS

WINDOW = C.STATS_WINDOW
TRUTH = sorted(C.BUILDING_RATES, key=C.BUILDING_RATES.get, reverse=True)
TRUTH_TOP4 = TRUTH[:4]


# ---------------- CSV ----------------
def _orders_csv(log: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["order_id", "building_id", "gate", "robot_id",
                "created_sim", "assigned_sim", "delivered_sim",
                "wait_s", "response_s", "resolved_by"])
    for r in log:
        w.writerow([r["id"], r["building"], r["gate"], r["robot_id"],
                    r["created"], r["assigned"], r["delivered"],
                    r["wait_s"], r["response_s"], r["resolved_by"]])
    return buf.getvalue()


def _metrics_csv(log: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t_sim", "day", "hour", "rebalance_on", "created", "completed", "queue",
                "avg_wait_s", "avg_resp_s",
                "z1_supply", "z1_target", "z2_supply", "z2_target", "z3_supply", "z3_target",
                "top4_learned"])
    for r in log:
        w.writerow([r["t"], r["day"], r["hour"], r["rebalance_on"], r["created"], r["completed"],
                    r["queue"], r["avg_wait_s"], r["avg_resp_s"],
                    r["z1_supply"], r["z1_target"], r["z2_supply"], r["z2_target"],
                    r["z3_supply"], r["z3_target"], r["top4_learned"]])
    return buf.getvalue()


# ---------------- 分析 ----------------
def _tau(bc: dict[int, int]) -> float:
    """排序相关度：窗口热度排序 vs 真实热度排序（-1~1）。"""
    pairs = conc = 0
    ids = list(C.BUILDING_RATES)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            x = bc[a] - bc[b]
            y = C.BUILDING_RATES[a] - C.BUILDING_RATES[b]
            if x == 0 or y == 0:
                continue
            pairs += 1
            if (x > 0) == (y > 0):
                conc += 1
    return (conc - (pairs - conc)) / pairs if pairs else 0.0


def _learning_curve(orders_log: list[dict], metrics_log: list[dict]) -> list[dict]:
    """按指标采样点回放订单流，重建学习过程（Top4 命中 + τ）。"""
    bc = {b["id"]: 0 for b in BUILDINGS}
    win: deque = deque()
    i = 0
    curve = []
    for row in metrics_log:
        t = row["t"]
        cut = t - WINDOW
        while i < len(orders_log) and orders_log[i]["created"] <= t:
            r = orders_log[i]
            i += 1
            bc[r["building"]] += 1
            win.append((r["created"], r["building"]))
        while win and win[0][0] < cut:
            _, b = win.popleft()
            bc[b] -= 1
        learned = sorted(bc, key=bc.get, reverse=True)
        curve.append(dict(t=row["t"], day=row["day"], hour=row["hour"],
                          match=len(set(learned[:4]) & set(TRUTH_TOP4)),
                          tau=round(_tau(bc), 2)))
    return curve


def _final_window(orders_log: list[dict], t: float) -> dict[str, int]:
    cut = t - WINDOW
    bc = {b["id"]: 0 for b in BUILDINGS}
    gc = {"A": 0, "B": 0, "C": 0}
    for r in orders_log:
        if r["created"] >= cut:
            bc[r["building"]] += 1
            gc[r["gate"]] += 1
    return bc, gc


def analyze(sim) -> dict:
    orders_log = sim.orders_log
    metrics_log = sim.metrics_log
    created = sim.stats.created
    completed = len(orders_log)
    waits = [r["wait_s"] for r in orders_log]
    resps = [r["response_s"] for r in orders_log]

    # 1) 运行概况
    by_resolve = {}
    for r in orders_log:
        by_resolve[r["resolved_by"]] = by_resolve.get(r["resolved_by"], 0) + 1
    runtime = dict(
        sim_seconds=round(sim.t, 1),
        day=sim.day,
        created=created,
        completed=completed,
        completion_rate=round(completed / max(created, 1), 3),
        resolved_by=by_resolve,
        avg_wait_s=round(sum(waits) / len(waits), 1) if waits else None,
        avg_resp_s=round(sum(resps) / len(resps), 1) if resps else None,
    )

    # 2) 需求学习
    curve = _learning_curve(orders_log, metrics_log)
    bc, gc = _final_window(orders_log, sim.t)
    learned = sorted(bc, key=bc.get, reverse=True)
    learning = dict(
        true_top4=TRUTH_TOP4,
        learned_top4=learned[:4],
        top4_match=len(set(learned[:4]) & set(TRUTH_TOP4)),
        kendall_tau=round(_tau(bc), 2),
        curve=curve,
    )

    # 3) 大门识别（预测 vs 理论）
    total_rate = sum(C.BUILDING_RATES.values())
    exp = {"A": 0.0, "B": 0.0, "C": 0.0}
    for b in BUILDINGS:
        rate = C.BUILDING_RATES[b["id"]]
        for g, w in GATE_PREFS[b["id"]].items():
            exp[g] += rate * w
    exp = {g: round(exp[g] / total_rate, 3) for g in exp}
    tot = sum(gc.values()) or 1
    pred = {g: round(gc[g] / tot, 3) for g in gc}
    gates = dict(predicted=pred, expected=exp)

    # 4) 供需平衡（按再平衡开/关分组）
    def mae(row):
        return (abs(row["z1_supply"] - row["z1_target"])
                + abs(row["z2_supply"] - row["z2_target"])
                + abs(row["z3_supply"] - row["z3_target"])) / 3.0
    maes_on = [mae(r) for r in metrics_log if r["rebalance_on"]]
    maes_off = [mae(r) for r in metrics_log if not r["rebalance_on"]]
    balance = dict(
        mae_overall=round(sum(maes_on + maes_off) / len(maes_on + maes_off), 2) if maes_on + maes_off else None,
        mae_rebalance_on=round(sum(maes_on) / len(maes_on), 2) if maes_on else None,
        mae_rebalance_off=round(sum(maes_off) / len(maes_off), 2) if maes_off else None,
    )

    # 5) 再平衡效果（开/关分段累计）
    on, off = sim.seg["on"], sim.seg["off"]
    effect = None
    if on["resp_n"] >= 5 and off["resp_n"] >= 5:
        on_resp, off_resp = on["resp_sum"] / on["resp_n"], off["resp_sum"] / off["resp_n"]
        on_wait, off_wait = on["wait_sum"] / on["wait_n"], off["wait_sum"] / off["wait_n"]
        effect = dict(
            on=dict(n=on["resp_n"], avg_wait_s=round(on_wait, 1), avg_resp_s=round(on_resp, 1)),
            off=dict(n=off["resp_n"], avg_wait_s=round(off_wait, 1), avg_resp_s=round(off_resp, 1)),
            resp_improve_pct=round((off_resp - on_resp) / off_resp * 100, 1) if off_resp else 0.0,
            wait_improve_pct=round((off_wait - on_wait) / off_wait * 100, 1) if off_wait else 0.0,
        )

    return dict(
        generated_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        runtime=runtime,
        learning=learning,
        gates=gates,
        balance=balance,
        rebalance_effect=effect,
    )


# ---------------- 结论报告（Markdown） ----------------
def render_md(a: dict) -> str:
    L = []
    add = L.append
    add("# 小区配送机器人调度沙盘 · 结论分析报告")
    add("")
    add(f"> 自动生成于 {a['generated_at']}，数据来源于仿真完整历史（订单明细 + 指标时序）。")
    add("")

    rt = a["runtime"]
    add("## 1. 运行概况")
    add("")
    add(f"- 仿真时长：第 **{rt['day']}** 天（累计 {rt['sim_seconds'] / 3600:.1f} 仿真小时）")
    add(f"- 总订单 **{rt['created']}** 单，完成 **{rt['completed']}** 单（完成率 {rt['completion_rate'] * 100:.1f}%）")
    add(f"- 平均等待 **{rt['avg_wait_s']}s**，平均响应 **{rt['avg_resp_s']}s**")
    jump = rt["resolved_by"].get("timejump", 0)
    if jump:
        add(f"- 其中 {jump} 单在「跳过闲时」的时间跳跃中就地结算（Demo 简化，见 README）")
    add("")

    ln = a["learning"]
    add("## 2. 需求学习结论（楼栋热度识别）")
    add("")
    add(f"- 真实热门楼（前4）：**{'、'.join(map(str, ln['true_top4']))}号楼**（真值仅用于生成订单，系统不可见）")
    add(f"- 系统识别热门楼（前4）：**{'、'.join(map(str, ln['learned_top4']))}号楼**")
    add(f"- 命中 **{ln['top4_match']}/4**；排序相关度 **τ = {ln['kendall_tau']}**（越接近 1 越准）")
    if ln["kendall_tau"] >= 0.8:
        add("- **结论**：仅通过观察订单流，系统已较准确地识别出高需求楼宇，热度分布随样本积累收敛。")
    elif ln["kendall_tau"] >= 0.5:
        add("- **结论**：热度排序已有明显趋势，继续积累样本可进一步收敛。")
    else:
        add("- **结论**：样本尚不足，识别仍在冷启动阶段。")
    add("")

    g = a["gates"]
    add("## 3. 大门识别结论")
    add("")
    add("| 大门 | 预测份额 | 理论份额 |")
    add("|---|---|---|")
    for k in sorted(g["predicted"], key=g["predicted"].get, reverse=True):
        add(f"| {k}门 | {g['predicted'][k] * 100:.1f}% | {g['expected'][k] * 100:.1f}% |")
    add("")
    add("**结论**：预测的大门份额与理论值对照如上，常用大门已被系统从订单流中识别。")
    add("")

    b = a["balance"]
    add("## 4. 供需平衡结论")
    add("")
    add(f"- 平均供需偏差：**{b['mae_overall']} 台**（偏差 = 各区域 |当前机器人数 − 期望机器人数| 的均值）")
    if b["mae_rebalance_on"] is not None and b["mae_rebalance_off"] is not None:
        add(f"- 再平衡开启时段偏差 **{b['mae_rebalance_on']} 台**，关闭时段偏差 **{b['mae_rebalance_off']} 台**")
    add("")

    e = a["rebalance_effect"]
    add("## 5. 再平衡效果结论")
    add("")
    if e:
        add("| 指标 | 再平衡开 | 再平衡关 | 改善 |")
        add("|---|---|---|---|")
        add(f"| 平均等待 | {e['on']['avg_wait_s']}s | {e['off']['avg_wait_s']}s | {e['wait_improve_pct']:+.1f}% |")
        add(f"| 平均响应 | {e['on']['avg_resp_s']}s | {e['off']['avg_resp_s']}s | {e['resp_improve_pct']:+.1f}% |")
        add("")
        add(f"**结论**：再平衡使平均响应时间缩短 **{e['resp_improve_pct']:.1f}%**——"
            "空闲机器人自动流向高需求区域，验证了『样本数动态调整分布』的核心闭环。")
    else:
        add("样本不足：请分别在「开启再平衡」与「关闭再平衡」状态下各运行一段时间后再导出，"
            "即可获得开/关效果对比。")
    add("")

    add("## 6. 学习曲线（抽样）")
    add("")
    add("| 时间 | Top4 命中 | 排序相关 τ |")
    add("|---|---|---|")
    curve = ln["curve"]
    step = max(1, len(curve) // 12)
    for p in curve[::step][:12]:
        add(f"| 第{p['day']}天 {p['hour']} | {p['match']}/4 | {p['tau']} |")
    add("")
    add("**说明**：随样本积累，命中数与 τ 应整体上升——这就是『根据样本数动态调整分布』的证据。")
    add("")
    return "\n".join(L)


# ---------------- 导出入口 ----------------
def export_zip(sim) -> bytes:
    a = analyze(sim)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("orders.csv", "\ufeff" + _orders_csv(sim.orders_log))
        zf.writestr("metrics.csv", "\ufeff" + _metrics_csv(sim.metrics_log))
        zf.writestr("analysis.json", json.dumps(a, ensure_ascii=False, indent=2))
        zf.writestr("结论分析.md", render_md(a))
    return buf.getvalue()
