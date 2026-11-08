"""Shared frame for the v3 deck: smaller type, 80 px side margins, more air."""
OUT = "/Users/talon/Desktop/bot_demo/机器人设计/汇报/ppt-master/shuangqingyuan_robot_20261107/svg_output/"
FONT = "'Times New Roman', 'Microsoft YaHei', 'PingFang SC', sans-serif"

# grid
ML, MR = 80, 1200            # content spans 1120 px
CW = MR - ML
TOP, BOT = 200, 628          # content zone

# type scale (px on a 1280 canvas; 1 px = 0.75 pt)
T_TITLE, T_SUB, T_H, T_BODY, T_LABEL, T_CAP = 30, 16, 18, 15, 13, 12

# colours
PRI, ACC, LAV, PALE, BG2 = "#3B1F4A", "#8A4FA3", "#C8B7D2", "#F3EEF5", "#F5F4F2"
INK, MUTED, FAINT, LINE = "#222222", "#6E6A72", "#9A969C", "#DCD8DE"


def r(v):
    v = round(v, 1)
    return int(v) if v == int(v) else v


def head(section, title, subtitle, role="content", defs=""):
    sub = f'\n    <text x="{ML}" y="146" font-size="{T_SUB}" fill="{MUTED}">{subtitle}</text>' if subtitle else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" data-pptx-page-role="{role}" font-family="{FONT}">
{defs}  <rect id="bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF"/>

  <g id="header" data-pptx-bounds="{ML} 52 {CW} 104">
    <line x1="{ML}" y1="66" x2="{ML + 20}" y2="66" stroke="{ACC}" stroke-width="1.5"/>
    <text x="{ML + 30}" y="70" font-size="{T_CAP}" fill="{ACC}">{section}</text>
    <text x="{ML}" y="114" font-size="{T_TITLE}" font-weight="bold" fill="{PRI}">{title}</text>{sub}
  </g>
'''


def foot(num, source=""):
    s = f'    <text x="{ML}" y="680" font-size="{T_CAP}" fill="{FAINT}">{source}</text>\n' if source else ""
    return f'''
  <g id="footer" data-pptx-role="footer" data-pptx-bounds="{ML} 666 {CW} 20">
{s}    <text x="{MR}" y="680" font-size="{T_CAP}" fill="{ACC}" text-anchor="end">{num}</text>
  </g>
</svg>
'''


def group(gid, bounds, items, extra=""):
    b = " ".join(str(r(v)) for v in bounds)
    return f'  <g id="{gid}" data-pptx-bounds="{b}"{extra}>\n    ' + "\n    ".join(items) + "\n  </g>\n"


def text(x, y, s, size=T_BODY, fill=INK, anchor=None, bold=False, extra=""):
    a = f' text-anchor="{anchor}"' if anchor and anchor != "start" else ""
    b = ' font-weight="bold"' if bold else ""
    return f'<text x="{r(x)}" y="{r(y)}" font-size="{size}" fill="{fill}"{a}{b}{extra}>{s}</text>'


def lines(x, y, rows, size=T_BODY, fill=INK, lh=None, anchor=None, bold=False):
    """One <text> paragraph with <tspan> lines."""
    lh = lh or round(size * 1.5)
    first, rest = rows[0], rows[1:]
    t = first + "".join(f'<tspan x="{r(x)}" dy="{lh}">{s}</tspan>' for s in rest)
    return text(x, y, t, size, fill, anchor, bold)


def hair(x1, y1, x2, y2, color=LINE, w=1):
    return f'<line x1="{r(x1)}" y1="{r(y1)}" x2="{r(x2)}" y2="{r(y2)}" stroke="{color}" stroke-width="{w}"/>'


def write(name, parts):
    open(OUT + name, "w").write("".join(parts))


_ARROW = {"arrowAccent": ACC, "arrowGrey": FAINT, "arrowPrimary": PRI}


def markers(*ids):
    body = "".join(f'''    <marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
      <path d="M0 0 L10 5 L0 10 Z" fill="{_ARROW[i]}"/>
    </marker>
''' for i in ids)
    return f"  <defs>\n{body}  </defs>\n"
