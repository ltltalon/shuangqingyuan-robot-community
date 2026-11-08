import json, math, subprocess
from common import *
import robot_geo as RG

# ---------------- P07 station plan (1 unit = 10 mm; robot 50 × 60 units)
S = 0.6; OX = ML; OY = 208
X = lambda u: r(OX + S * u); Y = lambda v: r(OY + S * v); L = lambda d: r(S * d)
def pts(*p): return " ".join(f"{X(a)},{Y(b)}" for a, b in p)
def pd(*p): return "M" + " L".join(f"{X(a)} {Y(b)}" for a, b in p)

o = [head("二 · 节点设计", "外侧存取，内侧全部留给机器人", "柜体代替原围栏作为边界，充电候车位沿东墙竖排", defs=markers("arrowAccent", "arrowGrey"))]
g = []
g.append(f'<rect x="{X(0)}" y="{Y(0)}" width="{L(1000)}" height="{L(150)}" fill="{BG2}"/>')
g.append(f'<g fill="none" stroke="#C9C5CC" stroke-width="1" stroke-dasharray="4,3">' + "".join(f'<rect x="{X(u)}" y="{Y(10)}" width="{L(140)}" height="{L(46)}"/>' for u in (330, 490, 650, 810)) + '</g>')
g.append(f'<rect x="{X(665)}" y="{Y(21)}" width="{L(110)}" height="{L(24)}" rx="6" fill="#FFFFFF" stroke="{MUTED}" stroke-width="1"/>')
g.append(f'<line x1="{X(700)}" y1="{Y(15)}" x2="{X(700)}" y2="{Y(51)}" stroke="{MUTED}" stroke-width="1.2"/>')
g.append(f'<rect x="{X(300)}" y="{Y(92)}" width="{L(600)}" height="{L(58)}" fill="{PALE}"/>')
for u in (360, 500):
    g.append(f'<ellipse cx="{X(u)}" cy="{Y(121)}" rx="{L(22)}" ry="{L(11)}" fill="#FFFFFF" stroke="{MUTED}" stroke-width="1"/>')
    g.append(f'<circle cx="{X(u)}" cy="{Y(121)}" r="{L(8)}" fill="{LINE}" stroke="{MUTED}" stroke-width="0.8"/>')
g.append(f'<g stroke="{FAINT}" stroke-width="3"><line x1="{X(0)}" y1="{Y(178)}" x2="{X(40)}" y2="{Y(178)}"/><line x1="{X(180)}" y1="{Y(178)}" x2="{X(300)}" y2="{Y(178)}"/><line x1="{X(900)}" y1="{Y(178)}" x2="{X(1000)}" y2="{Y(178)}"/></g>')
g.append(f'<g fill="none" stroke="{FAINT}" stroke-width="1" stroke-dasharray="4,3"><path d="M{X(40)} {Y(178)} A{L(70)} {L(70)} 0 0 1 {X(110)} {Y(248)}"/><path d="M{X(180)} {Y(178)} A{L(70)} {L(70)} 0 0 0 {X(110)} {Y(248)}"/></g>')
g.append(f'<rect x="{X(300)}" y="{Y(210)}" width="{L(660)}" height="{L(330)}" fill="#F7F3F8"/>')
g.append(f'<line x1="{X(960)}" y1="{Y(174)}" x2="{X(960)}" y2="{Y(540)}" stroke="{MUTED}" stroke-width="4"/>')
g.append(f'<rect x="{X(300)}" y="{Y(150)}" width="{L(600)}" height="{L(60)}" fill="#FFFFFF" stroke="{MUTED}" stroke-width="1"/>')
g.append(f'<g stroke="{LINE}" stroke-width="1">' + "".join(f'<line x1="{X(u)}" y1="{Y(150)}" x2="{X(u)}" y2="{Y(210)}"/>' for u in (350, 400, 800, 850)) + '</g>')
g.append(f'<g fill="{PRI}"><rect x="{X(367)}" y="{Y(144)}" width="{L(16)}" height="{L(8)}"/><rect x="{X(817)}" y="{Y(144)}" width="{L(16)}" height="{L(8)}"/></g>')
g.append(f'<g fill="#E8E0EC" stroke="{ACC}" stroke-width="1.2">' + "".join(f'<rect x="{X(u)}" y="{Y(150)}" width="{L(60)}" height="{L(60)}"/>' for u in (470, 570, 670)) + '</g>')
g.append(f'<g fill="none" stroke="{LAV}" stroke-width="2"><polyline points="{pts((300, 210), (300, 540), (330, 540))}"/><polyline points="{pts((390, 540), (810, 540))}"/><polyline points="{pts((870, 540), (960, 540))}"/></g>')
for u in (475, 575):   # docked, front edge facing the opening
    g.append(f'<rect x="{X(u)}" y="{Y(214)}" width="{L(50)}" height="{L(60)}" rx="3" fill="#FFFFFF" stroke="{PRI}" stroke-width="1"/>')
    g.append(f'<line x1="{X(u + 5)}" y1="{Y(215.5)}" x2="{X(u + 45)}" y2="{Y(215.5)}" stroke="{ACC}" stroke-width="2.5"/>')
