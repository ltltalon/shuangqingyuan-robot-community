# D1 delivery robot geometry, in mm (origin = ground centre, y up).
# Envelope from 社区机器人设计方案.html: ≈ 500 W × 600 D × 1080 H, wheel ≈ 220.
W, D, H = 500, 600, 1080
SKIRT = (60, 236)          # dark bumper skirt
BODY = (240, 1030)         # white shell
LARGE = (270, 540)         # large door (fresh food)
SMALL = (560, 830)         # two small doors side by side (takeaway)
STRIP = 848                # status light strip
SCREEN = (870, 1010)       # screen, tilted back ~15°
DOME = (1030, H)           # camera dome
WHEEL = 220
CONTACT = (130, 190)       # charging contacts on the back skirt

INK, PRI, ACC, LAV, PALE, GREY, MID, LINE = "#3B1F4A", "#3B1F4A", "#8A4FA3", "#C8B7D2", "#F3EEF5", "#6E6A72", "#9A969C", "#DCD8DE"
DARK = "#4A4650"


def _r(v):
    v = round(v, 1)
    return int(v) if v == int(v) else v


class View:
    def __init__(self, cx, gy, s):
        self.cx, self.gy, self.s = cx, gy, s

    def X(self, mm): return _r(self.cx + mm * self.s)
    def Y(self, mm): return _r(self.gy - mm * self.s)
    def L(self, mm): return _r(mm * self.s)

    def rect(self, x0, y0, x1, y1, fill, stroke=None, sw=1.0, rx=0):
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        r = f' rx="{self.L(rx)}"' if rx else ""
        return f'<rect x="{self.X(x0)}" y="{self.Y(y1)}" width="{self.L(x1 - x0)}" height="{self.L(y1 - y0)}"{r} fill="{fill}"{st}/>'


def front(cx, gy, s, sw=1.2):
    v = View(cx, gy, s); g = []
    g.append(v.rect(-225, 0, -165, 90, DARK, rx=12))
    g.append(v.rect(165, 0, 225, 90, DARK, rx=12))
    g.append(v.rect(-W / 2, SKIRT[0], W / 2, SKIRT[1], DARK, rx=26))
    g.append(v.rect(-W / 2, BODY[0], W / 2, BODY[1], "#FFFFFF", INK, sw, rx=40))
    g.append(v.rect(-210, LARGE[0], 210, LARGE[1], PALE, ACC, sw, rx=12))
    g.append(v.rect(-210, SMALL[0], -10, SMALL[1], "#FFFFFF", ACC, sw, rx=12))
    g.append(v.rect(10, SMALL[0], 210, SMALL[1], "#FFFFFF", ACC, sw, rx=12))
    g.append(v.rect(-40, LARGE[1] - 40, 40, LARGE[1] - 26, LAV, rx=6))
    g.append(v.rect(-150, SMALL[1] - 40, -70, SMALL[1] - 26, LAV, rx=6))
    g.append(v.rect(70, SMALL[1] - 40, 150, SMALL[1] - 26, LAV, rx=6))
    g.append(f'<line x1="{v.X(-220)}" y1="{v.Y(STRIP)}" x2="{v.X(220)}" y2="{v.Y(STRIP)}" stroke="{ACC}" stroke-width="{max(_r(14 * s), 1.5)}" stroke-linecap="round"/>')
    g.append(v.rect(-180, SCREEN[0], 180, SCREEN[1], PRI, rx=16))
    g.append(v.rect(-40, DOME[0], 40, DOME[1], "#E8E0EC", INK, sw, rx=30))
    return g


