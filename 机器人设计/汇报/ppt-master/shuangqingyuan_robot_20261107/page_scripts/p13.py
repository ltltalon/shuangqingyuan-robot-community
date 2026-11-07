from common import *
import re
SRC="/private/tmp/claude-502/-Users-talon-Desktop-bot-demo/77ef458d-05af-41d7-b7ba-bc65e80f25d9/scratchpad/oldsvg/p14_map14.svg"
s=0.2925; px=64; py=196
old=open(SRC).read()
COL={"#660774":("#8A4FA3","#FFFFFF"),"#9B6FA3":("#3B1F4A","#FFFFFF"),"#4a4a52":("#6E6A72","#FFFFFF"),"#b48dbb":("#C8B7D2","#3B1F4A")}
m=[f'<image href="../images/site_plan.jpg" x="{px}" y="{py}" width="405" height="468" preserveAspectRatio="xMidYMid meet"/>',
   f'<rect x="{px}" y="{py}" width="405" height="468" fill="#FFFFFF" fill-opacity="0.35"/>']
for cx,cy,fill,txt in re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="40" fill="(#\w+)"[^>]*></circle><text[^>]*>(\d+)</text>',old):
    f,tc=COL[fill]; x=r(px+s*float(cx)); y=r(py+s*float(cy))
    m.append(f'<circle cx="{x}" cy="{y}" r="13" fill="{f}" stroke="#FFFFFF" stroke-width="1.5"/><text x="{x}" y="{r(y+6)}" font-size="18" font-weight="bold" fill="{tc}" text-anchor="middle">{txt}</text>')
for cx,cy,stroke,txt in re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="44" fill="#fff" stroke="(#\w+)"[^>]*></circle><text[^>]*>(.)</text>',old):
    f,_=COL[stroke]; x=r(px+s*float(cx)); y=r(py+s*float(cy))
    m.append(f'<circle cx="{x}" cy="{y}" r="15" fill="#FFFFFF" stroke="{f}" stroke-width="4"/><text x="{x}" y="{r(y+7)}" font-size="22" font-weight="bold" fill="{f if f!="#C8B7D2" else "#3B1F4A"}" text-anchor="middle">{txt}</text>')
o=[head("三 · 辐射范围与调度","四站就近分区","按总图路网距离，每栋楼归最近的门站")]
o.append('  <g id="zone-map" data-pptx-bounds="64 196 405 468">\n    '+"\n    ".join(m)+"\n  </g>\n")
cells=[("②","西北口","#3B1F4A","#FFFFFF",6,"2、3、4、10、11、12 号楼",520,206),
       ("①","东北口","#8A4FA3","#FFFFFF",5,"5、6、7、8、9 号楼",880,206),
       ("③","西南口","#6E6A72","#FFFFFF",4,"13、14、15、16 号楼",520,444),
       ("④","东南口","#C8B7D2","#3B1F4A",8,"17–24 号楼",880,444)]
for k,name,f,tc,n,lst,x,y in cells:
    numc = f if f!="#C8B7D2" else "#8A4FA3"
    g=[f'<line x1="{x}" y1="{y}" x2="{x+336}" y2="{y}" stroke="#DCD8DE" stroke-width="1"/>',
       f'<rect x="{x}" y="{y}" width="40" height="4" fill="{f}"/>',
       f'<text x="{x}" y="{y+42}" font-size="22" font-weight="bold" fill="#222222">门站 {k}<tspan font-weight="normal" fill="#6E6A72">  {name}</tspan></text>',
       f'<text x="{x}" y="{y+128}" font-size="72" font-weight="bold" fill="{numc}">{n}<tspan font-size="22" fill="#222222" font-weight="normal"> 栋</tspan></text>',
       f'<text x="{x}" y="{y+170}" font-size="18" fill="#6E6A72">{lst}</text>']
    o.append(f'  <g id="station-{"①②③④".index(k)+1}" data-pptx-bounds="{x} {y-2} 336 190">\n    '+"\n    ".join(g)+"\n  </g>\n")
o.append(foot("13","依据：1021 汇报框架总平面，沿图中道路计算各楼到四站的距离"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/13_四站就近分区.svg","w").write("".join(o))
print(len(m))
