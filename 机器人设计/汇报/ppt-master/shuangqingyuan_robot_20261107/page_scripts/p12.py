from common import *
o=[head("二 · 节点设计","同一台车按排班切换配送、随行、巡逻","外形不变，屏幕显示当前任务；清扫车沿用现有设计")]
D=("#3B1F4A","#FFFFFF"); Lt=("#C8B7D2","#3B1F4A"); Ac=("#8A4FA3","#FFFFFF")
segs=[(0,6,"巡逻 · 轮流充电",D),(6,10.5,"平峰：随行 + 配送",Lt),(10.5,13.5,"午餐：全员配送",Ac),(13.5,17,"平峰：随行 + 配送",Lt),
      (17,20.5,"晚餐：全员配送",Ac),(20.5,22,"配送",Lt),(22,24,"巡逻",D)]
g=[]
for a,b,t,(f,tc) in segs:
    x=64+a*48; w=(b-a)*48
    g.append(f'<rect x="{r(x+1)}" y="212" width="{r(w-2)}" height="36" fill="{f}"/>')
    g.append(f'<text x="{r(x+w/2)}" y="236" font-size="18" fill="{tc}" text-anchor="middle">{t}</text>')
for h,anc in ((0,"start"),(6,"middle"),(12,"middle"),(18,"middle"),(24,"end")):
    g.append(f'<text x="{r(64+h*48)}" y="272" font-size="18" fill="#6E6A72" text-anchor="{anc}">{h}:00</text>')
o.append('  <g id="schedule" data-pptx-bounds="64 206 1152 72">\n    '+"\n    ".join(g)+"\n  </g>\n")
cards=[("photo_mode_delivery.png","配送","屏幕：门牌号 · 取件码",64),("photo_mode_escort.png","随行","屏幕：随行中 → 前往 16 号楼",340),
       ("photo_mode_patrol.png","巡逻","屏幕：巡逻中 · 异常即上报",616),("photo_clean.png","清扫车","沿用现有设计",964)]
for i,(img,t,s_,x) in enumerate(cards):
    o.append(f'''  <g id="mode-{i+1}" data-pptx-bounds="{x} 286 252 390">
    <image href="../images/{img}" x="{x}" y="290" width="252" height="320" preserveAspectRatio="xMidYMid slice"/>
    <text x="{x}" y="640" font-size="22" font-weight="bold" fill="#222222">{t}</text>
    <text x="{x}" y="664" font-size="18" fill="#6E6A72">{s_}</text>
  </g>
''')
o.append('  <g id="divider" data-pptx-role="decoration" data-pptx-bounds="914 290 4 320">\n    <line x1="916" y1="290" x2="916" y2="610" stroke="#DCD8DE" stroke-width="1"/>\n  </g>\n')
o.append(foot("12"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/12_一车三用.svg","w").write("".join(o))
