from common import *
from oldgeo import convert
SRC="/private/tmp/claude-502/-Users-talon-Desktop-bot-demo/77ef458d-05af-41d7-b7ba-bc65e80f25d9/scratchpad/oldsvg/p12_robot.svg"
s=0.7825; ox=410; oy=262
X=lambda u: r(ox+s*float(u)); Y=lambda v: r(oy+s*float(v)); L=lambda d: r(s*float(d))
geo=convert(SRC,X,Y,L,sw=0.9)
T=[]
def t(u,v,txt,size=18,fill="#6E6A72",anchor=None,bold=False):
    a=f' text-anchor="{anchor}"' if anchor else ""; b=' font-weight="bold"' if bold else ""
    T.append(f'<text x="{X(u)}" y="{Y(v)}" font-size="{size}" fill="{fill}"{a}{b}>{txt}</text>')
for u,txt in ((205,"正面"),(425,"侧面"),(630,"背面：靠东墙充电"),(860,"舱内剖面")): t(u,20,txt,22,"#222222","middle",True)
t(205,107,"取件码",18,"#FFFFFF","middle")
for v,txt in ((108,"屏幕"),(152,"小舱"),(200,"小舱"),(270,"大舱")): t(137,v,txt,18,"#8A4FA3" if txt!="屏幕" else "#3B1F4A","end")
t(345,200,"舱门面",18,"#8A4FA3","end")
for v,txt in ((152,"餐袋杯托"),(200,"餐袋"),(270,"生鲜")): t(938,v,txt,18,"#8A4FA3")
for u,txt in ((40,"1.70 m"),(205,"≈600"),(425,"≈700")): t(u,400,txt,18,"#6E6A72","middle")
t(700,214,"≈1570",18,"#6E6A72")
o=[head("二 · 节点设计","三个舱、一块屏，全部在同一面","下方大舱装生鲜，上方两个小舱装外卖，装车与取件都在这一面")]
o.append('''  <g id="robot-photo" data-pptx-bounds="64 206 306 458">
    <image href="../images/photo_robot.png" x="64" y="206" width="305" height="458" preserveAspectRatio="xMidYMid slice"/>
  </g>
''')
o.append(f'  <g id="robot-views" data-pptx-bounds="404 236 820 350">\n    '+"\n    ".join(geo+T)+"\n  </g>\n")
o.append('''  <g id="robot-size" data-pptx-bounds="410 600 806 64">
    <line x1="410" y1="608" x2="1216" y2="608" stroke="#DCD8DE" stroke-width="1"/>
    <text x="410" y="650" font-size="22" fill="#222222">外廓 <tspan font-weight="bold" fill="#3B1F4A">≈ 600 × 700 × 1570 mm</tspan>（宽 × 深 × 高）</text>
  </g>
''')
o.append(foot("11"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/11_配送机器人.svg","w").write("".join(o))
print(len(geo))
