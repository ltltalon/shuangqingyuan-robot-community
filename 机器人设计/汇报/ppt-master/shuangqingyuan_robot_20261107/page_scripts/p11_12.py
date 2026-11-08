import math
from common import *
import robot_geo as RG


def badge(x, y, n):
    return [f'<circle cx="{r(x)}" cy="{r(y)}" r="9" fill="{ACC}"/>', text(x, y + 4, str(n), T_CAP, "#FFFFFF", "middle", True)]


# ---------------- P11 parts and functions
o = [head("二 · 节点设计", "三个舱、一块屏，全部在同一面", "腰高 1.08 m 的低重心分舱车：正面装车与取件，背面充电与移离")]
o.append(group("robot-photo", (ML, 204, 260, 418), [
    f'<image href="../images/photo_robot.png" x="{ML}" y="204" width="260" height="390" preserveAspectRatio="xMidYMid slice"/>',
    text(ML, 616, "概念外观", T_CAP, FAINT)]))
s = 0.36; GY = 596; FX, BX = 530, 770
v = RG.View(FX, GY, s); vb = RG.View(BX, GY, s)
g = RG.front(FX, GY, s, sw=1.2) + RG.back(BX, GY, s, sw=1.2)
g.append(hair(FX - 130, GY, BX + 120, GY, MUTED, 1.2))
g.append(text(FX, GY + 26, "正面", T_LABEL, INK, "middle", True))
g.append(text(BX, GY + 26, "背面", T_LABEL, INK, "middle", True))
front_marks = [(1, 1055, 40), (2, 940, 180), (3, RG.STRIP, 220), (4, 695, 210), (5, 405, 210), (6, 160, 250)]
bx = FX - 120
for n, mm, edge in front_marks:
    y = v.Y(mm)
    g.append(hair(bx + 9, y, v.X(-edge), y, ACC, 0.8))
    g += badge(bx, y, n)
back_marks = [(7, 160, 90), (8, 900, 150)]
bx2 = BX + 112
for n, mm, edge in back_marks:
    y = vb.Y(mm)
    g.append(hair(vb.X(edge), y, bx2 - 9, y, ACC, 0.8))
    g += badge(bx2, y, n)
o.append(group("robot-views", (FX - 140, 204, BX + 130 - (FX - 140), 428), g))
key = [("摄像头圆罩", "巡逻取证、行进避障"),
       ("屏幕 · 上倾约 15°", "骑手选门牌号与舱型，住户输码取件"),
       ("状态灯带", "行进 / 交付 / 回站，一眼可辨"),
       ("小舱 ×2 · 并排", "外卖；一单一舱，凭码只开本舱"),
       ("大舱", "生鲜、日用品；重物放低，重心更稳"),
       ("底盘与轮组", "轮径约 220 mm，带悬挂，低速静音"),
       ("充电触点 · 背面", "倒车靠东墙，自动对接充电"),
       ("把手与急停 · 背面", "失能时就地停车，可手动推离")]
KX = 924; k = []
for i, (t, d) in enumerate(key):
    y = 226 + i * 48
    k += badge(KX + 9, y - 5, i + 1)
    k.append(text(KX + 28, y, t, T_LABEL, INK, bold=True))
    k.append(text(KX + 28, y + 19, d, T_CAP, MUTED))
o.append(group("parts-key", (KX, 206, MR - KX, 382), k))
o.append(foot("11", "外廓与轮径取自前期《社区机器人设计方案》，均为概念值，待样机实测"))
write("11_配送机器人.svg", o)

# ---------------- P12 dimensions and envelope
o = [head("二 · 节点设计", "按人和通道定尺度：腰高 1.08 m，占地 0.3 m²", "外廓约 500 × 600 × 1080 mm（宽 × 深 × 高）；舱位高度、转向直径由外廓推算",
          defs=markers("arrowGrey"))]
s = 0.18; GY = 532
PX, FX, SX = ML + 50, ML + 210, ML + 380
vf = RG.View(FX, GY, s); vs = RG.View(SX, GY, s)
g = RG.person(PX, GY, s, fill="#C9C5CC") + RG.front(FX, GY, s, sw=1) + RG.side(SX, GY, s, sw=1, facing=1)
g.append(hair(ML, GY, ML + 560, GY, MUTED, 1.2))
y108 = vf.Y(1080)
g.append(f'<line x1="{PX + 52}" y1="{y108}" x2="{SX + 70}" y2="{y108}" stroke="{ACC}" stroke-width="1" stroke-dasharray="5,4"/>')
g.append(text(SX + 70, y108 - 10, "1.08 m · 约成人肘高", T_CAP, ACC, "end"))
g.append(text(PX, GY + 22, "成人 1.70 m", T_CAP, MUTED, "middle"))


def dim_h(x1, x2, y, label):
    return [hair(x1, y, x2, y, MUTED, 0.8), hair(x1, y - 4, x1, y + 4, MUTED, 0.8), hair(x2, y - 4, x2, y + 4, MUTED, 0.8),
            text((x1 + x2) / 2, y + 16, label, T_CAP, INK, "middle")]


def dim_v(x, y1, y2, label, anchor="end", dx=-8):
    return [hair(x, y1, x, y2, MUTED, 0.8), hair(x - 4, y1, x + 4, y1, MUTED, 0.8), hair(x - 4, y2, x + 4, y2, MUTED, 0.8),
            text(x + dx, (y1 + y2) / 2 + 4, label, T_CAP, INK, anchor)]


