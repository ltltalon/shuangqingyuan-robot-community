#!/usr/bin/env python3
"""由 CAD 抽取结果生成沙盘的候选地图（真实小区 · 门站制）。

输入（都在 sim/maps/src/）：
  shuangqingyuan_dwg.json   tools/dwg_extract.mjs 从《双清苑总平面图.dwg》抽出的选定图层（米，y 朝下）
  overrides.json            人工修正和判断：门的位置、门站落位、缺失的层数、补的路段……每条都带 why
  old_map_baseline.json     旧手绘地图（0.37 m/像素）的门→楼里程等对照数据；旧地图还在时用
                            --refresh-baseline 重新生成
输出（同一目录）：
  shuangqingyuan_v2.json    候选地图，字段 = 现有 sim/maps/shuangqingyuan.json 的约定 + 新增字段
  核对表.md                  给人看的逐楼核对表
  preview/*.png             叠加图：CAD 线稿（浅灰）+ 候选地图

运行（仓库根目录）：
  .venv/bin/python -X utf8 tools/build_site_map.py            # 全部重新生成
  .venv/bin/python -X utf8 tools/build_site_map.py --no-preview

只用标准库；出图用 matplotlib（已在 requirements.txt）。本脚本不改 sim/、web/ 下任何现有文件。
"""
from __future__ import annotations

import argparse
import heapq
import itertools
import json
import math
import re
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "sim" / "maps" / "src"
SRC_FILE = SRC_DIR / "shuangqingyuan_dwg.json"
OVERRIDES_FILE = SRC_DIR / "overrides.json"
BASELINE_FILE = SRC_DIR / "old_map_baseline.json"
OUT_FILE = SRC_DIR / "shuangqingyuan_v2.json"
TABLE_FILE = SRC_DIR / "核对表.md"
PREVIEW_DIR = SRC_DIR / "preview"
OLD_MAP_FILE = ROOT / "sim" / "maps" / "shuangqingyuan.json"

SPEEDS = dict(road=1.2, path=1.2, crowd=0.3)   # 只用于“最快路径”的选路，与 sim/config.py 的 SITE_SPEEDS 一致

# ---------------------------------------------------------------- 几何小工具

def ring_area(r):
    n = len(r)
    return 0.5 * sum(r[i][0] * r[(i + 1) % n][1] - r[(i + 1) % n][0] * r[i][1] for i in range(n))


def ring_centroid(r):
    a = ring_area(r)
    cx = cy = 0.0
    n = len(r)
    for i in range(n):
        (x1, y1), (x2, y2) = r[i], r[(i + 1) % n]
        c = x1 * y2 - x2 * y1
        cx += (x1 + x2) * c
        cy += (y1 + y2) * c
    return cx / (6 * a), cy / (6 * a)


def polyline_length(p):
    return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))


def pt_seg(p, a, b):
    """点到线段：返回 (距离, 垂足, 参数 t)。"""
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    q = (ax + t * dx, ay + t * dy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q, t


def pt_ring(p, ring):
    best = (1e18, None)
    n = len(ring)
    for i in range(n):
        d, q, _ = pt_seg(p, ring[i], ring[(i + 1) % n])
        if d < best[0]:
            best = (d, q)
    return best


def pt_in_ring(p, ring):
    x, y = p
    inside = False
    n = len(ring)
    for i in range(n):
        (x1, y1), (x2, y2) = ring[i], ring[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def ray_ring(p, d, ring, max_s):
    """从 p 沿单位向量 d 射出，返回最近的 (s, 交点)；无交点返回 None。"""
    best = None
    n = len(ring)
    for i in range(n):
        (x1, y1), (x2, y2) = ring[i], ring[(i + 1) % n]
        ex, ey = x2 - x1, y2 - y1
        den = d[0] * ey - d[1] * ex
        if abs(den) < 1e-12:
            continue
        s = ((x1 - p[0]) * ey - (y1 - p[1]) * ex) / den
        u = ((x1 - p[0]) * d[1] - (y1 - p[1]) * d[0]) / den
        if 0 <= s <= max_s and -1e-9 <= u <= 1 + 1e-9 and (best is None or s < best[0]):
            best = (s, (p[0] + s * d[0], p[1] + s * d[1]))
    return best


def simplify_line(pts, tol):
    """Douglas–Peucker（折线，两端保留）。"""
    if tol <= 0 or len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        worst, k = -1.0, -1
        for i in range(a + 1, b):
            d = pt_seg(pts[i], pts[a], pts[b])[0]
            if d > worst:
                worst, k = d, i
        if worst > tol:
            keep[k] = True
            stack += [(a, k), (k, b)]
    return [p for p, f in zip(pts, keep) if f]


def simplify_ring(ring, tol):
    n = len(ring)
    if n < 5:
        return list(ring)
    j = max(range(n), key=lambda i: math.dist(ring[i], ring[0]))
    h1 = simplify_line(ring[:j + 1], tol)
    h2 = simplify_line(ring[j:] + [ring[0]], tol)
    return h1[:-1] + h2[:-1]


def union_outline(rings, bridge=0.6):
    """若干闭合环（可重叠、可贴邻）并集的外轮廓。

    做法：把所有边在交点处打断，从最左的顶点出发沿外侧走一圈。坐标取到厘米、用有理数求交，
    避免浮点误差。贴邻的楼段之间在图上留有 0.1–0.2 m 的缝，先在相对的两条平行墙线之间搭一小块
    “桥”让并集连通（外轮廓上留下的 2 cm 小缺口随后被抽稀抹掉）。
    """
    to_i = lambda v: int(round(v * 100))
    segs = []
    for r in rings:
        ir = [(to_i(x), to_i(y)) for x, y in r]
        segs += [(ir[i], ir[(i + 1) % len(ir)]) for i in range(len(ir))]
    for i in range(len(rings)):
        for j in range(i + 1, len(rings)):
            for quad in _bridges(rings[i], rings[j], bridge):
                q = [(to_i(x), to_i(y)) for x, y in quad]
                segs += [(q[k], q[(k + 1) % 4]) for k in range(4)]
    segs = sorted({(min(a, b), max(a, b)) for a, b in segs if a != b})
    n = len(segs)
    cuts = [[a, b] for a, b in segs]
    box = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b in segs]
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    within = lambda a, b, p: (min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
                              and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))
    for i in range(n):
        a, b = segs[i]
        bi = box[i]
        for j in range(i + 1, n):
            bj = box[j]
            if bi[2] < bj[0] or bj[2] < bi[0] or bi[3] < bj[1] or bj[3] < bi[1]:
                continue
            c, d = segs[j]
            d1, d2 = cross(a, b, c), cross(a, b, d)
            if d1 == 0 and d2 == 0:          # 共线：互相把落在对方身上的端点记为断点
                cuts[i] += [p for p in (c, d) if within(a, b, p)]
                cuts[j] += [p for p in (a, b) if within(c, d, p)]
                continue
            if (d1 > 0 and d2 > 0) or (d1 < 0 and d2 < 0):
                continue
            d3, d4 = cross(c, d, a), cross(c, d, b)
            if (d3 > 0 and d4 > 0) or (d3 < 0 and d4 < 0):
                continue
            t = Fraction(d3, d3 - d4)
            p = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            cuts[i].append(p)
            cuts[j].append(p)
    adj: dict = {}
    for (a, b), ps in zip(segs, cuts):
        dx, dy = b[0] - a[0], b[1] - a[1]
        ps = sorted(set(ps), key=lambda p: (p[0] - a[0]) * dx + (p[1] - a[1]) * dy)
        for u, v in zip(ps, ps[1:]):
            adj.setdefault(u, set()).add(v)
            adj.setdefault(v, set()).add(u)
    start = min(adj)
    prev, cur, first, ring = (start[0] - 1, start[1]), start, None, []
    for _ in range(20 * len(adj) + 10):
        base = math.atan2(float(prev[1] - cur[1]), float(prev[0] - cur[0]))
        best = None
        for w in adj[cur]:
            ang = (math.atan2(float(w[1] - cur[1]), float(w[0] - cur[0])) - base) % (2 * math.pi)
            if ang < 1e-12:
                ang = 2 * math.pi
            if best is None or ang < best[0]:
                best = (ang, w)
        nxt = best[1]
        if first is None:
            first = (cur, nxt)
        elif (cur, nxt) == first:
            break
        ring.append(cur)
        prev, cur = cur, nxt
    else:
        raise RuntimeError("外轮廓没有闭合")
    changed = True                      # 去掉走进死胡同又原路返回的毛刺
    while changed and len(ring) > 3:
        changed = False
        for i in range(len(ring)):
            if ring[i - 1] == ring[(i + 1) % len(ring)]:
                for k in sorted({i, (i + 1) % len(ring)}, reverse=True):
                    ring.pop(k)
                changed = True
                break
    return [(float(x) / 100, float(y) / 100) for x, y in ring]


def _bridges(ring_a, ring_b, max_gap):
    out = []
    for i in range(len(ring_a)):
        a1, a2 = ring_a[i], ring_a[(i + 1) % len(ring_a)]
        la = math.dist(a1, a2)
        if la < 0.5:
            continue
        ux, uy = (a2[0] - a1[0]) / la, (a2[1] - a1[1]) / la
        for j in range(len(ring_b)):
            b1, b2 = ring_b[j], ring_b[(j + 1) % len(ring_b)]
            lb = math.dist(b1, b2)
            if lb < 0.5:
                continue
            vx, vy = (b2[0] - b1[0]) / lb, (b2[1] - b1[1]) / lb
            if abs(ux * vy - uy * vx) > 0.02:
                continue
            off = (((b1[0] - a1[0]) * -uy + (b1[1] - a1[1]) * ux)
                   + ((b2[0] - a1[0]) * -uy + (b2[1] - a1[1]) * ux)) / 2
            if abs(off) > max_gap or abs(off) < 0.005:
                continue
            s1 = (b1[0] - a1[0]) * ux + (b1[1] - a1[1]) * uy
            s2 = (b2[0] - a1[0]) * ux + (b2[1] - a1[1]) * uy
            lo, hi = max(0.0, min(s1, s2)) + 0.02, min(la, max(s1, s2)) - 0.02
            if hi - lo < 0.3:
                continue
            e = 0.03 if off > 0 else -0.03
            pt = lambda s, o: (a1[0] + ux * s - uy * o, a1[1] + uy * s + ux * o)
            out.append([pt(lo, -e), pt(hi, -e), pt(hi, off + e), pt(lo, off + e)])
    return out


