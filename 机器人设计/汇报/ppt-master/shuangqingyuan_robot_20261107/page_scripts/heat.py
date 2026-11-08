"""Service-reach heat layer for the site plan: every pixel belongs to the gate that serves the nearest building,
and its strength falls with the road-path distance from that gate. Output: site_plan_heat.jpg (same size as the plan)."""
import heapq, math, sys
import numpy as np
from PIL import Image, ImageFilter

PLAN = sys.argv[1]; OUT = sys.argv[2]

ROADS = [
    [(300, 140), (290, 350), (290, 1195), (290, 1490)],
    [(290, 350), (985, 350), (1250, 350)],
    [(985, 103), (985, 350), (985, 460)],
    [(985, 460), (930, 560), (870, 720), (820, 880), (780, 1000), (720, 1110), (640, 1190)],
    [(40, 1195), (290, 1195), (580, 1195), (640, 1190)],
    [(580, 1498), (580, 1195)],
    [(40, 135), (40, 1195), (40, 1490)],
    [(40, 1490), (278, 1478), (290, 1490), (580, 1498), (880, 1500)],
    [(1290, 140), (1262, 357), (1100, 850), (950, 1300), (880, 1500)],
    [(1250, 350), (1262, 357)],
    [(335, 103), (300, 140)],
    [(40, 135), (300, 140)],
]
GATES = {3: (278, 1478), 4: (580, 1498), 1: (985, 103), 2: (335, 103)}
BLDG = {2: (175, 220), 3: (95, 420), 4: (430, 295), 5: (760, 295), 6: (1100, 290), 7: (1140, 470), 8: (1010, 650),
        9: (740, 610), 10: (460, 615), 11: (175, 540), 12: (95, 740), 13: (175, 855), 14: (95, 1030), 15: (215, 1100),
        16: (430, 925), 17: (675, 925), 18: (1010, 850), 19: (880, 965), 20: (905, 1140), 21: (700, 1235),
        22: (435, 1250), 23: (440, 1425), 24: (730, 1345)}
ASSIGN = {2: 2, 3: 2, 4: 2, 10: 2, 11: 2, 12: 2,
          5: 1, 6: 1, 7: 1, 8: 1, 9: 1,
          13: 3, 14: 3, 15: 3, 16: 3, 22: 3, 23: 3,
          17: 4, 18: 4, 19: 4, 20: 4, 21: 4, 24: 4}
HUE = {1: (0x8A, 0x4F, 0xA3), 2: (0x4A, 0x4A, 0x9C), 3: (0x3E, 0x8E, 0x9E), 4: (0xC4, 0x5C, 0x8A)}
DMAX = 1500.0
STEP = 4

# --- road network sampled every ~8 px
nodes, adj = [], []
def add(p):
    nodes.append(p); adj.append([]); return len(nodes) - 1