g.append(f'<rect x="{X(675)}" y="{Y(214)}" width="{L(50)}" height="{L(60)}" rx="3" fill="none" stroke="{ACC}" stroke-width="1" stroke-dasharray="4,3"/>')
for v in (232, 304, 376, 448):   # charging row, backs to the east wall
    g.append(f'<rect x="{X(895)}" y="{Y(v)}" width="{L(60)}" height="{L(50)}" rx="3" fill="#FFFFFF" stroke="{PRI}" stroke-width="1"/>')
    g.append(f'<line x1="{X(896.5)}" y1="{Y(v + 5)}" x2="{X(896.5)}" y2="{Y(v + 45)}" stroke="{ACC}" stroke-width="2.5"/>')
    g.append(f'<rect x="{X(955)}" y="{Y(v + 15)}" width="{L(5)}" height="{L(20)}" fill="{ACC}"/>')
g.append(f'<rect x="{X(190)}" y="{Y(182)}" width="{L(100)}" height="{L(118)}" fill="#EDEBEE" stroke="{FAINT}" stroke-width="1"/>')
g.append(f'<rect x="{X(205)}" y="{Y(318)}" width="{L(60)}" height="{L(50)}" rx="3" fill="none" stroke="{FAINT}" stroke-width="1" stroke-dasharray="4,3"/>')
g.append(f'<rect x="{X(0)}" y="{Y(570)}" width="{L(1000)}" height="{L(70)}" fill="#EDEBEE"/>')
g.append(f'<g fill="{LINE}"><rect x="{X(330)}" y="{Y(546)}" width="{L(60)}" height="{L(14)}"/><rect x="{X(810)}" y="{Y(546)}" width="{L(60)}" height="{L(14)}"/></g>')
g.append(f'<path d="{pd((892, 330), (700, 330), (700, 278))}" fill="none" stroke="{ACC}" stroke-width="1.5" marker-end="url(#arrowAccent)"/>')
g.append(f'<path d="{pd((500, 276), (500, 390), (360, 390), (360, 585))}" fill="none" stroke="{ACC}" stroke-width="1.5" marker-end="url(#arrowAccent)"/>')
g.append(f'<path d="{pd((840, 585), (840, 474), (890, 474))}" fill="none" stroke="{ACC}" stroke-width="1.5" stroke-dasharray="6,4" marker-end="url(#arrowAccent)"/>')
g.append(f'<path d="{pd((250, 585), (240, 372))}" fill="none" stroke="{FAINT}" stroke-width="1.5" stroke-dasharray="2,4" marker-end="url(#arrowGrey)"/>')
g.append(f'<path d="{pd((0, 76), (330, 76), (330, 90))}" fill="none" stroke="{FAINT}" stroke-width="1.5" stroke-dasharray="6,4" marker-end="url(#arrowGrey)"/>')
g.append(f'<path d="{pd((320, 140), (110, 140), (110, 560))}" fill="none" stroke="{FAINT}" stroke-width="1.5" stroke-dasharray="6,4" marker-end="url(#arrowGrey)"/>')
def T(u, v, s, size=T_CAP, fill=MUTED, anchor=None, bold=False): g.append(text(X(u), Y(v), s, size, fill, anchor, bold))
T(14, 36, "街侧（外）", T_LABEL, MUTED, bold=True)
T(985, 40, "骑手短停", anchor="end")
T(709, 126, "存取区：骑手存件 · 居民取件", T_CAP, ACC, "middle", True)
T(150, 62, "居民", anchor="middle")
T(110, 166, "人行门", anchor="middle")
T(990, 166, "原围栏", anchor="end")
for i, u in enumerate((500, 600, 700)): T(u, 188, f"洞口{i + 1}", T_CAP, ACC, "middle", True)
T(240, 248, "门卫", T_LABEL, INK, "middle", True)
T(272, 350, "异常位")
T(535, 312, "停靠位 · 对准洞口", T_CAP, ACC)
T(790, 318, "补位", T_CAP, ACC, "middle", True)
T(882, 520, "充电候车 · 沿东墙竖排", T_CAP, ACC, "end", True)
T(972, 316, "东墙", T_LABEL, INK, bold=True)
T(600, 470, "机器人专用 · 居民不进入", anchor="middle")
g.append(lines(X(122), Y(486), ["取件后", "进门回家"], T_CAP, MUTED, lh=17))
T(600, 614, "小区内部道路", anchor="middle")
T(372, 614, "出站", T_CAP, ACC, bold=True)
T(828, 614, "回站", T_CAP, ACC, "end", True)
o.append(group("station-plan", (ML, 200, 630, 400), g))
lx = 780; ly = 226; rows = [text(lx, ly, "图例", T_LABEL, INK, bold=True)]
items = [("robot", "机器人 50 × 60 cm（紫边为屏幕与舱门）"), ("solid", "机器人出站、补位"), ("dash", "机器人回站"), ("grey", "居民"),
         ("dot", "异常件"), ("screen", "柜体操作屏"), ("contact", "充电触点")]
