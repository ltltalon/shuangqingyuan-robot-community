from common import *
import robot_geo as RG

# ---------------- P05 system section (people and robots at one scale: 0.11 px/mm)
o = [head("二 · 节点设计", "四座门站，两种交付，一车三用", "柜体代替围栏：外侧人工存取，内侧由机器人送到入户门外",
          defs=markers("arrowAccent"))]
GY = 530; s = 0.11
g = []
# zone fills + labels
zones = [(ML, 372, "外侧", "骑手存件 · 居民取件"), (372, 436, "边界", "柜体代替围栏"), (436, 700, "内侧", "机器人专用后场"),
         (700, 900, "社区道路", ""), (900, MR, "楼栋", "乘梯到户")]
g.append(f'<rect x="{ML}" y="290" width="{372 - ML}" height="{GY - 290}" fill="{BG2}"/>')
g.append(f'<rect x="436" y="290" width="264" height="{GY - 290}" fill="#F7F3F8"/>')
for x0, x1, t, sub in zones:
    cx = (x0 + x1) / 2
    g.append(text(cx, 226, t, T_BODY, INK, "middle", True))
    if sub: g.append(text(cx, 246, sub, T_CAP, MUTED, "middle"))
g.append(hair(ML, GY, MR, GY, MUTED, 1.2))
# outside: scooter, resident, rider
g.append(f'<g fill="none" stroke="{FAINT}" stroke-width="1.5"><circle cx="112" cy="{GY - 13}" r="13"/><circle cx="170" cy="{GY - 13}" r="13"/><path d="M112 {GY - 13} L134 {GY - 40} L170 {GY - 13}"/></g>')
g.append(f'<rect x="100" y="{GY - 62}" width="28" height="20" fill="{LAV}"/>')
g += RG.person(232, GY, s, fill="#C9C5CC")
g += RG.person(318, GY, s, fill="#9A969C")
g.append(text(232, 318, "居民取件", T_CAP, MUTED, "middle"))
g.append(text(318, 318, "骑手装车", T_CAP, MUTED, "middle"))
# cabinet: 0.5 m deep, 2.2 m tall, opening 0.25–1.10 m
cx0, cx1 = 372, 436
top = GY - 2200 * s
g.append(f'<rect x="{cx0 - 18}" y="{r(top - 8)}" width="{cx1 - cx0 + 36}" height="6" fill="{LAV}"/>')
g.append(f'<rect x="{cx0}" y="{r(top)}" width="{cx1 - cx0}" height="{r(2200 * s)}" fill="#E9E5EC" stroke="{FAINT}" stroke-width="1"/>')
g.append(f'<rect x="{cx0}" y="{r(GY - 1100 * s)}" width="{cx1 - cx0}" height="{r(850 * s)}" fill="#FFFFFF" stroke="{ACC}" stroke-width="1.5"/>')
g.append(hair(cx0, GY - 1650 * s, cx1, GY - 1650 * s, FAINT))
g.append(text((cx0 + cx1) / 2, GY - 1350 * s + 4, "柜格", T_CAP, MUTED, "middle"))
g.append(text((cx0 + cx1) / 2, GY + 18, "洞口", T_CAP, ACC, "middle", True))
# inside: docked robot (front faces the opening) and one charging robot
g += RG.side(cx1 + 300 * s + 4, GY, s, sw=1, facing=-1)
g += RG.side(640, GY, s, sw=1, facing=-1)
g.append(hair(684, GY - 1300 * s, 684, GY, MUTED, 3))
g.append(text(640, GY - 1080 * s - 14, "东墙充电候车", T_CAP, MUTED, "middle"))
# road
g.append(f'<line x1="500" y1="{GY - 196}" x2="880" y2="{GY - 196}" stroke="{ACC}" stroke-width="1.5" marker-end="url(#arrowAccent)"/>')
g.append(text(690, GY - 206, "出站", T_CAP, ACC, "middle", True))
g += RG.side(800, GY, s, sw=1, facing=1)
# building at its own smaller scale (0.06 px/mm); robot and resident share it
s2 = 0.042; fl = 2900 * s2
bx0, bx1 = 920, MR - 10
g.append(f'<rect x="{bx0}" y="{r(GY - 2 * fl)}" width="{bx1 - bx0}" height="{r(2 * fl)}" fill="#FFFFFF" stroke="{MUTED}" stroke-width="1.2"/>')
g.append(hair(bx0, GY - fl, bx1, GY - fl, LINE))
g.append(f'<rect x="938" y="{r(GY - 2 * fl)}" width="36" height="{r(2 * fl)}" fill="{BG2}" stroke="{FAINT}" stroke-width="1"/>')
g.append(f'<line x1="956" y1="{GY - 8}" x2="956" y2="{r(GY - fl - 10)}" stroke="{ACC}" stroke-width="1.5" stroke-dasharray="5,4" marker-end="url(#arrowAccent)"/>')
g.append(text(982, GY - 40, "乘梯", T_CAP, ACC))
g += RG.side(1060, GY - fl, s2, sw=0.8, facing=1)
g.append(f'<rect x="1104" y="{r(GY - fl - 2100 * s2)}" width="{r(900 * s2)}" height="{r(2100 * s2)}" fill="{BG2}" stroke="{MUTED}" stroke-width="1"/>')
g += RG.person(1150, GY - fl, s2, fill="#9A969C")
g.append(text(1080, r(GY - 2 * fl - 10), "入户门外交付", T_CAP, ACC, "middle", True))
o.append(group("section-diagram", (ML, 206, CW, 352), g))
st = [hair(ML, 566, MR, 566),
      text(ML, 604, '<tspan font-weight="bold" fill="#3B1F4A">不在家</tspan>  存柜，居民外侧自取', T_BODY, INK),
      text(640, 604, '<tspan font-weight="bold" fill="#3B1F4A">一车三用</tspan>  配送 · 随行 · 巡逻', T_BODY, INK, "middle"),
      text(MR, 604, '<tspan font-weight="bold" fill="#3B1F4A">在家</tspan>  机器人送到入户门外', T_BODY, INK, "end")]
