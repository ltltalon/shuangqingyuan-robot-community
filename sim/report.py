"""数据导出与结论分析：从仿真历史自动生成「结论闭环」。

导出 zip 包含：
  orders.csv     订单明细（五段生命周期时间戳 + KPI）
  metrics.csv    指标时序（每 60 仿真秒一行）
  analysis.json  结构化结论
  结论分析.md     人读结论报告
  report.html    带图表的报告（离线可读）

评估口径（见 docs/REFERENCES.md）：
  - 到门时长：下单 → 机器人抵达取餐大门（再平衡的核心收益指标）
  - 热度识别：Top4 命中 + Kendall τ
  - 大门份额误差：预测 vs 真值
  - 空驶里程：再平衡的代价
"""
from __future__ import annotations

import csv
import io
import json
import math
import time as _time
import zipfile
from collections import deque

from . import config as C
from .world import BUILDINGS, GATES

SLOT = 1800.0
WINDOW = C.RECENT_WINDOW


# ---------------- CSV ----------------
def _orders_csv(log: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["order_id", "building_id", "gate", "robot_id",
                "created_sim", "assigned_sim", "at_gate_sim", "picked_sim", "delivered_sim",
                "wait_s", "to_gate_s", "service_s", "response_s",
                "approach_m", "resolved_by"])
    for r in log:
        w.writerow([r["id"], r["building"], r["gate"], r["robot_id"],
                    r["created"], r["assigned"], r["at_gate"], r["picked"], r["delivered"],
                    r["wait_s"], r["to_gate_s"], r["service_s"], r["response_s"],
                    r["approach_m"], r["resolved_by"]])
    return buf.getvalue()


def _metrics_csv(log: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t_sim", "day", "hour", "policy", "scenario", "created", "completed", "queue",
                "wait_p50_s", "to_gate_p50_s", "to_gate_p90_s", "util",
                "gA_supply", "gA_target", "gB_supply", "gB_target", "gC_supply", "gC_target",
                "top4_learned"])
    for r in log:
        w.writerow([r["t"], r["day"], r["hour"], r["policy"], r["scenario"],
                    r["created"], r["completed"], r["queue"],
                    r["wait_p50"], r["to_gate_p50"], r["to_gate_p90"], r["util"],
                    r["gA_supply"], r["gA_target"], r["gB_supply"], r["gB_target"],
                    r["gC_supply"], r["gC_target"], r["top4"]])
    return buf.getvalue()


# ---------------- 学习曲线 ----------------
def _tau(rates: dict[int, float], truth: dict[int, float]) -> float:
    pairs = conc = 0
    ids = list(truth)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            x = rates[a] - rates[b]
            y = truth[a] - truth[b]
            if x == 0 or y == 0:
                continue
            pairs += 1
            if (x > 0) == (y > 0):
                conc += 1
    return (conc - (pairs - conc)) / pairs if pairs else 0.0


def learning_series(sim, sample_every: int = 5) -> list[dict]:
    """按指标采样点回放订单流，重建学习过程（Top4 命中 / τ / 门份额误差）。"""
    if not sim.metrics_log:
        return []
    rows = sim.metrics_log[::sample_every]
    logs = sim.orders_log
    bq: deque = deque()
    gq: deque = deque()
    i = 0
    out = []
    for row in rows:
        t = row["t"]
        cut = t - WINDOW
        while i < len(logs) and logs[i]["created"] <= t:
            o = logs[i]
            i += 1
            bq.append((o["created"], o["building"]))
            gq.append((o["created"], o["gate"]))
        while bq and bq[0][0] < cut:
            bq.popleft()
        while gq and gq[0][0] < cut:
            gq.popleft()
        bc = {b["id"]: 0 for b in BUILDINGS}
        gc = {g["id"]: 0 for g in GATES}
        for _, b in bq:
            bc[b] += 1
        for _, g in gq:
            gc[g] += 1
        truth = sim.truth_weights(t)
        truth_top4 = [b for b, _ in sorted(truth.items(), key=lambda kv: kv[1], reverse=True)][:4]
        learned = [b for b, _ in sorted(bc.items(), key=lambda kv: kv[1], reverse=True)]
        true_gate = sim.true_gate_share(t)
        gsum = sum(gc.values()) or 1
        gate_mae = sum(abs(gc[g] / gsum - true_gate[g]) for g in gc) / len(gc)
        out.append(dict(t=round(t, 1), day=row["day"], hour=row["hour"],
                        match=len(set(learned[:4]) & set(truth_top4)),
                        tau=round(_tau(bc, truth), 2),
                        gate_mae=round(gate_mae, 3)))
    return out


