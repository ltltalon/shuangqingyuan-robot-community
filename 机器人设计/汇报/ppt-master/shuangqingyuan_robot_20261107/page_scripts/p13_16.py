import re
from common import *

# ---------------- P13 one robot, three modes
o = [head("二 · 节点设计", "同一台车按排班切换配送、随行、巡逻", "外形不变，屏幕显示当前任务；清扫车沿用现有设计")]
D = (PRI, "#FFFFFF"); Lt = (LAV, PRI); Ac = (ACC, "#FFFFFF")
segs = [(0, 6, "巡逻 · 轮流充电", D), (6, 10.5, "平峰：随行 + 配送", Lt), (10.5, 13.5, "午餐：全员配送", Ac), (13.5, 17, "平峰：随行 + 配送", Lt),
        (17, 20.5, "晚餐：全员配送", Ac), (20.5, 22, "配送", Lt), (22, 24, "巡逻", D)]
hw = CW / 24
g = []
for a, b, t, (f, tc) in segs:
    x = ML + a * hw; w = (b - a) * hw
    g.append(f'<rect x="{r(x + 1)}" y="206" width="{r(w - 2)}" height="26" fill="{f}"/>')
    g.append(text(x + w / 2, 223, t, T_CAP, tc, "middle"))
for h, anc in ((0, "start"), (6, "middle"), (12, "middle"), (18, "middle"), (24, "end")):
    g.append(text(ML + h * hw, 250, f"{h}:00", T_CAP, MUTED, anc))
o.append(group("schedule", (ML, 202, CW, 54), g))
cw_ = 240; cards = [("photo_mode_delivery.png", "配送", "屏幕：门牌号 · 取件码", ML), ("photo_mode_escort.png", "随行", "屏幕：随行中 → 前往 16 号楼", ML + 264),
                    ("photo_mode_patrol.png", "巡逻", "屏幕：巡逻中 · 异常即上报", ML + 528), ("photo_clean.png", "清扫车", "沿用现有设计", MR - cw_)]
for i, (img, t, s_, x) in enumerate(cards):
    o.append(group(f"mode-{i + 1}", (x, 280, cw_, 356), [
        f'<image href="../images/{img}" x="{x}" y="284" width="{cw_}" height="300" preserveAspectRatio="xMidYMid slice"/>',
        text(x, 610, t, T_BODY, INK, bold=True), text(x, 630, s_, T_CAP, MUTED)]))
dx = (ML + 528 + cw_ + MR - cw_) / 2
o.append(f'  <g id="divider" data-pptx-role="decoration" data-pptx-bounds="{r(dx - 2)} 284 4 300">\n    {hair(dx, 284, dx, 584)}\n  </g>\n')
o.append(foot("13"))
write("13_一车三用.svg", o)

# ---------------- P14 zoning and service reach (heat)
ph = 468; pw = r(ph * 1340 / 1600); px, py = ML, 186; s = ph / 1600
HUE = {1: "#8A4FA3", 2: "#4A4A9C", 3: "#3E8E9E", 4: "#C45C8A"}
ASSIGN = {2: [2, 3, 4, 10, 11, 12], 1: [5, 6, 7, 8, 9], 3: [13, 14, 15, 16, 22, 23], 4: [17, 18, 19, 20, 21, 24]}
BLDG = {2: (175, 220), 3: (95, 420), 4: (430, 295), 5: (760, 295), 6: (1100, 290), 7: (1140, 470), 8: (1010, 650),
        9: (740, 610), 10: (460, 615), 11: (175, 540), 12: (95, 740), 13: (175, 855), 14: (95, 1030), 15: (215, 1100),
        16: (430, 925), 17: (675, 925), 18: (1010, 850), 19: (880, 965), 20: (905, 1140), 21: (700, 1235),
        22: (435, 1250), 23: (440, 1425), 24: (730, 1345)}