def oriented_box(ring):
    """沿主墙方向的外接矩形 → (轴线两端, 进深, 单位方向)。

    主墙方向 = 轮廓各边方向（对 90° 取模）按边长加权的众数。板楼带塔楼、带转角时，
    纯粹的“最小面积外接矩形”会歪几度，这里不用它。
    """
    bins: dict = {}
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        length = math.dist(a, b)
        if length < 0.3:
            continue
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0
        key = round(ang * 2) / 2 % 90.0
        acc = bins.setdefault(key, [0.0, 0.0, 0.0])
        acc[0] += length
        acc[1] += length * math.cos(math.radians(ang * 4))
        acc[2] += length * math.sin(math.radians(ang * 4))
    key = max(bins, key=lambda k: bins[k][0] + bins.get((k + 0.5) % 90, [0])[0] + bins.get((k - 0.5) % 90, [0])[0])
    cs = sum(bins.get(k % 90, [0, 0, 0])[1] for k in (key - 0.5, key, key + 0.5))
    sn = sum(bins.get(k % 90, [0, 0, 0])[2] for k in (key - 0.5, key, key + 0.5))
    ang = math.radians((math.degrees(math.atan2(sn, cs)) / 4) % 90.0)
    best = None
    for a in (ang, ang + math.pi / 2):
        ux, uy = math.cos(a), math.sin(a)
        s = [p[0] * ux + p[1] * uy for p in ring]
        t = [-p[0] * uy + p[1] * ux for p in ring]
        w, d = max(s) - min(s), max(t) - min(t)
        if best is None or w > best[0]:
            cs_, ct_ = (max(s) + min(s)) / 2, (max(t) + min(t)) / 2
            best = (w, d, (ux, uy), (cs_ * ux - ct_ * uy, cs_ * uy + ct_ * ux))
    w, d, (ux, uy), c = best
    if ux < -1e-9 or (abs(ux) < 1e-9 and uy < 0):      # 轴线统一从西往东（竖楼从北往南）
        ux, uy = -ux, -uy
    p1 = (c[0] - ux * w / 2, c[1] - uy * w / 2)
    p2 = (c[0] + ux * w / 2, c[1] + uy * w / 2)
    return [p1, p2], d, (ux, uy)


def text_center(t):
    """文字中心的估计（插入点在左下角；汉字按字高×0.8 宽，西文减半）。"""
    w = sum(1.0 if ord(c) > 255 else 0.6 for c in t["s"]) * t["h"] * 0.8
    return (t["p"][0] + w / 2, t["p"][1] - t["h"] / 2)


def r2(v):
    return round(float(v), 2)


def r1(v):
    return round(float(v), 1)


def pts2(pts):
    return [[r2(x), r2(y)] for x, y in pts]


def pts1(pts):
    out = []
    for x, y in pts:
        q = [r1(x), r1(y)]
        if not out or out[-1] != q:
            out.append(q)
    return out


# ---------------------------------------------------------------- 楼栋

FLOOR_RE = re.compile(r"^(\d+)F(?:/D\d)?$")
HOUSEHOLD_RE = re.compile(r"(\d+)户$")
MAIN_PIECE_AREA = 300.0        # 闭合后面积不小于它的轮廓线才算“楼的主体”（小于它的是门斗、设备间、1 层小房子）
LABEL_TOL = 1.0                # 楼号文字中心离轮廓多近算“在这栋楼上”
ENTRANCE_REACH = 15.0          # 入口三角顺着箭头方向多远之内碰到楼才算这栋楼的入口


def build_buildings(src, ov, notes):
    layers = src["layers"]
    pieces = [[tuple(p) for p in pl] for pl in layers["建筑物轮廓线"]["lines"]]
    mains = {}
    for i, p in enumerate(pieces):
        if len(p) < 8:
            continue
        ring = p[:-1] if p[0] == p[-1] else p     # 没闭合的，首尾直接连上
        if abs(ring_area(ring)) >= MAIN_PIECE_AREA:
            mains[i] = ring
    labels = {}
    for t in layers["派出所楼号"]["texts"]:
        m = re.match(r"^(\d+)号楼$", t["s"])
        if m:
            labels[int(m.group(1))] = t
    member: dict[int, list[int]] = {}
    for b, t in labels.items():
        c = text_center(t)
        for i, ring in mains.items():
            if pt_in_ring(c, ring) or pt_ring(c, ring)[0] <= LABEL_TOL:
                member.setdefault(b, []).append(i)
    used = {i for v in member.values() for i in v}

    def ring_gap(a, b):
        return min(min(pt_ring(p, b)[0] for p in a), min(pt_ring(p, a)[0] for p in b))

    grew = True                 # 没有楼号落在身上的主体轮廓：贴着哪栋楼就并进哪栋（板楼的分段）
    while grew:
        grew = False
        for i, ring in mains.items():
            if i in used:
                continue
            for b, v in member.items():
                if any(ring_gap(ring, mains[j]) < 1.0 for j in v):
                    v.append(i)
                    used.add(i)
                    grew = True
                    break
    extra_rings: dict[int, list] = {}
    for bid, o in ov.get("buildings", {}).items():       # 人工补进来的小块轮廓（面积不到阈值）
        for at in o.get("pieces_at", []):
            hit = [i for i, p in enumerate(pieces)
                   if len(p) >= 4 and pt_in_ring(at, p[:-1] if p[0] == p[-1] else p)]
            if not hit:
                raise SystemExit(f"overrides: {bid} 号楼 pieces_at {at} 没有落在任何轮廓线里")
            i = min(hit, key=lambda k: abs(ring_area(pieces[k])))
            extra_rings.setdefault(int(bid), []).append(pieces[i][:-1] if pieces[i][0] == pieces[i][-1] else pieces[i])

    out = {}
    for b in sorted(member):
        rings = [mains[i] for i in sorted(member[b])] + extra_rings.get(b, [])
        # 完全重复画了两遍的轮廓只留一份
        uniq = []
        for r in rings:
            c, a = ring_centroid(r), abs(ring_area(r))
            if not any(math.dist(c, ring_centroid(u)) < 0.5 and abs(a - abs(ring_area(u))) < 0.02 * a for u in uniq):
                uniq.append(r)
        poly = simplify_ring(union_outline(uniq), 0.03)
        if ring_area(poly) < 0:
            poly.reverse()
        piece_sum = sum(abs(ring_area(r)) for r in uniq)
        if abs(ring_area(poly)) < 0.97 * piece_sum:
            notes.append(f"{b} 号楼：合并后的轮廓面积 {abs(ring_area(poly)):.0f} m² 小于各段之和 {piece_sum:.0f} m²，检查分段是否连上")
        axis, depth, u = oriented_box(poly)
        out[b] = dict(id=b, name=f"{b}号楼", poly=poly, sections=uniq, axis=axis, depth=depth, u=u,
                      area=abs(ring_area(poly)), n_pieces=len(uniq))
    stray = [mains[i] for i in mains if i not in used]

    # ---- 单元入口：小三角的尖指向门，顺着尖的方向找第一栋碰到的楼
    raw_entrances: dict[int, list] = {}
    unassigned = 0
    for tri in layers["建筑入口标识"]["solids"]:
        tri = [tuple(p) for p in tri]
        sides = [(math.dist(tri[i], tri[(i + 1) % 3]), i) for i in range(3)]
        _, k = max(sides)
        base_mid = ((tri[k][0] + tri[(k + 1) % 3][0]) / 2, (tri[k][1] + tri[(k + 1) % 3][1]) / 2)
        apex = tri[(k + 2) % 3]
        h = math.dist(apex, base_mid)
        if h < 1e-6:
            continue
        d = ((apex[0] - base_mid[0]) / h, (apex[1] - base_mid[1]) / h)
        best = None
        for b, bd in out.items():
            hit = ray_ring(base_mid, d, bd["poly"], ENTRANCE_REACH)
            if hit and (best is None or hit[0] < best[0]):
                best = (hit[0], b, hit[1])
        if best is None:
            unassigned += 1
            continue
        raw_entrances.setdefault(best[1], []).append(dict(door=best[2], mark=apex, reach=best[0]))
    for b, bd in out.items():
        merged = []
        for e in sorted(raw_entrances.get(b, []), key=lambda e: (e["door"][0] * bd["u"][0] + e["door"][1] * bd["u"][1])):
            if merged and math.dist(merged[-1]["door"], e["door"]) < 1.5:     # 图上每个入口画了两个重叠的三角
                continue
            merged.append(e)
        bd["entrance_marks"] = merged
        bd["entrances"] = [e["door"] for e in merged]

    # ---- 层数：AN_mark 里字高 2.5 的 “18F/D3” 之类，落在哪栋楼的轮廓里就是哪栋的
    for bd in out.values():
        bd["floor_labels"] = []
    for t in layers["AN_mark"]["texts"]:
        m = FLOOR_RE.match(t["s"])
        if not m or t["h"] < 2.0:
            continue
        c = text_center(t)
        for b, bd in out.items():
            if pt_in_ring(c, bd["poly"]) or pt_in_ring(t["p"], bd["poly"]):
                bd["floor_labels"].append(dict(n=int(m.group(1)), s=t["s"], p=tuple(t["p"])))
                break
    # ---- 户数
    for bd in out.values():
        bd["household_labels"] = []
    for t in layers["楼面积、户数"]["texts"]:
        m = HOUSEHOLD_RE.search(t["s"])
        if not m:
            continue
        c = text_center(t)
        for b, bd in out.items():
            if pt_in_ring(c, bd["poly"]) or pt_in_ring(t["p"], bd["poly"]):
                bd["household_labels"].append(dict(n=int(m.group(1)), s=t["s"]))
                break
    # ---- 地上建筑面积、屋顶面积（只用来在缺层数时做估算和核对）
    for bd in out.values():
        bd["area_labels"] = {}
    for t in layers["楼面积、户数"]["texts"]:
        m = re.match(r"^([\d.]+)m!（(地上建筑面积|屋顶面积)）$", t["s"])
        if not m:
            continue
        c = text_center(t)
        for b, bd in out.items():
            if pt_in_ring(c, bd["poly"]) or pt_in_ring(t["p"], bd["poly"]):
                bd["area_labels"].setdefault(m.group(2), float(m.group(1)))
                break

    for b, bd in out.items():
        o = ov.get("buildings", {}).get(str(b), {})
        labs = sorted(bd["floor_labels"], key=lambda f: f["p"][0] * bd["u"][0] + f["p"][1] * bd["u"][1])
        bd["floors_src"] = " + ".join(f["s"] for f in labs) if labs else None
        bd["floors"] = max((f["n"] for f in labs), default=None)
        # 每个入口（单元）的层数：层数文字写在各单元的左端，取入口左侧最近的那一个
        ef = []
        for door in bd["entrances"]:
            s = door[0] * bd["u"][0] + door[1] * bd["u"][1]
            left = [f for f in labs if f["p"][0] * bd["u"][0] + f["p"][1] * bd["u"][1] <= s + 1.0]
            pick = left[-1] if left else (labs[0] if labs else None)
            ef.append(pick["n"] if pick else None)
        bd["entrance_floors"] = ef
        bd["floors_est"] = False
        if "floors" in o:
            bd["floors"] = o["floors"]
            bd["floors_est"] = True
            bd["entrance_floors"] = o.get("entrance_floors", [o["floors"]] * len(bd["entrances"]))
            if len(bd["entrance_floors"]) != len(bd["entrances"]):
                raise SystemExit(f"overrides: {b} 号楼 entrance_floors 个数与入口数 {len(bd['entrances'])} 不符")
        hl = bd["household_labels"]
        bd["households_src"] = hl[0]["s"] if hl else None
        bd["households"] = hl[0]["n"] if hl else None
        if len(hl) > 1:
            notes.append(f"{b} 号楼：轮廓内有多个户数标注 {[h['s'] for h in hl]}，取第一个")
        bd["households_fixed"] = False
        if "households" in o:
            bd["households"] = o["households"]
            bd["households_fixed"] = True
        bd["override_why"] = {k: o[k] for k in o if k.endswith("why")}
    return out, stray, unassigned