y = ly + 36
for k, t in items:
    if k == "robot": rows.append(f'<rect x="{lx + 4}" y="{y - 13}" width="30" height="18" rx="3" fill="#FFFFFF" stroke="{PRI}" stroke-width="1"/><line x1="{lx + 7}" y1="{y - 12}" x2="{lx + 31}" y2="{y - 12}" stroke="{ACC}" stroke-width="2.5"/>')
    if k == "solid": rows.append(f'<line x1="{lx}" y1="{y - 5}" x2="{lx + 36}" y2="{y - 5}" stroke="{ACC}" stroke-width="1.5" marker-end="url(#arrowAccent)"/>')
    if k == "dash": rows.append(f'<line x1="{lx}" y1="{y - 5}" x2="{lx + 36}" y2="{y - 5}" stroke="{ACC}" stroke-width="1.5" stroke-dasharray="6,4" marker-end="url(#arrowAccent)"/>')
    if k == "grey": rows.append(f'<line x1="{lx}" y1="{y - 5}" x2="{lx + 36}" y2="{y - 5}" stroke="{FAINT}" stroke-width="1.5" stroke-dasharray="6,4" marker-end="url(#arrowGrey)"/>')
    if k == "dot": rows.append(f'<line x1="{lx}" y1="{y - 5}" x2="{lx + 36}" y2="{y - 5}" stroke="{FAINT}" stroke-width="1.5" stroke-dasharray="2,4" marker-end="url(#arrowGrey)"/>')
    if k == "screen": rows.append(f'<rect x="{lx + 11}" y="{y - 9}" width="14" height="7" fill="{PRI}"/>')
    if k == "contact": rows.append(f'<rect x="{lx + 15}" y="{y - 14}" width="5" height="16" fill="{ACC}"/>')
    rows.append(text(lx + 52, y, t, T_LABEL, INK))
    y += 32
y += 12
rows.append(f'<g stroke="{MUTED}" stroke-width="1.2"><line x1="{lx}" y1="{y}" x2="{lx + 60}" y2="{y}"/><line x1="{lx}" y1="{y - 4}" x2="{lx}" y2="{y + 4}"/><line x1="{lx + 30}" y1="{y - 4}" x2="{lx + 30}" y2="{y + 4}"/><line x1="{lx + 60}" y1="{y - 4}" x2="{lx + 60}" y2="{y + 4}"/></g>')
rows.append(text(lx + 72, y + 4, "0–1 m", T_CAP, MUTED))
rows.append(lines(lx, y + 60, ["模块约 6 m 宽、后场进深约 3.3 m，", "按各门现状调整"], T_LABEL, MUTED, lh=22))
o.append(group("legend", (lx, 208, 420, y + 92 - 208), rows))
o.append(foot("07"))
write("07_门站平面.svg", o)

# ---------------- P09 street-side elevation (mm, drawn to scale)
o = [head("二 · 节点设计", "一面墙完成存件、取件、装车", "柜格用两翼操作屏，装车用机器人屏幕；车停稳才开闸板", defs=markers("arrowAccent"))]
s = 0.0775; GX = ML + 1000 * s + 4; GY = 446
EX = lambda mm: r(GX + mm * s); EY = lambda mm: r(GY - mm * s)
def erect(x0, y0, x1, y1, fill, stroke=None, sw=0.8):
    st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    return f'<rect x="{EX(x0)}" y="{EY(y1)}" width="{r((x1 - x0) * s)}" height="{r((y1 - y0) * s)}" fill="{fill}"{st}/>'