g += dim_h(vf.X(-250), vf.X(250), GY + 14, "500")
g += dim_h(vs.X(-300), vs.X(300), GY + 14, "600")
g += dim_v(vf.X(-250) - 14, vf.Y(1080), GY, "1080")
tx = vs.X(300) + 18
for lab, a, b in (("屏幕", RG.SCREEN[0], RG.SCREEN[1]), ("小舱", RG.SMALL[0], RG.SMALL[1]), ("大舱", RG.LARGE[0], RG.LARGE[1])):
    g.append(f'<rect x="{tx}" y="{vs.Y(b)}" width="3" height="{r((b - a) * s)}" fill="{LAV}"/>')
    g.append(text(tx + 10, (vs.Y(a) + vs.Y(b)) / 2 + 4, f"{lab} {a / 1000:.2f}–{b / 1000:.2f} m", T_CAP, MUTED))
o.append(group("elevation", (ML, 206, 600, 362), g))

# top view envelope, front facing up
s = 0.2; CXT = 900; RY0 = 528   # robot back edge
tv = lambda mm: r(RY0 - mm * s)    # distance from the back edge, upwards
tx_ = lambda mm: r(CXT + mm * s)
W, D = RG.W, RG.D
g = []
lane_x = tx_(W / 2 + 120)
g.append(f'<rect x="{lane_x}" y="{tv(D + 420 + 450)}" width="{r(420 * s)}" height="{r((D + 420 + 450) * s)}" fill="#F7F3F8" stroke="{LAV}" stroke-width="1" stroke-dasharray="5,4"/>')
g.append(lines(lane_x + 210 * s, tv(D + 420 + 450) - 22, ["失能时留通行带", "现场实测"], T_CAP, ACC, lh=16, anchor="middle"))
g.append(f'<rect x="{tx_(-300)}" y="{tv(D + 420 + 450)}" width="{r(600 * s)}" height="{r(450 * s)}" fill="{BG2}" stroke="{FAINT}" stroke-width="1" stroke-dasharray="4,3"/>')
g.append(text(CXT, tv(D + 420 + 225) + 4, "取件人站位 600 × 450", T_CAP, MUTED, "middle"))
hy = tv(D)
g.append(f'<path d="M{tx_(-210)} {hy} L{tx_(-210)} {tv(D + 420)} A{r(420 * s)} {r(420 * s)} 0 0 1 {tx_(210)} {hy} Z" fill="{PALE}" stroke="{ACC}" stroke-width="1" stroke-dasharray="4,3"/>')
g.append(text(tx_(-210) - 8, tv(D + 200) + 4, "开舱范围 ≤ 420", T_CAP, ACC, "end"))
rc = math.hypot(W, D) / 2
g.append(f'<circle cx="{CXT}" cy="{tv(D / 2)}" r="{r(rc * s)}" fill="none" stroke="{FAINT}" stroke-width="1" stroke-dasharray="6,4"/>')
g.append(f'<rect x="{tx_(-W / 2)}" y="{tv(D)}" width="{r(W * s)}" height="{r(D * s)}" rx="6" fill="#FFFFFF" stroke="{PRI}" stroke-width="1.2"/>')
g.append(hair(tx_(-W / 2 + 30), tv(D) + 2, tx_(W / 2 - 30), tv(D) + 2, ACC, 3))
g.append(f'<rect x="{tx_(-90)}" y="{RY0 - 3}" width="{r(60 * s)}" height="3" fill="{ACC}"/><rect x="{tx_(30)}" y="{RY0 - 3}" width="{r(60 * s)}" height="3" fill="{ACC}"/>')
g.append(text(CXT, tv(D / 2) + 4, "前 ↑", T_CAP, MUTED, "middle"))
g.append(f'<line x1="{tx_(-rc) - 40}" y1="{tv(D / 2) + 60}" x2="{r(CXT - rc * s * 0.72)}" y2="{r(tv(D / 2) + rc * s * 0.69)}" stroke="{FAINT}" stroke-width="1" marker-end="url(#arrowGrey)"/>')
g.append(lines(tx_(-rc) - 44, tv(D / 2) + 64, ["原地转向", "Ø ≈ 780"], T_CAP, MUTED, lh=16, anchor="end"))
g += [hair(tx_(-W / 2), RY0 + 14, tx_(W / 2), RY0 + 14, MUTED, 0.8), text(CXT, RY0 + 30, "500", T_CAP, INK, "middle")]
g.append(text(CXT + 160, RY0 + 30, "俯视 · 动作与通行范围", T_CAP, INK, "middle", True))
o.append(group("top-envelope", (700, 196, 500, 372), g))

params = [("外廓", "500 × 600 × 1080 mm"), ("原地转向直径", "≈ 780 mm"), ("限速三档", "0.8 / 0.5 / 0.3 m/s"), ("单舱载重", "按 5 kg 设计")]
p = [hair(ML, 572, MR, 572)]
cw = CW / 4
for i, (a, b) in enumerate(params):
    x = ML + i * cw
    p.append(text(x, 598, a, T_CAP, MUTED))
    p.append(text(x, 624, b, 17, PRI, bold=True))
o.append(group("params", (ML, 570, CW, 62), p))
o.append(foot("12", "外廓、轮径、限速取自前期《社区机器人设计方案》（概念值）；单舱载重据 Q12 单份 2–5 kg；均待样机实测"))
write("12_机器人参数.svg", o)
print("p11-12 ok")
