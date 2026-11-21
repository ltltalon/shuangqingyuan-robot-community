"""把 results.json 变成《耗时模拟结论.md》和 PPT / 展板用图（PNG + 同名 SVG）。

用法（先跑 sim.lastmile 生成 results.json）：
    .venv/bin/python -X utf8 -m sim.lastmile_report            # 结论 + 图 2–7b（每张图一份 PNG、一份 SVG）
    .venv/bin/python -X utf8 -m sim.lastmile_report --no-figs  # 只写结论（不需要 matplotlib）
    .venv/bin/python -X utf8 -m sim.lastmile_report --no-svg   # 只出 PNG
    .venv/bin/python -X utf8 -m sim.lastmile_report --results /某个临时目录/results.json   # 结论和图写到该文件所在目录

结论的结构：一、一句话结论；二、要点；三、怎么读这些数；四节以后是附录（章节编号在 SEC 里）。
文中的数字全部从 results.json 算出来，不要写死。
图 7（需求量—所需车数）和图 7b（各门所需车数）来自 results.json 的 demand_scan；没有扫描就不出这两张。
图 1（真实总图沙盘运行截图）来自真实页面截图，不在这里生成。
配色：紫 #5B2A86 + 灰；中文用系统自带字体。SVG 里的文字转成了曲线，换电脑打开不依赖字体。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from .lastmile import OUT_DIR

PURPLE, PURPLE_2, PURPLE_3, PURPLE_4 = "#5B2A86", "#8A63B0", "#B9A0D2", "#E4DAEE"
GRAY, GRAY_2, INK = "#9A9A9A", "#D5D5D5", "#2B2B2B"
GRAY_DARK = "#5F5F5F"
# 图 7b 四个门的堆叠色：同一紫色由深到浅四级（最浅一级在白底上仍看得清），按到站份额从大到小用
GATE_RAMP = ("#5B2A86", "#7A4FA3", "#9A79BD", "#B9A0D2")
LEVELS = ["low", "mid", "high"]
FIGS = dict(dist="图2_各门配送时长分布.png", turn="图3_周转时间分段.png",
            levels="图4_三档车队对比.png", sweep="图5_各门车队规模与排队.png",
            whatif="图6_限速与装载敏感性.png", scan="图7_需求量与所需车数.png",
            scan_gates="图7b_各门所需车数.png")


def m(v, nd=1):
    return "—" if v is None else f"{v / 60:.{nd}f}"


def gate_order(R: dict) -> list[str]:
    """四个门按到站份额从大到小（份额来自地图，= 片区户数占比）。"""
    share = R["meta"]["site"]["gate_share"]
    return sorted(share, key=lambda g: -share[g])


def fleet_txt(n):
    """够用车数；扫描上限内找不到够用的车数时为 None。"""
    return f"{n} 台" if n is not None else "超出扫描上限（每门 30 台）"


# ---------------------------------------------------------------- 结论文档
# 章节编号集中在这里：一至三节是正文，四节以后是附录。正文里引用附录时用 SEC[...]，不要写死。
SEC = dict(scan="四", map="五", levels="六", gates="七", time="八", sens="九", speed="十", bld="十一",
           basis="十二", files="十三")


def scan_default(R: dict):
    """需求—车数扫描里的默认线（默认速度、两舱）和最接近默认需求的那个点；没有扫描时返回三个 None。"""
    S = R.get("demand_scan")
    if not S or not S.get("series"):
        return None, None, None
    ser = next(x for x in S["series"] if x["key"] == S["default_key"])
    pt = min(ser["points"], key=lambda p: abs(p["demand"] - S["default_demand"]))
    return S, ser, pt


def headline(R: dict) -> dict:
    """正文用的那一组数：有扫描时取默认需求、车配够的那个点；没有时退回中位需求（测算车队，或存量车队）。"""
    S, ser, pt = scan_default(R)
    if pt and pt["total"] is not None:
        t = pt["turnaround"]
        return dict(scan=True, demand=pt["demand"], total=pt["total"], operating=pt["operating"],
                    gate_op={g: v["operating"] for g, v in pt["gates"].items()},
                    total_mean=pt["total_mean"], total_p90=pt["total_p90"], turn_mean=pt["turn_mean"],
                    cap_cycle=pt["cap_cycle"], per_trip=pt["per_trip"], load=t["load_wait"],
                    drive=t["drive_out"] + t["drive_back"], indoor=t["indoor"] + t["handover"], ci=pt["seed_ci"])
    key = "fitted_mid" if R.get("fitted_fleet") else "base_mid"
    s = R["scenarios"][key]
    o = s["overall"]
    return dict(scan=False, key=key, demand=R["meta"]["levels"]["mid"]["demand"], total=o["fleet"],
                operating=o["operating"], gate_op={g: v["operating"] for g, v in s["gates"].items()},
                total_mean=o["total_mean"], total_p90=o["total_p90"], turn_mean=o["turn_mean"],
                cap_cycle=o["cap_cycle"], per_trip=o["per_trip"], load=o["cyc_load"],
                drive=o["cyc_drive"] + o["cyc_return"], indoor=o["cyc_indoor"] + o["cyc_handover"],
                ci=(R.get("seed_ci") or {}).get("scenarios", {}).get(key))


def ci_min(ci: dict | None, key: str) -> str:
    """种子间 95% 置信区间（秒 → 分钟）的括号说明；没有就返回空串。"""
    c = (ci or {}).get(key) or {}
    return f"（95% 置信区间 {c['ci95'][0] / 60:.1f}–{c['ci95'][1] / 60:.1f}）" if c.get("ci95") else ""


def ci_num(ci: dict | None, key: str, nd: int = 1) -> str:
    c = (ci or {}).get(key) or {}
    return f"（95% 置信区间 {c['ci95'][0]:.{nd}f}–{c['ci95'][1]:.{nd}f}）" if c.get("ci95") else ""


def n_txt(n) -> str:
    return "超上限" if n is None else str(n)


def write_md(R: dict, path: Path, embed_figs: bool = False):
    M, sc = R["meta"], R["scenarios"]
    A, site, gn = M["assumptions"], M["site"], M["site"]["gate_name"]
    GATES = gate_order(R)
    mid = sc["base_mid"]
    fit = R.get("fitted_fleet")
    W = R.get("whatif")
    CI = (R.get("seed_ci") or {}).get("scenarios", {})
    ROB = R.get("fleet_robustness")
    S, ser0, pt0 = scan_default(R)
    H = headline(R)
    lvm = M["levels"]["mid"]
    n_mid, d_mid = sum(lvm["fleet"].values()), lvm["demand"]          # 中位：存量车队台数、需求
    n_seed = len(M["seeds"])
    v0 = A["speeds_mps"]["road"]
    pct = lambda v, nd=0: f"{v * 100:.{nd}f}%"
    ids = lambda xs: "、".join(str(x) for x in xs)
    short = lambda g: gn[g].replace("门", "")
    o = mid["overall"]
    fit_total = sum(fit["mid"][g]["with_spare"] for g in GATES) if fit and all(
        fit["mid"][g]["with_spare"] for g in GATES) else None
    L = []
    add = L.append
    add("# 双清苑最后一公里配送耗时模拟 · 结论\n")
    add(f"> 生成时间 {M['generated']}；{n_seed} 套随机订单（随机种子 {M['seeds'][0]}–{M['seeds'][-1]}）各模拟一晚后合并；数据文件 `results.json`。")
    add(f"> 一至三节是结论和读数方法；第{SEC['scan']}节起是附录（明细表、全部假设、复现方法）。时间单位都是分钟。\n")

    # ------------------------------------------------------------ 一、一句话结论
    add("## 一、一句话结论\n")
    f0 = ser0["fit"] if ser0 else None
    done = f"一单从骑手交到门站到送到家门口平均 {m(H['total_mean'])} 分钟，九成订单在 {m(H['total_p90'])} 分钟内"
    if H["scan"]:
        add(f"**晚高峰每小时 {H['demand']:.0f} 单时，全小区需要 {H['total']} 台机器人（{H['operating']} 台出车，每个门另留 1 台备用）"
            + (f"；需求每多 50 单/小时，约多 {f0['per_50']:.0f} 台" if f0 else "") + f"。** 车配够后，{done}。\n")
        add(f"小区真实的需求现在没法知道，所以把 {S['demands'][0]:.0f}–{S['demands'][-1]:.0f} 单/小时整条线都算了出来，需求是多少就查多少（第二节的对照表"
            + (f"和图 7" if embed_figs else "") + "）。\n")
    elif fit_total:
        add(f"**晚高峰每小时 {d_mid:.0f} 单时，全小区需要 {fit_total} 台机器人（各门含 1 台备用）。** 车配够后，{done}。\n")
    else:
        add(f"**这次没有做车队测算。** 队友的 {n_mid} 台对 {d_mid:.0f} 单/小时：{done}。\n")

    # ------------------------------------------------------------ 二、要点
    add("## 二、要点\n")
    k = 0

    def point(title: str, body: str):
        nonlocal k
        k += 1
        add(f"{k}. **{title}** {body}")

    t_assumed, cap0 = A["teammate"]["turnaround_s"], A["teammate"]["capacity_per_h"]
    cond = f"{H['demand']:.0f} 单/小时、车配够时" if H["scan"] or fit_total else f"队友的 {n_mid} 台、{d_mid:.0f} 单/小时下"
    parts = sorted([("院内来回行驶", H["drive"]), ("楼内（门禁、等电梯、乘电梯、走道）加交付", H["indoor"]),
                    ("在门站等单装车", H["load"])], key=lambda x: -x[1])
    point(f"一趟车要 {m(H['turn_mean'], 0)} 分钟，时间花在路上和楼里。",
          f"{cond}，机器人从收到第一单到回到门站平均 {m(H['turn_mean'])} 分钟{ci_min(H['ci'], 'turn_mean')}："
          + "，".join(f"{name} {m(v)} 分钟" for name, v in parts)
          + f"。队友原先按 {t_assumed / 60:.0f} 分钟估算，模拟结果是它的 {H['turn_mean'] / t_assumed:.1f} 倍。"
          + f"一单从交到门站到送到家门口平均 {m(H['total_mean'])} 分钟{ci_min(H['ci'], 'total_mean')}。")
    real = (f"车队要留余量应付订单扎堆，所以按够用的车队算，每台出车的车实际每小时送 {H['demand'] / H['operating']:.1f} 单。"
            if H["scan"] else "")
    point(f"一台车一小时送 {H['cap_cycle']:.0f} 单左右。",
          f"每趟平均带 {H['per_trip']:.1f} 单，一趟接一趟不停地跑，每台每小时送 {H['cap_cycle']:.1f} 单{ci_num(H['ci'], 'cap_cycle')}，"
          f"是队友假设 {cap0:.0f} 单的 {H['cap_cycle'] / cap0 * 100:.0f}%。{real}")
    if H["scan"]:
        rob0 = next((r for r in (ROB or {}).get("rows", []) if r["demand"] == H["demand"] and r.get("range")), None)
        body = (f"{H['demand']:.0f} 单/小时时四个门出车 " + "、".join(f"{short(g)} {H['gate_op'][g]}" for g in GATES)
                + f" 台，另各留 1 台备用，共 {H['total']} 台。")
        if f0:
            gaps = {b - a for a, b in zip(S["demands"], S["demands"][1:])}
            body += (f"把 {f0['x_min']:.0f}–{f0['x_max']:.0f} 单/小时"
                     + (f"每隔 {gaps.pop():.0f} 单" if len(gaps) == 1 else f"取 {f0['n']} 个需求点各") + "算一遍，结果接近一条直线："
                     f"台数 ≈ {f0['intercept']:.0f} + {f0['slope']:.2f} × 每小时单数，也就是每多 50 单/小时约多 {f0['per_50']:.1f} 台"
                     + (f"（逐段看是 {f0['step_50'][0]}–{f0['step_50'][1]} 台）" if f0["step_50"] else "")
                     + f"。直线估出来的台数和逐点算的最多差 {math.ceil(f0['resid_max'])} 台。")
        if rob0:
            body += (f"换一组随机订单重算，{H['demand']:.0f} 单/小时的答案在 {rob0['range'][0]}–{rob0['range'][1]} 台之间"
                     if rob0["range"][0] != rob0["range"][1] else
                     f"换一组随机订单重算，{H['demand']:.0f} 单/小时的答案仍是 {rob0['range'][0]} 台") + "（做法见第三节）。"
        point(f"{H['demand']:.0f} 单/小时要 {H['total']} 台" + (f"，每多 50 单/小时约多 {f0['per_50']:.0f} 台。" if f0 else "。"), body)
        at = lambda x: x["total"][x["demand"].index(H["demand"])]
        slower = sorted((x for x in S["series"] if x["cap"] == ser0["cap"] and x["key"] != ser0["key"]),
                        key=lambda x: -x["road_speed"])
        other = [x for x in S["series"] if x["cap"] != ser0["cap"]]
        if slower:
            body = (f"默认行驶速度 {v0} m/s 处在文献范围的上沿（依据见附录第{SEC['basis']}节）。同样 {H['demand']:.0f} 单/小时："
                    + "；".join(
                        f"按 {x['road_speed']} m/s（{x['role']}）算要 {n_txt(at(x))} 台"
                        + (f"，多 {at(x) - H['total']} 台" if at(x) is not None else "")
                        + (f"，每多 50 单/小时约多 {x['fit']['per_50']:.1f} 台" if x["fit"] else "") for x in slower) + "。")
            for x in other:
                px = x["points"][x["demand"].index(H["demand"])]
                if px["total"] is not None:
                    dt = px["total_mean"] - H["total_mean"]
                    body += (f"反过来，三个舱都装外卖（每趟最多 {x['cap']} 单，默认只用两个小舱）能省车：{px['total']} 台，"
                             f"少 {H['total'] - px['total']} 台；代价是每单平均{'多' if dt >= 0 else '少'}花 {m(abs(dt))} 分钟"
                             f"（{m(px['total_mean'])} 分钟），因为一趟要多跑一户。")
            point("机器人越慢，要的车越多。", body)
    if fit_total:
        body = (f"队友按 {d_mid:.0f} 单/小时配了 {n_mid} 台（{o['operating']} 台出车）。模拟里这个需求要 {fit_total} 台，是 {n_mid} 台的 {fit_total / n_mid:.1f} 倍；"
                f"只有 {n_mid} 台时，一单平均 {m(o['total_mean'], 0)} 分钟才送到。原因有两个：一趟比假设的 {t_assumed / 60:.0f} 分钟长；"
                "车是按另一套权重分到各门的，和按户数算的到站量对不上。")
        cs = W["capacity_search"] if W else None
        if cs:
            low = cs["rows"][0]
            low_short = [g for g in GATES if not low["gates_adequate"][g]]
            if cs["stable_demand"]:
                body += f"按原来的分法，{n_mid} 台能稳定接住约 {cs['stable_demand']} 单/小时。"
            elif low_short:
                body += (f"按原来的分法，试过的最低需求 {low['demand']} 单/小时下"
                         + "、".join(f"{gn[g]}（到站占 {pct(site['gate_share'][g])}，只有 {mid['gates'][g]['operating']} 台出车）" for g in low_short)
                         + "就已经不够。")
        if ser0:
            can = [(d, t) for d, t in zip(ser0["demand"], ser0["total"]) if t is not None and t <= n_mid]
            cannot = [(d, t) for d, t in zip(ser0["demand"], ser0["total"]) if t is not None and t > n_mid]
            if can and cannot:
                body += (f"{n_mid} 台如果按到站量重新分到各门，够 {can[-1][0]:.0f} 单/小时（要 {can[-1][1]} 台），"
                         f"不够 {cannot[0][0]:.0f} 单/小时（要 {cannot[0][1]} 台）。")
        point(f"队友的 {n_mid} 台方案接不住 {d_mid:.0f} 单/小时。", body)
    add("")
    if S:
        if embed_figs:
            add(f"![图 7 需求量—所需车数]({FIGS['scan']})\n")
        add("**需求—车数对照表**（需要的机器人总数，台，含每个门 1 台备用）\n")
        cols = sorted(S["series"], key=lambda x: (x["cap"] != ser0["cap"], -x["road_speed"]))
        name = lambda x: (f"{x['road_speed']} m/s（{x['role']}）" if x["cap"] == ser0["cap"] else
                          f"{x['road_speed']} m/s、每趟最多 {x['cap']} 单")
        add("| 晚高峰需求 单/小时 | " + " | ".join(name(x) for x in cols) + " |")
        add("|---|" + "---|" * len(cols))
        for i, dem in enumerate(S["demands"]):
            mark = "**" if dem == H["demand"] else ""
            add(f"| {mark}{dem:.0f}{mark} | " + " | ".join(f"{mark}{n_txt(x['total'][i])}{mark}" for x in cols) + " |")
        add("\n- 行驶速度指主路和宅前路，一起变；每趟最多几单指一台车一趟装几户的外卖。各门的车数见附录第"
            + SEC["scan"] + "节。")
        lv_txt = [f"{M['levels'][lv]['name']} {M['levels'][lv]['demand']:.0f} 单/小时要 {sum(fit[lv][g]['with_spare'] for g in GATES)} 台"
                  for lv in LEVELS if fit and all(fit[lv][g]["with_spare"] for g in GATES)]
        if lv_txt:
            add(f"- 队友的三档需求不在网格上，单独算过（{v0} m/s）：" + "、".join(lv_txt) + "。")
        add("")

    # ------------------------------------------------------------ 三、怎么读这些数
    add("## 三、怎么读这些数\n")
    C = R.get("criterion")
    add("- **「够用」的标准。** " + (C["text"] if C else A["adequate"] + "。") + "四个门不共用车，各算各的。")
    add(f"- **统计哪一段。** {A['window']}。「送到」指机器人到达入户门外，不含住户开门取件。")
    add("- **「九成订单在 X 分钟内」。** 把订单按时长从短到长排，排在 90% 位置的那一单用了 X 分钟；附录的表里写作 P90，P50 是排在正中间的那一单。")
    add(f"- **随机种子和置信区间。** 订单几点来、去哪栋楼哪一层、等多久电梯，都是随机的。每个方案用 {n_seed} 套随机订单（一个随机种子对应一套）各模拟一晚；"
        "同一个种子在所有方案里订单完全相同，所以方案之间的差别不是运气造成的。文中的分钟数是把这些晚上的订单合在一起统计的。"
        + (f"括号里的 95% 置信区间这样算：每一晚各算一个均值，得到 {n_seed} 个数，按 t 分布取它们均值的区间。"
           "它表示换一批随机订单，均值大概落在哪里；不包含假设本身不准带来的偏差。" if CI and n_seed > 1 else ""))
    if ROB and ROB.get("rows"):
        r0 = ROB["rows"][0]
        h = [len(x["seeds"]) for x in r0["halves"]]
        dev = max((abs(t - r["all"]["total"]) for r in ROB["rows"] if r["all"]["total"] is not None
                   for t in [x["total"] for x in r["halves"]] + (r["leave_one_out"]["totals"] if r["leave_one_out"] else [])
                   if t is not None), default=None)
        add("- **车数稳不稳。** 车数是整数，排队时间刚好卡在标准线上时，订单多一张少一张就会差 1 台。检验办法：同一批模拟结果，换一组种子合并统计，重新找够用的车数"
            + (f"——只用前 {h[0]} 个种子、只用后 {h[1]} 个、去掉任意 1 个（共 {n_seed} 种去法）" if h else f"——去掉任意 1 个种子（共 {n_seed} 种去法）")
            + (f"。结果都在正式答案的 ±{dev} 台以内：" if dev else "。结果和正式答案完全相同：") + "\n")
        add(f"  | 需求 单/小时 | 全部 {n_seed} 个种子（正式答案） | " + (f"只用前 {h[0]} 个 | 只用后 {h[1]} 个 | " if h else "")
            + "去掉任意 1 个 |")
        add("  |---|---|" + ("---|---|" if h else "") + "---|")
        for r in ROB["rows"]:
            loo = r["leave_one_out"]
            loo_txt = "—" if not loo else (
                (f"{loo['total_min']}–{loo['total_max']} 台" if loo["total_min"] != loo["total_max"] else f"{loo['total_min']} 台")
                + f"（{loo['same_as_all']} 次与正式答案相同）")
            add(f"  | {r['demand']:.0f}（{r['name']}） | {n_txt(r['all']['total'])} 台 | "
                + "".join(f"{n_txt(x['total'])} 台 | " for x in r["halves"]) + f"{loo_txt} |")
        add("")
    chk = (S or {}).get("checks") or []
    if chk:
        ok = sum(1 for c in chk if c["same"])
        add(f"- **算法对照。** 对照表里的车数用快速搜索得到（先估一个起点，再向上向下逐台确认）。在 {len(chk)} 个条件下和「从 1 台逐台试到 30 台」的结果对照过，"
            + ("各门车数全部一致。" if ok == len(chk) else f"{ok} 个一致，不一致的是：" + "、".join(c["what"] for c in chk if not c["same"]) + "。"))
    add(f"- **哪些是量出来的，哪些是假设。** 路程、单元门位置、层数和户数取自 CAD 总图，是量出来的。楼内时间（等电梯、交付等）和行驶速度没有实测，是假设，清单在附录第{SEC['basis']}节。"
        f"没有算进去的：{A['not_modeled']}；这些都只会让实际更慢。")
    add("")

    # ------------------------------------------------------------ 附录
    if S:
        add(f"## {SEC['scan']}、附录：需求—车数扫描明细\n")
        add(f"**默认条件（{ser0['road_speed']} m/s、每趟最多 {ser0['cap']} 单）下各门出车的车数，和车配够后的表现**\n")
        add("| 需求 单/小时 | " + " | ".join(gn[g] for g in GATES) + " | 出车合计 | 含备用 | 送达平均 | 九成订单在…内 | 一趟平均 | 单车运力 单/小时 |")
        add("|---|" + "---|" * (len(GATES) + 6))
        for p in ser0["points"]:
            add(f"| {p['demand']:.0f} | " + " | ".join(n_txt(p["gates"][g]["operating"]) for g in GATES)
                + f" | {n_txt(p['operating'])} | {n_txt(p['total'])} | {m(p['total_mean'])} | {m(p['total_p90'])} | {m(p['turn_mean'])} | {p['cap_cycle']:.1f} |")
        add("\n- 单车运力 = 一趟接一趟不停地跑时每台每小时送的单数（每趟单数 ÷ 一趟时长）。需求小的时候一趟常常装不满，所以运力低一些。")
        add("- 单个门的车数偶尔会随需求增加反而少 1 台，这是第三节说的 ±1 台波动，不是规律。")
        add("\n**四种条件的直线拟合，和车配够后的表现（范围 = 各需求点的最小–最大）**\n")
        add("| 条件 | 台数 ≈ | 每多 50 单/小时多几台（95% 置信区间） | 逐段实际 | 直线与逐点最多差 | 送达平均 | 九成订单在…内 | 一趟平均 | 单车运力 |")
        add("|---|---|---|---|---|---|---|---|---|")
        rng = lambda v, f: "—" if not [x for x in v if x is not None] else (
            f"{f(min(x for x in v if x is not None))}–{f(max(x for x in v if x is not None))}")
        for x in sorted(S["series"], key=lambda x: (x["cap"] != ser0["cap"], -x["road_speed"])):
            f = x["fit"]
            add(f"| {x['road_speed']} m/s、每趟最多 {x['cap']} 单 | "
                + (f"{f['intercept']:.1f} + {f['slope']:.3f} × 需求 | {f['per_50']:.1f}（{f['per_50_ci95'][0]:.1f}–{f['per_50_ci95'][1]:.1f}） | "
                   + (f"{f['step_50'][0]}–{f['step_50'][1]} 台" if f["step_50"] else "—") + f" | {f['resid_max']:.1f} 台 | " if f else "— | — | — | — | ")
                + f"{rng(x['total_mean'], m)} | {rng(x['total_p90'], m)} | {rng(x['turn_mean'], m)} | {rng(x['cap_cycle'], lambda v: f'{v:.1f}')} |")
        add(f"\n- 每个点都按同一标准配够了车，所以送达时间几乎不随需求变；它随行驶速度和每趟单数变。")
        add(f"- 扫描共 {S['simulations']} 次模拟"
            + ("，每个点的结果都和「按测算车队整体再跑一遍」核对一致。" if S["verified"] else "；有的点和整体复跑不一致，需要检查。"))
        if embed_figs:
            add(f"\n![图 7b 各门所需车数]({FIGS['scan_gates']})")
        add("")

    add(f"## {SEC['map']}、附录：地图与订单分布\n")
    us = site["unit_stats"]
    add(f"- {A['map_source']}。地图文件 `sim/maps/shuangqingyuan.json` 由 `tools/build_site_map.py` 生成，逐楼核对见 `sim/maps/src/核对表.md`。")
    add(f"- 用地范围：东西约 {site['extent_m']['east_west']} m，南北约 {site['extent_m']['north_south']} m。")
    add(f"- {A['floors_inferred']}；其余楼栋的层数是图上直接标的。")
    add(f"- 全小区接单的住户共 {site['households_total']} 户、{us['n']} 个单元。{A['no_order']}。")
    add("- 到站份额（= 片区户数 ÷ 全小区户数）：")
    add("")
    add("| 门站 | 楼栋 | 户数 | 到站份额 | 队友的规划权重（只作对照） |")
    add("|---|---|---|---|---|")
    for g in GATES:
        add(f"| {gn[g]} | {ids(site['gate_buildings'][g])} | {site['gate_households'][g]} | {pct(site['gate_share'][g], 1)} | {pct(site['gate_share_planned'][g])} |")
    add("")
    add(f"- 分单：{A['building_demand']}。{A['floors_rule']}。按户数加权，单元平均 {us['floors_mean']:.1f} 层，订单平均在 {us['order_floor_mean']:.1f} 层。")
    add(f"- 上路点到单元门：{A['unit_access']}。按户数加权，沿路偏移平均 {us['off_abs_mean_m']:.0f} m（最大 {us['off_abs_max_m']:.0f} m），"
        f"退距平均 {us['setback_mean_m']:.0f} m（{us['setback_range_m'][0]:.0f}–{us['setback_range_m'][1]:.0f} m）。")
    add("- 每栋楼只有一个上路点，朝门一侧的单元会被算成先到上路点再折回，行驶时间略偏长（逐单元的数见核对表第八节）。")
    add("- 门到各楼栋上路点的路程（米）：")
    for g in GATES:
        add(f"  - {gn[g]}：" + "，".join(f"{b} 号楼 {d}" for b, d in site["gate_to_building_m"][g].items()))
    add("")

    add(f"## {SEC['levels']}、附录：队友的三档需求 × 对应车队\n")
    add("存量车队 = 队友原方案的车数；沙盘测算车队 = 按第三节的标准配够的车数。\n")
    add("| 档位 | 需求 单/h | 车队（出车） | 总时长均值（95% 置信区间） | P50 | P90 | 一趟（完整周转） | 单车运力 单/h | 积压峰值 |")
    add("|---|---|---|---|---|---|---|---|---|")

    def level_row(key, lv, kind):
        s = sc[key]["overall"]
        c = (CI.get(key) or {}).get("total_mean") or {}
        ci_txt = f"（{c['ci95'][0] / 60:.1f}–{c['ci95'][1] / 60:.1f}）" if c.get("ci95") else ""
        add(f"| {M['levels'][lv]['name']}·{kind} | {M['levels'][lv]['demand']:.0f} | {s['fleet']}（{s['operating']}） | {m(s['total_mean'])}{ci_txt} | {m(s['total_p50'])} | {m(s['total_p90'])} | {m(s['turn_mean'])} | {s['cap_cycle']:.1f} | {s['queue_peak_mean']:.0f} 单 |")

    for lv in LEVELS:
        level_row(f"base_{lv}", lv, "存量车队")
    if fit:
        for lv in LEVELS:
            level_row(f"fitted_{lv}", lv, "沙盘测算车队")
    bad_lv = [lv for lv in LEVELS if not all(sc[f"base_{lv}"]["gates"][g]["adequate"] for g in GATES)]
    add("\n- 存量车队每站 1 台备用车不上线。"
        + ("三档存量车队都严重积压，总时长里绝大部分是排队等车位。" if len(bad_lv) == len(LEVELS) else
           "、".join(M["levels"][lv]["name"] for lv in bad_lv) + "档的存量车队不够用，总时长里绝大部分是排队等车位。" if bad_lv else
           "三档存量车队按标准都够用。"))
    add("- 总时长 = 骑手把外卖交到门站 → 机器人到达入户门外。积压峰值 = 高峰期门站里同时等车位的订单最多有几单（各种子平均）。\n")

    add(f"## {SEC['gates']}、附录：按门站（中位 {d_mid:.0f} 单/h）\n")
    add("| 门站 | 存量车队（出车） | 到站 单/h | 总时长均值 | P50 | P90 | 一趟 | 单车运力 | 接单位空缺 | 积压峰值 | 够用吗 | 测算车队 |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for g in GATES:
        b = mid["gates"][g]
        need = f"{fit['mid'][g]['operating']} 出车 + 1 备用" if fit else "—"
        add(f"| {gn[g]} | {b['fleet']}（{b['operating']}） | {b['orders_per_h']:.0f} | {m(b['total_mean'])} | {m(b['total_p50'])} | {m(b['total_p90'])} | {m(b['turn_mean'])} | {b['cap_cycle']:.1f} | {b['vacant_share'] * 100:.0f}% | {b['queue_peak_mean']:.0f} 单 | {'够' if b['adequate'] else '不够'} | {need} |")
    add("\n- 接单位空缺 = 高峰期两个接单位没有车可用的时间占比。空缺越高，说明车都在外面回不来。")
    add("- 存量车队在各门之间的分布和到站量对不上（车队是按规划权重分的，到站份额按户数）："
        + "；".join(f"{gn[g]}到站 {pct(site['gate_share'][g])}、车队占 {pct(lvm['fleet'][g] / n_mid)}" for g in GATES) + "。")
    if mid["undelivered"] > 0:
        add(f"- 存量车队下平均每晚有 {mid['undelivered']:.0f} 张高峰订单到 23:00 仍未送达，它们不计入上表的总时长，实际比表里更差。")
    if fit:
        add("- 配够车后各门总时长（中位）：" + "；".join(
            f"{gn[g]} 均值 {m(sc['fitted_mid']['gates'][g]['total_mean'])} / P90 {m(sc['fitted_mid']['gates'][g]['total_p90'])} 分钟" for g in GATES) + "。")
        add("- 三档测算车队（出车的车数，另加每站 1 台备用）：")
        for lv in LEVELS:
            tot = sum(fit[lv][g]["with_spare"] or 0 for g in GATES)
            add(f"  - {M['levels'][lv]['name']}：" + "、".join(f"{gn[g]} {n_txt(fit[lv][g]['operating'])}" for g in GATES)
                + f"；含备用共 {tot} 台（存量 {sum(M['levels'][lv]['fleet'].values())} 台）。")
        add("- 只按流量平衡算的下限（门需求 ÷ 模拟单车运力，向上取整，不含备用）：" + "、".join(
            f"{gn[g]} {math.ceil(M['levels']['mid']['demand'] * site['gate_share'][g] / mid['gates'][g]['cap_cycle'])}" for g in GATES)
            + "。低于这个数，积压只增不减。")
    add("")

    add(f"## {SEC['time']}、附录：时间花在哪\n")
    add(f"**一趟车（中位 {d_mid:.0f} 单/h，存量车队）**\n")
    add("| 分段 | 分钟 | 占比 |")
    add("|---|---|---|")
    segs = [("cyc_load", "站内装载等待"), ("cyc_drive", "去程行驶（含宅前路）"), ("cyc_indoor", "楼内（门禁、候梯、乘梯、走道）"),
            ("cyc_handover", "交付（取件或机械臂放置）"), ("cyc_return", "返站")]
    tot = sum(o[k] for k, _ in segs)
    for k, name in segs:
        add(f"| {name} | {m(o[k])} | {o[k] / tot * 100:.0f}% |")
    add(f"| **合计（完整周转）** | **{m(tot)}** | 队友假设 {t_assumed / 60:.1f} |")
    t_drive, t_in = o["cyc_drive"] + o["cyc_return"], o["cyc_indoor"] + o["cyc_handover"]
    add(f"\n- 每趟平均 {o['per_trip']:.2f} 单，行驶 {o['trip_dist_m']:.0f} m。行驶（去程 + 返站）{m(t_drive)} 分钟，楼内加交付 {m(t_in)} 分钟，"
        + (f"光是行驶就已超过 {t_assumed / 60:.0f} 分钟。" if t_drive > t_assumed else
           f"两项合计 {m(t_drive + t_in)} 分钟，{'已超过' if t_drive + t_in > t_assumed else '不到'} {t_assumed / 60:.0f} 分钟。"))
    add(f"- 楼内每单：上行候梯均值 {o['lift_wait_mean']:.0f} 秒，乘梯 {o['lift_ride_mean']:.0f} 秒，交付 {o['handover_mean']:.0f} 秒。")
    add(f"- 存量车队下，车一回站就有单在等，所以装载等待很短；车配够以后，车在站里等单的时间变长（第二节第 1 条里是 {m(H['load'])} 分钟）。" if H["scan"] else
        "- 存量车队下，车一回站就有单在等，所以装载等待很短。")
    add(f"- 一趟里楼内加交付占 {t_in / tot * 100:.0f}%，行驶占 {t_drive / tot * 100:.0f}%。车配够后订单几乎不排队，再加车不会更快；想再快或再省车，要动的是行驶速度、楼内候梯和每趟单数。\n")
    if fit:
        f = sc["fitted_mid"]["overall"]
        add(f"**一张订单（中位 {d_mid:.0f} 单/h，车队配够后）**\n")
        add("| 分段 | 分钟 |")
        add("|---|---|")
        for k, name in [("seg_queue", "排队等车位"), ("seg_cabin", "舱内等发车"), ("seg_drive", "院内行驶"),
                        ("seg_pre_indoor", "等同车前一单的楼内时间"), ("seg_indoor_up", "本单上楼（门禁、候梯、乘梯、走道）")]:
            add(f"| {name} | {m(f[k])} |")
        add(f"| **合计（总时长均值）** | **{m(f['total_mean'])}** |")
        add(f"\n- 到门后至交付完成再加约 {m(f['done_mean'] - f['total_mean'])} 分钟。\n")

    add(f"## {SEC['sens']}、附录：敏感性（中位 {d_mid:.0f} 单/h，存量 {n_mid} 台）\n")
    add("| 方案 | 总时长均值 | P90 | 完整周转 | 单车运力 单/h |")
    add("|---|---|---|---|---|")
    for k in ["base_mid"] + [x for x in sc if x.startswith("sens_")]:
        s = sc[k]["overall"]
        add(f"| {sc[k]['label']} | {m(s['total_mean'])} | {m(s['total_p90'])} | {m(s['turn_mean'])} | {s['cap_cycle']:.1f} |")
    helpers = [("sens_spare", "备用车上线"), ("sens_cap3", "三舱"), ("sens_lift05", "候梯减半")]
    saved = [name for k, name in helpers if all(sc[k]["gates"][g]["adequate"] for g in GATES)]
    add("\n- 备用车上线、三舱、候梯减半都有帮助，" + (f"其中{'、'.join(saved)}按标准已够用。" if saved else f"但都救不回 {n_mid} 台。"))
    add("- 三舱让每趟多带 1 单，周转变长，净运力从 "
        f"{o['cap_cycle']:.1f} 升到 {sc['sens_cap3']['overall']['cap_cycle']:.1f} 单/车·小时。")
    add("- 地图取自 CAD 总图，路程和楼层是量出来的，所以不做比例尺和楼层数的敏感性。\n")

    if W:
        gate_hdr = " / ".join(short(g) for g in GATES)
        rows = sorted(W["speeds"], key=lambda x: -x["road_speed"])
        add(f"## {SEC['speed']}、附录：中位需求下的行驶速度、组合方案，和 {n_mid} 台能接多少\n")
        add(f"> 默认行驶速度是 {v0} m/s（用户设定，处在文献有效速度范围的上沿，依据见第{SEC['basis']}节参数依据表）。"
            + "、".join(f"{x['road_speed']} m/s 是{x['role']}" for x in rows if x["key"] != "base_mid")
            + f"。主路和宅前路一起变，单元内 {A['speeds_mps']['unit']} m/s、门区 {A['speeds_mps']['crowd']} m/s 始终不变。\n")
        add(f"**1. 如果机器人更慢（中位 {d_mid:.0f} 单/h；前五列是存量 {n_mid} 台、出车 {o['operating']} 台时的结果）**\n")
        add(f"| 行驶速度 m/s | 完整周转 | 单车运力 单/h | 总时长均值 | P90 | 积压峰值 | 够用需要的车数（{gate_hdr}，各含 1 备用） | 合计 |")
        add("|---|---|---|---|---|---|---|---|")
        for x in rows:
            v = sc[x["key"]]["overall"]
            need = " / ".join("—" if x["need"][g]["fleet"] is None else str(x["need"][g]["fleet"] + 1) for g in GATES)
            add(f"| {x['road_speed']}（{x['role']}） | {m(v['turn_mean'])} | {v['cap_cycle']:.1f} | {m(v['total_mean'])} | {m(v['total_p90'])} | {v['queue_peak_mean']:.0f} 单 | {need} | {fleet_txt(x['need_total_with_spare'])} |")
        lo = sc[rows[-1]["key"]]["overall"]
        add(f"\n- 速度从 {rows[0]['road_speed']} 降到 {rows[-1]['road_speed']} m/s（慢了 {(1 - rows[-1]['road_speed'] / rows[0]['road_speed']) * 100:.0f}%），"
            f"周转长了 {(lo['turn_mean'] / o['turn_mean'] - 1) * 100:.0f}%。楼内时间和门区慢行不随行驶速度变，所以周转变化比速度变化小。")
        if all(not sc[x["key"]]["gates"][g]["adequate"] for x in rows for g in GATES):
            add(f"- 三档速度下，存量 {n_mid} 台都接不住 {d_mid:.0f} 单/h。")
        add("- 这里的够用车数来自车队规模扫描（每门 1–30 台逐一试），标准相同；其它需求下的车数见第二节对照表。\n")
        c = W["combo"]
        vc = sc[c["at_25"]]["overall"]
        add(f"**2. 组合方案：三舱都装外卖（每趟最多 {c['cap']} 单）+ 备用车上线（行驶速度仍是 {c['road_speed']} m/s）**\n")
        add(f"| 方案 | {n_mid} 台时总时长均值 | P90 | 完整周转 | 单车运力 单/h | 积压峰值 | 够用需要的车数（{gate_hdr}） | 合计 |")
        add("|---|---|---|---|---|---|---|---|")
        if fit:
            add(f"| 基准：2 单/趟、备用不上线 | {m(o['total_mean'])} | {m(o['total_p90'])} | {m(o['turn_mean'])} | {o['cap_cycle']:.1f} | {o['queue_peak_mean']:.0f} 单 | "
                + " / ".join(n_txt(fit['mid'][g]['with_spare']) for g in GATES) + f"（各含 1 备用） | {fleet_txt(fit_total)} |")
        add(f"| {c['label']} | {m(vc['total_mean'])} | {m(vc['total_p90'])} | {m(vc['turn_mean'])} | {vc['cap_cycle']:.1f} | {vc['queue_peak_mean']:.0f} 单 | "
            + " / ".join("—" if c['need'][g]['fleet'] is None else str(c['need'][g]['fleet']) for g in GATES)
            + f"（全部上线） | {fleet_txt(c['need_total'])} |")
        c_ok = all(sc[c["at_25"]]["gates"][g]["adequate"] for g in GATES)
        add(f"\n- 组合方案下 {n_mid} 台明显好转：总时长均值从 {m(o['total_mean'], 0)} 分钟降到 {m(vc['total_mean'], 0)} 分钟"
            + ("，按标准已够用。" if c_ok else "，但仍有积压，还不算够用。"))
        if fit_total and c["need_total"]:
            add(f"- 按同一标准，组合方案需要约 {c['need_total']} 台，比基准的 {fit_total} 台少 {fit_total - c['need_total']} 台。"
                f"它把备用车也算进出车的车里，故障和充电时没有顶班车；要保留每站 1 台备用，共 {c['need_total'] + len(GATES)} 台。"
                "大舱装外卖也要重新论证。\n")
        else:
            add("- 组合方案把备用车也算进出车的车里，故障和充电时没有顶班车；要保留每站 1 台备用，各门再加 1 台。\n")
        cs = W["capacity_search"]
        flow = cs["operating"] * o["cap_cycle"]
        r100 = next((x for x in cs["rows"] if x["demand"] == 100), None)
        add(f"**3. 反过来算：{n_mid} 台（各门车数按存量分配）能接住多少需求**\n")
        add("| 全社区需求 单/h | 总时长均值 | 排队等车位 P90 | 19:30 积压 | 四门都够用 |")
        add("|---|---|---|---|---|")
        for x in cs["rows"]:
            if x["demand"] <= 130 or x["demand"] == 200:
                add(f"| {x['demand']} | {m(x['total_mean'])} | {m(x['queue_p90'])} | {x['queue_at_peak_end']:.0f} 单 | {'是' if x['all_adequate'] else '否'} |")
        if cs["stable_demand"] and cs["first_overload"]:
            add(f"\n- 按「够用」标准，{n_mid} 台（出车 {cs['operating']} 台）能稳定接住约 **{cs['stable_demand']}–{cs['first_overload']} 单/h**，"
                f"约为中位需求的 {cs['stable_demand'] / d_mid * 100:.0f}%–{cs['first_overload'] / d_mid * 100:.0f}%。")
        elif cs["stable_demand"]:
            add(f"\n- 按「够用」标准，{n_mid} 台（出车 {cs['operating']} 台）在试过的需求范围内（到 {cs['stable_demand']} 单/h）都接得住。")
        else:
            add(f"\n- 按「够用」标准，{n_mid} 台（出车 {cs['operating']} 台）在试过的最低需求 {cs['rows'][0]['demand']} 单/h 下也不够用。")
        add(f"- 只看流量平衡的上限是 {cs['operating']} 台 × {o['cap_cycle']:.1f} 单 ≈ {flow:.0f} 单/h；车次和订单到达都有波动，稳定接住的需求明显低于这个数。"
            + (f"到 100 单/h 时排队 P90 已是 {m(r100['queue_p90'], 0)} 分钟。" if r100 else ""))
        low = cs["rows"][0]
        low_short = [g for g in GATES if not low["gates_adequate"][g]]
        if low_short and len(low_short) < len(GATES):
            add(f"- {low['demand']} 单/h 时不够用的只有"
                + "、".join(f"{gn[g]}（出车 {mid['gates'][g]['operating']} 台，到站份额 {pct(site['gate_share'][g])}）" for g in low_short)
                + "：车是按规划权重分的，和按户数算的到站量对不上。")
        add("")

    src = sc["fitted_mid"] if fit else mid
    add(f"## {SEC['bld']}、附录：按楼栋（{src['label']}）\n")
    add("| 楼栋 | 门站 | 门到楼 m | 单数 | 总时长均值 | P50 | P90 |")
    add("|---|---|---|---|---|---|---|")
    for bid, b in src["buildings"].items():
        add(f"| {bid} 号楼 | {gn[b['gate']]} | {site['gate_to_building_m'][b['gate']][bid]} | {b['n']} | {m(b['total_mean'])} | {m(b['total_p50'])} | {m(b['total_p90'])} |")
    far = max(src["buildings"].items(), key=lambda kv: kv[1]["total_mean"])
    near = min(src["buildings"].items(), key=lambda kv: kv[1]["total_mean"])
    add(f"\n- 最慢 {far[0]} 号楼（均值 {m(far[1]['total_mean'])} 分钟），最快 {near[0]} 号楼（{m(near[1]['total_mean'])} 分钟）。差距来自门到楼的路程和楼层数（层数越高，乘梯越久）。")
    add(f"- {ids(site['no_order_buildings'])} 号楼不接外卖订单，不在表里。\n")

    add(f"## {SEC['basis']}、附录：数据来源与全部假设\n")
    add("**来自 CAD 总图（量出来的，不是假设）**")
    add(f"- {A['map_source']}。")
    add(f"- {A['floors_inferred']}（推算依据见核对表）。")
    add("\n**来自队友存量测算**")
    add("- 晚高峰需求低 / 中 / 高 = " + " / ".join(f"{M['levels'][lv]['demand']:.0f}" for lv in LEVELS) + " 单/h。")
    add("- 车队" + "、".join(
        f"{M['levels'][lv]['name'][0]} {sum(M['levels'][lv]['fleet'].values())}（{'/'.join(str(M['levels'][lv]['fleet'][g]) for g in GATES)}）"
        for lv in LEVELS) + "，顺序为" + " / ".join(short(g) for g in GATES) + "，每站含 1 台备用。")
    add("- 规划时四个门的权重：" + "、".join(f"{gn[g]} {pct(site['gate_share_planned'][g])}" for g in GATES) + "。沙盘不用它，只作对照。")
    add(f"- 待验证：2 单/趟、周转 {A['teammate']['turnaround_s'] / 60:.0f} 分钟、{A['teammate']['capacity_per_h']:.0f} 单/车·小时。")
    add("\n**来自最终汇报稿**")
    add(f"- 速度：单元内 {A['speeds_mps']['unit']} m/s，人多处 {A['speeds_mps']['crowd']} m/s。汇报稿的道路 0.8 m/s 没有沿用，见下面「用户设定」。")
    add(f"- 每站 6 泊位，同时 {A['slots']} 台接单中；收到第一单后最多等 {A['max_wait_s'] / 60:.0f} 分钟，舱满或到时即发车；一台离站，待命车补位。")
    add(f"- 一单一舱、不混舱；基准每趟最多 {A['cap']} 单（两个小舱），大舱装外卖作敏感性。")
    add("- 居民先乘梯；送到入户门外；无人在家由机械臂放门口，不带回。")
    add("\n**用户设定**")
    add("- 楼栋分区固定：" + "；".join(f"{gn[g]} {ids(site['gate_buildings'][g])}" for g in GATES) + "。")
    add(f"- {A['gate_share']}。")
    add(f"- {A['building_demand']}。{A['no_order']}。")
    add(f"- 院内行驶速度：主路 {A['speeds_mps']['road']} m/s、宅前路 {A['speeds_mps']['path']} m/s（两个参数可分开调）。在文献范围内，依据见下面的参数依据表。")
    add("\n**本沙盘自行设定（无实测，均可在页面或 `sim/config.py` 调）**")
    add(f"- 时间：{A['window']}。需求强度：{A['demand_profile']}。到站服从泊松过程。")
    add(f"- 人多处的范围：{A['crowd_zone']}；其余主路按 {A['speeds_mps']['road']} m/s、宅前路按 {A['speeds_mps']['path']} m/s。")
    add(f"- 骑手交件每单 {A['load_s']:.0f} 秒。装舱时优先放进顺路的那台车。多单按总行驶时间最短排序，并列时近的先送。")
    add(f"- 楼栋入口：{A['unit_access']}。")
    add(f"- 楼层：{A['floors_rule']}。")
    lf = A["lift"]
    add(f"- 电梯：上行候梯均值 {lf['wait_up_mean_s']:.0f} 秒（三角分布，{lf['wait_shape'][0]}–{lf['wait_shape'][2]} 倍均值），下行为上行的 {lf['wait_down_ratio']} 倍；开关门 {lf['door_s']:.0f} 秒，每层 {lf['per_floor_s']} 秒，每层有 {lf['stop_p'] * 100:.0f}% 概率中途停 {lf['stop_s']:.0f} 秒。")
    add(f"- 单元门禁 {A['door_s']:.0f} 秒；门厅 {A['lobby_m']:.0f} m、楼层走道 {A['corridor_m']:.0f} m。")
    add(f"- 交付：住户在家 {A['handover_s'][0]:.0f}–{A['handover_s'][2]:.0f} 秒（众数 {A['handover_s'][1]:.0f}）；无人在家比例 {A['absent_p'] * 100:.0f}%，固定 {A['absent_s']:.0f} 秒放置完毕。")
    add(f"- 备用车：{A['spare']}。")
    add(f"- 未建模：{A['not_modeled']}。这些都只会让实际更慢。")
    add("")
    if A.get("basis"):
        add("**参数依据表**\n")
        add("每个参数标一类依据：**文献**（有论文或报告）、**厂商参数**（产品公开规格）、**假设·需实测**（没有可靠出处，要到现场测）。标「待核对」的出处还没有核对原文，不能当定论引用。\n")
        add("| 参数 | 取值 | 依据类别 | 怎么读 |")
        add("|---|---|---|---|")
        for b in A["basis"]:
            add(f"| {b['param']} | {b['value']} | {b['tag']} | {b['reading']} |")
        add("\n出处：\n")
        for b in A["basis"]:
            if not b["sources"]:
                add(f"- **{b['param']}**：无出处。")
                continue
            add(f"- **{b['param']}**")
            for x in b["sources"]:
                st = "" if x["status"] == "已核对" else f"【{x['status']}】"
                add(f"  - 〔{x['kind']}〕{st}{x['ref']}：{x['finding']}")
        add("")

    add(f"## {SEC['files']}、附录：文件与复现\n")
    add("- `results.json`：全部方案、按门、按楼栋、车队规模扫描；另有 `demand_scan`（需求—车数扫描）、`seed_ci`（各方案在种子之间的波动和置信区间）、"
        "`fleet_robustness`（换一组种子重算的车数）、`criterion`（够用的标准）。")
    add(f"- `图1_真实总图沙盘运行截图.png`（存量 {n_mid} 台）、`图1b_真实总图沙盘_配足车队.png`（配足车队）、`" + "`、`".join(FIGS.values()) + "`。")
    add("- 图 2–7b 由脚本生成，每张另存一份同名 `.svg`（矢量，放大不糊，文字已转成曲线）。图 1、图 1b 是页面截图，不由脚本生成；改了默认参数或换了地图后要重新截。")
    add("- 复现：在仓库根目录运行")
    add(f"  - `.venv/bin/python -X utf8 -m sim.lastmile`（本次用时 {M['elapsed_s']:.0f} 秒；`--no-scan` 跳过需求—车数扫描，`--no-sweep` 跳过车队规模扫描）"
        if M.get("elapsed_s") else "  - `.venv/bin/python -X utf8 -m sim.lastmile`")
    add("  - `.venv/bin/python -X utf8 -m sim.lastmile_report`")
    add("  - `.venv/bin/python -X utf8 -m sim.server` 后打开 http://127.0.0.1:8000 看实时沙盘。")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 图
def make_figs(R: dict, out: Path, svg: bool = True):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    have = {f.name for f in font_manager.fontManager.ttflist}
    fonts = [f for f in ("PingFang SC", "Hiragino Sans GB", "Heiti TC", "STHeiti", "Songti SC",
                         "Arial Unicode MS", "Microsoft YaHei", "SimHei", "Noto Sans CJK SC") if f in have]
    plt.rcParams.update({
        "font.sans-serif": fonts + ["DejaVu Sans"], "font.family": "sans-serif",
        "axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": GRAY, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
        "axes.titlesize": 15, "axes.titleweight": "bold", "axes.titlepad": 14,
        "axes.labelsize": 11.5, "xtick.labelsize": 11, "ytick.labelsize": 11,
        "legend.frameon": False, "legend.fontsize": 10.5, "figure.dpi": 100, "savefig.dpi": 200,
        "axes.grid": True, "grid.color": "#ECECEC", "grid.linewidth": 0.8, "axes.axisbelow": True,
        "svg.fonttype": "path", "svg.hashsalt": "lastmile"})
    M, sc = R["meta"], R["scenarios"]
    gn = M["site"]["gate_name"]
    GATES = gate_order(R)
    mid, fit = sc["base_mid"], R.get("fitted_fleet")
    d_mid = M["levels"]["mid"]["demand"]
    note = f"{len(M['seeds'])} 个随机种子合并 · 统计 18:00–19:30 到站订单 · 路程和楼层取自 CAD 总图 · 楼内时间与行驶速度为假设"

    def finish(fig, name, y=-0.04):
        fig.text(0.012, y, note, fontsize=8.5, color=GRAY, ha="left", va="top")
        fig.savefig(out / name, bbox_inches="tight", facecolor="white", pad_inches=0.25)
        if svg:      # 同名矢量版，给展板用；不写日期，重跑同样的数据得到同样的文件
            fig.savefig((out / name).with_suffix(".svg"), bbox_inches="tight", facecolor="white", pad_inches=0.25,
                        metadata={"Date": None})
        plt.close(fig)

    # ---- 图 2：各门配送时长分布 ----
    cases = [("存量车队", mid, GRAY, GRAY_2)] + ([("沙盘测算车队", sc["fitted_mid"], PURPLE, PURPLE_4)] if fit else [])
    fig, axes = plt.subplots(1, len(cases), figsize=(11.5, 4.9), gridspec_kw=dict(wspace=0.22))
    axes = [axes] if len(cases) == 1 else list(axes)
    for ax, (name, s, c, c2) in zip(axes, cases):
        for i, g in enumerate(GATES):
            b = {k: v / 60 for k, v in s["gates"][g]["total_box"].items()}
            ax.plot([i, i], [b["p5"], b["p95"]], color=c, lw=1.6, zorder=2)
            ax.add_patch(plt.Rectangle((i - 0.28, b["p25"]), 0.56, b["p75"] - b["p25"], fc=c2, ec=c, lw=1.6, zorder=3))
            ax.plot([i - 0.28, i + 0.28], [b["p50"], b["p50"]], color=c, lw=2.6, zorder=4)
            ax.plot(i, b["mean"], "o", color="white", mec=c, mew=1.8, ms=7, zorder=5)
            ax.annotate(f"均值 {b['mean']:.1f}", (i, b["p95"]), xytext=(0, 7), textcoords="offset points",
                        ha="center", fontsize=10, color=INK)
        ax.set_xticks(range(len(GATES)), [f"{gn[g]}\n{s['gates'][g]['fleet']} 台" for g in GATES])
        ax.set_xlim(-0.6, len(GATES) - 0.4)
        ax.set_ylim(0, None)
        ax.margins(y=0.14)
        ax.grid(axis="x", visible=False)
        ax.set_title(f"{name} · 共 {s['overall']['fleet']} 台", fontsize=12.5, fontweight="normal", pad=8)
    axes[0].set_ylabel("门站 → 入户门外（分钟）")
    fig.suptitle(f"各门配送时长分布 · 中位需求 {d_mid:.0f} 单/h", fontsize=15, fontweight="bold", x=0.012, ha="left", y=1.03)
    fig.text(0.988, -0.04, "箱体 P25–P75，横线 P50，须线 P5–P95，圆点均值", fontsize=8.5, color=GRAY, ha="right", va="top")
    finish(fig, FIGS["dist"])

    # ---- 图 3：周转时间分段 ----
    segs = [("cyc_load", "站内装载等待", PURPLE_4), ("cyc_drive", "去程行驶", PURPLE_2),
            ("cyc_indoor", "楼内（候梯 / 乘梯 / 走道）", PURPLE), ("cyc_handover", "交付", GRAY),
            ("cyc_return", "返站", PURPLE_3)]
    rows = [("全社区", mid["overall"])] + [(gn[g], mid["gates"][g]) for g in GATES]
    fig, ax = plt.subplots(figsize=(11.5, 4.6))
    ys = list(range(len(rows)))[::-1]
    left = [0.0] * len(rows)
    for k, name, c in segs:
        vals = [r[1][k] / 60 for r in rows]
        ax.barh(ys, vals, left=left, color=c, height=0.56, label=name, edgecolor="white", linewidth=1.2)
        for y, l, v in zip(ys, left, vals):
            if v >= 1.0:
                ax.text(l + v / 2, y, f"{v:.1f}", ha="center", va="center", fontsize=10,
                        color="white" if c in (PURPLE, PURPLE_2, GRAY) else INK)
        left = [l + v for l, v in zip(left, vals)]
    for y, l in zip(ys, left):
        ax.text(l + 0.35, y, f"{l:.1f} 分钟", va="center", fontsize=11, fontweight="bold", color=INK)
    ax.axvline(12, color=INK, lw=1.4, ls=(0, (4, 3)))
    ax.text(12.25, len(rows) - 0.42, "队友假设 12 分钟", ha="left", va="bottom", fontsize=10.5, color=INK)
    ax.set_yticks(ys, [r[0] for r in rows])
    ax.set_xlim(0, max(left) * 1.14)
    ax.set_ylim(-0.6, len(rows) - 0.1)
    ax.set_xlabel("一趟完整周转（分钟）：收到第一单 → 回到门站")
    ax.grid(axis="y", visible=False)
    ax.legend(ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.17), handlelength=1.2, columnspacing=1.6)
    ax.set_title(f"周转时间分段 · 沙盘模拟 {mid['overall']['turn_mean'] / 60:.1f} 分钟，单车 {mid['overall']['cap_cycle']:.1f} 单/小时", loc="left")
    finish(fig, FIGS["turn"], -0.14)

    # ---- 图 4：三档车队对比 ----
    fig, ax = plt.subplots(figsize=(11.5, 4.9))
    groups = [("存量车队", "base_", GRAY_2, GRAY)] + ([("沙盘测算车队", "fitted_", PURPLE, PURPLE)] if fit else [])
    wbar = 0.36
    for j, (name, key, c, ec) in enumerate(groups):
        for i, lv in enumerate(LEVELS):
            s = sc[key + lv]["overall"]
            x = i + (j - (len(groups) - 1) / 2) * (wbar + 0.04)
            mean, p90 = s["total_mean"] / 60, s["total_p90"] / 60
            ax.bar(x, mean, wbar, color=c, edgecolor=ec, linewidth=1.2, label=name if i == 0 else None, zorder=3)
            ax.plot([x - wbar / 2 + 0.03, x + wbar / 2 - 0.03], [p90, p90], color=INK, lw=2, zorder=4,
                    label="P90" if (i == 0 and j == 0) else None)
            ax.plot([x, x], [mean, p90], color=INK, lw=0.9, zorder=4)
            ax.text(x, p90 + 2.5, f"均值 {mean:.0f}\nP90 {p90:.0f}", ha="center", va="bottom", fontsize=10, color=INK)
            ax.text(x, -0.035, f"{s['fleet']} 台", ha="center", va="top", fontsize=10.5, color=ec if ec != GRAY else INK,
                    transform=ax.get_xaxis_transform(), fontweight="bold")
    ax.set_xticks(range(len(LEVELS)), [f"\n{M['levels'][lv]['name']}需求 {M['levels'][lv]['demand']:.0f} 单/h" for lv in LEVELS])
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel("门站 → 入户门外（分钟）")
    ax.set_ylim(0, max(sc["base_" + lv]["overall"]["total_p90"] for lv in LEVELS) / 60 * 1.22)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.18))
    all_short = all(not sc["base_" + lv]["gates"][g]["adequate"] for lv in LEVELS for g in GATES)
    ax.set_title(("三档需求 × 车队：存量车队严重积压" if all_short else "三档需求 × 车队：存量车队 vs 沙盘测算车队") + (
        f"，配够后约 {sc['fitted_mid']['overall']['total_mean'] / 60:.0f} 分钟送到门口" if fit else ""), loc="left")
    finish(fig, FIGS["levels"], -0.14)

    # ---- 图 5：各门车队规模与排队 ----
    if fit:
        fig, axes = plt.subplots(1, 4, figsize=(12.5, 3.9), sharey=True, gridspec_kw=dict(wspace=0.08))
        for ax, g in zip(axes, GATES):
            sw = R["sweep"]["mid"][g]
            need, have_n = fit["mid"][g]["operating"], mid["gates"][g]["operating"]
            xmax = need + 5
            xs = [x["operating"] for x in sw if x["operating"] <= xmax and x["queue_p90"] is not None]
            ys = [min(60.0, x["queue_p90"] / 60) for x in sw if x["operating"] <= xmax and x["queue_p90"] is not None]
            ax.plot(xs, ys, color=PURPLE, lw=2.2, zorder=3)
            ax.axhline(2, color=GRAY, lw=1, ls=(0, (4, 3)))
            for xv, c, txt, dy, ha in ((have_n, GRAY, f"存量 {have_n} 台", 0.80, "left"),
                                       (need, PURPLE, f"够用 {need} 台", 0.62, "right")):
                ax.axvline(xv, color=c, lw=1.2, ls=":")
                ax.text(xv + (0.3 if ha == "left" else -0.3), 60 * dy, txt, color=c if c != GRAY else INK,
                        fontsize=10.5, va="center", ha=ha, fontweight="bold", zorder=6,
                        bbox=dict(fc="white", ec="none", pad=1.5, alpha=0.9))
            ax.set_title(f"{gn[g]} · {M['levels']['mid']['demand'] * M['site']['gate_share'][g]:.0f} 单/h", fontsize=12, fontweight="normal", pad=8)
            ax.set_xlim(1, xmax)
            ax.set_ylim(0, 62)
            ax.set_xlabel("运营车数（不含备用）")
        axes[0].set_ylabel("排队等车位 P90（分钟，60 封顶）")
        axes[0].text(1.3, 3.2, "判据 2 分钟", fontsize=9, color=GRAY)
        fig.suptitle(f"每个门要几台车才不排队 · 中位需求 {d_mid:.0f} 单/h", fontsize=15, fontweight="bold", x=0.012, ha="left", y=1.04)
        finish(fig, FIGS["sweep"], -0.08)

    if R.get("whatif"):
        fig_whatif(R, out, plt, finish)
    if (R.get("demand_scan") or {}).get("series"):
        fig_scan(R, out, plt, svg)


def fig_whatif(R, out, plt, finish):
    """图 6：行驶速度与装载敏感性。"""
    sc, W, fit = R["scenarios"], R["whatif"], R.get("fitted_fleet")
    base = sc["base_mid"]["overall"]
    combo = W["combo"]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.6), gridspec_kw=dict(wspace=0.34, width_ratios=[1.0, 1.25, 1.25]))
    # 速度从默认到慢排；默认用深紫，越慢越浅
    sp = sorted(W["speeds"], key=lambda x: -x["road_speed"])
    cols = [PURPLE, PURPLE_2, PURPLE_3, PURPLE_4][:len(sp)]
    tick = [f"{x['road_speed']}\n{x['role']}" for x in sp]
    # (a) 周转 vs 行驶速度
    ax = axes[0]
    for i, x in enumerate(sp):
        o = sc[x["key"]]["overall"]
        t = o["turn_mean"] / 60
        ax.bar(i, t, 0.62, color=cols[i], zorder=3)
        ax.text(i, t + 0.5, f"{t:.1f}", ha="center", va="bottom", fontsize=11, color=INK, fontweight="bold")
        ax.text(i, t / 2 + 6, f"{o['cap_cycle']:.1f}\n单/h", ha="center", va="center", fontsize=9.5,
                color="white" if cols[i] in (PURPLE, PURPLE_2) else INK)
    ax.axhline(12, color=INK, lw=1.3, ls=(0, (4, 3)), zorder=4)
    ax.text(-0.45, 10.2, "假设 12 分钟", ha="left", fontsize=9.5, color="white",
            bbox=dict(fc=INK, ec="none", pad=2), zorder=6)
    ax.set_xticks(range(len(sp)), tick)
    ax.set_xlabel("行驶速度（m/s）")
    ax.set_ylabel("完整周转（分钟）")
    ax.set_ylim(0, max(sc[x["key"]]["overall"]["turn_mean"] for x in sp) / 60 * 1.15)
    ax.set_title("周转（柱顶）与单车运力（柱内）", fontsize=12.5, fontweight="normal", pad=8)
    # (b) 25 台时的总时长
    ax = axes[1]
    items = [(tick[i], sc[x["key"]]["overall"], cols[i], None) for i, x in enumerate(sp)]
    items.append((f"{combo['road_speed']}\n组合", sc[combo["at_25"]]["overall"], PURPLE, "//"))
    for i, (name, o, c, hatch) in enumerate(items):
        mean, p90 = o["total_mean"] / 60, o["total_p90"] / 60
        ax.bar(i, mean, 0.62, color=c, zorder=3, hatch=hatch, edgecolor="white", linewidth=0)
        ax.plot([i - 0.25, i + 0.25], [p90, p90], color=INK, lw=2, zorder=4)
        ax.plot([i, i], [mean, p90], color=INK, lw=0.9, zorder=4)
        ax.text(i, p90 + 2.5, f"{mean:.0f}", ha="center", va="bottom", fontsize=10.5, color=INK, fontweight="bold")
    ax.axvline(len(sp) - 0.5, color=GRAY_2, lw=1)
    ax.set_xticks(range(len(items)), [n for n, _, _, _ in items])
    ax.set_xlabel("行驶速度（m/s）｜组合 = 三舱 + 备用车上线")
    ax.set_ylabel("门站 → 入户门外（分钟）")
    ax.set_ylim(0, max(o["total_p90"] for _, o, _, _ in items) / 60 * 1.12)
    ax.set_title("存量 25 台时的总时长（横线 = P90）", fontsize=12.5, fontweight="normal", pad=8)
    # (c) 够用需要的车数
    ax = axes[2]
    need = [(tick[i], x["need_total_with_spare"], cols[i], None) for i, x in enumerate(sp)]
    need.append((f"{combo['road_speed']}\n组合", combo["need_total"], PURPLE, "//"))
    need = [x for x in need if x[1] is not None]
    for i, (name, n, c, hatch) in enumerate(need):
        ax.bar(i, n, 0.62, color=c, zorder=3, hatch=hatch, edgecolor="white", linewidth=0)
        ax.text(i, n + 1.2, f"{n} 台", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=INK)
    ax.axhline(25, color=INK, lw=1.3, ls=(0, (4, 3)), zorder=4)
    ax.text(-0.45, 21.2, "存量 25 台", ha="left", fontsize=9.5, color="white",
            bbox=dict(fc=INK, ec="none", pad=2), zorder=6)
    ax.axvline(len(sp) - 0.5, color=GRAY_2, lw=1)
    ax.set_xticks(range(len(need)), [n for n, _, _, _ in need])
    ax.set_xlabel("前三柱含每站 1 台备用｜组合不含备用")
    ax.set_ylabel("够用需要的车队（台）")
    ax.set_ylim(0, max(n for _, n, _, _ in need) * 1.22)
    ax.set_title("够用需要多少台", fontsize=12.5, fontweight="normal", pad=8)
    for ax in axes:
        ax.grid(axis="x", visible=False)
        ax.tick_params(axis="x", length=0)
    fig.suptitle("行驶速度与装载敏感性 · 中位需求 200 单/h", fontsize=15, fontweight="bold", x=0.012, ha="left", y=1.04)
    fig.text(0.012, -0.145, W["note"], fontsize=8.5, color=GRAY, ha="left", va="top")
    finish(fig, FIGS["whatif"], -0.10)


def fig_scan(R, out, plt, svg=True):
    """图 7：需求量—所需车数（默认速度主线、慢速带、三舱线、默认需求与队友三档）；图 7b：默认条件下各门的车数。"""
    S, M = R["demand_scan"], R["meta"]
    gn, GATES = M["site"]["gate_name"], gate_order(R)
    fit, C = R.get("fitted_fleet"), R.get("criterion")
    base = next(x for x in S["series"] if x["key"] == S["default_key"])
    nan = float("nan")
    ys = lambda x: [nan if v is None else v for v in x["total"]]
    speeds = sorted((x for x in S["series"] if x["cap"] == base["cap"]), key=lambda x: x["road_speed"])   # 慢 → 快
    other = [x for x in S["series"] if x["cap"] != base["cap"]]
    xs = base["demand"]
    d0 = min(xs, key=lambda d: abs(d - S["default_demand"]))
    n0 = base["total"][xs.index(d0)]
    f0 = base["fit"]
    ymax = max(v for x in S["series"] for v in x["total"] if v is not None)
    rob = {r["demand"]: r for r in (R.get("fleet_robustness") or {}).get("rows", []) if r.get("range")}
    spread = max((max(abs(r["range"][0] - r["all"]["total"]), abs(r["range"][1] - r["all"]["total"]))
                  for r in rob.values() if r["all"]["total"] is not None), default=None)
    foot = [f"{len(S['seeds'])} 套随机订单各模拟一晚后合并 · 统计 18:00–19:30 交到门站的订单 · 路程和楼层取自 CAD 总图 · 楼内时间与行驶速度为假设"]
    if C:
        foot.append(f"车数 = 让九成订单等车位不超过 {C['queue_p90_max_s'] / 60:.0f} 分钟、高峰结束时积压不超过 {C['queue_at_peak_end_max']:.0f} 单的最少台数，"
                    f"另加每个门 {C['spare_per_gate']} 台备用" + (f" · {len(rob)} 个需求点换一组随机订单重算，总车数相差不超过 {spread} 台" if spread else ""))

    def save(fig, name, y):
        fig.text(0.012, y, "\n".join(foot), fontsize=9, color=GRAY_DARK, ha="left", va="top", linespacing=1.6)
        fig.savefig(out / name, bbox_inches="tight", facecolor="white", pad_inches=0.25)
        if svg:
            fig.savefig((out / name).with_suffix(".svg"), bbox_inches="tight", facecolor="white", pad_inches=0.25,
                        metadata={"Date": None})
        plt.close(fig)

    # ---------------- 图 7 ----------------
    fig, ax = plt.subplots(figsize=(11.5, 6.4))
    if len(speeds) > 1:
        ax.fill_between(xs, ys(speeds[-1]), ys(speeds[0]), color=PURPLE_4, alpha=0.75, lw=0, zorder=1)
    ends = []                                             # 右端直接标注：(末端 y, 文字, 颜色, 线型)
    for x in speeds:
        main = x["key"] == base["key"]
        slowest = x is speeds[0] and not main
        col = PURPLE if main else (PURPLE_3 if slowest else PURPLE_2)
        ax.plot(xs, ys(x), color=col, lw=3.2 if main else 1.8, zorder=5 if main else 3, solid_capstyle="round",
                marker="o" if main else None, ms=6.5, mfc=PURPLE, mec="white", mew=1.4)
        ends.append((x["total"][-1], f"{x['road_speed']} m/s（{x['role']}）", col, "-"))
    for x in other:
        ax.plot(xs, ys(x), color=GRAY_DARK, lw=2, ls=(0, (5, 2.5)), zorder=4)
        ends.append((x["total"][-1], f"{x['road_speed']} m/s，每趟装 {x['cap']} 单", GRAY_DARK, "--"))
    # 右端标注：按 y 排开，至少隔 gap，避免相撞
    ends = sorted((e for e in ends if e[0] is not None), key=lambda e: e[0])
    gap, pos = ymax * 0.062, []
    for e in ends:
        pos.append(max(e[0], pos[-1] + gap) if pos else e[0])
    span = xs[-1] - xs[0]
    x_lab = xs[-1] + span * 0.055
    for (y, txt, col, ls), yl in zip(ends, pos):
        ax.plot([xs[-1] + span * 0.012, x_lab - span * 0.008], [y, yl], color=col, lw=1.6, ls=ls, clip_on=False, zorder=3)
        ax.text(x_lab, yl, txt, ha="left", va="center", fontsize=12, color=INK, clip_on=False)
    ax.text(x_lab, pos[-1] + gap * 1.15, "机器人行驶速度", ha="left", va="center", fontsize=11, color=GRAY_DARK, clip_on=False)

    # 队友三档：原方案的车数（灰方块）→ 模拟需要的车数（菱形），竖线是差距
    if fit:
        side = {"low": ("left", 1), "mid": ("left", 1), "high": ("right", -1)}
        for lv in LEVELS:
            info = M["levels"][lv]
            if not all(fit[lv][g]["with_spare"] for g in fit[lv]):
                continue
            need, plan, dem = sum(fit[lv][g]["with_spare"] for g in fit[lv]), sum(info["fleet"].values()), info["demand"]
            ax.plot([dem, dem], [plan, need], color=GRAY, lw=1.3, zorder=2)
            ax.plot(dem, plan, "s", ms=8.5, mfc=GRAY, mec="white", mew=1.2, zorder=6)
            ax.plot(dem, need, "D", ms=9, mfc="white", mec=INK, mew=1.8, zorder=7)
            ha, sg = side[lv]
            ax.annotate(f"队友{info['name']} {dem:.0f} 单/小时\n原方案 {plan} 台，需要 {need} 台", (dem, plan),
                        xytext=(sg * 9, -3), textcoords="offset points", ha=ha, va="top", fontsize=11, color=INK,
                        linespacing=1.45)
    # 默认需求
    if n0 is not None:
        ax.plot(d0, n0, "o", ms=14, mfc=PURPLE, mec="white", mew=2.2, zorder=8)
        ax.annotate(("默认 " if d0 == S["default_demand"] else "") + f"{d0:.0f} 单/小时：{n0} 台", (d0, n0), xytext=(d0 - span * 0.03, n0 + ymax * 0.26),
                    ha="center", va="bottom", fontsize=13, fontweight="bold", color=INK,
                    arrowprops=dict(arrowstyle="-", color=INK, lw=1.1, shrinkB=8))
    tips = []
    if f0:
        tips.append(f"粗线（默认速度）：台数 ≈ {f0['intercept']:.0f} + {f0['slope']:.2f} × 每小时单数")
    if len(speeds) > 1:
        tips.append("紫色带：机器人更慢时要多出来的车")
    if fit:
        tips.append("方块 → 菱形：队友原方案的车数 → 模拟算出需要的车数")
    ax.text(0.03, 0.965, "\n".join(tips), transform=ax.transAxes, ha="left", va="top", fontsize=11.5, color=INK,
            linespacing=1.7)
    ax.set_xlim(xs[0] - span * 0.04, xs[-1] + span * 0.03)
    ax.set_ylim(0, ymax * 1.12)
    ax.set_xticks(xs if len(xs) <= 6 else [d for d in xs if d % 50 == 0] or xs)
    ax.tick_params(labelsize=12)
    ax.set_xlabel("晚高峰需求（单/小时）", fontsize=13)
    ax.set_ylabel("需要的机器人（台，含每个门 1 台备用）", fontsize=13)
    ax.set_title((f"每小时 {d0:.0f} 单要 {n0} 台机器人" if n0 is not None else "需求越大，要的车越多")
                 + (f"，每多 50 单约多 {f0['per_50']:.0f} 台" if f0 else ""), loc="left", fontsize=17)
    save(fig, FIGS["scan"], -0.02)

    # ---------------- 图 7b ----------------
    pick = [i for i, d in enumerate(xs) if d % 50 == 0]
    pick = pick if len(pick) >= 3 else list(range(len(xs)))
    pick = [i for i in pick if base["total"][i] is not None]
    fig, ax = plt.subplots(figsize=(11.5, 5.6))
    bottom = [0.0] * len(pick)
    layers = [(gn[g], [base["operating_by_gate"][g][i] for i in pick], GATE_RAMP[j % len(GATE_RAMP)], "white" if j < 2 else INK)
              for j, g in enumerate(GATES)]
    n_spare = [base["total"][i] - base["operating"][i] for i in pick]
    layers.append((f"备用（每个门 {C['spare_per_gate'] if C else 1} 台，不出车）", n_spare, GRAY_2, INK))
    mids = []
    for name, vals, col, tcol in layers:
        ax.bar(range(len(pick)), vals, 0.62, bottom=bottom, color=col, edgecolor="white", linewidth=2, zorder=3)
        for j, (b, v) in enumerate(zip(bottom, vals)):
            if v >= ymax * 0.035:
                ax.text(j, b + v / 2, f"{v}", ha="center", va="center", fontsize=12, color=tcol, zorder=4)
        mids.append((bottom[-1] + vals[-1] / 2, name))
        bottom = [b + v for b, v in zip(bottom, vals)]
    for j, tot in enumerate(bottom):
        ax.text(j, tot + ymax * 0.02, f"{tot:.0f} 台", ha="center", va="bottom", fontsize=13, fontweight="bold", color=INK)
    for y, name in mids:                                  # 右侧直接标出每一层是哪个门
        ax.text(len(pick) - 1 + 0.42, y, name, ha="left", va="center", fontsize=12, color=INK, clip_on=False)
    ax.set_xticks(range(len(pick)), [f"{xs[i]:.0f}" for i in pick])
    ax.tick_params(axis="x", length=0, labelsize=12)
    ax.tick_params(axis="y", labelsize=12)
    ax.set_xlim(-0.6, len(pick) - 0.4)
    ax.set_ylim(0, max(bottom) * 1.13)
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("晚高峰需求（单/小时）", fontsize=13)
    ax.set_ylabel("需要的机器人（台）", fontsize=13)
    ax.set_title(f"四个门各要几台车 · 行驶速度 {base['road_speed']} m/s、每趟最多 {base['cap']} 单", loc="left", fontsize=17)
    foot.insert(1, "柱内数字 = 该门出车的台数；各门的订单量按片区户数占比："
                + "、".join(f"{gn[g]} {M['site']['gate_share'][g] * 100:.0f}%" for g in GATES))
    save(fig, FIGS["scan_gates"], -0.02)


def main():
    ap = argparse.ArgumentParser(description="生成耗时模拟结论与图表")
    ap.add_argument("--results", default=str(OUT_DIR / "results.json"))
    ap.add_argument("--no-figs", action="store_true")
    ap.add_argument("--no-svg", action="store_true", help="只出 PNG，不另存 SVG")
    a = ap.parse_args()
    src = Path(a.results)
    R = json.loads(src.read_text(encoding="utf-8"))
    out = src.parent
    if not a.no_figs:
        try:
            make_figs(R, out, svg=not a.no_svg)
        except ImportError:
            raise SystemExit("出图需要 matplotlib：.venv/bin/pip install matplotlib（或加 --no-figs 只写结论）")
        for f in FIGS.values():
            if (out / f).exists():
                print("已写", out / f, "" if a.no_svg else "+ .svg")
    # 图 7 / 7b 已经在同一目录里时，结论里直接嵌图
    write_md(R, out / "耗时模拟结论.md", embed_figs=(out / FIGS["scan"]).exists() and bool(R.get("demand_scan")))
    print("已写", out / "耗时模拟结论.md")


if __name__ == "__main__":
    main()
