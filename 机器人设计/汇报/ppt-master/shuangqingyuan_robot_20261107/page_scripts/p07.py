from common import *
S=0.7; OX=64; OY=210
X=lambda u: r(OX+S*u); Y=lambda v: r(OY+S*v); L=lambda d: r(S*d)
def pts(*p): return " ".join(f"{X(a)},{Y(b)}" for a,b in p)
def pd(*p): return "M"+" L".join(f"{X(a)} {Y(b)}" for a,b in p)
o=[]
o.append(head("二 · 节点设计","外侧存取，内侧全部留给机器人","柜体代替原围栏作为边界，充电候车位沿东墙竖排",defs=MARKERS))
# ---- plan drawing
g=[]
g.append(f'<rect x="{X(0)}" y="{Y(0)}" width="{L(1000)}" height="{L(150)}" fill="#F5F4F2"/>')
g.append(f'<g fill="none" stroke="#C9C5CC" stroke-width="1" stroke-dasharray="4,3">'+"".join(f'<rect x="{X(u)}" y="{Y(10)}" width="{L(140)}" height="{L(46)}"/>' for u in (330,490,650,810))+'</g>')
g.append(f'<rect x="{X(665)}" y="{Y(21)}" width="{L(110)}" height="{L(24)}" rx="7" fill="#FFFFFF" stroke="#6E6A72" stroke-width="1.2"/>')
g.append(f'<line x1="{X(700)}" y1="{Y(15)}" x2="{X(700)}" y2="{Y(51)}" stroke="#6E6A72" stroke-width="1.5"/>')
g.append(f'<rect x="{X(300)}" y="{Y(92)}" width="{L(600)}" height="{L(58)}" fill="#F3EEF5"/>')
for u in (360,500):
    g.append(f'<ellipse cx="{X(u)}" cy="{Y(121)}" rx="{L(22)}" ry="{L(11)}" fill="#FFFFFF" stroke="#6E6A72" stroke-width="1.2"/><circle cx="{X(u)}" cy="{Y(121)}" r="{L(8)}" fill="#DCD8DE" stroke="#6E6A72" stroke-width="1"/>')
g.append(f'<g stroke="#9A969C" stroke-width="3.5"><line x1="{X(0)}" y1="{Y(178)}" x2="{X(40)}" y2="{Y(178)}"/><line x1="{X(180)}" y1="{Y(178)}" x2="{X(300)}" y2="{Y(178)}"/><line x1="{X(900)}" y1="{Y(178)}" x2="{X(1000)}" y2="{Y(178)}"/></g>')
g.append(f'<g fill="none" stroke="#9A969C" stroke-width="1" stroke-dasharray="4,3"><path d="M{X(40)} {Y(178)} A{L(70)} {L(70)} 0 0 1 {X(110)} {Y(248)}"/><path d="M{X(180)} {Y(178)} A{L(70)} {L(70)} 0 0 0 {X(110)} {Y(248)}"/></g>')
g.append(f'<rect x="{X(300)}" y="{Y(210)}" width="{L(660)}" height="{L(330)}" fill="#F7F3F8"/>')
g.append(f'<line x1="{X(960)}" y1="{Y(174)}" x2="{X(960)}" y2="{Y(540)}" stroke="#6E6A72" stroke-width="5.6"/>')
g.append(f'<rect x="{X(300)}" y="{Y(150)}" width="{L(600)}" height="{L(60)}" fill="#FFFFFF" stroke="#6E6A72" stroke-width="1.2"/>')
g.append(f'<g stroke="#DCD8DE" stroke-width="1">'+"".join(f'<line x1="{X(u)}" y1="{Y(150)}" x2="{X(u)}" y2="{Y(210)}"/>' for u in (350,400,800,850))+'</g>')
g.append(f'<g fill="#3B1F4A"><rect x="{X(367)}" y="{Y(144)}" width="{L(16)}" height="{L(8)}"/><rect x="{X(817)}" y="{Y(144)}" width="{L(16)}" height="{L(8)}"/></g>')
g.append(f'<g fill="#E8E0EC" stroke="#8A4FA3" stroke-width="1.5">'+"".join(f'<rect x="{X(u)}" y="{Y(150)}" width="{L(70)}" height="{L(60)}"/>' for u in (465,565,665))+'</g>')
g.append(f'<g fill="none" stroke="#C8B7D2" stroke-width="2"><polyline points="{pts((300,210),(300,540),(330,540))}"/><polyline points="{pts((390,540),(810,540))}"/><polyline points="{pts((870,540),(960,540))}"/></g>')
for u in (470,570):
    g.append(f'<rect x="{X(u)}" y="{Y(214)}" width="{L(60)}" height="{L(70)}" rx="5" fill="#FFFFFF" stroke="#3B1F4A" stroke-width="1.2"/><line x1="{X(u+6)}" y1="{Y(215)}" x2="{X(u+54)}" y2="{Y(215)}" stroke="#8A4FA3" stroke-width="3.5"/>')
