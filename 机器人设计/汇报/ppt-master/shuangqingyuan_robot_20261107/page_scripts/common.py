FONT = "'Times New Roman', 'Microsoft YaHei', 'PingFang SC', sans-serif"
def r(v): 
    v = round(v, 1)
    return int(v) if v == int(v) else v
def head(section, title, subtitle, role="content", defs=""):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720" data-pptx-page-role="{role}" font-family="{FONT}">
{defs}  <rect id="bg" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="#FFFFFF"/>

  <g id="header" data-pptx-bounds="64 40 1152 152">
    <line x1="64" y1="58" x2="96" y2="58" stroke="#8A4FA3" stroke-width="2"/>
    <text x="108" y="64" font-size="18" fill="#8A4FA3">{section}</text>
    <text x="64" y="120" font-size="50" font-weight="bold" fill="#3B1F4A">{title}</text>
    <text x="64" y="174" font-size="38" fill="#6E6A72">{subtitle}</text>
  </g>
'''
def foot(num, source=""):
    s = f'    <text x="64" y="702" font-size="18" fill="#6E6A72">{source}</text>\n' if source else ""
    return f'''
  <g id="footer" data-pptx-role="footer" data-pptx-bounds="64 684 1152 24">
{s}    <text x="1216" y="702" font-size="18" fill="#8A4FA3" text-anchor="end">{num}</text>
  </g>
</svg>
'''
MARKERS = '''  <defs>
    <marker id="arrowAccent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">
      <path d="M0 0 L10 5 L0 10 Z" fill="#8A4FA3"/>
    </marker>
    <marker id="arrowGrey" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">
      <path d="M0 0 L10 5 L0 10 Z" fill="#9A969C"/>
    </marker>
  </defs>
'''
