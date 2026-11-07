from common import *
import json, math, subprocess
S="/private/tmp/claude-502/-Users-talon-Desktop-bot-demo/77ef458d-05af-41d7-b7ba-bc65e80f25d9/scratchpad"
SK=S+"/ext/ppt-master/skills/ppt-master"
def presets(items):
    out=subprocess.run([S+"/pm/bin/python",SK+"/scripts/preset_shape_svg.py","render-batch","--input","-"],input=json.dumps(items),capture_output=True,text=True,check=True).stdout
    frags={}; cur=None
    for line in out.splitlines():
        if line.startswith('<g id="'): cur=line.split('"')[1]; frags[cur]=[line]
        elif cur: frags[cur].append(line)
    return {k:"\n".join(v) for k,v in frags.items()}
P="#3B1F4A"; A="#8A4FA3"; G="#9A969C"
items=[]; texts={}
def node(id_,preset,x,y,w,h,title,sub,dark=False,grey=False):
    fill=P if dark else "#FFFFFF"; stroke="none" if dark else (G if grey else P)
    it={"preset":preset,"id":id_,"frame":[x,y,w,h],"fill":fill,"stroke":stroke}
    if stroke!="none": it["stroke_width"]=1.5
    items.append(it)
    tc="#FFFFFF" if dark else ("#6E6A72" if grey else "#222222"); sc="#E8E0EC" if dark else "#6E6A72"
    cx=r(x+w/2)
    if sub:
        texts[id_]=f'<text x="{cx}" y="{r(y+h/2-4)}" font-size="22" font-weight="bold" fill="{tc}" text-anchor="middle">{title}</text><text x="{cx}" y="{r(y+h/2+22)}" font-size="18" fill="{sc}" text-anchor="middle">{sub}</text>'
    else:
        texts[id_]=f'<text x="{cx}" y="{r(y+h/2+8)}" font-size="22" font-weight="bold" fill="{tc}" text-anchor="middle">{title}</text>'
# left
node("n-start","flowChartTerminator",64,212,280,64,"骑手到门站","看用户在平台的备注")
node("n-home","flowChartDecision",114,302,180,84,"在家？",None)
node("n-store","flowChartProcess",64,432,280,64,"柜体屏选格 · 存入","系统发取件码")
node("n-pick","flowChartTerminator",64,560,280,64,"居民回家","在外侧凭码取件")
# loop
CX,CY,RX,RY=690,436,224,168; W,H=180,62
loop=[("n-load",180,"洞口装载","骑手用机器人屏幕",True),("n-out",240,"出站","下一台补位",False),("n-lift",300,"乘梯到户","居民先乘梯",False),
      ("n-door",0,"入户门外交付","住户在屏幕输码",False),("n-back",60,"返程","按电量回站",False),("n-charge",120,"充电候车","沿东墙竖排",True)]
boxes={}
for id_,ang,t,s_,dk in loop:
    nx=CX+RX*math.cos(math.radians(ang)); ny=CY+RY*math.sin(math.radians(ang))
    x=r(nx-W/2); y=r(ny-H/2); boxes[id_]=(x,y,W,H,ang)
    node(id_,"flowChartProcess",x,y,W,H,t,s_,dark=dk)
# exception
EX=1028; EW=188
node("e-1","flowChartProcess",EX,212,EW,64,"无人取件 / 超时","交付未完成",grey=True)
node("e-2","flowChartProcess",EX,320,EW,64,"机器人回门卫","停在异常位",grey=True)
node("e-3","flowChartProcess",EX,428,EW,64,"保安取出","转存外卖柜",grey=True)
node("e-4","flowChartTerminator",EX,560,EW,64,"居民回家","在外侧凭码取件",grey=True)
F=presets(items)
def inside(px,py,b,m=8):
    x,y,w,h,_=b; return x-m<=px<=x+w+m and y-m<=py<=y+h+m