g.append(f'<rect x="{X(670)}" y="{Y(214)}" width="{L(60)}" height="{L(70)}" rx="5" fill="none" stroke="#8A4FA3" stroke-width="1.2" stroke-dasharray="4,3"/>')
for v in (228,300,372,444):
    g.append(f'<rect x="{X(885)}" y="{Y(v)}" width="{L(70)}" height="{L(60)}" rx="5" fill="#FFFFFF" stroke="#3B1F4A" stroke-width="1.2"/><line x1="{X(886)}" y1="{Y(v+6)}" x2="{X(886)}" y2="{Y(v+54)}" stroke="#8A4FA3" stroke-width="3.5"/><rect x="{X(950)}" y="{Y(v+18)}" width="{L(8)}" height="{L(24)}" fill="#8A4FA3"/>')
g.append(f'<rect x="{X(190)}" y="{Y(182)}" width="{L(100)}" height="{L(118)}" fill="#EDEBEE" stroke="#9A969C" stroke-width="1"/>')
g.append(f'<rect x="{X(200)}" y="{Y(312)}" width="{L(80)}" height="{L(60)}" rx="4" fill="none" stroke="#9A969C" stroke-width="1" stroke-dasharray="4,3"/>')
g.append(f'<rect x="{X(0)}" y="{Y(570)}" width="{L(1000)}" height="{L(70)}" fill="#EDEBEE"/>')
g.append(f'<g fill="#DCD8DE"><rect x="{X(330)}" y="{Y(546)}" width="{L(60)}" height="{L(14)}"/><rect x="{X(810)}" y="{Y(546)}" width="{L(60)}" height="{L(14)}"/></g>')
# paths
g.append(f'<path d="{pd((882,330),(700,330),(700,290))}" fill="none" stroke="#8A4FA3" stroke-width="2" marker-end="url(#arrowAccent)"/>')
g.append(f'<path d="{pd((500,288),(500,390),(360,390),(360,585))}" fill="none" stroke="#8A4FA3" stroke-width="2" marker-end="url(#arrowAccent)"/>')
g.append(f'<path d="{pd((840,585),(840,474),(880,474))}" fill="none" stroke="#8A4FA3" stroke-width="2" stroke-dasharray="6,4" marker-end="url(#arrowAccent)"/>')
g.append(f'<path d="{pd((250,585),(245,376))}" fill="none" stroke="#9A969C" stroke-width="2" stroke-dasharray="2,4" marker-end="url(#arrowGrey)"/>')
g.append(f'<path d="{pd((0,76),(330,76),(330,90))}" fill="none" stroke="#9A969C" stroke-width="2" stroke-dasharray="6,4" marker-end="url(#arrowGrey)"/>')
g.append(f'<path d="{pd((320,140),(110,140),(110,560))}" fill="none" stroke="#9A969C" stroke-width="2" stroke-dasharray="6,4" marker-end="url(#arrowGrey)"/>')
t=[]
def T(u,v,s,txt,size=18,fill="#6E6A72",anchor=None,bold=False):
    a=f' text-anchor="{anchor}"' if anchor else ""; b=' font-weight="bold"' if bold else ""
    t.append(f'<text x="{X(u) if u is not None else s}" y="{Y(v)}" font-size="{size}" fill="{fill}"{a}{b}>{txt}</text>')
