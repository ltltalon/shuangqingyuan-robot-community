import math
from common import *

# ---------------- P01 cover
o = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" data-pptx-page-role="cover" font-family="{FONT}">
  <rect id="bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF"/>

''']
o.append(group("cover-photo", (600, 0, 680, 720), ['<image href="../images/photo_inside.png" x="600" y="0" width="680" height="720" preserveAspectRatio="xMidYMid slice"/>']))
o.append(group("cover-title", (ML, 214, 460, 260), [
    hair(ML, 230, ML + 24, 230, ACC, 2),
    text(ML, 266, "双清苑社区配送机器人服务系统", 14, MUTED),
    lines(ML, 336, ["四座门站与", "一车三用的", "配送机器人"], 44, PRI, lh=60, bold=True)]))
info = [text(ML, y, t, T_LABEL, MUTED) for y, t in ((566, "汇报人："), (600, "指导老师："), (634, "日期："))]
info += [hair(ML, y, 400, y) for y in (576, 610, 644)]
o.append(group("cover-info", (ML, 548, 330, 104), info))
o.append("</svg>\n")
write("01_封面.svg", o)

# ---------------- P02 four gates
o = [head("开场", "四个人行门，是外卖进入小区的必经节点", "七个出入口中 ①–④ 为人行门，骑手需换车或步行进入")]
lw, lh_ = 580, round(580 * 705 / 999)
o.append(group("location", (ML, 200, lw, lh_ + 40), [
    f'<image href="../images/site_location.jpg" x="{ML}" y="200" width="{lw}" height="{lh_}" preserveAspectRatio="xMidYMid slice"/>',
    f'<rect x="{ML}" y="200" width="{lw}" height="{lh_}" fill="none" stroke="{LINE}" stroke-width="1"/>',
    text(ML, 200 + lh_ + 28, "区位：八家东西线、双清路、大华电子厂中路、双清西一路围合", T_LABEL, MUTED)]))
ph = 410; pw = r(ph * 1385 / 1600); px = MR - pw; py = 200; s = pw / 1385
m = [f'<image href="../images/site_plan.jpg" x="{px}" y="{py}" width="{pw}" height="{ph}" preserveAspectRatio="xMidYMid meet"/>']
for u, v in ((1261.9, 356.9), (34.9, 625), (34.9, 932)):
    m.append(f'<circle cx="{r(px + s * u)}" cy="{r(py + s * v)}" r="8" fill="#FFFFFF" stroke="{FAINT}" stroke-width="2"/>')
for k, (u, v) in {1: (985, 103), 2: (335, 103), 3: (278, 1478), 4: (580, 1498)}.items():
    cx, cy = r(px + s * u), r(py + s * v)
    m.append(f'<circle cx="{cx}" cy="{cy}" r="11" fill="{ACC}" stroke="#FFFFFF" stroke-width="2"/>')
    m.append(text(cx, cy + 4.5, str(k), T_LABEL, "#FFFFFF", "middle", True))
m.append(f'<circle cx="{px + 6}" cy="{py + ph + 24}" r="6" fill="{ACC}"/>')
m.append(text(px + 18, py + ph + 28, "人行门 ①–④", T_CAP, INK))
m.append(f'<circle cx="{px + 116}" cy="{py + ph + 24}" r="5.5" fill="#FFFFFF" stroke="{FAINT}" stroke-width="1.5"/>')
m.append(text(px + 128, py + ph + 28, "消防通道、车库口 ⑤–⑦", T_CAP, INK))
o.append(group("site-plan", (px, py, pw, ph + 36), m))
o.append(foot("02", "来源：1021 汇报框架（区位图、总平面）"))
write("02_四个人行门.svg", o)

# ---------------- survey helpers
GAP = 56
COLW = (CW - 2 * GAP) / 3
COLX = [ML + i * (COLW + GAP) for i in range(3)]


def bars(x, y, rows, label_w=96, scale=190, pitch=32, th=11, first_hi=1, size=T_LABEL):
    g = []
    for i, (lab, v) in enumerate(rows):
        yy = y + i * pitch
        hi = i < first_hi
        g.append(text(x + label_w - 10, yy + th - 1, lab, size, INK, "end"))
        g.append(f'<rect x="{r(x + label_w)}" y="{r(yy)}" width="{r(v * scale)}" height="{th}" fill="{ACC if hi else LAV}"/>')
        g.append(text(x + label_w + v * scale + 8, yy + th - 1, f"{v * 100:.1f}%", size, INK if hi else MUTED, bold=hi))
    return g


def column(i, gid, tag, q, body, concl, note=None, note_y=None):
    x = COLX[i]
    g = [hair(x, 204, x + COLW, 204), text(x, 230, tag, T_CAP, ACC), text(x, 258, q, T_H, INK, bold=True)]
    g += body
    if note:
        g.append(note if note.startswith("<") else text(x, note_y, note, T_LABEL, MUTED))
    g += [hair(x, 528, x + COLW, 528), hair(x, 528, x + 24, 528, ACC, 2)]
    g.append(lines(x, 560, concl, 16, PRI, lh=26, bold=True))
    return group(gid, (x, 196, COLW, 430), g)


def donut(cx, cy, ro, ri, frac, c1, c2):
    def pt(a, rad): return (r(cx + rad * math.sin(a)), r(cy - rad * math.cos(a)))
    a = 2 * math.pi * frac
    big = 1 if frac > 0.5 else 0
    p0o, p1o, p0i, p1i = pt(0, ro), pt(a, ro), pt(0, ri), pt(a, ri)
    d1 = f"M{p0o[0]} {p0o[1]} A{ro} {ro} 0 {big} 1 {p1o[0]} {p1o[1]} L{p1i[0]} {p1i[1]} A{ri} {ri} 0 {big} 0 {p0i[0]} {p0i[1]} Z"
    d2 = f"M{p1o[0]} {p1o[1]} A{ro} {ro} 0 {1 - big} 1 {p0o[0]} {p0o[1]} L{p0i[0]} {p0i[1]} A{ri} {ri} 0 {1 - big} 0 {p1i[0]} {p1i[1]} Z"
    return [f'<path d="{d1}" fill="{c1}" stroke="#FFFFFF" stroke-width="2"/>', f'<path d="{d2}" fill="{c2}" stroke="#FFFFFF" stroke-width="2"/>']


SRC = "来源：社区机器人服务体系调研问卷（2026.11），加权 = 双清苑 60% + 跨地区 40%"

# ---------------- P03
o = [head("一 · 问卷分析", "送到哪里、送什么，决定交付方式与舱门", "问卷 26 份（双清苑 4、跨地区 22），另访谈安保、物业、居委会")]
x = COLX[0]
o.append(column(0, "col-q16", "Q16 · Q16b", "送到哪里？",
                bars(x, 292, [("家门口", .795), ("本层电梯间", .336), ("单元门口", .091), ("社区指定点", .091)], label_w=88, scale=180, pitch=34),
                ["在家：机器人送到入户门外", "不在家：存门口外卖柜"],
                lines(x, 454, ["选“社区指定点”的 5 人，", "全部希望配取件柜"], T_LABEL, MUTED, lh=21)))
x = COLX[1]; cx = x + COLW / 2
o.append(column(1, "col-q18", "Q18", "能接受一车多户吗？",
                donut(cx, 364, 70, 54, .741, ACC, LAV) + [
                    text(cx, 368, "74.1%", 24, ACC, "middle", True),
                    text(cx, 388, "独立舱才接受", T_CAP, MUTED, "middle"),
                    text(cx, 470, "完全接受 25.9%", T_LABEL, MUTED, "middle")],
                ["不同住户不混舱", "一单可以占多个舱"]))
x = COLX[2]
o.append(column(2, "col-q11", "Q11 · Q12", "送什么、多重？",
                bars(x, 286, [("生鲜果蔬", .836), ("餐饮外卖", .627), ("日用品", .536), ("药品", .241), ("鲜花蛋糕", .186)], label_w=76, scale=180, pitch=30),
                ["舱门只分大、小两种", "大舱装生鲜、日用品，小舱装外卖"],
                text(x, 474, '<tspan font-size="20" font-weight="bold" fill="#8A4FA3">65.0%</tspan>  单份重量在 2–5 kg', T_LABEL, MUTED)))
o.append(foot("03", SRC))
write("03_送到哪里送什么.svg", o)

# ---------------- P04
o = [head("一 · 问卷分析", "服务、时段与顾虑，决定分工和运行规则", "配送与清洁并列第一，巡查、随行由配送车错峰承担")]
x = COLX[0]
o.append(column(0, "col-q3", "Q3", "要哪些服务？",
                bars(x, 282, [("物品配送", .927), ("公共清洁", .927), ("巡查与报修", .741), ("辅助随行", .609), ("垃圾转运", .591), ("信息指引", .518), ("交流陪伴", .314)],
                     label_w=80, scale=170, pitch=27, th=10, first_hi=2),
                ["配送车兼做巡查、随行", "清扫车独立"]))
x = COLX[1]
cols = ["早高峰", "午休", "晚高峰", "夜间", "平峰"]
rows = [("巡查", [16, 35, 18, 35, 54]), ("随行", [39, 31, 33, 9, 45]), ("清洁", [5, 11, 4, 46, 61])]
chosen = {(0, 3), (1, 4), (2, 4)}
cw, ch, lx = 54, 40, 48
t0 = 300
g = [text(x + lx + j * cw + cw / 2, t0 - 12, c, T_CAP, MUTED, "middle") for j, c in enumerate(cols)]
for i, (lab, vals) in enumerate(rows):
    yy = t0 + i * ch
    g.append(text(x, yy + 25, lab, T_LABEL, INK))
    for j, v in enumerate(vals):
        fill = LAV if v >= 45 else ("#E8E0EC" if v >= 30 else BG2)
        g.append(f'<rect x="{x + lx + j * cw}" y="{yy}" width="{cw - 2}" height="{ch - 2}" fill="{fill}"/>')
        g.append(text(x + lx + j * cw + cw / 2 - 1, yy + 24, str(v), T_LABEL, INK, "middle", (i, j) in chosen))
for i, j in chosen:
    g.append(f'<rect x="{x + lx + j * cw + 1}" y="{t0 + i * ch + 1}" width="{cw - 4}" height="{ch - 4}" fill="none" stroke="{ACC}" stroke-width="2"/>')
ly = t0 + 3 * ch + 30
g += [f'<rect x="{x}" y="{ly - 10}" width="12" height="12" fill="{LAV}"/>', text(x + 18, ly, "接受度高", T_CAP, MUTED),
      f'<rect x="{x + 96}" y="{ly - 10}" width="12" height="12" fill="none" stroke="{ACC}" stroke-width="1.5"/>', text(x + 114, ly, "本方案采用的时段", T_CAP, MUTED)]
o.append(column(1, "col-q4", "Q4 · 加权 %", "什么时段可以运行？", g, ["平峰随行 · 夜间巡逻", "清扫在平峰，配送按订单量"]))
x = COLX[2]
b = bars(x, 282, [("占用电梯", .668), ("运行噪声", .650), ("故障堵塞通道", .591), ("丢失或错送", .573), ("隐私与门禁", .536)], label_w=94, scale=170, pitch=26, th=10, first_hi=3)
b.append(text(x, 434, "充电与存放选在哪里（Q8）", T_CAP, MUTED))
b += bars(x, 450, [("物业用房", .555), ("单元门厅", .164)], label_w=94, scale=170, pitch=26, th=10, first_hi=1)
o.append(column(2, "col-q6", "Q6 · Q8", "担心什么？", b, ["居民先乘梯 · 低噪运行 · 异常回门卫", "集中充电，不进单元门厅"]))
o.append(foot("04", SRC))
write("04_服务时段顾虑.svg", o)
print("p01-04 ok")