o.append(group("statements", (ML, 560, CW, 56), st))
o.append(foot("05", "比例：人物 1.70 m、机器人 1.08 m 同比例绘制；楼栋部分缩小示意"))
write("05_系统总览剖面.svg", o)

# ---------------- P06 four gate stations
o = [head("二 · 节点设计", "四个人行门各设一座门站", "同一标准模块，按各门宽度与岗亭位置适配")]
ph = 420; pw = r(ph * 1385 / 1600); px, py = ML, 200; s = pw / 1385
m = [f'<image href="../images/site_plan.jpg" x="{px}" y="{py}" width="{pw}" height="{ph}" preserveAspectRatio="xMidYMid meet"/>']
for k, (u, v) in {1: (985, 103), 2: (335, 103), 3: (278, 1478), 4: (580, 1498)}.items():
    cx, cy = r(px + s * u), r(py + s * v)
    m.append(f'<circle cx="{cx}" cy="{cy}" r="11" fill="{ACC}" stroke="#FFFFFF" stroke-width="2"/>')
    m.append(text(cx, cy + 4.5, str(k), T_LABEL, "#FFFFFF", "middle", True))
o.append(group("site-plan", (px, py, pw, ph), m))
cw, ch, gx = 320, 186, 40
X0 = MR - 2 * cw - gx
cells = [(2, "② 西北口", X0, 200, None), (1, "① 东北口", X0 + cw + gx, 200, "gate1_ne.jpg"),
         (3, "③ 西南口", X0, 438, "gate3_sw.jpg"), (4, "④ 东南口", X0 + cw + gx, 438, "gate4_se.jpg")]
for k, lab, x, y, img in cells:
    if img:
        g = [f'<image href="../images/{img}" x="{x}" y="{y}" width="{cw}" height="{ch}" preserveAspectRatio="xMidYMid slice"/>']
    else:
        g = [f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" fill="{BG2}"/>', text(x + cw / 2, y + ch / 2 + 5, "现状照片（待补）", T_LABEL, FAINT, "middle")]
    g.append(text(x, y + ch + 24, lab, T_BODY, INK, bold=True))
    o.append(group(f"gate-{k}", (x, y, cw, ch + 32), g))
o.append(foot("06", "来源：总平面引自 1021 汇报框架；现状照片为 2026.11 调研"))
write("06_四座门站的位置.svg", o)

# ---------------- P08 station views
o = [head("二 · 节点设计", "街侧是一面取件墙，院内是机器人后场", "外侧骑手与居民存取，内侧机器人停靠、补位与充电")]
w = (CW - 32) / 2; h = r(w * 2 / 3)
for i, (img, lab, sub) in enumerate((("photo_outside.png", "外侧", "街道视角"), ("photo_inside.png", "内侧", "小区视角"))):
    x = r(ML + i * (w + 32))
    o.append(group(f"view-{i + 1}", (x, 206, w, h + 40), [
        f'<image href="../images/{img}" x="{x}" y="210" width="{r(w)}" height="{h}" preserveAspectRatio="xMidYMid slice"/>',
        text(x, 210 + h + 30, f'<tspan font-weight="bold" fill="#222222">{lab}</tspan>  {sub}', T_LABEL, MUTED)]))
o.append(foot("08"))
write("08_门站效果.svg", o)
print("p05-08 ok")