T(14,34,None,"街侧（外）",22,"#6E6A72",bold=True)
T(965,40,None,"骑手短停",18,"#6E6A72","end")
T(709,128,None,"存取区：骑手存件 · 居民取件",18,"#8A4FA3","middle",True)
T(150,60,None,"居民",18,"#6E6A72","middle")
T(110,166,None,"人行门",18,"#6E6A72","middle")
T(990,166,None,"原围栏",18,"#6E6A72","end")
for i,u in enumerate((500,600,700)): T(u,193,None,f"洞口{i+1}",18,"#8A4FA3","middle",True)
T(240,250,None,"门卫",22,"#222222","middle",True)
T(240,349,None,"异常位",18,"#6E6A72","middle")
T(520,316,None,"停靠位",18,"#8A4FA3")
T(520,350,None,"对准洞口",18,"#8A4FA3")
T(790,320,None,"补位",18,"#8A4FA3","middle",True)
T(872,412,None,"充电候车 · 沿东墙竖排",18,"#8A4FA3","end",True)
T(972,316,None,"东墙",18,"#222222",bold=True)
T(600,486,None,"机器人专用 · 居民不进入",18,"#6E6A72","middle")
T(122,490,None,"取件后",18,"#6E6A72")
T(122,524,None,"进门回家",18,"#6E6A72")
T(600,616,None,"小区内部道路",18,"#6E6A72","middle")
T(372,616,None,"出站",18,"#8A4FA3",bold=True)
T(828,616,None,"回站",18,"#8A4FA3","end",True)
o.append(f'  <g id="station-plan" data-pptx-bounds="64 206 720 456">\n    '+"\n    ".join(g)+"\n    "+"\n    ".join(t)+"\n  </g>\n")
# legend
lx=820; ly=236; rows=[]
rows.append(f'<text x="{lx}" y="{ly}" font-size="18" font-weight="bold" fill="#222222">图例</text>')
items=[("robot","机器人（紫边为屏幕与舱门）"),("solid","机器人出站、补位"),("dash","机器人回站"),("grey","居民"),("dot","异常件"),("screen","柜体操作屏"),("contact","充电触点")]
y=ly+40
for k,txt in items:
    if k=="robot": rows.append(f'<rect x="{lx}" y="{y-14}" width="40" height="22" rx="4" fill="#FFFFFF" stroke="#3B1F4A" stroke-width="1.2"/><line x1="{lx+4}" y1="{y-13}" x2="{lx+36}" y2="{y-13}" stroke="#8A4FA3" stroke-width="3.5"/>')
    if k=="solid": rows.append(f'<line x1="{lx}" y1="{y-6}" x2="{lx+40}" y2="{y-6}" stroke="#8A4FA3" stroke-width="2" marker-end="url(#arrowAccent)"/>')
    if k=="dash": rows.append(f'<line x1="{lx}" y1="{y-6}" x2="{lx+40}" y2="{y-6}" stroke="#8A4FA3" stroke-width="2" stroke-dasharray="6,4" marker-end="url(#arrowAccent)"/>')
    if k=="grey": rows.append(f'<line x1="{lx}" y1="{y-6}" x2="{lx+40}" y2="{y-6}" stroke="#9A969C" stroke-width="2" stroke-dasharray="6,4" marker-end="url(#arrowGrey)"/>')
    if k=="dot": rows.append(f'<line x1="{lx}" y1="{y-6}" x2="{lx+40}" y2="{y-6}" stroke="#9A969C" stroke-width="2" stroke-dasharray="2,4" marker-end="url(#arrowGrey)"/>')
    if k=="screen": rows.append(f'<rect x="{lx+12}" y="{y-10}" width="16" height="8" fill="#3B1F4A"/>')
    if k=="contact": rows.append(f'<rect x="{lx+16}" y="{y-16}" width="6" height="18" fill="#8A4FA3"/>')
    rows.append(f'<text x="{lx+56}" y="{y}" font-size="18" fill="#222222">{txt}</text>')
    y+=36
y+=14
rows.append(f'<g stroke="#6E6A72" stroke-width="1.5"><line x1="{lx}" y1="{y}" x2="{lx+70}" y2="{y}"/><line x1="{lx}" y1="{y-5}" x2="{lx}" y2="{y+5}"/><line x1="{lx+35}" y1="{y-5}" x2="{lx+35}" y2="{y+5}"/><line x1="{lx+70}" y1="{y-5}" x2="{lx+70}" y2="{y+5}"/></g>')
rows.append(f'<text x="{lx+86}" y="{y+6}" font-size="18" fill="#6E6A72">0–1 m</text>')
o.append(f'  <g id="legend" data-pptx-bounds="{lx} 214 396 {y+16-214}">\n    '+"\n    ".join(rows)+"\n  </g>\n")
o.append(foot("07"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/07_门站平面.svg","w").write("".join(o))
print("written")
