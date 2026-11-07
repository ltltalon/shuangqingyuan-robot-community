import re, xml.etree.ElementTree as ET
from common import r
CM={"#E7D7EA":"#E8E0EC","#9B6FA3":"#8A4FA3","#F2E8F3":"#F3EEF5","#27182B":"#3B1F4A","#3d2f43":"#3B1F4A","#660774":"#8A4FA3","#D8BCDC":"#C8B7D2",
    "#555":"#6E6A72","#666":"#6E6A72","#777":"#6E6A72","#888":"#9A969C","#8a8a8a":"#9A969C","#999":"#9A969C","#aaa":"#C9C5CC","#bbb":"#C9C5CC","#ccc":"#DCD8DE","#444":"#3B1F4A",
    "#eee":"#F5F4F2","#e6e6e6":"#EDEBEE","#ececec":"#EDEBEE","#f2f2f2":"#F5F4F2","#f4f4f4":"#F5F4F2","#fafafa":"#FAFAFA","#fbf7fb":"#FBF8FC","#fff":"#FFFFFF"}
def c(v): return CM.get(v, v.upper() if v and v.startswith('#') else v)
def convert(src, X, Y, L, skip=lambda tag,a: False, sw=1.0):
    out=[]
    for el in ET.parse(src).getroot().iter():
        tag=el.tag.split('}')[-1]; a=el.attrib
        if tag in ('svg','defs','marker','text','g') or skip(tag,a): continue
        st=''
        if a.get('stroke') and a.get('stroke')!='none':
            st=f' stroke="{c(a["stroke"])}" stroke-width="{r(max(float(a.get("stroke-width","1"))*sw,0.8))}"'
        fill=c(a.get('fill','none'))
        if tag=='rect':
            rx=f' rx="{L(a["rx"])}"' if a.get('rx') else ''
            out.append(f'<rect x="{X(a["x"])}" y="{Y(a["y"])}" width="{L(a["width"])}" height="{L(a["height"])}"{rx} fill="{fill}"{st}/>')
        elif tag=='circle':
            out.append(f'<circle cx="{X(a["cx"])}" cy="{Y(a["cy"])}" r="{L(a["r"])}" fill="{fill}"{st}/>')
        elif tag=='line':
            out.append(f'<line x1="{X(a["x1"])}" y1="{Y(a["y1"])}" x2="{X(a["x2"])}" y2="{Y(a["y2"])}"{st if st else " stroke=\"#6E6A72\""}/>')
        elif tag in ('polygon','polyline'):
            nums=[float(n) for n in re.findall(r'-?\d+\.?\d*',a['points'])]
            pts=" ".join(f"{X(nums[i])},{Y(nums[i+1])}" for i in range(0,len(nums),2))
            out.append(f'<{tag} points="{pts}" fill="{fill}"{st}/>')
        elif tag=='path':
            d=a['d']; toks=re.findall(r'[A-Za-z]|-?\d+\.?\d*',d); res=[]; buf=[]
            for t in toks:
                if t.isalpha():
                    res.append(t)
                else:
                    buf.append(float(t))
                    if len(buf)==2: res.append(f"{X(buf[0])} {Y(buf[1])}"); buf=[]
            out.append(f'<path d="{" ".join(res)}" fill="{fill}"{st}/>')
    return out
