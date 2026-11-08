from common import *
import robot_geo as RG

# ---------------- P05 system overview: axonometric image, numbered markers, key
o = [head("二 · 节点设计", "四座门站，两种交付，一车三用", "柜体代替围栏：外侧人工存取，内侧由机器人送到入户门外")]
IW, IH = 720, 480; IX, IY = ML, 172; k = IW / 1536
def pos(x, y): return r(IX + x * k), r(IY + y * k)
marks = [(1, 452, 690, ACC), (2, 905, 758, FAINT), (3, 955, 572, ACC), (4, 955, 336, ACC), (5, 1205, 298, ACC), (6, 1312, 198, ACC)]
g = [f'<image href="../images/iso_system.png" x="{IX}" y="{IY}" width="{IW}" height="{IH}" preserveAspectRatio="xMidYMid meet"/>']
for n, x, y, c in marks:
    bx, by = pos(x, y)
    g.append(f'<circle cx="{bx}" cy="{by}" r="9.5" fill="{c}" stroke="#FFFFFF" stroke-width="1.5"/>')
    g.append(text(bx, by + 4.2, str(n), T_LABEL, "#FFFFFF", "middle", True))
o.append(group("axonometric", (IX, IY, IW, IH), g))
KX = 840; key = []
rows = [(1, ACC, "骑手装车", "在洞口的机器人屏幕上选门牌号、舱型"),
        (2, FAINT, "存柜取件", "不在家：存入两翼外卖柜，居民外侧凭码取件"),
        (3, ACC, "机器人后场", "装好出站，其余沿东墙充电候车"),
        (4, ACC, "社区道路", "机器人沿路前往楼栋"),
        (5, ACC, "乘梯", "居民先乘梯，机器人再上"),
        (6, ACC, "入户门外", "住户在机器人屏幕上输码取件")]
for i, (n, c, t, d) in enumerate(rows):
    y = 214 + i * 52
    key.append(f'<circle cx="{KX + 9.5}" cy="{y - 5}" r="9.5" fill="{c}"/>')
    key.append(text(KX + 9.5, y - 0.8, str(n), T_LABEL, "#FFFFFF", "middle", True))
    key.append(text(KX + 30, y, t, T_BODY, INK, bold=True))
    key.append(text(KX + 30, y + 20, d, T_LABEL, MUTED))
o.append(group("key", (KX, 196, MR - KX, 330), key))
nt = [hair(KX, 548, MR, 548),
      text(KX, 576, '<tspan font-weight="bold" fill="#3B1F4A">在家</tspan>  机器人送到入户门外', T_LABEL, INK),
      text(KX, 598, '<tspan font-weight="bold" fill="#3B1F4A">不在家</tspan>  存柜，居民外侧自取', T_LABEL, INK),
      text(KX, 620, '<tspan font-weight="bold" fill="#3B1F4A">一车三用</tspan>  配送 · 随行 · 巡逻', T_LABEL, INK)]
o.append(group("statements", (KX, 540, MR - KX, 94), nt))
o.append(foot("05", "示意：机器人约 1.08 m 高，到成人腰部；楼栋为示意"))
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