g = []
OPEN = [(2040, 2600), (2720, 3280), (3400, 3960)]
for x0, x1 in OPEN: g.append(erect(x0, 250, x1, 1100, "#EDEBEE"))
for x0, x1 in OPEN[:2]: g += RG.front(EX((x0 + x1) / 2), GY, s, sw=0.6)
g.append(erect(-200, 2250, 6200, 2330, LAV))
for a, b in ((0, 1920), (4080, 6000)):
    g.append(erect(a, 200, b, 2200, "#FFFFFF", FAINT))
    g.append(erect(a, 200, b, 1100, PALE))
    for k in range(1, 4): g.append(hair(EX(a + k * 480), EY(200), EX(a + k * 480), EY(2200), LINE, 0.8))
    for yy in (650, 1100, 1466, 1833): g.append(hair(EX(a), EY(yy), EX(b), EY(yy), LINE, 0.8))
    g.append(erect(a + 1000, 1250, a + 1400, 1640, PRI))
g.append(erect(1920, 1100, 4080, 2200, "#FFFFFF", FAINT))
for k in range(1, 4): g.append(hair(EX(1920 + k * 540), EY(1100), EX(1920 + k * 540), EY(2200), LINE, 0.8))
for yy in (1466, 1833): g.append(hair(EX(1920), EY(yy), EX(4080), EY(yy), LINE, 0.8))
for a, b in ((1920, 2040), (2600, 2720), (3280, 3400), (3960, 4080)): g.append(erect(a, 200, b, 1100, "#FFFFFF", FAINT))
g.append(erect(0, 0, 6000, 250, "#E9E5EC", FAINT))
g.append(erect(3400, 250, 3960, 1100, "#E9E5EC", FAINT))
for yy in range(330, 1100, 80): g.append(hair(EX(3400), EY(yy), EX(3960), EY(yy), "#C9C5CC", 0.8))
for x0, x1 in OPEN: g.append(erect(x0, 250, x1, 1100, "none", ACC, 1.2))
g += RG.person(EX(-600), GY, s, fill="#C9C5CC")
g += RG.person(EX(6600), GY, s, fill="#9A969C")
g.append(hair(ML, GY, ML + 640, GY, MUTED, 1.2))
for x_, t in ((-600, "居民"), (960, "外卖柜"), (3000, "三个交接洞口"), (5040, "外卖柜"), (6600, "骑手")):
    g.append(text(EX(x_), GY + 20, t, T_CAP, MUTED, "middle"))
for tx, target, t in ((EX(2320) - 20, (EX(2320), EY(1100)), "机器人屏幕与舱门"), (EX(3680) + 24, (EX(3680), EY(1100)), "闸板 · 无车时关闭")):
    g.append(text(tx, 226, t, T_CAP, ACC, "middle"))
    g.append(hair(tx, 232, target[0], target[1], ACC, 0.8))
g.append(lines(ML, 500, ["两翼柜格：小格放外卖，大格放生鲜、日用品，每翼一块柜体屏；", "洞口高 0.25–1.10 m，正好框住机器人的屏幕与舱门"], T_LABEL, MUTED, lh=22))
o.append(group("elevation", (ML, 212, 640, 316), g))
o.append(group("loading-photo", (760, 212, 440, 293), ['<image href="../images/photo_loading.png" x="760" y="212" width="440" height="293" preserveAspectRatio="xMidYMid slice"/>']))
# four hatch states, pictograms at one scale
st = [("① 无车", "闸板关闭", dict(robot=False, shut=True, arm=False, leave=False)),
      ("② 车到位锁定", "闸板打开，屏幕朝外", dict(robot=True, shut=False, arm=False, leave=False)),
      ("③ 骑手在机器人屏幕上操作", "选门牌号、舱型，放入", dict(robot=True, shut=False, arm=True, leave=False)),
      ("④ 装载完毕", "闸板关闭，出站后下一台补位", dict(robot=True, shut=True, arm=False, leave=True))]