for road in ROADS:
    prev = None
    for a, b in zip(road, road[1:]):
        n = max(1, int(math.dist(a, b) // 8))
        for k in range(n + 1):
            p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            i = add(p)
            if k == 0 and prev is not None:
                adj[prev].append((i, 0.0)); adj[i].append((prev, 0.0))   # joint of two segments
            elif k > 0:
                adj[i].append((i - 1, math.dist(nodes[i], nodes[i - 1]))); adj[i - 1].append((i, math.dist(nodes[i], nodes[i - 1])))
            prev = i
Q = np.array(nodes)
# stitch coincident / nearby samples from different roads (junctions)
for i in range(len(nodes)):
    d = np.hypot(Q[:, 0] - Q[i, 0], Q[:, 1] - Q[i, 1])
    for j in np.nonzero((d < 9) & (d > 0))[0]:
        if j > i: adj[i].append((int(j), float(d[j]))); adj[int(j)].append((i, float(d[j])))

def dijkstra(src):
    dist = np.full(len(nodes), 1e9); dist[src] = 0; pq = [(0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]: continue
        for v, w in adj[u]:
            if d + w < dist[v]: dist[v] = d + w; heapq.heappush(pq, (d + w, v))
    return dist
DG = {}
for g, p in GATES.items():
    s = int(np.argmin(np.hypot(Q[:, 0] - p[0], Q[:, 1] - p[1])))
    DG[g] = dijkstra(s) + float(np.hypot(Q[s, 0] - p[0], Q[s, 1] - p[1]))

# --- grid
base = Image.open(PLAN).convert("RGB"); W, H = base.size
gx = np.arange(0, W, STEP); gy = np.arange(0, H, STEP)
PX, PY = np.meshgrid(gx, gy); P = np.stack([PX.ravel(), PY.ravel()], 1).astype(np.float32)
B = np.array(list(BLDG.values()), np.float32); BG = np.array([ASSIGN[b] for b in BLDG])
nearest = np.argmin(((P[:, None, :] - B[None, :, :]) ** 2).sum(2), 1)
gate_of = BG[nearest]
shape = (len(gy), len(gx))

def box_blur(a, r):
    """separable box blur on a 2-D float array (edge padded)."""
    k = 2 * r + 1
    for ax in (0, 1):
        pad = [(0, 0), (0, 0)]; pad[ax] = (r + 1, r)
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax)
        a = (np.take(c, range(k, c.shape[ax]), axis=ax) - np.take(c, range(0, c.shape[ax] - k), axis=ax)) / k
    return a
def soft(a, r=9):
    for _ in range(3): a = box_blur(a, r)
    return a

dist = {}
for g in GATES:
    best = np.full(len(P), 1e9, np.float32)
    for c in range(0, len(P), 4000):
        sub = P[c:c + 4000]
        dd = np.sqrt(((sub[:, None, :] - Q[None, :, :]) ** 2).sum(2)) + DG[g][None, :]
        best[c:c + 4000] = dd.min(1)
    dist[g] = best
TAU = 470.0
heat = {}
for g in GATES:
    w = soft((gate_of == g).astype(np.float32).reshape(shape))
    heat[g] = w * (0.08 + 0.9 * np.exp(-dist[g] / TAU).reshape(shape))

# --- site mask
poly = [(8, 66), (1305, 66), (1312, 357), (1140, 850), (990, 1300), (922, 1530), (8, 1530)]
mask = Image.new("L", (W, H), 0)
from PIL import ImageDraw
ImageDraw.Draw(mask).polygon(poly, fill=255)
mask = mask.resize((len(gx), len(gy)), Image.BILINEAR)
m = np.array(mask, np.float32).reshape(len(gy), len(gx)) / 255.0

# --- tint field (white -> hue), multiplied onto a washed plan
tint = np.ones(shape + (3,), np.float32)
for g, col in HUE.items():
    c = np.array(col, np.float32) / 255.0
    tint *= 1 - heat[g][:, :, None] * (1 - c[None, None, :])
m = soft(m, 4)
tint = 1 - m[:, :, None] * (1 - tint)
timg = Image.fromarray((tint * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(7))
# erase the plan's own "N号楼" labels (the page draws numbered badges instead)
VERT = {3, 12, 14, 7, 18, 20}
ba = np.array(base.convert("L"), np.float32); br = np.array(base, np.float32)
for bno, (cx, cy) in BLDG.items():
    hw, hh = (46, 100) if bno in VERT else (100, 30)
    x0, x1, y0, y1 = max(0, cx - hw), min(W, cx + hw), max(0, cy - hh), min(H, cy + hh)
    dark = Image.fromarray(((ba[y0:y1, x0:x1] < 160) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
    dm = np.array(dark) > 0
    br[y0:y1, x0:x1][dm] = 244
base = Image.fromarray(br.astype(np.uint8))
wash = Image.blend(base, Image.new("RGB", (W, H), "white"), 0.5)
from PIL import ImageChops
out = ImageChops.multiply(wash, timg)
# white out the plan's own legend, compass and outer road names east of the site
wm = Image.new("L", (W, H), 0)
ImageDraw.Draw(wm).polygon([(1338, 0), (W, 0), (W, H), (940, H), (952, 1530), (1012, 1300), (1166, 850), (1332, 357)], fill=255)
wm = wm.filter(ImageFilter.GaussianBlur(5))
out = Image.composite(Image.new("RGB", (W, H), "white"), out, wm)
out.save(OUT, quality=90)
print("ok", out.size)