def adaptation_seconds(series: list[dict], start_t: float) -> float | None:
    """需求突变后，τ 连续 5 个采样点 >= 0.7 所需时间（分钟）。"""
    streak = 0
    for p in series:
        if p["t"] < start_t:
            continue
        if p["tau"] >= 0.7:
            streak += 1
            if streak >= 5:
                return round((p["t"] - start_t) / 60.0, 0)
        else:
            streak = 0
    return None


# ---------------- 分析 ----------------
def analyze(sim, twin=None) -> dict:
    rows = sim.orders_log
    created = sim.stats.created
    completed = len(rows)
    k = sim.kpi(exclude_warmup=True)
    series = learning_series(sim)
    ins = sim.insight()
    gate_share = sim.forecaster.gate_share(sim.t)
    true_gate = sim.true_gate_share(sim.t)

    # 待命分布偏差（按指标时序的 |供给-目标| 均值）
    maes = []
    for r in sim.metrics_log:
        maes.append((abs(r["gA_supply"] - r["gA_target"])
                     + abs(r["gB_supply"] - r["gB_target"])
                     + abs(r["gC_supply"] - r["gC_target"])) / 3.0)
    staging_mae = round(sum(maes) / len(maes), 2) if maes else None

    adapt = None
    if sim.params.scenario == "shift":
        shift_t = (C.SHIFT_DAY - 1) * 86400 + C.LUNCH_WINDOW[0] * 3600
        adapt = adaptation_seconds(series, shift_t)

    out = dict(
        generated_at=_time.strftime("%Y-%m-%d %H:%M:%S"),
        params=sim.params.to_dict(),
        runtime=dict(
            sim_hours=round((sim.t - C.T0) / 3600.0, 1),
            day=sim.day,
            created=created,
            completed=completed,
            completion_rate=round(completed / max(created, 1), 3),
        ),
        kpi=k,
        learning=dict(
            true_top4=ins["true_top"],
            learned_top4=ins["learned_top"],
            top4_match=ins["match"],
            kendall_tau=ins["tau"],
            gate_mae=ins["gate_mae"],
            adaptation_min=adapt,
            curve=series,
        ),
        gates=dict(
            predicted={g: round(gate_share[g], 3) for g in gate_share},
            expected={g: round(true_gate[g], 3) for g in true_gate},
        ),
        staging=dict(gate_supply_demand_mae=staging_mae),
    )
    if twin is not None:
        out["twin"] = dict(policy=twin.params.policy, kpi=twin.kpi(exclude_warmup=True))
        a, b = out["kpi"], out["twin"]["kpi"]
        # 统一口径：改善 = (对照组 − 实验组) / 对照组，正值表示实验组更优
        if a.get("to_gate_p50") and b.get("to_gate_p50"):
            out["paired"] = dict(
                to_gate_p50_delta_pct=round((b["to_gate_p50"] - a["to_gate_p50"])
                                            / b["to_gate_p50"] * 100, 1),
                wait_p50_delta_pct=round((b["wait_p50"] - a["wait_p50"])
                                         / b["wait_p50"] * 100, 1) if b.get("wait_p50") else None,
                util_delta_pct=round((b["util"] - a["util"]) * 100, 1),
            )
    return out


# ---------------- 报告：Markdown ----------------
def _fmt(v, unit=""):
    return "-" if v is None else f"{v}{unit}"


