from common import *
o=[head("收尾","接下来把门站、机器人、调度各做深一层","五项细化设计及其成果",role="ending")]
items=[("01","门站","四门适配的平立剖",["柜体、闸板、东墙充电"]),("02","机器人与交互","三视图与屏幕界面",["舱体尺寸按餐袋、","生鲜袋定"]),
       ("03","楼内段","门禁、梯控与停靠",["单元门、电梯、入户门外"]),("04","调度","四站分区与车数",["真实总图路网，重写代码"]),("05","清扫","清扫路线与排班",["与配送车错峰"])]
W=211.2
for i,(n,t,a,b) in enumerate(items):
    x=r(64+i*(W+24))
    g=[f'<line x1="{x}" y1="268" x2="{r(x+W)}" y2="268" stroke="#DCD8DE" stroke-width="1"/>',
       f'<rect x="{x}" y="266" width="40" height="4" fill="#8A4FA3"/>',
       f'<text x="{x}" y="362" font-size="72" fill="#8A4FA3">{n}</text>',
       f'<text x="{x}" y="430" font-size="28" font-weight="bold" fill="#3B1F4A">{t}</text>',
       f'<text x="{x}" y="478" font-size="22" fill="#222222">{a}</text>']
    sub=f'<text x="{x}" y="516" font-size="18" fill="#6E6A72">{b[0]}'+"".join(f'<tspan x="{x}" dy="26">{l}</tspan>' for l in b[1:])+'</text>'
    g.append(sub)
    o.append(f'  <g id="next-{n}" data-pptx-bounds="{x} 260 {W} 290">\n    '+"\n    ".join(g)+"\n  </g>\n")
o.append(foot("15"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/15_下一步.svg","w").write("".join(o))
