from common import *
import xml.etree.ElementTree as ET
SRC="/private/tmp/claude-502/-Users-talon-Desktop-bot-demo/77ef458d-05af-41d7-b7ba-bc65e80f25d9/scratchpad/oldsvg/p10_elev.svg"
s=0.645; ox=64; oy=r(206-27*s)
X=lambda u: r(ox+s*float(u)); Y=lambda v: r(oy+s*float(v)); L=lambda d: r(s*float(d))
CM={"#E7D7EA":"#E8E0EC","#9B6FA3":"#C8B7D2","#F2E8F3":"#F3EEF5","#27182B":"#3B1F4A","#3d2f43":"#3B1F4A","#660774":"#8A4FA3","#D8BCDC":"#C8B7D2",
    "#555":"#6E6A72","#666":"#6E6A72","#777":"#6E6A72","#8a8a8a":"#9A969C","#999":"#9A969C","#aaa":"#C9C5CC","#bbb":"#C9C5CC","#444":"#3B1F4A",
    "#eee":"#F5F4F2","#e6e6e6":"#EDEBEE","#ececec":"#EDEBEE","#fafafa":"#FAFAFA","#fff":"#FFFFFF"}
def c(v): return CM.get(v, v.upper() if v and v.startswith('#') else v)
root=ET.parse(SRC).getroot(); ns=''
geo=[]; badges=[]
for el in root.iter():
    tag=el.tag.split('}')[-1]; a=el.attrib
    if tag=='text': continue
    if tag=='rect':
        if float(a['y'])>380: continue
        st=f' stroke="{c(a["stroke"])}" stroke-width="{r(float(a.get("stroke-width","1"))*0.9)}"' if a.get('stroke') and a.get('stroke')!='none' else ''
        rx=f' rx="{L(a["rx"])}"' if a.get('rx') else ''
        geo.append(f'<rect x="{X(a["x"])}" y="{Y(a["y"])}" width="{L(a["width"])}" height="{L(a["height"])}"{rx} fill="{c(a["fill"])}"{st}/>')
    elif tag=='circle':
        cy=float(a['cy'])
        if cy>380: continue
        if a.get('fill')=='#660774' and float(a['r'])==11: badges.append((X(a['cx']),Y(a['cy']))); continue
        st=f' stroke="{c(a["stroke"])}" stroke-width="1.2"' if a.get('stroke') else ''
        geo.append(f'<circle cx="{X(a["cx"])}" cy="{Y(a["cy"])}" r="{max(L(a["r"]),1.2)}" fill="{c(a["fill"])}"{st}/>')
    elif tag=='line':
        geo.append(f'<line x1="{X(a["x1"])}" y1="{Y(a["y1"])}" x2="{X(a["x2"])}" y2="{Y(a["y2"])}" stroke="{c(a["stroke"])}" stroke-width="{r(float(a.get("stroke-width","1"))*0.9)}"/>')
lab=[]
for i,(bx,by) in enumerate(badges):
    L_="ABCDEF"[i]
    lab.append(f'<circle cx="{bx}" cy="{by}" r="12" fill="#8A4FA3" stroke="#FFFFFF" stroke-width="2"/><text x="{bx}" y="{r(by+6.3)}" font-size="18" font-weight="bold" fill="#FFFFFF" text-anchor="middle">{L_}</text>')
for u,t in ((400,"洞口 1"),(530,"洞口 2"),(660,"洞口 3")):
    lab.append(f'<text x="{X(u)}" y="{Y(388)}" font-size="18" fill="#6E6A72" text-anchor="middle">{t}</text>')
for u,t in ((55.5,"居民"),(1004.5,"骑手")):
    lab.append(f'<text x="{X(u)}" y="{Y(388)}" font-size="18" fill="#6E6A72" text-anchor="middle">{t}</text>')
o=[head("二 · 节点设计","一面墙完成存件、取件、装车","柜格用两翼操作屏，装车用机器人屏幕，车停稳才开闸板",defs=MARKERS)]
o.append('  <g id="elevation" data-pptx-bounds="64 198 720 250">\n    '+"\n    ".join(geo+lab)+"\n  </g>\n")
keys=[("A","小格 · 外卖"),("B","大格 · 生鲜、日用品"),("C","柜体屏（两翼各一）"),("D","洞口：机器人自带屏幕与舱门"),("E","闸板（无车时关闭）"),("F","雨棚")]
k=[]
for i,(a,t) in enumerate(keys):
    col=i%3; row=i//3
    kx=64+[0,290,516][col]; ky=474+row*34
    k.append(f'<circle cx="{kx+11}" cy="{ky-6}" r="12" fill="#8A4FA3"/><text x="{kx+11}" y="{ky}" font-size="18" font-weight="bold" fill="#FFFFFF" text-anchor="middle">{a}</text><text x="{kx+30}" y="{ky}" font-size="18" fill="#222222">{t}</text>')