def pt(a): return (CX+RX*math.cos(math.radians(a)), CY+RY*math.sin(math.radians(a)))
arcs=[]
ids=[l[0] for l in loop]
for i,id_ in enumerate(ids):
    b1=boxes[id_]; b2=boxes[ids[(i+1)%6]]
    a=b1[4]; e=a+60
    s=a
    while inside(*pt(s),b1): s+=0.5
    t=e
    while inside(*pt(t),b2): t-=0.5
    p1=pt(s); p2=pt(t)
    arcs.append(f'<path d="M{r(p1[0])} {r(p1[1])} A{RX} {RY} 0 0 1 {r(p2[0])} {r(p2[1])}" fill="none" stroke="{A}" stroke-width="2" marker-end="url(#arrowAccent)"/>')
o=[head("二 · 节点设计","一单的完整流程","按备注分流，机器人一圈闭环，异常件回门卫转存外卖柜",defs=MARKERS.replace("  </defs>","    <marker id=\"arrowPrimary\" viewBox=\"0 0 10 10\" refX=\"9\" refY=\"5\" markerWidth=\"8\" markerHeight=\"8\" orient=\"auto\">\n      <path d=\"M0 0 L10 5 L0 10 Z\" fill=\"#3B1F4A\"/>\n    </marker>\n  </defs>"))]
left=[F["n-start"],texts["n-start"],F["n-home"],texts["n-home"],F["n-store"],texts["n-store"],F["n-pick"],texts["n-pick"],
 f'<line x1="204" y1="276" x2="204" y2="300" stroke="{P}" stroke-width="1.5" marker-end="url(#arrowPrimary)"/>',
 f'<line x1="204" y1="386" x2="204" y2="430" stroke="{P}" stroke-width="1.5" marker-end="url(#arrowPrimary)"/>',
 f'<line x1="204" y1="496" x2="204" y2="558" stroke="{P}" stroke-width="1.5" marker-end="url(#arrowPrimary)"/>',
 f'<path d="M294 344 L350 344 L350 436 L374 436" fill="none" stroke="{A}" stroke-width="2" marker-end="url(#arrowAccent)"/>',
 f'<text x="216" y="416" font-size="18" fill="#6E6A72">不在家</text>',
 f'<text x="306" y="334" font-size="18" font-weight="bold" fill="{A}">在家</text>']
o.append('  <g id="flow-split" data-pptx-bounds="64 206 312 424">\n    '+"\n    ".join(left)+"\n  </g>\n")
lp=[]
for id_ in ids: lp+= [F[id_],texts[id_]]
lp+=arcs
lp.append(f'<text x="{CX}" y="{CY+2}" font-size="28" font-weight="bold" fill="{P}" text-anchor="middle">机器人一圈</text>')
lp.append(f'<text x="{CX}" y="{CY+32}" font-size="18" fill="#6E6A72" text-anchor="middle">门站 → 入户门外 → 门站</text>')
o.append('  <g id="flow-loop" data-pptx-bounds="377 206 628 424">\n    '+"\n    ".join(lp)+"\n  </g>\n")
ex=[]
for k in ("e-1","e-2","e-3","e-4"): ex+=[F[k],texts[k]]
ex.append(f'<path d="M1004 436 L1016 436 L1016 244 L1026 244" fill="none" stroke="{G}" stroke-width="1.5" stroke-dasharray="5,4" marker-end="url(#arrowGrey)"/>')
for y1,y2 in ((276,318),(384,426),(492,558)):
    ex.append(f'<line x1="1122" y1="{y1}" x2="1122" y2="{y2}" stroke="{G}" stroke-width="1.5" marker-end="url(#arrowGrey)"/>')
o.append('  <g id="flow-exception" data-pptx-bounds="1006 206 210 424">\n    '+"\n    ".join(ex)+"\n  </g>\n")
o.append(foot("10"))
open("/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/10_一单的完整流程.svg","w").write("".join(o))
print("ok")