GATES = {1: (985, 103), 2: (335, 103), 3: (278, 1478), 4: (580, 1498)}
zone = {b: g for g, bs in ASSIGN.items() for b in bs}
m = [f'<image href="../images/site_plan_heat.jpg" x="{px}" y="{py}" width="{pw}" height="{ph}" preserveAspectRatio="xMinYMid slice"/>']
for bno, (u, v) in BLDG.items():
    x = r(px + s * u); y = r(py + s * v)
    m.append(f'<circle cx="{x}" cy="{y}" r="9.5" fill="#FFFFFF" stroke="{HUE[zone[bno]]}" stroke-width="2"/>')
    m.append(text(x, y + 4, str(bno), 11, INK, "middle", True))
for g, (u, v) in GATES.items():
    x = r(px + s * u); y = r(py + s * v)
    m.append(f'<circle cx="{x}" cy="{y}" r="12" fill="{HUE[g]}" stroke="#FFFFFF" stroke-width="2"/>')
    m.append(text(x, y + 4.5, "①②③④"[g - 1], 13, "#FFFFFF", "middle", True))
o = [head("三 · 辐射范围与调度", "四站分区与辐射范围", "按路网距离分区，22、23 号楼划给西南口；底色越深，机器人从门站出发到达越快")]
o.append(group("zone-map", (px, py, pw, ph), m))
cells = [(2, "②", "西北口", 6, "2、3、4、10、11、12 号楼"), (1, "①", "东北口", 5, "5、6、7、8、9 号楼"),
         (3, "③", "西南口", 6, "13、14、15、16、22、23 号楼"), (4, "④", "东南口", 6, "17–21、24 号楼")]
