from common import *
o=[head("二 · 节点设计","街侧是一面取件墙，院内是机器人后场","外侧骑手与居民存取，内侧机器人停靠、补位与充电")]
for i,(img,lab,sub) in enumerate((("photo_outside.png","外侧","街道视角"),("photo_inside.png","内侧","小区视角"))):
    x=64+i*588
    o.append(f'''  <g id="view-{i+1}" data-pptx-bounds="{x} 218 564 438">
    <image href="../images/{img}" x="{x}" y="222" width="564" height="376" preserveAspectRatio="xMidYMid slice"/>
    <text x="{x}" y="636" font-size="22" fill="#6E6A72"><tspan font-weight="bold" fill="#222222">{lab}</tspan> · {sub}</text>
  </g>
''')
o.append(foot("08"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/08_门站效果.svg","w").write("".join(o))