o.append('  <g id="elevation-key" data-pptx-bounds="64 454 720 62">\n    '+"\n    ".join(k)+"\n  </g>\n")
o.append('''  <g id="loading-photo" data-pptx-bounds="800 206 416 280">
    <image href="../images/photo_loading.png" x="800" y="206" width="416" height="277" preserveAspectRatio="xMidYMid slice"/>
  </g>
''')
# four hatch states
st=[("① 无车","闸板关闭",dict(robot=False,shutter="closed",arm=False,leave=False)),
    ("② 车到位锁定","闸板打开，屏幕朝外",dict(robot=True,shutter="open",arm=False,leave=False)),
    ("③ 在机器人屏幕上操作","选门牌号、舱型，放入",dict(robot=True,shutter="open",arm=True,leave=False)),
    ("④ 装载完毕","闸板关闭，出站，下一台补位",dict(robot=True,shutter="closed",arm=False,leave=True))]
g=['<line x1="64" y1="528" x2="1216" y2="528" stroke="#DCD8DE" stroke-width="1"/>']
for i,(t1,t2,f) in enumerate(st):
    x0=64+i*294; y0=548; cx=x0+96
    g.append(f'<line x1="{x0}" y1="{y0+64}" x2="{x0+200}" y2="{y0+64}" stroke="#C9C5CC" stroke-width="1"/>')
    g.append(f'<rect x="{cx-5}" y="{y0}" width="10" height="16" fill="#C9C5CC"/><rect x="{cx-5}" y="{y0+56}" width="10" height="8" fill="#C9C5CC"/>')
    if f["shutter"]=="closed": g.append(f'<rect x="{cx-3}" y="{y0+16}" width="6" height="40" fill="#3B1F4A"/>')
    else: g.append(f'<rect x="{cx-3}" y="{y0+12}" width="6" height="6" fill="#3B1F4A"/>')
    px=cx-48
    g.append(f'<g fill="none" stroke="#6E6A72" stroke-width="1.6"><circle cx="{px}" cy="{y0+10}" r="6" fill="#FFFFFF"/><line x1="{px}" y1="{y0+16}" x2="{px}" y2="{y0+42}"/><line x1="{px}" y1="{y0+42}" x2="{px-6}" y2="{y0+64}"/><line x1="{px}" y1="{y0+42}" x2="{px+6}" y2="{y0+64}"/>'
             +(f'<line x1="{px}" y1="{y0+24}" x2="{cx+8}" y2="{y0+26}"/>' if f["arm"] else f'<line x1="{px}" y1="{y0+24}" x2="{px+8}" y2="{y0+38}"/>')+'</g>')
    if f["robot"]:
        rx=cx+8
        g.append(f'<rect x="{rx}" y="{y0+8}" width="36" height="52" rx="4" fill="#FFFFFF" stroke="#3B1F4A" stroke-width="1.2"/><line x1="{rx+1}" y1="{y0+12}" x2="{rx+1}" y2="{y0+56}" stroke="#8A4FA3" stroke-width="3"/><circle cx="{rx+9}" cy="{y0+62}" r="2.5" fill="#6E6A72"/><circle cx="{rx+27}" cy="{y0+62}" r="2.5" fill="#6E6A72"/>')
        if f["leave"]: g.append(f'<line x1="{rx+44}" y1="{y0+34}" x2="{rx+84}" y2="{y0+34}" stroke="#8A4FA3" stroke-width="2" marker-end="url(#arrowAccent)"/>')
    if i==0:
        g.append(f'<text x="{cx-14}" y="{y0+2}" font-size="18" fill="#9A969C" text-anchor="end">外</text><text x="{cx+14}" y="{y0+2}" font-size="18" fill="#9A969C">内</text>')
    g.append(f'<text x="{x0}" y="{y0+94}" font-size="22" font-weight="bold" fill="#222222">{t1}</text>')
    g.append(f'<text x="{x0}" y="{y0+120}" font-size="18" fill="#6E6A72">{t2}</text>')
o.append('  <g id="hatch-states" data-pptx-bounds="64 522 1152 158">\n    '+"\n    ".join(g)+"\n  </g>\n")
o.append(foot("09"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/09_外侧一面墙.svg","w").write("".join(o))
print(len(geo),len(badges))