g = [hair(ML, 548, MR, 548)]
ps = 0.032
for i, (t1, t2, f) in enumerate(st):
    x0 = ML + i * 280; gy = 640; wx = x0 + 48
    g.append(hair(x0, gy, x0 + 100, gy, "#C9C5CC"))
    g.append(f'<rect x="{wx - 3}" y="{r(gy - 2200 * ps)}" width="6" height="{r(1100 * ps)}" fill="#C9C5CC"/>')
    g.append(f'<rect x="{wx - 3}" y="{r(gy - 250 * ps)}" width="6" height="{r(250 * ps)}" fill="#C9C5CC"/>')
    if f["shut"]: g.append(f'<rect x="{wx - 2}" y="{r(gy - 1100 * ps)}" width="4" height="{r(850 * ps)}" fill="{PRI}"/>')
    else: g.append(f'<rect x="{wx - 2}" y="{r(gy - 1100 * ps - 4)}" width="4" height="4" fill="{PRI}"/>')
    g += RG.person(wx - 22, gy, ps, fill="#9A969C")
    if f["arm"]: g.append(f'<line x1="{wx - 18}" y1="{r(gy - 1250 * ps)}" x2="{wx + 6}" y2="{r(gy - 1020 * ps)}" stroke="#9A969C" stroke-width="2.5" stroke-linecap="round"/>')
    if f["robot"]:
        g += RG.side(wx + 4 + 300 * ps, gy, ps, sw=0.6, facing=-1)
        if f["leave"]: g.append(f'<line x1="{wx + 26}" y1="{gy - 14}" x2="{wx + 56}" y2="{gy - 14}" stroke="{ACC}" stroke-width="1.5" marker-end="url(#arrowAccent)"/>')
    g.append(text(x0 + 114, 606, t1, T_LABEL, INK, bold=True))
    g.append(text(x0 + 114, 628, t2, T_CAP, MUTED))
o.append(group("hatch-states", (ML, 544, CW, 98), g))
o.append(foot("09"))
write("09_外侧一面墙.svg", o)

# ---------------- P10 flow
S_ = "/private/tmp/claude-502/-Users-talon-Desktop-bot-demo/77ef458d-05af-41d7-b7ba-bc65e80f25d9/scratchpad"
SK = S_ + "/ext/ppt-master/skills/ppt-master"
def presets(items):
    out = subprocess.run([S_ + "/pm/bin/python", SK + "/scripts/preset_shape_svg.py", "render-batch", "--input", "-"], input=json.dumps(items), capture_output=True, text=True, check=True).stdout
    frags = {}; cur = None
    for line in out.splitlines():
        if line.startswith('<g id="'): cur = line.split('"')[1]; frags[cur] = [line]
        elif cur: frags[cur].append(line)
    return {k: "\n".join(v) for k, v in frags.items()}
items = []; texts = {}
def node(id_, preset, x, y, w, h, title, sub, dark=False, grey=False):
    fill = PRI if dark else "#FFFFFF"; stroke = "none" if dark else (FAINT if grey else PRI)
    it = {"preset": preset, "id": id_, "frame": [x, y, w, h], "fill": fill, "stroke": stroke}
    if stroke != "none": it["stroke_width"] = 1.2
    items.append(it)
    tc = "#FFFFFF" if dark else (MUTED if grey else INK); sc = "#E8E0EC" if dark else MUTED
    cx = r(x + w / 2)
    if sub:
        texts[id_] = text(cx, y + h / 2 - 3, title, 14, tc, "middle", True) + text(cx, y + h / 2 + 15, sub, T_CAP, sc, "middle")
    else:
        texts[id_] = text(cx, y + h / 2 + 5, title, 14, tc, "middle", True)
LX, LW = ML, 220
node("n-start", "flowChartTerminator", LX, 216, LW, 50, "骑手到门站", "看用户在平台的备注")
node("n-home", "flowChartDecision", LX + 40, 300, 140, 66, "在家？", None)
node("n-store", "flowChartProcess", LX, 420, LW, 50, "柜体屏选格 · 存入", "系统发取件码")
node("n-pick", "flowChartTerminator", LX, 546, LW, 50, "居民回家", "在外侧凭码取件")
CX, CY, RX, RY = 660, 410, 196, 140; W, H = 156, 50
loop = [("n-load", 180, "洞口装载", "骑手用机器人屏幕", True), ("n-out", 240, "出站", "下一台补位", False), ("n-lift", 300, "乘梯到户", "居民先乘梯", False),
        ("n-door", 0, "入户门外交付", "住户在屏幕输码", False), ("n-back", 60, "返程", "按电量回站", False), ("n-charge", 120, "充电候车", "沿东墙竖排", True)]
