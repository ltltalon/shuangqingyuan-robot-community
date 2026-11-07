from common import *
o=[head("三 · 辐射范围与调度","排班层定车做什么，订单层定四件事","在调度沙盘基础上接入真实总图与门站流程")]
C={"配送":"#8A4FA3","随行":"#C8B7D2","巡逻":"#3B1F4A","充电":"#DCD8DE"}
cols=[("夜间",[("巡逻",28),("充电",72)]),("早间平峰",[("配送",42),("随行",29),("充电",29)]),("午餐",[("配送",100)]),
      ("午后平峰",[("配送",42),("随行",29),("充电",29)]),("晚餐",[("配送",100)]),("晚间",[("配送",57),("充电",43)])]
top=232; H=150; g=[]
g.append('<text x="64" y="262" font-size="28" font-weight="bold" fill="#3B1F4A">排班层</text>')
g.append('<text x="64" y="292" font-size="18" fill="#6E6A72">按时段分配</text>')
for i,(lab,segs) in enumerate(cols):
    x=260+i*100; y=top+H
    for k,p in segs:
        h=H*p/100
        g.append(f'<rect x="{x}" y="{r(y-h+1)}" width="64" height="{r(h-2)}" fill="{C[k]}"/>')
        y-=h
    g.append(f'<text x="{x+32}" y="{top+H+28}" font-size="18" fill="#6E6A72" text-anchor="middle">{lab}</text>')
g.append(f'<line x1="250" y1="{top+H}" x2="834" y2="{top+H}" stroke="#9A969C" stroke-width="1"/>')
for i,k in enumerate(("配送","随行","巡逻","充电")):
    y=252+i*34
    g.append(f'<rect x="900" y="{y-14}" width="16" height="16" fill="{C[k]}"/><text x="926" y="{y}" font-size="18" fill="#222222">{k}</text>')
g.append('<text x="900" y="404" font-size="18" fill="#6E6A72">柱高：各模式占全站车辆的比例</text>')
g.append('<text x="900" y="380" font-size="18" fill="#8A4FA3">情景数据 · 示意比例</text>')
o.append('  <g id="layer-schedule" data-pptx-bounds="64 206 1152 214">\n    '+"\n    ".join(g)+"\n  </g>\n")
d=[('<line x1="64" y1="440" x2="1216" y2="440" stroke="#DCD8DE" stroke-width="1"/>')]
d.append('<text x="64" y="512" font-size="28" font-weight="bold" fill="#3B1F4A">订单层</text>')
d.append('<text x="64" y="542" font-size="18" fill="#6E6A72">每一单的四个决策</text>')
dec=[("1","谁来装","队首、电量够的车补位"),("2","何时走","满舱、等待到上限或顺路"),("3","怎么走","按楼栋顺路，居民先乘梯"),("4","回哪里","电量低充电，余缺跨站调拨")]
for i,(n,t,s) in enumerate(dec):
    x=260+i*244
    d.append(f'<rect x="{x}" y="478" width="40" height="3" fill="#8A4FA3"/>')
    d.append(f'<text x="{x}" y="530" font-size="28" font-weight="bold" fill="#8A4FA3">{n}<tspan fill="#222222">  {t}</tspan></text>')
    d.append(f'<text x="{x}" y="572" font-size="18" fill="#6E6A72">{s}</text>')
o.append('  <g id="layer-order" data-pptx-bounds="64 436 1160 150">\n    '+"\n    ".join(d)+"\n  </g>\n")
o.append(foot("14","基础：调度沙盘（门站待命、按需求份额调拨）"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/14_调度两层.svg","w").write("".join(o))