X0 = 580; cw2 = 290; gap = 40
for i, (g, k, name, n, lst) in enumerate(cells):
    x = X0 + (i % 2) * (cw2 + gap); y = 212 + (i // 2) * 182
    c = [hair(x, y, x + cw2, y), f'<rect x="{x}" y="{y - 1}" width="32" height="3" fill="{HUE[g]}"/>',
         text(x, y + 34, f'门站 {k}<tspan font-weight="normal" fill="#6E6A72">  {name}</tspan>', T_BODY, INK, bold=True),
         text(x, y + 100, f'{n}<tspan font-size="15" fill="#222222" font-weight="normal"> 栋</tspan>', 44, HUE[g], bold=True),
         text(x, y + 130, lst, T_CAP, MUTED)]
    o.append(group(f"station-{g}", (x, y - 4, cw2, 148), c))
lg = [text(X0, 624, "辐射范围", T_LABEL, INK, bold=True), text(X0 + 64, 624, "近", T_CAP, MUTED)]
for j in range(5):
    lg.append(f'<rect x="{X0 + 82 + j * 22}" y="613" width="20" height="13" fill="#6E6A72" fill-opacity="{[0.8, 0.6, 0.42, 0.26, 0.12][j]}"/>')
lg.append(text(X0 + 82 + 5 * 22 + 6, 624, "远", T_CAP, MUTED))
lg.append(text(X0 + 250, 624, "色调 = 所属门站，深浅 = 路网距离", T_CAP, FAINT))
o.append(group("heat-legend", (X0, 604, 620, 30), lg))
o.append(foot("14", "依据：1021 汇报框架总平面，沿道路计算各楼到四站的距离；22、23 号楼按调整划入西南口；热力为路网距离示意，非实测"))
write("14_四站就近分区.svg", o)

# ---------------- P15 two dispatch layers
o = [head("三 · 辐射范围与调度", "排班层定车做什么，订单层定四件事", "在调度沙盘基础上接入真实总图与门站流程")]
C = {"配送": ACC, "随行": LAV, "巡逻": PRI, "充电": LINE}
cols = [("夜间", [("巡逻", 28), ("充电", 72)]), ("早间平峰", [("配送", 42), ("随行", 29), ("充电", 29)]), ("午餐", [("配送", 100)]),
        ("午后平峰", [("配送", 42), ("随行", 29), ("充电", 29)]), ("晚餐", [("配送", 100)]), ("晚间", [("配送", 57), ("充电", 43)])]
top = 214; H = 130; g = []
g.append(text(ML, 238, "排班层", T_H, PRI, bold=True))
g.append(text(ML, 260, "按时段分配", T_CAP, MUTED))
for i, (lab, sg) in enumerate(cols):
    x = 300 + i * 96; y = top + H
    for k_, p in sg:
        h = H * p / 100
        g.append(f'<rect x="{x}" y="{r(y - h + 1)}" width="52" height="{r(h - 2)}" fill="{C[k_]}"/>')
        y -= h
    g.append(text(x + 26, top + H + 22, lab, T_CAP, MUTED, "middle"))
g.append(hair(290, top + H, 880, top + H, FAINT))
for i, k_ in enumerate(("配送", "随行", "巡逻", "充电")):
    y = 232 + i * 26
    g.append(f'<rect x="960" y="{y - 11}" width="12" height="12" fill="{C[k_]}"/>')
    g.append(text(980, y, k_, T_LABEL, INK))
g.append(text(960, 354, "情景数据 · 示意比例", T_CAP, ACC))
g.append(text(960, 372, "柱高：各模式占全站车辆的比例", T_CAP, MUTED))
o.append(group("layer-schedule", (ML, 206, CW, 186), g))
d = [hair(ML, 412, MR, 412)]
d.append(text(ML, 470, "订单层", T_H, PRI, bold=True))
d.append(text(ML, 492, "每一单的四个决策", T_CAP, MUTED))
dec = [("1", "谁来装", "队首、电量够的车补位"), ("2", "何时走", "满舱、等待到上限或顺路"), ("3", "怎么走", "按楼栋顺路，居民先乘梯"), ("4", "回哪里", "电量低充电，余缺跨站调拨")]
for i, (n, t, s_) in enumerate(dec):
    x = 300 + i * 228
    d.append(f'<rect x="{x}" y="450" width="24" height="2" fill="{ACC}"/>')
    d.append(text(x, 488, f'{n}<tspan fill="#222222">  {t}</tspan>', T_H, ACC, bold=True))
    d.append(text(x, 514, s_, T_CAP, MUTED))
o.append(group("layer-order", (ML, 406, CW, 120), d))
o.append(foot("15", "基础：调度沙盘（门站待命、按需求份额调拨）"))
write("15_调度两层.svg", o)

# ---------------- P16 next steps
o = [head("收尾", "接下来把门站、机器人、调度各做深一层", "五项细化设计及其成果", role="ending")]
items = [("01", "门站", "四门适配的平立剖", ["柜体、闸板、东墙充电"]), ("02", "机器人与交互", "样机尺寸与屏幕界面", ["舱体按餐袋、生鲜袋实测"]),
         ("03", "楼内段", "门禁、梯控与停靠", ["单元门、电梯、入户门外"]), ("04", "调度", "四站分区与车数", ["真实总图路网，重写代码"]), ("05", "清扫", "清扫路线与排班", ["与配送车错峰"])]
gap = 40; W5 = (CW - 4 * gap) / 5
for i, (n, t, a, b) in enumerate(items):
    x = r(ML + i * (W5 + gap))
    g = [hair(x, 262, x + W5, 262), f'<rect x="{x}" y="261" width="24" height="3" fill="{ACC}"/>',
         text(x, 330, n, 44, ACC), text(x, 384, t, T_H, PRI, bold=True), text(x, 414, a, T_BODY, INK),
         lines(x, 440, b, T_CAP, MUTED, lh=18)]
    o.append(group(f"next-{n}", (x, 254, W5, 200), g))
o.append(foot("16"))
write("16_下一步.svg", o)
print("p13-16 ok")
