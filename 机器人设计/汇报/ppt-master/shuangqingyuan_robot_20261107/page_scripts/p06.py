from common import *
o=[head("二 · 节点设计","四个人行门各设一座门站","同一标准模块，按各门宽度与岗亭位置适配")]
s=0.2925; px=64; py=196
G={1:(985,103),2:(335,103),3:(278,1478),4:(580,1498)}
m=[f'<image href="../images/site_plan.jpg" x="{px}" y="{py}" width="405" height="468" preserveAspectRatio="xMidYMid meet"/>']
for k,(u,v) in G.items():
    cx=r(px+s*u); cy=r(py+s*v)
    m.append(f'<circle cx="{cx}" cy="{cy}" r="15" fill="#8A4FA3" stroke="#FFFFFF" stroke-width="2"/>')
    m.append(f'<text x="{cx}" y="{r(cy+6.3)}" font-size="18" font-weight="bold" fill="#FFFFFF" text-anchor="middle">{k}</text>')
o.append('  <g id="site-plan" data-pptx-bounds="64 196 405 468">\n    '+"\n    ".join(m)+"\n  </g>\n")
# 2x2 grid: cols x 520 / 880 (w 336), rows y 206 / 444 (h 190)
cells=[(2,"② 西北口",520,206,None),(1,"① 东北口",880,206,"gate1_ne.jpg"),(3,"③ 西南口",520,444,"gate3_sw.jpg"),(4,"④ 东南口",880,444,"gate4_se.jpg")]
for k,lab,x,y,img in cells:
    g=[]
    if img:
        g.append(f'<image href="../images/{img}" x="{x}" y="{y}" width="336" height="190" preserveAspectRatio="xMidYMid slice"/>')
    else:
        g.append(f'<rect x="{x}" y="{y}" width="336" height="190" fill="#F5F4F2"/>')
        g.append(f'<text x="{x+168}" y="{y+101}" font-size="18" fill="#9A969C" text-anchor="middle">现状照片（待补）</text>')
    g.append(f'<text x="{x}" y="{y+222}" font-size="22" font-weight="bold" fill="#222222">{lab}</text>')
    o.append(f'  <g id="gate-{k}" data-pptx-bounds="{x} {y} 336 230">\n    '+"\n    ".join(g)+"\n  </g>\n")
o.append(foot("06","来源：总平面引自 1021 汇报框架；现状照片为 2026.11 调研"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/06_四座门站的位置.svg","w").write("".join(o))
print("ok")