# ---------------------------------------------------------------- 路网

class FineGraph:
    """CAD 中心线打断后的细图：顶点很多（弧被打散），之后再收缩成沙盘用的节点和边。"""

    def __init__(self):
        self.P: list[list[float]] = []
        self.adj: dict[int, set[int]] = {}
        self.key: dict[int, str] = {}      # 必须成为节点的顶点 → 节点名
        self.keep: set[int] = set()        # 修剪断头路时不能剪掉的顶点（入口正对的位置）
        self.kind: dict[frozenset, str] = {}

    def vid(self, p, tol):
        for i, q in enumerate(self.P):
            if i in self.adj and abs(q[0] - p[0]) <= tol and abs(q[1] - p[1]) <= tol and math.dist(q, p) <= tol:
                return i
        self.P.append([float(p[0]), float(p[1])])
        self.adj[len(self.P) - 1] = set()
        return len(self.P) - 1

    def link(self, i, j, kind=None):
        if i == j:
            return
        self.adj[i].add(j)
        self.adj[j].add(i)
        if kind:
            self.kind[frozenset((i, j))] = kind

    def unlink(self, i, j):
        self.adj[i].discard(j)
        self.adj[j].discard(i)
        return self.kind.pop(frozenset((i, j)), None)

    def edges(self):
        return [(i, j) for i in self.adj for j in self.adj[i] if i < j]

    def nearest_edge(self, p, skip=()):
        best = (1e18, None, None)
        for i, j in self.edges():
            if i in skip or j in skip:
                continue
            d, q, _ = pt_seg(p, self.P[i], self.P[j])
            if d < best[0]:
                best = (d, (i, j), q)
        return best

    def split(self, edge, q, tol=0.3):
        """在边上的 q 处加一个顶点（离端点不到 tol 就直接用端点）。"""
        i, j = edge
        if math.dist(q, self.P[i]) <= tol:
            return i
        if math.dist(q, self.P[j]) <= tol:
            return j
        kind = self.unlink(i, j)
        k = len(self.P)
        self.P.append([float(q[0]), float(q[1])])
        self.adj[k] = set()
        self.link(i, k, kind)
        self.link(k, j, kind)
        return k

    def remove(self, i):
        for j in list(self.adj[i]):
            self.unlink(i, j)
        del self.adj[i]

    def edge_len(self, i, j):
        return math.dist(self.P[i], self.P[j])