def back(cx, gy, s, sw=1.2):
    v = View(cx, gy, s); g = []
    g.append(v.rect(-225, 0, -165, 90, DARK, rx=12))
    g.append(v.rect(165, 0, 225, 90, DARK, rx=12))
    g.append(v.rect(-W / 2, SKIRT[0], W / 2, SKIRT[1], DARK, rx=26))
    g.append(v.rect(-90, CONTACT[0], -30, CONTACT[1], ACC))
    g.append(v.rect(30, CONTACT[0], 90, CONTACT[1], ACC))
    g.append(v.rect(-W / 2, BODY[0], W / 2, BODY[1], "#FFFFFF", INK, sw, rx=40))
    g.append(v.rect(-200, 330, 200, 760, "#F5F4F2", "#C9C5CC", sw * 0.8, rx=12))
    g.append(v.rect(-150, 880, 150, 920, "#FFFFFF", GREY, sw, rx=20))
    g.append(f'<circle cx="{v.X(0)}" cy="{v.Y(975)}" r="{v.L(28)}" fill="{PRI}"/>')
    g.append(v.rect(-40, DOME[0], 40, DOME[1], "#E8E0EC", INK, sw, rx=30))
    return g


def side(cx, gy, s, sw=1.2, facing=1):
    """Side view, front face towards +x when facing=1."""
    v = View(cx, gy, s); f = facing; g = []
    for wx in (-190, 190):
        g.append(f'<circle cx="{v.X(wx)}" cy="{v.Y(90)}" r="{v.L(90)}" fill="{DARK}"/>')
    g.append(v.rect(-D / 2, SKIRT[0], D / 2, SKIRT[1], DARK, rx=26))
    fx, bx = D / 2 * f, -D / 2 * f
    pts = [(bx, BODY[0]), (fx, BODY[0]), (fx, SCREEN[0] - 10), (fx - 40 * f, BODY[1]), (bx, BODY[1])]
    g.append(f'<polygon points="{" ".join(f"{v.X(a)},{v.Y(b)}" for a, b in pts)}" fill="#FFFFFF" stroke="{INK}" stroke-width="{sw}"/>')
    g.append(f'<line x1="{v.X(fx)}" y1="{v.Y(LARGE[0])}" x2="{v.X(fx)}" y2="{v.Y(SMALL[1])}" stroke="{ACC}" stroke-width="{max(_r(16 * s), 2)}"/>')
    g.append(f'<line x1="{v.X(fx)}" y1="{v.Y(SCREEN[0])}" x2="{v.X(fx - 34 * f)}" y2="{v.Y(SCREEN[1])}" stroke="{PRI}" stroke-width="{max(_r(22 * s), 2.5)}"/>')
    g.append(f'<line x1="{v.X(bx + 10 * f)}" y1="{v.Y(STRIP)}" x2="{v.X(fx - 4 * f)}" y2="{v.Y(STRIP)}" stroke="{ACC}" stroke-width="{max(_r(12 * s), 1.5)}"/>')
    cx0 = min(bx - 8 * f, bx); g.append(v.rect(cx0, CONTACT[0], cx0 + 8, CONTACT[1], ACC))
    g.append(v.rect(-40, DOME[0], 40, DOME[1], "#E8E0EC", INK, sw, rx=30))
    return g


def person(cx, gy, s, fill="#DCD8DE", h=1700):
    """Architectural scale figure, 1.70 m."""
    v = View(cx, gy, s); k = h / 1700; g = []
    g.append(f'<circle cx="{v.X(0)}" cy="{v.Y(1595 * k)}" r="{v.L(100 * k)}" fill="{fill}"/>')
    g.append(v.rect(-185 * k, 880 * k, 185 * k, 1460 * k, fill, rx=90 * k))
    g.append(v.rect(-245 * k, 820 * k, -165 * k, 1400 * k, fill, rx=40 * k))
    g.append(v.rect(165 * k, 820 * k, 245 * k, 1400 * k, fill, rx=40 * k))
    g.append(v.rect(-150 * k, 0, -20 * k, 940 * k, fill, rx=40 * k))
    g.append(v.rect(20 * k, 0, 150 * k, 940 * k, fill, rx=40 * k))
    return g