def render_md(a: dict) -> str:
    L: list[str] = []
    add = L.append
    rt, kp, ln, gt = a["runtime"], a["kpi"], a["learning"], a["gates"]

    add("# 小区配送机器人调度沙盘 · 结论分析报告")
    add("")
    add(f"> 自动生成于 {a['generated_at']}。数据来自完整仿真历史（订单明细 + 指标时序）。")
    add("")
    add("## 1. 实验设计")
    add("")
    p = a["params"]
    add(f"- 规模 **N = {p['robots']}** 台，目标负载率 **ρ = {p['load']}**，需求场景 **{C.SCENARIOS.get(p['scenario'], p['scenario'])}**")
    add(f"- 策略 **{C.POLICIES.get(p['policy'], p['policy'])}**" +
        (f"，对照 **{C.POLICIES.get(a.get('twin', {}).get('policy', ''), '')}**" if a.get("twin") else ""))
    add(f"- 预测参数：半衰期 {p['half_life_min']} 分钟，历史曲线权重 {p['profile_weight']}")
    add(f"- 随机种子 {p['seed']}；仿真时长 {rt['sim_hours']} 小时（第 {rt['day']} 天）")
    add("")
    add("## 2. 运行概况")
    add("")
    add(f"- 订单 **{rt['created']}** 单，完成 **{rt['completed']}** 单（完成率 {rt['completion_rate'] * 100:.1f}%）")
    add(f"- 到门时长 **P50 {_fmt(kp['to_gate_p50'], 's')} / P90 {_fmt(kp['to_gate_p90'], 's')}**（下单→机器人抵达取餐大门）")
    add(f"- 排队等待 P50 {_fmt(kp['wait_p50'], 's')}；响应 P50 {_fmt(kp['resp_p50'], 's')}")
    add(f"- 机器人利用率 **{round((kp['util'] or 0) * 100)}%**；空驶 {_fmt(kp['deadhead_m'], ' m/单')}（其中调度 {_fmt(kp['reposition_m'], ' m/单')}）")
    add("")
    add("## 3. 需求学习结论")
    add("")
    add(f"- 真实热门楼（前4）：**{'、'.join(map(str, ln['true_top4']))} 号楼**（真值仅用于生成订单与评估）")
    add(f"- 系统识别（前4）：**{'、'.join(map(str, ln['learned_top4']))} 号楼**")
    add(f"- Top4 命中 **{ln['top4_match']}/4**；排序相关 **τ = {ln['kendall_tau']}**")
    add(f"- 大门份额预测误差 MAE **{ln['gate_mae']}**")
    if ln.get("adaptation_min") is not None:
        add(f"- 需求突变（第 {C.SHIFT_DAY} 天）后，系统约 **{int(ln['adaptation_min'])} 分钟**内重新识别出新的热门楼")
    add("")
    verdict = ("已较准确识别高需求楼宇" if (ln["kendall_tau"] or 0) >= 0.8
               else "已有明显趋势，继续积累样本可收敛" if (ln["kendall_tau"] or 0) >= 0.5
               else "仍在冷启动阶段")
    add(f"**结论**：仅通过观察订单流，系统{verdict}——这是「样本数动态调整分布」的直接证据。")
    add("")
    add("## 4. 大门待命分布")
    add("")
    add("| 大门 | 预测份额 | 真值份额 |")
    add("|---|---|---|")
    for g in sorted(gt["predicted"], key=gt["predicted"].get, reverse=True):
        add(f"| {g} 门 | {gt['predicted'][g] * 100:.1f}% | {gt['expected'][g] * 100:.1f}% |")
    add("")
    add(f"待命分布偏差（|当前-目标| 均值）：**{a['staging']['gate_supply_demand_mae']} 台**")
    add("")
    if a.get("twin"):
        tw = a["twin"]["kpi"]
        pr = a.get("paired", {})
        add("## 5. 策略对比（同一订单流配对）")
        add("")
        add("| 指标 | 实验组 | 对照组 | 改善（正值=更优） |")
        add("|---|---|---|---|")
        add(f"| 到门 P50 | {kp['to_gate_p50']}s | {tw['to_gate_p50']}s | {pr.get('to_gate_p50_delta_pct')}% |")
        add(f"| 到门 P90 | {kp['to_gate_p90']}s | {tw['to_gate_p90']}s | - |")
        add(f"| 等待 P50 | {kp['wait_p50']}s | {tw['wait_p50']}s | {pr.get('wait_p50_delta_pct')}% |")
        add(f"| 占用率 | {round(kp['util'] * 100)}% | {round(tw['util'] * 100)}% | {pr.get('util_delta_pct')}pp |")
        add(f"| 空驶 | {kp['deadhead_m']} m/单 | {tw['deadhead_m']} m/单 | - |")
        add("")
        add("**结论**：正值表示实验组更优（相对对照组改善），负值表示更差；")
        add("空驶里程是再平衡的代价，需要和收益一起看。")
        add("")
    add("## 6. 学习曲线（抽样）")
    add("")
    add("| 时间 | Top4 命中 | τ | 门份额误差 |")
    add("|---|---|---|---|")
    curve = ln["curve"]
    step = max(1, len(curve) // 12)
    for pt in curve[::step][:12]:
        add(f"| 第{pt['day']}天 {pt['hour']} | {pt['match']}/4 | {pt['tau']} | {pt['gate_mae']} |")
    add("")
    add("**说明**：随样本积累，命中与 τ 应整体上升并保持；τ 的大幅跌落对应需求突变，随后恢复即自适应。")
    add("")
    add("## 7. 复现")
    add("")
    add("```bash")
    add("py -X utf8 -m sim.experiment --robots {} --loads {} --policies {},{} --seeds {}".format(
        p["robots"], p["load"], p["policy"], (a.get("twin") or {}).get("policy", p["compare"]), p["seed"]))
    add("```")
    return "\n".join(L)


# ---------------- 报告：HTML ----------------
def _sparkline(points: list[float], color: str, width: int = 620, height: int = 150,
               ymin: float = 0.0, ymax: float = 1.0) -> str:
    if len(points) < 2:
        return ""
    xs = [i / (len(points) - 1) * (width - 20) + 10 for i in range(len(points))]
    ys = [height - 12 - (v - ymin) / (ymax - ymin) * (height - 24) for v in points]
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    return (f'<svg viewBox="0 0 {width} {height}" class="spark">'
            f'<line x1="10" y1="{height - 12}" x2="{width - 10}" y2="{height - 12}" stroke="#e8e6dc"/>'
            f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="2"/></svg>')


def render_html(a: dict) -> str:
    rt, kp, ln, gt = a["runtime"], a["kpi"], a["learning"], a["gates"]
    p = a["params"]
    curve = ln["curve"]
    tau_svg = _sparkline([c["tau"] for c in curve], "#d97757", ymin=-1.0, ymax=1.0)
    mae_svg = _sparkline([c["gate_mae"] for c in curve], "#6a9bcc", ymin=0.0, ymax=0.5)
    twin_rows = ""
    if a.get("twin"):
        tw = a["twin"]["kpi"]
        pr = a.get("paired", {})
        twin_rows = f"""
        <h2>5. 策略对比（同一订单流配对）</h2>
        <table><tr><th>指标</th><th>实验组</th><th>对照组</th><th>改善（正值=更优）</th></tr>
        <tr><td>到门 P50</td><td>{kp['to_gate_p50']}s</td><td>{tw['to_gate_p50']}s</td><td class="{'good' if (pr.get('to_gate_p50_delta_pct') or 0) >= 0 else 'bad'}">{pr.get('to_gate_p50_delta_pct')}%</td></tr>
        <tr><td>等待 P50</td><td>{kp['wait_p50']}s</td><td>{tw['wait_p50']}s</td><td>{pr.get('wait_p50_delta_pct')}%</td></tr>
        <tr><td>占用率</td><td>{round(kp['util'] * 100)}%</td><td>{round(tw['util'] * 100)}%</td><td>{pr.get('util_delta_pct')}pp</td></tr>
        <tr><td>空驶</td><td>{kp['deadhead_m']} m/单</td><td>{tw['deadhead_m']} m/单</td><td>-</td></tr></table>"""
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>调度沙盘 · 结论分析报告</title>
<style>
  body {{ background:#faf9f5; color:#141413; font-family: Georgia, "Microsoft YaHei", serif;
         max-width: 860px; margin: 0 auto; padding: 48px 28px 80px; line-height: 1.7; }}
  h1 {{ font-family: Arial, "Microsoft YaHei", sans-serif; font-size: 30px; letter-spacing: -.3px; }}
  h2 {{ font-family: Arial, "Microsoft YaHei", sans-serif; font-size: 20px; margin-top: 40px; }}
  .meta {{ color:#6b6a63; font-size: 14px; }}
  .grid {{ display:grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin: 20px 0; }}
  .card {{ background:#fff; border:1px solid #e8e6dc; border-radius:12px; padding:16px 18px; }}
  .card .v {{ font-family: Arial, sans-serif; font-size: 26px; font-weight:600; }}
  .card .l {{ color:#6b6a63; font-size: 13px; }}
  table {{ width:100%; border-collapse: collapse; margin: 12px 0 24px; font-size: 14px; }}
  th, td {{ text-align:left; padding: 8px 10px; border-bottom: 1px solid #e8e6dc; }}
  th {{ color:#6b6a63; font-weight:600; font-family: Arial, sans-serif; }}
  .good {{ color:#3f7d4e; }} .bad {{ color:#b3402c; }}
  .spark {{ width:100%; height:auto; margin: 8px 0 20px; }}
  .note {{ color:#6b6a63; font-size: 14px; }}
  code {{ background:#f0eee6; padding:1px 5px; border-radius:4px; }}
</style></head><body>
<h1>小区配送机器人调度沙盘 · 结论分析报告</h1>
<div class="meta">自动生成于 {a['generated_at']} · 数据来自完整仿真历史</div>

<h2>1. 实验设计</h2>
<p>规模 <b>N = {p['robots']}</b> 台 · 目标负载率 <b>ρ = {p['load']}</b> ·
场景 <b>{C.SCENARIOS.get(p['scenario'], p['scenario'])}</b> ·
策略 <b>{C.POLICIES.get(p['policy'], p['policy'])}</b>{(' vs ' + str(C.POLICIES.get(a.get('twin', {}).get('policy', ''), ''))) if a.get('twin') else ''} ·
种子 {p['seed']} · 时长 {rt['sim_hours']} 小时</p>

<h2>2. 运行概况</h2>
<div class="grid">
  <div class="card"><div class="l">到门时长 P50</div><div class="v">{kp['to_gate_p50']}s</div></div>
  <div class="card"><div class="l">到门时长 P90</div><div class="v">{kp['to_gate_p90']}s</div></div>
  <div class="card"><div class="l">订单 / 完成</div><div class="v">{rt['created']} / {rt['completed']}</div></div>
  <div class="card"><div class="l">机器人利用率</div><div class="v">{round((kp['util'] or 0) * 100)}%</div></div>
</div>
<p>平均等待 {kp['wait_p50']}s · 平均响应 {kp['resp_p50']}s · 空驶 {kp['deadhead_m']} m/单
（其中调度移动 {kp['reposition_m']} m/单）</p>

<h2>3. 需求学习</h2>
<p>真实热门楼：<b>{'、'.join(map(str, ln['true_top4']))} 号楼</b> ·
系统识别：<b>{'、'.join(map(str, ln['learned_top4']))} 号楼</b> ·
命中 <b>{ln['top4_match']}/4</b> · τ = <b>{ln['kendall_tau']}</b>
{('· 突变后 ' + str(int(ln['adaptation_min'])) + ' 分钟恢复识别') if ln.get('adaptation_min') is not None else ''}</p>
<h3>学习曲线（τ 与门份额误差）</h3>
{tau_svg}{mae_svg}

<h2>4. 大门待命分布</h2>
<table><tr><th>大门</th><th>预测份额</th><th>真值份额</th></tr>
{''.join(f'<tr><td>{g} 门</td><td>{gt["predicted"][g]*100:.1f}%</td><td>{gt["expected"][g]*100:.1f}%</td></tr>' for g in sorted(gt['predicted'], key=gt['predicted'].get, reverse=True))}
</table>
<p class="note">待命分布偏差（|当前-目标| 均值）：{a['staging']['gate_supply_demand_mae']} 台</p>

{twin_rows}

<h2>{6 if a.get('twin') else 5}. 复现</h2>
<p><code>py -X utf8 -m sim.experiment --robots {p['robots']} --loads {p['load']} --policies {p['policy']},{p['compare']} --seeds {p['seed']}</code></p>
</body></html>"""


# ---------------- 导出 ----------------
def export_zip(sim, twin=None) -> bytes:
    a = analyze(sim, twin)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("orders.csv", "\ufeff" + _orders_csv(sim.orders_log))
        zf.writestr("metrics.csv", "\ufeff" + _metrics_csv(sim.metrics_log))
        zf.writestr("analysis.json", json.dumps(a, ensure_ascii=False, indent=2, default=str))
        zf.writestr("结论分析.md", render_md(a))
        zf.writestr("report.html", render_html(a))
    return buf.getvalue()