boxes = {}
for id_, ang, t, s_, dk in loop:
    nx = CX + RX * math.cos(math.radians(ang)); ny = CY + RY * math.sin(math.radians(ang))
    x = r(nx - W / 2); y = r(ny - H / 2); boxes[id_] = (x, y, W, H, ang)
    node(id_, "flowChartProcess", x, y, W, H, t, s_, dark=dk)
EX_, EW = 1020, 180
node("e-1", "flowChartProcess", EX_, 216, EW, 50, "无人取件 / 超时", "交付未完成", grey=True)
node("e-2", "flowChartProcess", EX_, 326, EW, 50, "机器人回门卫", "停在异常位", grey=True)
node("e-3", "flowChartProcess", EX_, 436, EW, 50, "保安取出", "转存外卖柜", grey=True)
node("e-4", "flowChartTerminator", EX_, 546, EW, 50, "居民回家", "在外侧凭码取件", grey=True)
F = presets(items)
def inside(px, py, b, m=6):
    x, y, w, h, _ = b; return x - m <= px <= x + w + m and y - m <= py <= y + h + m
def pt(a): return (CX + RX * math.cos(math.radians(a)), CY + RY * math.sin(math.radians(a)))
arcs = []; ids = [l[0] for l in loop]
for i, id_ in enumerate(ids):
    b1 = boxes[id_]; b2 = boxes[ids[(i + 1) % 6]]
    a = b1[4]; e = a + 60; s0 = a
    while inside(*pt(s0), b1): s0 += 0.5
    t = e
    while inside(*pt(t), b2): t -= 0.5
    p1 = pt(s0); p2 = pt(t)
    arcs.append(f'<path d="M{r(p1[0])} {r(p1[1])} A{RX} {RY} 0 0 1 {r(p2[0])} {r(p2[1])}" fill="none" stroke="{ACC}" stroke-width="1.5" marker-end="url(#arrowAccent)"/>')
o = [head("二 · 节点设计", "一单的完整流程", "按备注分流，机器人一圈闭环，异常件回门卫转存外卖柜", defs=markers("arrowAccent", "arrowGrey", "arrowPrimary"))]
mx = LX + LW / 2
left = [F["n-start"], texts["n-start"], F["n-home"], texts["n-home"], F["n-store"], texts["n-store"], F["n-pick"], texts["n-pick"],
        f'<line x1="{mx}" y1="266" x2="{mx}" y2="298" stroke="{PRI}" stroke-width="1.2" marker-end="url(#arrowPrimary)"/>',
        f'<line x1="{mx}" y1="366" x2="{mx}" y2="418" stroke="{PRI}" stroke-width="1.2" marker-end="url(#arrowPrimary)"/>',
        f'<line x1="{mx}" y1="470" x2="{mx}" y2="544" stroke="{PRI}" stroke-width="1.2" marker-end="url(#arrowPrimary)"/>',
        f'<path d="M{LX + 180} 333 L{LX + 268} 333 L{LX + 268} 410 L{boxes["n-load"][0] - 2} 410" fill="none" stroke="{ACC}" stroke-width="1.5" marker-end="url(#arrowAccent)"/>',
        text(mx + 10, 398, "不在家", T_CAP, MUTED),
        text(LX + 196, 324, "在家", T_CAP, ACC, bold=True)]
o.append(group("flow-split", (ML, 210, 400 - ML, 392), left))
lp = []
for id_ in ids: lp += [F[id_], texts[id_]]
lp += arcs
lp.append(text(CX, CY + 2, "机器人一圈", 20, PRI, "middle", True))
lp.append(text(CX, CY + 26, "门站 → 入户门外 → 门站", T_CAP, MUTED, "middle"))
o.append(group("flow-loop", (404, 210, 594, 392), lp))
ex = []
for k in ("e-1", "e-2", "e-3", "e-4"): ex += [F[k], texts[k]]
ex.append(f'<path d="M{boxes["n-door"][0] + W + 2} 410 L1004 410 L1004 241 L1018 241" fill="none" stroke="{FAINT}" stroke-width="1.2" stroke-dasharray="5,4" marker-end="url(#arrowGrey)"/>')
for y1, y2 in ((266, 324), (376, 434), (486, 544)):
    ex.append(f'<line x1="{EX_ + EW / 2}" y1="{y1}" x2="{EX_ + EW / 2}" y2="{y2}" stroke="{FAINT}" stroke-width="1.2" marker-end="url(#arrowGrey)"/>')
o.append(group("flow-exception", (1000, 210, 200, 392), ex))
o.append(foot("10"))
write("10_一单的完整流程.svg", o)
print("p07-10 ok")
