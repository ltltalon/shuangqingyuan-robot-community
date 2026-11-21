"""把 results.json 变成《耗时模拟结论.md》和 PPT 用图（PNG）。

用法（先跑 sim.lastmile 生成 results.json）：
    .venv/bin/python -X utf8 -m sim.lastmile_report            # 结论 + 图 2–6
    .venv/bin/python -X utf8 -m sim.lastmile_report --no-figs  # 只写结论（不需要 matplotlib）
    .venv/bin/python -X utf8 -m sim.lastmile_report --results /某个临时目录/results.json   # 结论和图写到该文件所在目录

图 1（真实总图沙盘运行截图）来自真实页面截图，不在这里生成。
配色：紫 #5B2A86 + 灰；中文用系统自带字体。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from .lastmile import OUT_DIR

PURPLE, PURPLE_2, PURPLE_3, PURPLE_4 = "#5B2A86", "#8A63B0", "#B9A0D2", "#E4DAEE"
GRAY, GRAY_2, INK = "#9A9A9A", "#D5D5D5", "#2B2B2B"
LEVELS = ["low", "mid", "high"]
FIGS = dict(dist="图2_各门配送时长分布.png", turn="图3_周转时间分段.png",
            levels="图4_三档车队对比.png", sweep="图5_各门车队规模与排队.png",
            whatif="图6_限速与装载敏感性.png")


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
def write_md(R: dict, path: Path):
    M, sc = R["meta"], R["scenarios"]
    A, site, gn = M["assumptions"], M["site"], M["site"]["gate_name"]
    GATES = gate_order(R)
    mid = sc["base_mid"]
    fit = R.get("fitted_fleet")
    lvm = M["levels"]["mid"]
    n_mid, d_mid = sum(lvm["fleet"].values()), lvm["demand"]          # 中位：存量车队台数、需求
    pct = lambda v, nd=0: f"{v * 100:.{nd}f}%"
    ids = lambda xs: "、".join(str(x) for x in xs)
    L = []
    add = L.append
    add("# 双清苑最后一公里配送耗时模拟 · 结论\n")
    add(f"> 生成时间 {M['generated']}；{len(M['seeds'])} 个随机种子合并；数据文件 `results.json`。")
    add("> 口径：只统计 18:00–19:30 到站的订单。**总时长 = 骑手把外卖交到门站 → 机器人到达入户门外。**\n")

    o = mid["overall"]
    tight = max(GATES, key=lambda g: mid["gates"][g]["total_mean"])
    add("## 一、先说结论\n")
    t_assumed = A["teammate"]["turnaround_s"]
    add(f"1. **{t_assumed / 60:.0f} 分钟周转不成立。** 真实路网上一趟模拟得 {m(o['turn_mean'])} 分钟（P90 {m(o['turn_p90'])} 分钟），是假设的 {o['turn_mean'] / t_assumed:.1f} 倍。")
    cap0 = A["teammate"]["capacity_per_h"]
    add(f"2. **单车运力只有 {o['cap_cycle']:.1f} 单/车·小时**，是假设 {cap0:.0f} 单的 {o['cap_cycle'] / cap0 * 100:.0f}%。")
    short = [g for g in GATES if not mid["gates"][g]["adequate"]]
    short_txt = "四个门都不够" if len(short) == len(GATES) else "、".join(gn[g] for g in short) + "不够"
    if short:
        add(f"3. **中位 {n_mid} 台接不住 {d_mid:.0f} 单/h。** 运营车 {o['operating']} 台，高峰总时长均值 {m(o['total_mean'], 0)} 分钟、P90 {m(o['total_p90'], 0)} 分钟，站内积压峰值平均 {o['queue_peak_mean']:.0f} 单。{short_txt}，{gn[tight]}最紧。")
    else:
        add(f"3. **中位 {n_mid} 台按判据接得住 {d_mid:.0f} 单/h。** 运营车 {o['operating']} 台，高峰总时长均值 {m(o['total_mean'])} 分钟、P90 {m(o['total_p90'])} 分钟。")
    if fit:
        f = sc["fitted_mid"]["overall"]
        need = {g: fit["mid"][g] for g in GATES}
        add(f"4. **中位需求要约 {sum(v['with_spare'] for v in need.values())} 台**（" + "、".join(
            f"{gn[g]} {need[g]['with_spare']}" for g in GATES) + f"，各含 1 台备用）。配够后总时长均值 {m(f['total_mean'])} 分钟、P90 {m(f['total_p90'])} 分钟。")
    add("5. 车队配够后，订单几乎不排队，时间主要花在院内行驶和楼内。想再快，要改的是行驶速度、楼内候梯和每趟单数，不是加车。")
    add("6. 路程、单元门位置、层数和户数都取自 CAD 总图，是量出来的，不再是估算。还没有实测的输入是**楼内时间**（候梯、交付等）和**行驶速度**，见第九节。")
    add("7. **四个门的到站份额按片区户数占比算**（" + "、".join(f"{gn[g]} {pct(site['gate_share'][g], 1)}" for g in GATES)
        + "）。队友的三档车队是按另一套规划权重（" + "、".join(f"{gn[g]} {pct(site['gate_share_planned'][g])}" for g in GATES)
        + "）分到各门的，所以存量车队在各门之间的分布和到站量对不上，见第四节。")
    W = R.get("whatif")
    v0 = A["speeds_mps"]["road"]
    if W:
        slow = sorted((x for x in W["speeds"] if x["key"] != "base_mid"), key=lambda x: -x["road_speed"])
        add(f"8. **行驶速度按 {v0} m/s 计**（用户设定，处在文献有效速度范围的上沿，见第九节参数依据表）。如果实际更慢："
            + "；".join(f"{x['road_speed']} m/s（{x['role']}）时周转 {m(sc[x['key']]['overall']['turn_mean'])} 分钟、"
                       f"中位需求要约 {fleet_txt(x['need_total_with_spare'])}" for x in slow) + "。")
    add("")

    add("## 二、地图与订单分布\n")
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

    add("## 三、三档需求 × 对应车队\n")
    add("| 档位 | 需求 单/h | 车队（运营） | 总时长均值 | P50 | P90 | 完整周转 | 单车运力 单/h | 积压峰值 |")
    add("|---|---|---|---|---|---|---|---|---|")
    for lv in LEVELS:
        s = sc[f"base_{lv}"]["overall"]
        add(f"| {M['levels'][lv]['name']}·存量车队 | {M['levels'][lv]['demand']:.0f} | {s['fleet']}（{s['operating']}） | {m(s['total_mean'])} | {m(s['total_p50'])} | {m(s['total_p90'])} | {m(s['turn_mean'])} | {s['cap_cycle']:.1f} | {s['queue_peak_mean']:.0f} 单 |")
    if fit:
        for lv in LEVELS:
            s = sc[f"fitted_{lv}"]["overall"]
            add(f"| {M['levels'][lv]['name']}·沙盘测算车队 | {M['levels'][lv]['demand']:.0f} | {s['fleet']}（{s['operating']}） | {m(s['total_mean'])} | {m(s['total_p50'])} | {m(s['total_p90'])} | {m(s['turn_mean'])} | {s['cap_cycle']:.1f} | {s['queue_peak_mean']:.0f} 单 |")
    bad_lv = [lv for lv in LEVELS if not all(sc[f"base_{lv}"]["gates"][g]["adequate"] for g in GATES)]
    add("\n时间单位：分钟。存量车队每站 1 台备用车不上线。"
        + ("三档存量车队都严重积压，总时长里绝大部分是排队等车位。" if len(bad_lv) == len(LEVELS) else
           "、".join(M["levels"][lv]["name"] for lv in bad_lv) + "档的存量车队不够用，总时长里绝大部分是排队等车位。" if bad_lv else
           "三档存量车队按判据都够用。") + "\n")

    add(f"## 四、按门站（中位 {d_mid:.0f} 单/h）\n")
    add("| 门站 | 存量车队（运营） | 到站 单/h | 总时长均值 | P50 | P90 | 周转 | 单车运力 | 接单位空缺 | 积压峰值 | 够用吗 | 测算车队 |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for g in GATES:
        b = mid["gates"][g]
        need = f"{fit['mid'][g]['operating']} 运营 + 1 备用" if fit else "—"
        add(f"| {gn[g]} | {b['fleet']}（{b['operating']}） | {b['orders_per_h']:.0f} | {m(b['total_mean'])} | {m(b['total_p50'])} | {m(b['total_p90'])} | {m(b['turn_mean'])} | {b['cap_cycle']:.1f} | {b['vacant_share'] * 100:.0f}% | {b['queue_peak_mean']:.0f} 单 | {'够' if b['adequate'] else '不够'} | {need} |")
    add(f"\n- 判据：{A['adequate']}。")
    add("- 接单位空缺 = 高峰期两个接单位没有车可用的时间占比。空缺越高，说明车都在外面回不来。")
    add("- 存量车队在各门之间的分布和到站量对不上（车队是按规划权重分的，到站份额按户数）："
        + "；".join(f"{gn[g]}到站 {pct(site['gate_share'][g])}、车队占 {pct(lvm['fleet'][g] / n_mid)}" for g in GATES) + "。")
    if mid["undelivered"] > 0:
        add(f"- 存量车队下平均每晚有 {mid['undelivered']:.0f} 张高峰订单到 23:00 仍未送达，它们不计入上表的总时长，实际比表里更差。")
    if fit:
        add("- 配够车后各门总时长（中位）：" + "；".join(
            f"{gn[g]} 均值 {m(sc['fitted_mid']['gates'][g]['total_mean'])} / P90 {m(sc['fitted_mid']['gates'][g]['total_p90'])} 分钟" for g in GATES) + "。")
        add("- 三档测算车队（运营车数，另加每站 1 台备用）：")
        for lv in LEVELS:
            tot = sum(fit[lv][g]["with_spare"] for g in GATES)
            add(f"  - {M['levels'][lv]['name']}：" + "、".join(f"{gn[g]} {fit[lv][g]['operating']}" for g in GATES)
                + f"；含备用共 {tot} 台（存量测算 {sum(M['levels'][lv]['fleet'].values())} 台）。")
        add("- 只按流量平衡算的下限（门需求 ÷ 模拟单车运力，向上取整，不含备用）：" + "、".join(
            f"{gn[g]} {math.ceil(M['levels']['mid']['demand'] * site['gate_share'][g] / mid['gates'][g]['cap_cycle'])}" for g in GATES)
            + "。低于这个数，积压只增不减。")
    add("")

    add("## 五、时间花在哪\n")
    add("**一趟车（中位，存量车队）**\n")
    add("| 分段 | 分钟 | 占比 |")
    add("|---|---|---|")
    segs = [("cyc_load", "站内装载等待"), ("cyc_drive", "去程行驶（含宅前路）"), ("cyc_indoor", "楼内（门禁、候梯、乘梯、走道）"),
            ("cyc_handover", "交付（取件或机械臂放置）"), ("cyc_return", "返站")]
    tot = sum(o[k] for k, _ in segs)
    for k, name in segs:
        add(f"| {name} | {m(o[k])} | {o[k] / tot * 100:.0f}% |")
    add(f"| **合计（完整周转）** | **{m(tot)}** | 队友假设 12.0 |")
    t_drive, t_in = o["cyc_drive"] + o["cyc_return"], o["cyc_indoor"] + o["cyc_handover"]
    add(f"\n- 每趟平均 {o['per_trip']:.2f} 单，行驶 {o['trip_dist_m']:.0f} m。行驶（去程 + 返站）{m(t_drive)} 分钟，楼内加交付 {m(t_in)} 分钟，"
        + ("光是行驶就已超过 12 分钟。" if t_drive > 720 else f"两项合计 {m(t_drive + t_in)} 分钟，{'已超过' if t_drive + t_in > 720 else '不到'} 12 分钟。"))
    add(f"- 楼内每单：上行候梯均值 {o['lift_wait_mean']:.0f} 秒，乘梯 {o['lift_ride_mean']:.0f} 秒，交付 {o['handover_mean']:.0f} 秒。")
    add("- 存量车队下，车一回站就有单在等，所以装载等待很短；队友假设的平均 2.5 分钟等单在这里不出现。\n")
    if fit:
        f = sc["fitted_mid"]["overall"]
        add("**一张订单（中位，车队配够后）**\n")
        add("| 分段 | 分钟 |")
        add("|---|---|")
        for k, name in [("seg_queue", "排队等车位"), ("seg_cabin", "舱内等发车"), ("seg_drive", "院内行驶"),
                        ("seg_pre_indoor", "等同车前一单的楼内时间"), ("seg_indoor_up", "本单上楼（门禁、候梯、乘梯、走道）")]:
            add(f"| {name} | {m(f[k])} |")
        add(f"| **合计（总时长均值）** | **{m(f['total_mean'])}** |")
        add(f"\n- 到门后至交付完成再加约 {m(f['done_mean'] - f['total_mean'])} 分钟。\n")

    add(f"## 六、敏感性（中位 {d_mid:.0f} 单/h，存量 {n_mid} 台）\n")
    add("| 方案 | 总时长均值 | P90 | 完整周转 | 单车运力 单/h |")
    add("|---|---|---|---|---|")
    for k in ["base_mid"] + [x for x in sc if x.startswith("sens_")]:
        s = sc[k]["overall"]
        add(f"| {sc[k]['label']} | {m(s['total_mean'])} | {m(s['total_p90'])} | {m(s['turn_mean'])} | {s['cap_cycle']:.1f} |")
    helpers = [("sens_spare", "备用车上线"), ("sens_cap3", "三舱"), ("sens_lift05", "候梯减半")]
    saved = [name for k, name in helpers if all(sc[k]["gates"][g]["adequate"] for g in GATES)]
    add("\n- 备用车上线、三舱、候梯减半都有帮助，" + (f"其中{'、'.join(saved)}按判据已够用。" if saved else f"但都救不回 {n_mid} 台。"))
    add("- 三舱让每趟多带 1 单，周转变长，净运力从 "
        f"{o['cap_cycle']:.1f} 升到 {sc['sens_cap3']['overall']['cap_cycle']:.1f} 单/车·小时。")
    add("- 地图取自 CAD 总图，路程和楼层是量出来的，所以不再做比例尺和楼层数的敏感性。\n")

    if W:
        gate_hdr = " / ".join(gn[g].replace("门", "") for g in GATES)
        fit_total = sum(fit["mid"][g]["with_spare"] for g in GATES) if fit else None
        rows = sorted(W["speeds"], key=lambda x: -x["road_speed"])
        add("## 七、行驶速度的影响，以及怎样让车队够用\n")
        add(f"> **说明：** 默认行驶速度是 {v0} m/s（用户设定，处在文献有效速度范围的上沿，依据见第九节参数依据表）。"
            + "、".join(f"{x['road_speed']} m/s 是{x['role']}" for x in rows if x["key"] != "base_mid")
            + f"。下面看机器人实际更慢时结果怎么变：主路和宅前路一起变，单元内 {A['speeds_mps']['unit']} m/s、门区 {A['speeds_mps']['crowd']} m/s 始终不变。\n")
        add(f"**1. 如果机器人更慢（中位 {d_mid:.0f} 单/h；前五列是存量 {n_mid} 台、运营 {o['operating']} 台时的结果）**\n")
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
        add("- 0.8 和 0.56 m/s 两档的够用车数来自同样的车队规模扫描（每门 1–30 台逐一试），判据相同。\n")
        c = W["combo"]
        vc = sc[c["at_25"]]["overall"]
        add(f"**2. 组合方案：三舱都装外卖（每趟最多 {c['cap']} 单）+ 备用车上线（行驶速度仍是 {c['road_speed']} m/s）**\n")
        add(f"| 方案 | {n_mid} 台时总时长均值 | P90 | 完整周转 | 单车运力 单/h | 积压峰值 | 够用需要的车数（{gate_hdr}） | 合计 |")
        add("|---|---|---|---|---|---|---|---|")
        if fit:
            add(f"| 基准：2 单/趟、备用不上线 | {m(o['total_mean'])} | {m(o['total_p90'])} | {m(o['turn_mean'])} | {o['cap_cycle']:.1f} | {o['queue_peak_mean']:.0f} 单 | "
                + " / ".join(str(fit['mid'][g]['with_spare']) for g in GATES) + f"（各含 1 备用） | {fit_total} 台 |")
        add(f"| {c['label']} | {m(vc['total_mean'])} | {m(vc['total_p90'])} | {m(vc['turn_mean'])} | {vc['cap_cycle']:.1f} | {vc['queue_peak_mean']:.0f} 单 | "
            + " / ".join("—" if c['need'][g]['fleet'] is None else str(c['need'][g]['fleet']) for g in GATES)
            + f"（全部上线） | {fleet_txt(c['need_total'])} |")
        c_ok = all(sc[c["at_25"]]["gates"][g]["adequate"] for g in GATES)
        add(f"\n- 组合方案下 {n_mid} 台明显好转：总时长均值从 {m(o['total_mean'], 0)} 分钟降到 {m(vc['total_mean'], 0)} 分钟"
            + ("，按判据已够用。" if c_ok else "，但仍有积压，还不算够用。"))
        if fit and c["need_total"]:
            add(f"- 按同一判据，组合方案需要约 {c['need_total']} 台，比基准的 {fit_total} 台少 {fit_total - c['need_total']} 台。")
            add(f"- 组合方案把备用车也算进运营，故障和充电时没有顶班车；要保留每站 1 台备用，各门再加 1 台，共 {c['need_total'] + len(GATES)} 台。\n")
        else:
            add("- 组合方案把备用车也算进运营，故障和充电时没有顶班车；要保留每站 1 台备用，各门再加 1 台。\n")
        cs = W["capacity_search"]
        flow = cs["operating"] * o["cap_cycle"]
        dem = M["levels"]["mid"]["demand"]
        r100 = next((x for x in cs["rows"] if x["demand"] == 100), None)
        add(f"**3. 反过来算：基准参数下 {n_mid} 台（各门车数按存量分配）能接住多少需求**\n")
        add("| 全社区需求 单/h | 总时长均值 | 排队等车位 P90 | 19:30 积压 | 四门都够用 |")
        add("|---|---|---|---|---|")
        for x in cs["rows"]:
            if x["demand"] <= 130 or x["demand"] == 200:
                add(f"| {x['demand']} | {m(x['total_mean'])} | {m(x['queue_p90'])} | {x['queue_at_peak_end']:.0f} 单 | {'是' if x['all_adequate'] else '否'} |")
        if cs["stable_demand"] and cs["first_overload"]:
            add(f"\n- 按「够用」判据，{n_mid} 台（运营 {cs['operating']} 台）能稳定接住约 **{cs['stable_demand']}–{cs['first_overload']} 单/h**，"
                f"约为中位需求的 {cs['stable_demand'] / dem * 100:.0f}%–{cs['first_overload'] / dem * 100:.0f}%。")
        elif cs["stable_demand"]:
            add(f"\n- 按「够用」判据，{n_mid} 台（运营 {cs['operating']} 台）在试过的需求范围内（到 {cs['stable_demand']} 单/h）都接得住。")
        else:
            add(f"\n- 按「够用」判据，{n_mid} 台（运营 {cs['operating']} 台）在试过的最低需求 {cs['rows'][0]['demand']} 单/h 下也不够用。")
        add(f"- 只看流量平衡的上限是 {cs['operating']} 台 × {o['cap_cycle']:.1f} 单 ≈ {flow:.0f} 单/h；车次和订单到达都有波动，稳定接住的需求明显低于这个数。"
            + (f"到 100 单/h 时排队 P90 已是 {m(r100['queue_p90'], 0)} 分钟。" if r100 else ""))
        low = cs["rows"][0]
        low_short = [g for g in GATES if not low["gates_adequate"][g]]
        if low_short and len(low_short) < len(GATES):
            add(f"- 这 {n_mid} 台在各门之间是按规划权重分的，和按户数算的到站量对不上：{low['demand']} 单/h 时不够用的只有"
                + "、".join(f"{gn[g]}（运营 {mid['gates'][g]['operating']} 台，到站份额 {pct(site['gate_share'][g])}）" for g in low_short)
                + "。同样的台数按到站量重新分配，能接住的需求会高一些。")
        add("\n**出路小结**")
        if fit:
            add(f"- 不改设计：按约 {fit_total} 台配置"
                + (f"，或把机器人服务范围收到约 {cs['stable_demand']}–{cs['first_overload']} 单/h。" if cs["stable_demand"] and cs["first_overload"] else "。"))
        if c["need_total"]:
            add(f"- 三舱都装外卖、备用车上线：约 {c['need_total']} 台。前提是大舱装外卖要重新论证，并且接受高峰时没有顶班车。")
        add(f"- 这些车数都以 {v0} m/s 为前提。现场实测的行驶速度如果更低，车数按上面第 1 小节上调。")
        add(f"- 再往下压车数，要动的是楼内时间和门到楼的路程：一趟里楼内加交付占 {t_in / tot * 100:.0f}%，行驶占 {t_drive / tot * 100:.0f}%。\n")

    src = sc["fitted_mid"] if fit else mid
    add(f"## 八、按楼栋（{src['label']}）\n")
    add("| 楼栋 | 门站 | 门到楼 m | 单数 | 总时长均值 | P50 | P90 |")
    add("|---|---|---|---|---|---|---|")
    for bid, b in src["buildings"].items():
        add(f"| {bid} 号楼 | {gn[b['gate']]} | {site['gate_to_building_m'][b['gate']][bid]} | {b['n']} | {m(b['total_mean'])} | {m(b['total_p50'])} | {m(b['total_p90'])} |")
    far = max(src["buildings"].items(), key=lambda kv: kv[1]["total_mean"])
    near = min(src["buildings"].items(), key=lambda kv: kv[1]["total_mean"])
    add(f"\n- 最慢 {far[0]} 号楼（均值 {m(far[1]['total_mean'])} 分钟），最快 {near[0]} 号楼（{m(near[1]['total_mean'])} 分钟）。差距来自门到楼的路程和楼层数（层数越高，乘梯越久）。")
    add(f"- {ids(site['no_order_buildings'])} 号楼不接外卖订单，不在表里。\n")

    add("## 九、数据来源与全部假设\n")
    add("**来自 CAD 总图（量出来的，不是假设）**")
    add(f"- {A['map_source']}。")
    add(f"- {A['floors_inferred']}（推算依据见核对表）。")
    add("\n**来自队友存量测算**")
    add("- 晚高峰需求低 / 中 / 高 = " + " / ".join(f"{M['levels'][lv]['demand']:.0f}" for lv in LEVELS) + " 单/h。")
    add("- 车队" + "、".join(
        f"{M['levels'][lv]['name'][0]} {sum(M['levels'][lv]['fleet'].values())}（{'/'.join(str(M['levels'][lv]['fleet'][g]) for g in GATES)}）"
        for lv in LEVELS) + "，顺序为" + " / ".join(gn[g].replace("门", "") for g in GATES) + "，每站含 1 台备用。")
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

    add("## 十、文件与复现\n")
    add("- `results.json`：全部方案、按门、按楼栋、车队规模扫描。")
    add(f"- `图1_真实总图沙盘运行截图.png`（存量 {n_mid} 台）、`图1b_真实总图沙盘_配足车队.png`（配足车队）、`" + "`、`".join(FIGS.values()) + "`。")
    add("- 图 1、图 1b 是页面截图，不由脚本生成；改了默认参数或换了地图后要重新截。")
    add("- 复现：在仓库根目录运行")
    add("  - `.venv/bin/python -X utf8 -m sim.lastmile`（约一分钟）")
    add("  - `.venv/bin/python -X utf8 -m sim.lastmile_report`")
    add("  - `.venv/bin/python -X utf8 -m sim.server` 后打开 http://127.0.0.1:8000 看实时沙盘。")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 图
def make_figs(R: dict, out: Path):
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
        "axes.grid": True, "grid.color": "#ECECEC", "grid.linewidth": 0.8, "axes.axisbelow": True})
    M, sc = R["meta"], R["scenarios"]
    gn = M["site"]["gate_name"]
    GATES = gate_order(R)
    mid, fit = sc["base_mid"], R.get("fitted_fleet")
    d_mid = M["levels"]["mid"]["demand"]
    note = f"{len(M['seeds'])} 个随机种子合并 · 统计 18:00–19:30 到站订单 · 路程和楼层取自 CAD 总图 · 楼内时间与行驶速度为假设"

    def finish(fig, name, y=-0.04):
        fig.text(0.012, y, note, fontsize=8.5, color=GRAY, ha="left", va="top")
        fig.savefig(out / name, bbox_inches="tight", facecolor="white", pad_inches=0.25)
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


def main():
    ap = argparse.ArgumentParser(description="生成耗时模拟结论与图表")
    ap.add_argument("--results", default=str(OUT_DIR / "results.json"))
    ap.add_argument("--no-figs", action="store_true")
    a = ap.parse_args()
    src = Path(a.results)
    R = json.loads(src.read_text(encoding="utf-8"))
    out = src.parent
    write_md(R, out / "耗时模拟结论.md")
    print("已写", out / "耗时模拟结论.md")
    if not a.no_figs:
        try:
            make_figs(R, out)
        except ImportError:
            raise SystemExit("出图需要 matplotlib：.venv/bin/pip install matplotlib（或加 --no-figs 只写结论）")
        for f in FIGS.values():
            if (out / f).exists():
                print("已写", out / f)


if __name__ == "__main__":
    main()