def build_graph(src, ov, buildings, notes):
    gov = ov["graph"]
    lines = [[tuple(p) for p in pl] for pl in src["layers"]["道路中心线"]["lines"]]
    # 人工剔除的中心线（路口转弯圆角等）
    for item in gov.get("drop_centerlines_at", []):
        at = item["at"]
        k = min(range(len(lines)), key=lambda i: min(pt_seg(at, a, b)[0] for a, b in zip(lines[i], lines[i][1:])))
        if min(pt_seg(at, a, b)[0] for a, b in zip(lines[k], lines[k][1:])) > 1.0:
            raise SystemExit(f"overrides: drop_centerlines_at {at} 附近 1 m 内没有中心线")
        lines.pop(k)
    # 图上重复画的中心线（整条都压在另一条更长的线上）只留长的。
    # 同一段弯道有的画成多段线、有的画成圆弧，两种画法之间最多差 7 cm，容差取 0.15 m。
    def covered(a, b):
        probe = list(a) + [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(a, a[1:])]
        return all(min(pt_seg(p, s, t)[0] for s, t in zip(b, b[1:])) < 0.15 for p in probe)
    order = sorted(range(len(lines)), key=lambda i: -polyline_length(lines[i]))
    kept: list = []
    dropped = 0
    for i in order:
        if any(covered(lines[i], k) for k in kept):
            dropped += 1
        else:
            kept.append(lines[i])
    raw_len = sum(polyline_length(pl) for pl in kept)

    g = FineGraph()
    ends = []
    for pl in kept:
        ids = [g.vid(p, 0.1) for p in pl]
        for a, b in zip(ids, ids[1:]):
            g.link(a, b, "road")
        ends += [ids[0], ids[-1]]
    # 1) 端点正好压在别的线身上（丁字路口）：把那条线在此处打断
    for v in dict.fromkeys(ends):
        if v not in g.adj:
            continue
        d, e, q = g.nearest_edge(g.P[v], skip=(v,))
        if e and d < 0.3:
            k = g.split(e, q, tol=0.3)
            if k != v:
                for w in list(g.adj[v]):
                    kind = g.unlink(v, w)
                    g.link(k, w, kind)
                if not g.adj[v]:
                    g.remove(v)
    # 2) 两条线十字相交处
    done = False
    while not done:
        done = True
        es = g.edges()
        for a in range(len(es)):
            i, j = es[a]
            for b in range(a + 1, len(es)):
                k, m = es[b]
                if len({i, j, k, m}) < 4:
                    continue
                p1, p2, p3, p4 = g.P[i], g.P[j], g.P[k], g.P[m]
                den = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
                if abs(den) < 1e-9:
                    continue
                t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / den
                u = ((p3[0] - p1[0]) * (p2[1] - p1[1]) - (p3[1] - p1[1]) * (p2[0] - p1[0])) / den
                if 1e-6 < t < 1 - 1e-6 and 1e-6 < u < 1 - 1e-6:
                    q = (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
                    v = g.split((i, j), q, tol=0.3)
                    w = g.split((k, m), q, tol=0.3)
                    if v != w:
                        for x in list(g.adj[w]):
                            kind = g.unlink(w, x)
                            g.link(v, x, kind)
                        g.remove(w)
                    done = False
                    break
            if not done:
                break
    # 3) 差一小截没画到头的断头（图上 2 m 左右）：延长接到对面的路上
    for v in [v for v in list(g.adj) if len(g.adj[v]) == 1]:
        d, e, q = g.nearest_edge(g.P[v], skip=(v,))
        if e and d <= gov["t_junction_reach_m"]:
            w = next(iter(g.adj[v]))
            fwd = (g.P[v][0] - g.P[w][0], g.P[v][1] - g.P[w][1])
            to = (q[0] - g.P[v][0], q[1] - g.P[v][1])
            cosine = (fwd[0] * to[0] + fwd[1] * to[1]) / (math.hypot(*fwd) * math.hypot(*to) or 1.0)
            if cosine < 0.85:
                continue                          # 对面的路不在这条线的延长方向上：是真的断头，不接
            k = g.split(e, q, tol=0.3)
            if d < 1.0:
                w = next(iter(g.adj[v]))
                kind = g.unlink(v, w)
                g.link(k, w, kind)
                g.remove(v)
            else:
                g.link(v, k, "road")
                notes.append(f"中心线断头 ({g.P[v][0]:.1f}, {g.P[v][1]:.1f}) 离对面的路 {d:.1f} m，已延长接上")
    # 4) 门：压在中心线上就地打断，否则从最近的断头接过去
    gate_v = {}
    for gate in ov["gates"]["list"]:
        p = gate["pos"]
        d, e, q = g.nearest_edge(p)
        if d <= 1.0:
            v = g.split(e, q, tol=0.05)
        else:
            tips = [x for x in g.adj if len(g.adj[x]) == 1]
            w = min(tips, key=lambda x: math.dist(g.P[x], p))
            if math.dist(g.P[w], p) > 15:
                raise SystemExit(f"门 {gate['node']} 离最近的中心线端点超过 15 m")
            v = g.vid(p, 0.05)
            g.link(v, w, "road")
        g.key[v] = gate["node"]
        gate_v[gate["node"]] = v
    # 5) 人工补的路段（CAD 没有中心线的地方）
    for item in gov.get("extra_edges", []):
        if not item.get("use", True):
            continue
        pts = item["pts"]
        ids = []
        for n, p in enumerate(pts):
            d, e, q = g.nearest_edge(p)
            if d <= 1.0:
                ids.append(g.split(e, q, tol=0.3))
            else:
                ids.append(g.vid(p, 0.05))
        for a, b in zip(ids, ids[1:]):
            g.link(a, b, item["kind"])
        for name, n in item.get("nodes", {}).items():
            g.key[ids[n]] = name
    # 6) 楼栋上路点：各单元入口位置的平均点，投到最近的路上
    access = {}
    for b, bd in buildings.items():
        o = ov.get("buildings", {}).get(str(b), {})
        if "access_node" in o:
            v = next(v for v, name in g.key.items() if name == o["access_node"])
            access[b] = v
            continue
        if not bd["entrances"]:
            continue
        doors = bd["entrances"]
        mean = (sum(p[0] for p in doors) / len(doors), sum(p[1] for p in doors) / len(doors))
        d, e, q = g.nearest_edge(mean)
        v = g.split(e, q, tol=0.3)
        if v in g.key:
            notes.append(f"{b} 号楼的上路点与节点 {g.key[v]} 重合，共用该节点")
        else:
            g.key[v] = f"A{b}"
        access[b] = v
        dist = []
        for door in doors:                       # 每个入口正对的路上位置：只用来防止断头路被剪过头
            d2, e2, q2 = g.nearest_edge(door)
            g.keep.add(g.split(e2, q2, tol=0.3))
            dist.append(d2)
        bd["setback"] = sum(dist) / len(dist)
    # 7) 剪掉不通向任何门、任何入口的断头路
    pruned = 0.0
    changed = True
    while changed:
        changed = False
        for v in list(g.adj):
            if len(g.adj[v]) == 1 and v not in g.key and v not in g.keep:
                pruned += g.edge_len(v, next(iter(g.adj[v])))
                g.remove(v)
                changed = True
            elif not g.adj[v]:
                g.remove(v)
    # 入口正对的位置只比路口多出一点点（不足 3 m）的小断头也剪掉
    for v in [v for v in list(g.adj) if len(g.adj[v]) == 1 and v not in g.key]:
        chain, length = [v], 0.0
        while True:
            nxt = [w for w in g.adj[chain[-1]] if len(chain) < 2 or w != chain[-2]]
            if len(nxt) != 1:
                break
            length += g.edge_len(chain[-1], nxt[0])
            chain.append(nxt[0])
            if len(g.adj[nxt[0]]) != 2 or nxt[0] in g.key:
                break
        if length < 3.0 and len(chain) > 1:
            for x in chain[:-1]:
                pruned += sum(g.edge_len(x, w) for w in g.adj[x])
                g.remove(x)
    # 8) 门区（人多处）：从门沿路往里 crowd_m 米
    crowd_m = gov["crowd_m"]
    for name, v in gate_v.items():
        prev, cur, left = None, v, crowd_m
        while left > 1e-6:
            nxt = [w for w in g.adj[cur] if w != prev]
            if len(nxt) != 1 or (cur != v and cur in g.key):
                break                             # 碰到路口或别的节点就停
            w = nxt[0]
            length = g.edge_len(cur, w)
            if length > left + gov["crowd_slack_m"]:   # 再往前不远就是路口的话，门区延到路口，不留一小截
                t = left / length
                q = (g.P[cur][0] + t * (g.P[w][0] - g.P[cur][0]), g.P[cur][1] + t * (g.P[w][1] - g.P[cur][1]))
                w = g.split((cur, w), q, tol=0.01)
                length = left
            g.kind[frozenset((cur, w))] = "crowd"
            left -= length
            prev, cur = cur, w
        if cur not in g.key:
            g.key[cur] = "C" + name[1:]
    return dict(g=g, access=access, gate_v=gate_v, raw_len=raw_len, dropped=dropped, pruned=pruned)


def chains_of(g, is_node):
    """把细图沿度为 2 的顶点串成链；链的两端是 is_node 里的顶点。"""
    chains, seen = [], set()
    for v in sorted(is_node):
        for w in sorted(g.adj[v]):
            if (v, w) in seen:
                continue
            chain = [v, w]
            while chain[-1] not in is_node:
                chain.append(next(x for x in g.adj[chain[-1]] if x != chain[-2]))
            seen.add((chain[0], chain[1]))
            seen.add((chain[-1], chain[-2]))
            chains.append(chain)
    return chains


def kerb_width(p, n, kerbs, reach=9.0):
    """过 p 点、沿法向 n 两侧到最近路缘线的距离之和；任一侧 reach 之内没有路缘则返回 None。"""
    out = []
    for sgn in (1, -1):
        d = (n[0] * sgn, n[1] * sgn)
        best = None
        for a, b in kerbs:
            ex, ey = b[0] - a[0], b[1] - a[1]
            den = d[0] * ey - d[1] * ex
            if abs(den) < 1e-12:
                continue
            s = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
            u = ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den
            if 0.3 <= s <= reach and 0 <= u <= 1 and (best is None or s < best):
                best = s
        if best is None:
            return None
        out.append(best)
    return out[0] + out[1]


def finish_graph(src, ov, gr, notes):
    """给每段路定类别，再收缩、抽稀、命名，输出沙盘用的 nodes / edges。"""
    g, gov = gr["g"], ov["graph"]
    kerbs = []
    for pl in src["layers"]["道路"]["lines"]:
        kerbs += [(pl[i], pl[i + 1]) for i in range(len(pl) - 1) if math.dist(pl[i], pl[i + 1]) > 0.5]
    rule = gov["class_rule"]
    # 1) 分类：以“路口到路口”的一整段为单位量路缘间距（上路点不打断），门区和人工补的支路保持原类别
    crowd_ends = {v for v in g.adj if any(g.kind.get(frozenset((v, w))) == "crowd" for w in g.adj[v])
                  and any(g.kind.get(frozenset((v, w))) != "crowd" for w in g.adj[v])}
    junctions = {v for v in g.adj if len(g.adj[v]) != 2} | crowd_ends
    sections = []
    for chain in chains_of(g, junctions):
        pts = [tuple(g.P[v]) for v in chain]
        kinds = {g.kind.get(frozenset((a, b)), "road") for a, b in zip(chain, chain[1:])}
        widths = []
        step, acc, run = 2.0, 1.0, 0.0
        for a, b in zip(pts, pts[1:]):
            seg = math.dist(a, b)
            while seg > 1e-9 and acc <= run + seg:
                t = (acc - run) / seg
                p = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                w = kerb_width(p, (-(b[1] - a[1]) / seg, (b[0] - a[0]) / seg), kerbs)
                if w is not None:
                    widths.append(w)
                acc += step
            run += seg
        widths.sort()
        width = widths[len(widths) // 2] if widths else None
        if "crowd" in kinds:
            kind = "crowd"
        elif "path" in kinds:
            kind = "path"
        elif width is None:
            kind = "road"
            notes.append(f"路段 ({pts[0][0]:.0f}, {pts[0][1]:.0f}) → ({pts[-1][0]:.0f}, {pts[-1][1]:.0f}) 两侧量不到路缘，按主路处理")
        else:
            kind = "road" if width >= rule["road_min_width_m"] else "path"
        sections.append(dict(chain=chain, pts=pts, kind=kind, width=width, length=polyline_length(pts)))
    for item in gov.get("class_overrides", []):
        at = item["at"]
        k = min(range(len(sections)),
                key=lambda i: min(pt_seg(at, a, b)[0] for a, b in zip(sections[i]["pts"], sections[i]["pts"][1:])))
        if sections[k]["kind"] != "crowd":
            sections[k]["kind"] = item["kind"]
            sections[k]["forced"] = item["why"]
    for sec in sections:
        for a, b in zip(sec["chain"], sec["chain"][1:]):
            g.kind[frozenset((a, b))] = sec["kind"]
    # 2) 收缩：路口、门、门区内端、上路点保留为节点；之间的折点按容差抽稀
    is_node = {v for v in g.adj if len(g.adj[v]) != 2 or v in g.key}
    tol = gov["simplify_tol_m"]
    names = dict(g.key)
    anon, edges = set(), []
    for chain in chains_of(g, is_node):
        pts = [tuple(g.P[v]) for v in chain]
        kind = g.kind[frozenset((chain[0], chain[1]))]
        keep = simplify_line(pts, tol)
        idx, k = [], 0
        for p in keep:
            while pts[k] != p:
                k += 1
            idx.append(chain[k])
        anon |= {v for v in idx if v not in names}
        edges += [(a, b, kind) for a, b in zip(idx, idx[1:])]
    for n, v in enumerate(sorted(anon, key=lambda v: (round(g.P[v][1], 2), round(g.P[v][0], 2))), 1):
        names[v] = f"n{n:03d}"
    used = {v for a, b, _ in edges for v in (a, b)}
    nodes = {names[v]: [r2(g.P[v][0]), r2(g.P[v][1])] for v in sorted(used, key=lambda v: names[v])}
    out_edges, seen = [], set()
    for a, b, kind in edges:
        key = frozenset((names[a], names[b]))
        if names[a] == names[b] or key in seen:
            continue
        seen.add(key)
        out_edges.append([names[a], names[b], kind])
    return nodes, out_edges, sections, names


# ---------------------------------------------------------------- 最短路（核对用）

def shortest(nodes, edges, speeds, src):
    """按行驶时间最快选路，返回 {节点: (时间, 里程)}，与 sim.world.SiteMap 的口径一致。"""
    adj: dict = {}
    for a, b, kind in edges:
        length = math.dist(nodes[a], nodes[b])
        adj.setdefault(a, []).append((b, length, length / speeds[kind]))
        adj.setdefault(b, []).append((a, length, length / speeds[kind]))
    best = {src: (0.0, 0.0)}
    heap = [(0.0, 0.0, src)]
    while heap:
        t, d, u = heapq.heappop(heap)
        if best[u][0] < t:
            continue
        for v, length, dt in adj.get(u, []):
            if v not in best or t + dt < best[v][0] - 1e-12:
                best[v] = (t + dt, d + length)
                heapq.heappush(heap, (t + dt, d + length, v))
    return best


def gate_building_dist(v2):
    """{(门 id, 楼号): 门节点到该楼上路点的里程}，只算各门自己片区的楼。"""
    nodes = {k: tuple(v) for k, v in v2["nodes"].items()}
    node_of = {b["id"]: b["node"] for b in v2["buildings"]}
    out = {}
    for gt in v2["gates"]:
        best = shortest(nodes, v2["edges"], SPEEDS, gt["node"])
        for b in gt["buildings"]:
            out[gt["id"], b] = best[node_of[b]][1]
    return out


def fit_similarity(src_pts, dst_pts):
    n = len(src_pts)
    sx, sy = sum(p[0] for p in src_pts) / n, sum(p[1] for p in src_pts) / n
    dx, dy = sum(p[0] for p in dst_pts) / n, sum(p[1] for p in dst_pts) / n
    a = b = den = 0.0
    for (x, y), (u, v) in zip(src_pts, dst_pts):
        x, y, u, v = x - sx, y - sy, u - dx, v - dy
        a += x * u + y * v
        b += x * v - y * u
        den += x * x + y * y
    a, b = a / den, b / den
    f = lambda p: (dx + a * (p[0] - sx) - b * (p[1] - sy), dy + b * (p[0] - sx) + a * (p[1] - sy))
    return f, math.hypot(a, b), math.degrees(math.atan2(b, a))


def make_baseline(buildings):
    """旧手绘地图（像素 × 0.37）的对照数据。旧地图被替换之后就只能读已经存下来的这份了。"""
    old = json.loads(OLD_MAP_FILE.read_text(encoding="utf-8"))
    if old.get("units") == "m" or abs(old.get("meters_per_px", 0) - 0.37) > 1e-9:
        raise SystemExit("sim/maps/shuangqingyuan.json 已不是旧的像素地图，无法重建对照数据")
    k = old["meters_per_px"]
    nodes = {n: (x * k, y * k) for n, (x, y) in old["nodes"].items()}
    dist = {}
    for gate in old["gates"]:
        best = shortest(nodes, old["edges"], SPEEDS, gate["node"])
        for b in old["buildings"]:
            dist.setdefault(gate["id"], {})[str(b["id"])] = round(best[b["node"]][1], 1)
    src_pts, dst_pts = [], []
    for b in old["buildings"]:
        (x1, y1), (x2, y2) = b["axis"]
        src_pts.append(((x1 + x2) / 2, (y1 + y2) / 2))
        dst_pts.append(ring_centroid(buildings[b["id"]]["poly"]))
    f, scale, rot = fit_similarity(src_pts, dst_pts)
    resid = [math.dist(f(a), b) for a, b in zip(src_pts, dst_pts)]
    xs = [p[0] for p in old["boundary"]]
    ys = [p[1] for p in old["boundary"]]
    by_kind: dict = {}
    for a, b, kind in old["edges"]:
        e = by_kind.setdefault(kind, [0, 0.0])
        e[0] += 1
        e[1] += math.dist(nodes[a], nodes[b])
    return dict(
        note="旧手绘地图（sim/maps/shuangqingyuan.json，像素坐标 × 0.37 m/像素）的对照数据，由 tools/build_site_map.py --refresh-baseline 生成",
        meters_per_px=k,
        extent_m=[round((max(xs) - min(xs)) * k, 1), round((max(ys) - min(ys)) * k, 1)],
        nodes=len(old["nodes"]), edges={kk: [v[0], round(v[1], 1)] for kk, v in by_kind.items()},
        gate_to_building_m=dist,
        building_length_m={str(b["id"]): round(math.dist(*b["axis"]) * k, 1) for b in old["buildings"]},
        building_depth_m={str(b["id"]): round(b["depth"] * k, 1) for b in old["buildings"]},
        fit=dict(note="旧图楼栋中心 → CAD 楼栋轮廓形心的相似变换拟合", scale_m_per_px=round(scale, 4),
                 rotation_deg=round(rot, 2), mean_residual_m=round(sum(resid) / len(resid), 1),
                 max_residual_m=round(max(resid), 1)),
        gates_fitted={gt["node"]: [r1(v) for v in f(old["nodes"][gt["node"]])] for gt in old["gates"]},
        decor_fitted=[dict(kind=d["kind"], name=d.get("name", ""),
                           pos=[r1(v) for v in f(d["pos"] if "pos" in d else d.get("ellipse", d.get("rect"))[:2])])
                      for d in old["decor"]],
    )


# ---------------------------------------------------------------- 组装

def assemble(src, ov, buildings, stray, nodes, edges, names, gr, notes):
    layers = src["layers"]
    g = gr["g"]
    gates = []
    for gate in ov["gates"]["list"]:
        gates.append(dict(id=gate["id"], no=gate["no"], name=gate["name"], node=gate["node"], share=gate["share"],
                          station=[r1(v) for v in gate["station"]], buildings=list(gate["buildings"])))
    gate_of = {b: gate["id"] for gate in gates for b in gate["buildings"]}
    blds = []
    for b in sorted(buildings):
        if b not in gate_of:
            continue
        bd = buildings[b]
        v = gr["access"].get(b)
        poly = pts2(bd["poly"])
        blds.append(dict(
            id=b, name=bd["name"], axis=pts2(bd["axis"]), depth=r1(bd["depth"]),
            node=names[v] if v is not None else None, gate=gate_of[b],
            poly=poly + [poly[0]],
            floors=bd["floors"], floors_src=bd["floors_src"],
            entrances=pts2(bd["entrances"]), entrance_floors=bd["entrance_floors"],
            households=bd["households"], households_src=bd["households_src"],
            footprint_m2=r1(bd["area"]),
            setback_m=r1(bd["setback"]) if "setback" in bd else None,
        ))
    # 配景
    decor = []
    one = buildings.get(1)
    for item in ov["decor"]:
        d = {k: v for k, v in item.items() if k not in ("why", "block_at")}
        if "block_at" in item:
            ring = None
            if one and pt_in_ring(item["block_at"], one["poly"]):
                ring = one["poly"]
            for r in stray:
                if pt_in_ring(item["block_at"], r):
                    ring = r
            if ring is None:
                raise SystemExit(f"overrides: decor block_at {item['block_at']} 没有落在任何非住宅建筑轮廓里")
            xs, ys = [p[0] for p in ring], [p[1] for p in ring]
            d["rect"] = [r1(min(xs)), r1(min(ys)), r1(max(xs) - min(xs)), r1(max(ys) - min(ys))]
            poly = pts1(simplify_ring(list(ring), 0.1))
            d["poly"] = poly + [poly[0]]
        decor.append(d)
    # 底图（只是画面用，抽稀到 0.1 m）
    def lines_of(name, tol, min_len=0.0):
        out = []
        for pl in layers[name].get("lines", []):
            if polyline_length(pl) < min_len:
                continue
            q = pts1(simplify_line([tuple(p) for p in pl], tol))
            if len(q) >= 2:
                out.append(q)
        return out
    greens = []
    for name in ("实土绿地", "覆土绿地", "绿地", "下凹绿地"):
        greens += lines_of(name, 0.3, 4.0)
    street_names = []
    for t in layers["AN_text"]["texts"]:
        s = t["s"].replace(" ", "")
        if s in {r["name"] for r in ov["outer_roads"]["list"]}:
            street_names.append(dict(name=s, pos=[r1(v) for v in t["p"]], rot=t["rot"]))
    backdrop = dict(
        note="CAD 线稿抽稀后的底图，只用于画面；坐标米，y 朝下",
        redline=lines_of("用地红线", 0.05),
        control=lines_of("建筑控制线", 0.05),
        walls=lines_of("围墙", 0.05),
        greens=greens,
        kerbs=lines_of("道路", 0.15, 1.0),
        streets=dict(lines=lines_of("AG_street", 0.2, 3.0), labels=street_names),
    )
    by_kind: dict = {}
    for a, b, kind in edges:
        e = by_kind.setdefault(kind, [0, 0.0])
        e[0] += 1
        e[1] += math.dist(nodes[a], nodes[b])
    size = src["size"]
    return dict(
        name="双清苑",
        source="《双清苑总平面图.dwg》（CAD 总图）→ sim/maps/src/shuangqingyuan_dwg.json + overrides.json，"
               "由 tools/build_site_map.py 生成；不要手改本文件",
        units="m",
        meters_per_px=1.0,
        scale_note="取自 CAD 总图，单位米，未做缩放（19 号楼轮廓面积 917 m² 对应图上标注的屋顶面积 926 m²）。"
                   "坐标是局部坐标：x = X − %g，y = %g − Y（y 轴朝下），与 CAD 无旋转。" % tuple(src["transform"]["origin_dwg"]),
        origin_dwg=src["transform"]["origin_dwg"],
        y_down=True,
        image_size=size,
        map_size=size,
        boundary=pts1(ov["boundary"]["ring"]),
        outer_roads=[{k: v for k, v in r.items() if k != "why"} for r in ov["outer_roads"]["list"]],
        decor=decor,
        backdrop=backdrop,
        nodes=nodes,
        edges=edges,
        gates=gates,
        buildings=blds,
        stats=dict(nodes=len(nodes), edges={k: [v[0], round(v[1], 1)] for k, v in sorted(by_kind.items())},
                   centerline_m=round(gr["raw_len"], 1), pruned_m=round(gr["pruned"], 1)),
    )


def check_contract(v2, ov, src, notes):
    """硬性检查：用户定的分区 / 份额不许走样，图必须连通。"""
    expect = {
        "NE": (1, "东北门", "G1", 0.35, [5, 6, 7, 8, 9]),
        "NW": (2, "西北门", "G2", 0.13, [2, 3, 4, 10, 11, 12]),
        "SW": (3, "西南门", "G3", 0.22, [13, 14, 15, 16, 22, 23]),
        "SE": (4, "东南门", "G4", 0.30, [17, 18, 19, 20, 21, 24]),
    }
    got = {gt["id"]: (gt["no"], gt["name"], gt["node"], gt["share"], gt["buildings"]) for gt in v2["gates"]}
    if got != expect:
        raise SystemExit(f"门站分区 / 份额与用户定的不一致：{got}")
    ids = [b["id"] for b in v2["buildings"]]
    if ids != list(range(2, 25)):
        raise SystemExit(f"楼栋编号应为 2–24，实际 {ids}")
    for b in v2["buildings"]:
        if b["name"] != f"{b['id']}号楼" or b["node"] is None or b["node"] not in v2["nodes"]:
            raise SystemExit(f"{b['id']} 号楼缺上路点")
    reach = shortest({k: tuple(v) for k, v in v2["nodes"].items()}, v2["edges"], SPEEDS, "G1")
    lost = [n for n in v2["nodes"] if n not in reach]
    if lost:
        raise SystemExit(f"路网不连通，孤立节点：{lost}")
    # 用地边界的每个角点都应压在 CAD 的建筑控制线或围墙上
    ref = []
    for name in ("建筑控制线", "围墙"):
        for pl in src["layers"][name]["lines"]:
            ref += list(zip(pl, pl[1:]))
    for p in ov["boundary"]["ring"]:
        if min(pt_seg(p, a, b)[0] for a, b in ref) > 0.1:
            notes.append(f"用地边界角点 {p} 不在建筑控制线 / 围墙上")


# ---------------------------------------------------------------- 核对表

def write_table(v2, ov, buildings, baseline, chain_info, unassigned_entrances, notes, variants=None):
    nodes = {k: tuple(v) for k, v in v2["nodes"].items()}
    gate_by_id = {gt["id"]: gt for gt in v2["gates"]}
    L = []
    w = L.append
    w("# 双清苑新地图核对表（CAD 总图 → 沙盘候选地图）")
    w("")
    w("本表由 `tools/build_site_map.py` 生成，不要手改；要改结论就改 `overrides.json` 再重跑。")
    w("对应的候选地图是 `shuangqingyuan_v2.json`，叠加图在 `preview/`。沙盘目前仍在用旧地图，这份还没有接入。")
    w("")
    w("## 一、逐楼核对")
    w("")
    w("- 楼号用的是 CAD 里「派出所楼号」图层的 1号楼…24号楼（和沙盘一致）；图上另一套 1#…24# 编号没有用。")
    w("- 层数来自图上的 `18F/D3` 这类标注（括号里是原文）；一栋楼分段不等高时取最高的一段，各单元的层数写在「各单元层数」里。")
    w("- 单元入口数 = 图上「建筑入口标识」小三角的个数（重叠的两个算一个），顺着三角尖的方向落到这栋楼的墙上。")
    w("- 户数来自「楼面积、户数」图层（括号里是原文）。")
    w("- 「各单元每层户数」是验算：每个单元每层按 2 户或 4 户，看 Σ(单元层数 × 每层户数) 能不能正好等于图上标的户数。"
      "打 ✓ 的说明层数、入口数、户数三样互相对得上。")
    w("- 轮廓长 × 进深：沿主墙方向量的外接矩形；带塔楼或转角的楼，进深是最凸出处的总进深。")
    w("")
    w("| 楼号 | 所属门 | 层数（图上标注） | 各单元层数 | 单元入口数 | 户数（图上标注） | 各单元每层户数（验算） | 轮廓长 × 进深 (m) | 备注 |")
    w("|---|---|---|---|---|---|---|---|---|")
    per_gate: dict = {}
    missing: dict = {}
    for b in v2["buildings"]:
        bd = buildings[b["id"]]
        gt = gate_by_id[b["gate"]]
        remarks = []
        if bd["floors_est"]:
            fl = f"{b['floors']}（图上没有标注，推算）"
        elif b["floors"] is None:
            fl = "未找到"
        else:
            fl = f"{b['floors']}（{b['floors_src']}）"
        if b["households"] is None:
            hh = "未找到"
        elif bd["households_fixed"]:
            hh = f"{b['households']}（图上写的是「{b['households_src']}」，已更正）"
        else:
            hh = f"{b['households']}（{b['households_src']}）"
        ef = b["entrance_floors"]
        per = ""
        if b["households"] and ef and all(ef):
            # 每个单元每层 2 户或 4 户（图上只有这两种户型），看能不能正好凑出标注的户数
            fit = [ks for ks in itertools.product((2, 4), repeat=len(ef))
                   if sum(k * f for k, f in zip(ks, ef)) == b["households"]]
            per = "/".join(str(k) for k in fit[0]) + " ✓" if fit else "凑不出 ⚠"
        for k, why in bd["override_why"].items():
            remarks.append(why)
        if bd["n_pieces"] > 1:
            remarks.append(f"轮廓在图上分 {bd['n_pieces']} 段画，已合并")
        if not b["entrances"]:
            remarks.append("图上没有入口标识")
        length = math.dist(*b["axis"])
        w(f"| {b['id']} | {gt['name']} {'①②③④'[gt['no'] - 1]} | {fl} | {'/'.join(str(x) for x in ef) or '—'} | "
          f"{len(b['entrances'])} | {hh} | {per or '—'} | {length:.1f} × {b['depth']:.1f} | {'；'.join(remarks) or '—'} |")
        acc = per_gate.setdefault(b["gate"], dict(hh=0, n=0, ent=0))
        acc["hh"] += b["households"] or 0
        acc["n"] += 1
        acc["ent"] += len(b["entrances"])
        if bd["floors_est"]:
            missing.setdefault("层数图上没有标注、按推算值填入（依据见第四节）", []).append(b["id"])
        elif b["floors"] is None:
            missing.setdefault("层数没有找到", []).append(b["id"])
        if b["households"] is None:
            missing.setdefault("户数图上没有标注", []).append(b["id"])
        if not b["entrances"]:
            missing.setdefault("没有单元入口标识", []).append(b["id"])
    w("")
    total = sum(v["hh"] for v in per_gate.values())
    w("## 二、合计")
    w("")
    w("| 门 | 楼栋 | 单元入口数 | 户数 | 占全小区户数 | 用户定的到站份额 |")
    w("|---|---|---|---|---|---|")
    for gt in v2["gates"]:
        acc = per_gate[gt["id"]]
        w(f"| {gt['name']} {'①②③④'[gt['no'] - 1]} | {'、'.join(str(x) for x in gt['buildings'])} | {acc['ent']} | "
          f"{acc['hh']} | {acc['hh'] / total:.1%} | {gt['share']:.0%} |")
    w(f"| 合计 | {sum(v['n'] for v in per_gate.values())} 栋 | {sum(v['ent'] for v in per_gate.values())} | {total} | 100% | 100% |")
    w("")
    w("到站份额（35% / 13% / 22% / 30%）是用户定的骑手到门比例，这里原样保留，没有按户数改。"
      "户数占比列在旁边只是供对照：西北门片区的户数占比明显高于它的到站份额。")
    w("")
    w("## 三、没能从图上确定的内容")
    w("")
    for what, ids in missing.items():
        w(f"- {what}：{'、'.join(str(i) for i in ids)} 号楼。")
    for item in ov.get("unresolved", []):
        w(f"- {item}")
    if unassigned_entrances:
        w(f"- 图上另有 {unassigned_entrances} 个入口三角不指向 2–24 号楼（1 号楼商业、配套用房等），没有采用。")
    w("")
    w("## 四、哪些是图上读出来的，哪些是人工判断")
    w("")
    w("**图上直接读出、脚本自动处理：** 楼栋轮廓、轴线和进深、单元入口位置、有标注的层数和户数、主路和宅前路的走向（CAD「道路中心线」）、"
      "丁字路口的打断、楼栋上路点（各单元入口的平均位置投到最近的路上）、路的分类（见下）。")
    w("")
    w("**人工判断（都记在 `overrides.json`，每条有理由）：**")
    w("")
    for gate in ov["gates"]["list"]:
        w(f"- {gate['name']}：门节点 {gate['pos']} —— {gate['pos_why']}；门站 {gate['station']} —— {gate['station_why']}")
    for bid, o in ov.get("buildings", {}).items():
        for k, why in o.items():
            if k.endswith("why"):
                w(f"- {bid} 号楼：{why}")
    for item in ov["graph"].get("drop_centerlines_at", []):
        w(f"- 路网：去掉 {item['at']} 处的中心线 —— {item['why']}")
    for item in ov["graph"].get("extra_edges", []):
        state = "已加入" if item.get("use", True) else "**没有加入**"
        w(f"- 路网：{item['name']}（{state}）—— {item['why']}")
    for item in ov["graph"].get("class_overrides", []):
        w(f"- 路网：{item['at']} 处的路段改为 {item['kind']} —— {item['why']}")
    w(f"- 路的分类规则：{ov['graph']['class_rule']['why']}")
    w(f"- 用地边界：{ov['boundary']['why']}")
    w(f"- 四条城市道路：{ov['outer_roads']['why']}")
    for item in ov["decor"]:
        label = item.get("name") or dict(block="无名称的配套用房", green="绿地示意")[item["kind"]]
        if item["kind"] == "vgate":
            label = f"不设门站的出入口 {label}"
        w(f"- 配景「{label}」：{item['why']}")
    w("")
    # ---- 路网与里程
    w("## 五、路网")
    w("")
    st = v2["stats"]
    w(f"- 节点 {st['nodes']} 个；边 " + "，".join(
        f"{dict(road='主路 road', path='宅前路 path', crowd='门区 crowd')[k]} {v[0]} 条 / {v[1]:.0f} m" for k, v in st["edges"].items())
      + f"；合计 {sum(v[1] for v in st['edges'].values()):.0f} m。")
    w(f"- CAD 中心线去重后共 {st['centerline_m']:.0f} m；剪掉不通向任何门和入口的断头 {st['pruned_m']:.0f} m。")
    w("- 每个门都能到每栋楼的上路点（已检查连通）。")
    for n in notes:
        w(f"- {n}。")
    if baseline:
        w(f"- 旧手绘地图：节点 {baseline['nodes']} 个；" + "，".join(
            f"{k} {v[0]} 条 / {v[1]:.0f} m" for k, v in sorted(baseline["edges"].items())) + "。")
    w("")
    w("各路段的路缘间距（CAD「道路」图层，沿中心线每 2 m 量一次取中位数）和分类：")
    w("")
    w("| 路段（起点 → 终点） | 长 (m) | 路缘间距中位数 (m) | 分类 |")
    w("|---|---|---|---|")
    for ci in sorted(chain_info, key=lambda c: (c["pts"][0][1], c["pts"][0][0])):
        a, b = ci["pts"][0], ci["pts"][-1]
        wd = f"{ci['width']:.1f}" if ci["width"] is not None else "量不到"
        kind = dict(road="主路", path="宅前路", crowd="门区")[ci["kind"]] + ("（人工指定）" if ci.get("forced") else "")
        w(f"| ({a[0]:.0f}, {a[1]:.0f}) → ({b[0]:.0f}, {b[1]:.0f}) | {ci['length']:.0f} | {wd} | {kind} |")
    w("")
    # ---- 新旧里程
    w("## 六、门 → 楼的行驶里程：旧地图 vs 新地图")
    w("")
    w("口径：从门节点沿最快路径到楼栋上路点的里程（米），与 `sim/world.py` 的 `SiteMap.dist` 一致；"
      "不含上路点到单元门的那一小段。旧地图按 0.37 m/像素。")
    w("")
    rows = []
    for gt in v2["gates"]:
        best = shortest(nodes, v2["edges"], SPEEDS, gt["node"])
        for bid in gt["buildings"]:
            b = next(x for x in v2["buildings"] if x["id"] == bid)
            new = best[b["node"]][1]
            old = baseline["gate_to_building_m"][gt["id"]][str(bid)] if baseline else None
            rows.append((gt, bid, old, new))
    w("| 门 | 楼号 | 旧 (m) | 新 (m) | 变化 (m) | 变化 |")
    w("|---|---|---|---|---|---|")
    for gt, bid, old, new in rows:
        if old is None:
            w(f"| {gt['name']} | {bid} | — | {new:.0f} | — | — |")
        else:
            w(f"| {gt['name']} | {bid} | {old:.0f} | {new:.0f} | {new - old:+.0f} | {(new - old) / old:+.0%} |")
    summary = {}
    if baseline:
        diffs = [new - old for _, _, old, new in rows]
        rel = [(new - old) / old for _, _, old, new in rows]
        worst = max(rows, key=lambda r: abs(r[3] - r[2]))
        summary = dict(mean_old=sum(r[2] for r in rows) / len(rows), mean_new=sum(r[3] for r in rows) / len(rows),
                       mean_diff=sum(diffs) / len(diffs), mean_abs=sum(abs(d) for d in diffs) / len(diffs),
                       max_abs=abs(worst[3] - worst[2]), worst=f"{worst[0]['name']} → {worst[1]} 号楼",
                       mean_rel=sum(rel) / len(rel))
        w("")
        w(f"- 23 栋楼平均：旧 {summary['mean_old']:.0f} m → 新 {summary['mean_new']:.0f} m，"
          f"平均变化 {summary['mean_diff']:+.0f} m（{summary['mean_rel']:+.0%}），平均绝对变化 {summary['mean_abs']:.0f} m。")
        w(f"- 变化最大的是 {summary['worst']}：{worst[2]:.0f} m → {worst[3]:.0f} m（{worst[3] - worst[2]:+.0f} m）。")
        w("- 变短的主要原因：旧图比例偏大约 7%；7、8 号楼的单元门实际朝向环路一侧，比旧图画的上路点近。"
          "变长的两处：2 号楼（门内弯道接到环路要绕一小段）和 17 号楼（见下一条）。")
    for name, changed in (variants or {}).items():
        if changed:
            txt = "；".join(f"{g} → {b} 号楼 {a:.0f} m → {c:.0f} m" for g, b, a, c in changed)
            w(f"- 如果加上没有采用的「{name}」：{txt}；其余不变。")
    if baseline:
        w("")
        w("## 七、范围与比例")
        w("")
        xs = [p[0] for p in v2["boundary"]]
        ys = [p[1] for p in v2["boundary"]]
        bx = [p[0] for b in v2["buildings"] for p in b["poly"]]
        by = [p[1] for b in v2["buildings"] for p in b["poly"]]
        f = baseline["fit"]
        w(f"- 新地图用地边界（建筑控制线，不含西南角宿舍用地）外包：东西 {max(xs) - min(xs):.0f} m × 南北 {max(ys) - min(ys):.0f} m；"
          f"2–24 号楼轮廓外包：{max(bx) - min(bx):.0f} m × {max(by) - min(by):.0f} m；画布 {v2['map_size'][0]:.0f} × {v2['map_size'][1]:.0f} m。")
        w(f"- 旧地图用地边界外包（0.37 m/像素）：{baseline['extent_m'][0]:.0f} m × {baseline['extent_m'][1]:.0f} m。")
        w(f"- 用 23 栋楼的中心把旧图对到 CAD 上，拟合出的比例是 {f['scale_m_per_px']} m/像素（旧图用的估算值是 0.37，偏大约 "
          f"{0.37 / f['scale_m_per_px'] - 1:.0%}），转角 {f['rotation_deg']}°，楼栋中心平均偏差 {f['mean_residual_m']} m、最大 {f['max_residual_m']} m。")
        gates_fit = baseline["gates_fitted"]
        gs = "；".join(f"{gt['name']} {math.dist(gates_fit[gt['node']], v2['nodes'][gt['node']]):.0f} m" for gt in v2["gates"])
        w(f"- 旧图的四个门对到 CAD 上之后，与新地图门节点的距离：{gs}。")
        lo = [(b["id"], baseline["building_length_m"][str(b["id"])], math.dist(*b["axis"])) for b in v2["buildings"]]
        w(f"- 楼栋轴线总长：旧 {sum(x[1] for x in lo):.0f} m → 新 {sum(x[2] for x in lo):.0f} m。"
          "（旧沙盘按轴线长度在同一个门的各楼之间分单；新地图给了每栋楼的户数，可以改按户数分。）")
    w("")
    TABLE_FILE.write_text("\n".join(L) + "\n", encoding="utf-8")
    return summary


# ---------------------------------------------------------------- 叠加图

GATE_COLORS = dict(NE="#d97757", NW="#6a9bcc", SW="#788c5d", SE="#b08fc7")
KIND_COLORS = dict(road="#1f4e9c", path="#1a9641", crowd="#d7191c")


def render_previews(src, v2):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["PingFang SC", "Heiti SC", "Hiragino Sans GB", "Microsoft YaHei",
                                       "SimHei", "Noto Sans CJK SC", "Arial Unicode MS"]
    plt.rcParams["axes.unicode_minus"] = False
    layers = src["layers"]
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    nodes = v2["nodes"]
    gate_by_id = {gt["id"]: gt for gt in v2["gates"]}

    def draw(ax, box, detail):
        x0, y0, x1, y1 = box
        vis = lambda pl: any(x0 - 20 <= p[0] <= x1 + 20 and y0 - 20 <= p[1] <= y1 + 20 for p in pl)
        for name, color, lw in (("实土绿地", "#d5e8d0", 0.4), ("覆土绿地", "#e6e6c4", 0.4), ("绿地", "#d5e8d0", 0.4),
                                ("AG_street", "#c9c9c9", 0.5), ("道路", "#b5b5b5", 0.6), ("围墙", "#9a9a9a", 0.9),
                                ("建筑控制线", "#d8c9a8", 0.6), ("用地红线", "#e0b8d8", 0.7),
                                ("建筑物轮廓线", "#9c9c9c", 0.5), ("道路中心线", "#f0a0a0", 0.5)):
            for pl in layers[name].get("lines", []):
                if vis(pl):
                    ax.plot([p[0] for p in pl], [p[1] for p in pl], color=color, lw=lw, zorder=1)
        bx = [p[0] for p in v2["boundary"]] + [v2["boundary"][0][0]]
        by = [p[1] for p in v2["boundary"]] + [v2["boundary"][0][1]]
        ax.plot(bx, by, color="#b0a080", lw=1.2, ls="--", zorder=2)
        for d in v2["decor"]:
            if d["kind"] == "block" and "poly" in d:
                ax.fill([p[0] for p in d["poly"]], [p[1] for p in d["poly"]], color="#dddddd", alpha=0.6, zorder=2)
                if d.get("name"):
                    ax.text(d["rect"][0] + d["rect"][2] / 2, d["rect"][1] + d["rect"][3] / 2, d["name"],
                            fontsize=7 if detail else 5, color="#666", ha="center", va="center", clip_on=True)
            elif d["kind"] == "vgate":
                ax.plot(*d["pos"], marker="D", color="#888", ms=5, zorder=6)
                ax.text(d["pos"][0], d["pos"][1] - 4, d["name"], fontsize=7, color="#666", ha="center", clip_on=True)
            elif d["kind"] == "label":
                ax.text(*d["pos"], d["name"], fontsize=7 if detail else 5, color="#7a8a66", ha="center", clip_on=True)
        for b in v2["buildings"]:
            c = GATE_COLORS[b["gate"]]
            ax.fill([p[0] for p in b["poly"]], [p[1] for p in b["poly"]], color=c, alpha=0.45, zorder=3)
            ax.plot([p[0] for p in b["poly"]], [p[1] for p in b["poly"]], color=c, lw=0.9, zorder=4)
            ax.plot([p[0] for p in b["axis"]], [p[1] for p in b["axis"]], color="#333", lw=0.5, ls=":", zorder=4)
            cx, cy = (b["axis"][0][0] + b["axis"][1][0]) / 2, (b["axis"][0][1] + b["axis"][1][1]) / 2
            txt = str(b["id"])
            if detail:
                txt += f"\n{b['floors'] or '?'}层 · {b['households'] if b['households'] is not None else '?'}户"
            ax.text(cx, cy, txt, fontsize=9 if detail else 8, color="#111", ha="center", va="center",
                    zorder=8, clip_on=True)
            for e in b["entrances"]:
                ax.plot(e[0], e[1], marker="o", color="#111", ms=3.2 if detail else 2, zorder=7)
            n = nodes[b["node"]]
            ax.plot([cx, n[0]], [cy, n[1]], color=c, lw=0.6, ls="--", zorder=4)
        for a, b, kind in v2["edges"]:
            ax.plot([nodes[a][0], nodes[b][0]], [nodes[a][1], nodes[b][1]], color=KIND_COLORS[kind],
                    lw=2.4 if detail else 1.8, zorder=5, solid_capstyle="round")
        for name, (x, y) in nodes.items():
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            if name.startswith("G"):
                continue
            big = name[0] in "AC"
            ax.plot(x, y, marker="o", color="#fff", mec="#222", mew=0.7, ms=5 if big else 3, zorder=6)
            if detail or big:
                ax.text(x + 1.2, y - 1.2, name, fontsize=6.5 if detail else 5, color="#222", zorder=9, clip_on=True)
        for gt in v2["gates"]:
            x, y = nodes[gt["node"]]
            c = GATE_COLORS[gt["id"]]
            ax.plot(x, y, marker="*", color=c, mec="#111", mew=0.8, ms=20 if detail else 15, zorder=10)
            ax.plot(*gt["station"], marker="s", color=c, mec="#111", mew=0.8, ms=10 if detail else 7, zorder=10)
            south = y > v2["map_size"][1] / 2
            ax.text(x - 4, y + (9 if south else -5), f"{gt['node']} {gt['name']} {gt['share']:.0%}",
                    fontsize=9 if detail else 7.5, color="#111", ha="right", zorder=11, clip_on=True,
                    bbox=dict(boxstyle="round,pad=0.2", fc="#fff", ec="none", alpha=0.8))
            ax.text(gt["station"][0] + 3, gt["station"][1] - 2, "门站", fontsize=7, color="#111", zorder=11, clip_on=True)
        for r in v2["outer_roads"]:
            ax.text(*r["label"], r["name"], fontsize=9, color="#999", ha="center", va="center",
                    rotation=90 if r.get("vertical") else 0, clip_on=True, zorder=2)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y1, y0)
        ax.set_aspect("equal")
        step = 50 if not detail else 10
        ax.set_xticks(range(int(x0 // step * step), int(x1) + 1, step))
        ax.set_yticks(range(int(y0 // step * step), int(y1) + 1, step))
        ax.tick_params(labelsize=6)
        ax.grid(True, lw=0.25, color="#ddd", zorder=0)

    def legend(ax):
        from matplotlib.lines import Line2D
        hs = [Line2D([], [], color=KIND_COLORS[k], lw=2.4, label=dict(road="主路 road", path="宅前路 path", crowd="门区 crowd")[k])
              for k in ("road", "path", "crowd")]
        hs += [Line2D([], [], marker="*", color="w", mfc="#888", mec="#111", ms=13, label="门节点 G1–G4"),
               Line2D([], [], marker="s", color="w", mfc="#888", mec="#111", ms=8, label="门站"),
               Line2D([], [], marker="o", color="w", mfc="#fff", mec="#222", ms=6, label="路网节点（A=楼栋上路点）"),
               Line2D([], [], marker="o", color="w", mfc="#111", ms=5, label="单元入口"),
               Line2D([], [], color="#b5b5b5", lw=1, label="CAD 线稿（路缘 / 轮廓 / 中心线）")]
        hs += [Line2D([], [], marker="s", color="w", mfc=GATE_COLORS[gt["id"]], alpha=0.6, ms=9,
                      label=f"{gt['name']}片区的楼") for gt in v2["gates"]]
        ax.legend(handles=hs, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, framealpha=0.92, borderaxespad=0)

    w, h = v2["map_size"]
    fig, ax = plt.subplots(figsize=(15, 15 * h / w))
    draw(ax, (0, 0, w, h), False)
    legend(ax)
    ax.set_title("双清苑 · CAD 总图（浅灰）与候选地图叠加（单位：米）", fontsize=12)
    fig.savefig(PREVIEW_DIR / "overview.png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    made = ["overview.png"]
    for gt in v2["gates"]:
        xs = [nodes[gt["node"]][0], gt["station"][0]]
        ys = [nodes[gt["node"]][1], gt["station"][1]]
        for b in v2["buildings"]:
            if b["gate"] == gt["id"]:
                xs += [p[0] for p in b["poly"]] + [nodes[b["node"]][0]]
                ys += [p[1] for p in b["poly"]] + [nodes[b["node"]][1]]
        box = (min(xs) - 14, min(ys) - 14, max(xs) + 14, max(ys) + 14)
        bw, bh = box[2] - box[0], box[3] - box[1]
        fig, ax = plt.subplots(figsize=(15, max(6.0, 15 * bh / bw)))
        draw(ax, box, True)
        legend(ax)
        ax.set_title(f"{gt['name']}片区（{gt['node']}，到站份额 {gt['share']:.0%}，楼栋 {'、'.join(map(str, gt['buildings']))}）", fontsize=12)
        name = f"zone_{gt['no']}_{gt['id']}.png"
        fig.savefig(PREVIEW_DIR / name, dpi=120, bbox_inches="tight")
        plt.close(fig)
        made.append(name)
    return made


# ---------------------------------------------------------------- 主流程

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-preview", action="store_true", help="不出叠加图")
    ap.add_argument("--refresh-baseline", action="store_true",
                    help="从旧的像素地图 sim/maps/shuangqingyuan.json 重新生成 old_map_baseline.json")
    args = ap.parse_args()
    src = json.loads(SRC_FILE.read_text(encoding="utf-8"))
    ov = json.loads(OVERRIDES_FILE.read_text(encoding="utf-8"))
    notes: list[str] = []
    buildings, stray, unassigned = build_buildings(src, ov, notes)
    if args.refresh_baseline or not BASELINE_FILE.exists():
        BASELINE_FILE.write_text(json.dumps(make_baseline(buildings), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"写出 {BASELINE_FILE.relative_to(ROOT)}")
    baseline = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    gr = build_graph(src, ov, buildings, notes)
    nodes, edges, chain_info, names = finish_graph(src, ov, gr, notes)
    v2 = assemble(src, ov, buildings, stray, nodes, edges, names, gr, notes)
    # 没有采用的备选路段：各自单独加上试算一遍，只为了在核对表里说明它影响多大
    variants = {}
    base = gate_building_dist(v2)
    for k, item in enumerate(ov["graph"].get("extra_edges", [])):
        if item.get("use", True):
            continue
        ov2 = json.loads(json.dumps(ov))
        ov2["graph"]["extra_edges"][k]["use"] = True
        b2, s2, _ = build_buildings(src, ov2, [])
        gr2 = build_graph(src, ov2, b2, [])
        n2, e2, _, names2 = finish_graph(src, ov2, gr2, [])
        alt = gate_building_dist(assemble(src, ov2, b2, s2, n2, e2, names2, gr2, []))
        gname = {gt["id"]: gt["name"] for gt in v2["gates"]}
        variants[item["name"]] = [(gname[g], b, base[g, b], alt[g, b]) for (g, b) in base if abs(alt[g, b] - base[g, b]) > 1.0]
    check_contract(v2, ov, src, notes)
    text = json.dumps(v2, ensure_ascii=False, separators=(",", ":"))
    # 一个顶层字段一行，方便 diff
    text = re.sub(r',"(boundary|outer_roads|decor|backdrop|nodes|edges|gates|buildings|stats)":', r',\n"\1":', text)
    text = text.replace('},{"id":', '},\n{"id":').replace('"redline":', '\n"redline":').replace('"control":', '\n"control":') \
               .replace('"walls":', '\n"walls":').replace('"greens":', '\n"greens":').replace('"kerbs":', '\n"kerbs":') \
               .replace('"streets":', '\n"streets":')
    OUT_FILE.write_text(text + "\n", encoding="utf-8")
    summary = write_table(v2, ov, buildings, baseline, chain_info, unassigned, notes, variants)
    print(f"写出 {OUT_FILE.relative_to(ROOT)}  {OUT_FILE.stat().st_size / 1024:.0f} KB")
    print(f"写出 {TABLE_FILE.relative_to(ROOT)}")
    st = v2["stats"]
    print(f"节点 {st['nodes']}；边 {st['edges']}；CAD 中心线 {st['centerline_m']} m，剪掉断头 {st['pruned_m']} m")
    hh = sum(b["households"] or 0 for b in v2["buildings"])
    print(f"楼栋 {len(v2['buildings'])}；单元入口 {sum(len(b['entrances']) for b in v2['buildings'])}；户数合计 {hh}")
    if summary:
        print(f"门→楼里程：旧均值 {summary['mean_old']:.0f} m → 新 {summary['mean_new']:.0f} m；"
              f"平均变化 {summary['mean_diff']:+.0f} m，平均绝对变化 {summary['mean_abs']:.0f} m，最大 {summary['max_abs']:.0f} m（{summary['worst']}）")
    for n in notes:
        print("注意：", n)
    if not args.no_preview:
        for name in render_previews(src, v2):
            print(f"写出 {(PREVIEW_DIR / name).relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
