#!/usr/bin/env python3
# 一次性离线工具：把《双清苑门站1124.3dm》里四个门的门站设计转成三维画面用的小 GLB 和一份清单
# web/models/gates.json。运行沙盘本身不需要这个脚本，也不需要 rhino3dm。
#
# 依赖（装在仓库之外，不进 requirements / 不进仓库；rhino3dm 是 McNeel 官方的 PyPI 包）：
#   python3 -m venv ~/.cache/gate-tools && ~/.cache/gate-tools/bin/pip install rhino3dm numpy
# 运行（在仓库根目录）：
#   ~/.cache/gate-tools/bin/python -X utf8 tools/gate_models.py --list [--gate NE]   # 只列清单，决定排除项用
#                                                   （--gate none 列不属于任何门的物体）
#   ~/.cache/gate-tools/bin/python -X utf8 tools/gate_models.py                      # 生成 GLB + gates.json
#   ~/.cache/gate-tools/bin/python -X utf8 tools/gate_models.py --3dm <文件> --out <目录>
#
# 输入：机器人设计/期中后深化/双清苑门站1124.3dm（约 196 MB，Rhino 8，毫米；用户未纳入版本管理，
# 不要拷进仓库）。只用 rhino3dm 读文件，不要用 Rhino 或其它 GUI 程序打开它。
#
# 关于这个文件（已核对）：
#   * 与 CAD 总图同一坐标系，只平移、不旋转：
#       地图 x = x_3dm/1000 + 20     地图 y = 520 − y_3dm/1000（y 朝南）     高度 h = z_3dm/1000
#     （DWG：X = x/1000 + 498500，Y = y/1000 + 315900；地图原点 origin_dwg = [498480, 316420]。）
#     「总图::建筑物轮廓线」换算后与地图楼栋轮廓的顶点中位差 3 cm。
#   * 图层名和位置对不上（例如「04 西南门」上有 51 个物体在西北门），所以按位置分门：
#     物体包围盒中心离哪个门节点最近、且不超过 GATE_RADIUS 米，就归哪个门。
#   * 没有块（block）；几乎所有 Brep 每个面都缓存了渲染网格，Extrusion 大多也有。没有网格的 Extrusion
#     用定向长方体代替（目前都在被排除的「05 场地总模」上）。
#   * 门站设备（三机门站 / 六机门站 / 四机停泊）约 700 万个三角形，里面还停着机器人；不导网格，
#     只量出每个部件的定向外接矩形 + 高度范围，写进清单的 equipment，由三维画面画成方盒。
#     东南门的停泊架做在「06 东南门智能驿站」的房子里，留在 GLB 里，同时也列进 equipment（in_glb: true）。
#     设备里停着的机器人只用来定泊位（berths）：车身中心、车头朝向、车底标高。
#   * 中文字：5 个平面文字（车辆出口 ×2、P 内部停车场 ×2、西南门）和驿站上的立体字（双清苑、配送驿站、
#     投餐、独立暂存、出库，按物体名认）都去掉。--list 能看到每个门剩下的物体名，新加字时在 LETTERING 里补。
#   * 「02 东北门::东南侧小门」在东侧围墙上（地图 decor 的 5 号车行门，约 (462, 120)），离东北门 99 m，不导。
#   * 东北门的三拱门廊高 12.25 m（x 350.9–378.3，y 61.1–69.5），和地图 decor 的「1号楼商业中心」体块重叠；
#     西南门的车库坡道（双车道下坡面）一直下到 −2.5 m。
#   * 原模型里有些细部和墙面共面，会闪；「门窗与细部」上的零件每边胀出 DETAIL_INFLATE。
#     东北门有 6 片不封闭的拱券内弧面，做成正反两面；其余零件都是封闭体，绕向朝外（脚本会数）。
#
# 输出：
#   web/models/gates/<门 id>.glb   门的建筑（门卫、门廊、门扇、围栏、铺装、驿站……），米，Y 朝上；
#                                 局部原点 = 门节点：GLB (X, Y, Z) = (地图 x − ox, h, 地图 y − oy)。
#                                 这是一个真旋转（不镜像），三角形绕向不变。没有法线（GLTFLoader 会用平面着色），
#                                 没有贴图，不压缩；每个门不超过约 10 种材质。
#   web/models/gates.json         每个门：文件、原点、三角形数、字节数、最高点、地面标高、范围、
#                                 实体占地（solids）、设计的门站位置（station）、停泊设备方盒（equipment）、
#                                 停泊位（berths）、乔木（trees）。坐标都是地图米（y 朝南），厘米精度。
from __future__ import annotations

import argparse
import datetime
import heapq
import json
import math
import re
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:
    import numpy as np
    import rhino3dm
except ImportError:
    sys.exit("缺少依赖。先安装：\n  python3 -m venv ~/.cache/gate-tools && ~/.cache/gate-tools/bin/pip install rhino3dm numpy\n"
             "再用 ~/.cache/gate-tools/bin/python 运行本脚本。")

ROOT = Path(__file__).resolve().parents[1]
SRC_3DM = ROOT / "机器人设计" / "期中后深化" / "双清苑门站1124.3dm"
MAP_FILE = ROOT / "sim" / "maps" / "shuangqingyuan.json"   # 门的 id、门节点位置从地图读，不写死
OUT_DIR = ROOT / "web" / "models"

# 3dm（毫米）→ 地图（米，y 朝南）
DX, DY = 20.0, 520.0
GATE_RADIUS = 60.0        # 物体离门节点超过这个距离就不算任何一个门的（米）

# ---------------------------------------------------------------- 排除项（每条一句理由）

# 整个图层（含子图层）不要。键是图层全名或其前缀（按「::」分段匹配）。
EXCLUDE_LAYERS = {
    "05 场地总模": "全小区的场地、楼体、绿地、围墙、路缘、车库坡道：三维画面自己画这些",
    "总图": "CAD 总图的参照线稿（文件里本来就隐藏）",
    "机器人": "单独摆放的机器人样车（画面里的机器人由模拟驱动）",
    "01 东南门::自行车": "门口停的自行车，是摆设不是门（4 个轮胎就有 3.3 万个三角形）",
    "02 东北门::自行车": "门口停的自行车，是摆设不是门",
    "03 西北门::停车场参照车辆": "停车场里示意尺度的小客车，是参照物不是门",
}
SKIP_HIDDEN_LAYERS = True  # Rhino 里关掉的图层（含父图层关掉的）是设计者没打开的，例如被驿站替换掉的「06::围墙」
SKIP_TYPES = {             # 只要有面的东西：线、文字、标注都不要
    "PolylineCurve": "线（铺地缝、灰缝、光幕光束、流线）",
    "LineCurve": "线（铺地缝、灰缝、光幕光束、流线）",
    "NurbsCurve": "线", "PolyCurve": "线", "ArcCurve": "线", "Point": "点",
    "Text": "平面文字（车辆出口、P 内部停车场、西南门）",
}
LETTERING = {              # 按物体名去掉的立体中文字（都在「06 东南门智能驿站::06 导视与信号」上）
    "双清苑": "驿站门头立体字",
    "配送驿站": "驿站门头立体字",
    "投餐": "投餐口立体字",
    "独立暂存": "暂存柜立体字",
    "出库": "出库口立体字",
}
KIT_LAYERS = ("三机门站", "六机门站", "四机停泊")  # 门站停泊设备：不导网格，量方盒写进 equipment
ROBOT_SUBLAYER = "_ROBOT_"  # 设备图层下名字带 _ROBOT_ 的子图层是停在泊位上的机器人：不要
# 东南门的停泊架做在驿站房子里：留在 GLB（被立面包着），同时列进 equipment（in_glb: true），站点取它们的中心
EMBEDDED_KIT_LAYERS = ("06 东南门智能驿站::双层纵列机架", "06 东南门智能驿站::分段输送与侧充电",
                       "06 东南门智能驿站::升降及转向平台")
TREE_LAYER = "乔灌木"      # 子图层名；其中下面这些物体是乔木，只把位置和高度写进清单（画面自己种树）
TREE_PARTS = {"树冠 · 冠幅估计", "落叶乔木 · 主干", "分枝"}
TREE_TRUNK = "落叶乔木 · 主干"

MIN_PART = 0.05            # 包围盒最长边短于它（米）的零件不要
TRI_BUDGET = 60000         # 每个门的三角形上限；超了按物体名成组去掉，最小的组先去（只去平均多于 BOX_TRIS 的组）
BOX_TRIS = 12              # 一个长方体的三角形数：这么简单的零件留着，删了也省不了多少
MAX_MATERIALS = 10         # 每个门最多几种材质（按颜色合并，按表面积加权）
WELD_MM = 1.0              # 焊接顶点的容差（毫米）
DETAIL_INFLATE = 0.004     # 「门窗与细部」上的零件（石材包边、檐口分格、窗框……）常和墙面共面，画面里会闪
                           # （z-fighting）；每边胀出这么多米（绕包围盒中心按轴缩放），让它们压在墙面上
DETAIL_SUBLAYER = "细部"
SOLID_MIN_H = 0.5          # solids：顶部高出地面这么多（米）的零件才算实体；底部也高出这么多的（屋顶、雨棚、
                           # 檐口）算「架空」，只和架空的合并，不和落地的合并（z 范围看得出是哪种）
MAX_SOLIDS = 80            # solids 合并到不超过这么多个
SOLID_FREE_WASTE = 0.3     # 合并后多占的面积小于它（平方米）的两块总是合并
EQUIP_HOST_PAD = 0.06      # 设备里归为 other 的零件（灯带、柜门、屏、触点、电机……）落在某个大部件的方盒
                           # （四周和上下各放宽这么多米）里面的，并进那个部件，不单列
EQUIP_TINY = 0.25          # 归为 other、长宽高都不到它（米）的零件（充电触点、充电针、状态灯……）落不进方盒也不单列

# 设备部件按物体名归类（第一个匹配的生效）；没匹配上的归 other
EQUIP_KINDS = [
    ("base", r"场地基座|连续底座|备用架底座"),
    ("canopy", r"雨棚|顶棚"),
    ("cabinet", r"柜体$|设备层|设备背板|端板|下裙板$|控制柜|充电背板"),
    ("glass", r"状态面板|开启状态后闸板"),
    ("bollard", r"防撞柱$"),
    ("platform", r"输送带|检修托底|升降平台|回转盘"),
    ("frame", r"立柱|架柱|横梁|边梁|导轨|边轨|限位梁|闸板$|卷帘盒|顶盒|左框|右框|同步轴|同步带"),
]

# ---------------------------------------------------------------- 小工具


def r2(v):
    return round(float(v), 2)


def srgb_to_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def to_map(pts_mm):
    """3dm 毫米 (N×3) → 地图米 (x, y 朝南, h)。"""
    p = np.asarray(pts_mm, dtype=np.float64)
    return np.column_stack([p[:, 0] / 1000.0 + DX, DY - p[:, 1] / 1000.0, p[:, 2] / 1000.0])


def convex_hull(pts):
    """二维凸包（Andrew 单调链），pts: N×2 → 逆时针顶点 K×2。"""
    p = np.unique(np.round(np.asarray(pts, dtype=np.float64), 4), axis=0)
    if len(p) <= 2:
        return p
    p = p[np.lexsort((p[:, 1], p[:, 0]))]

    def half(seq):
        out = []
        for q in seq:
            while len(out) >= 2:
                (ax, ay), (bx, by) = out[-2], out[-1]
                if (bx - ax) * (q[1] - ay) - (by - ay) * (q[0] - ax) <= 1e-12:
                    out.pop()
                else:
                    break
            out.append((q[0], q[1]))
        return out

    lower, upper = half(p), half(p[::-1])
    return np.array(lower[:-1] + upper[:-1])


def rect_at(h, yaw):
    """凸包 h 在方向 yaw 下的外接矩形 → (中心 x, y, 长 l（沿 yaw）, 宽 w)。"""
    c, s = math.cos(yaw), math.sin(yaw)
    u = h[:, 0] * c + h[:, 1] * s
    v = -h[:, 0] * s + h[:, 1] * c
    cu, cv = (u.max() + u.min()) / 2, (v.max() + v.min()) / 2
    return cu * c - cv * s, cu * s + cv * c, u.max() - u.min(), v.max() - v.min()


def min_rect(pts, prefer=None, slack=0.02):
    """最小面积定向外接矩形 → dict(c, size=[l, w], yaw)。yaw 从 +x 转向 +y（地图 y 朝南），l ≥ w。

    prefer：给一个参考方向（例如整套设备的方向）；它的面积不超过最小面积的 (1 + slack) 时用它，
    让同一套设备的方盒方向一致。
    """
    h = convex_hull(np.asarray(pts)[:, :2])
    if len(h) == 1:
        return dict(c=[float(h[0, 0]), float(h[0, 1])], size=[0.0, 0.0], yaw=0.0)
    cands = []
    for i in range(len(h)):
        a, b = h[i], h[(i + 1) % len(h)]
        if np.hypot(*(b - a)) > 1e-6:
            cands.append(math.atan2(b[1] - a[1], b[0] - a[0]))
    best = None
    for yaw in cands:
        cx, cy, l, w = rect_at(h, yaw)
        if best is None or l * w < best[0] - 1e-9:
            best = (l * w, yaw, cx, cy, l, w)
    if prefer is not None:
        for yaw in (prefer, prefer + math.pi / 2):
            cx, cy, l, w = rect_at(h, yaw)
            if l * w <= best[0] * (1 + slack) + 1e-4:
                best = (l * w, yaw, cx, cy, l, w)
                break
    _, yaw, cx, cy, l, w = best
    if w > l:
        l, w, yaw = w, l, yaw + math.pi / 2
    yaw = (yaw + math.pi / 2) % math.pi - math.pi / 2       # 归到 [-π/2, π/2)
    return dict(c=[cx, cy], size=[l, w], yaw=yaw)


def rect_corners(r):
    (cx, cy), (l, w), yaw = r["c"], r["size"], r["yaw"]
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[cx + c * u - s * v, cy + s * u + c * v]
                     for u, v in ((-l / 2, -w / 2), (l / 2, -w / 2), (l / 2, w / 2), (-l / 2, w / 2))])


def rect_json(r, z0, z1):
    return dict(c=[r2(r["c"][0]), r2(r["c"][1])], size=[r2(r["size"][0]), r2(r["size"][1])],
                yaw=round(r["yaw"], 3), z=[r2(z0), r2(z1)])


# ---------------------------------------------------------------- 读 3dm


class Part:
    """3dm 里的一个物体。"""
    __slots__ = ("oid", "layer", "top", "sub", "name", "typ", "gate", "dist", "bb", "role", "why",
                 "verts", "tris", "mat", "text", "nomesh", "closed")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))

    @property
    def size(self):          # 包围盒最长边（米）
        b = self.bb
        return max(b[3] - b[0], b[4] - b[1], b[5] - b[2])

    @property
    def diag(self):
        b = self.bb
        return math.dist(b[:3], b[3:])

    @property
    def ntris(self):
        return 0 if self.tris is None else len(self.tris)


def load_gates():
    m = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    return [dict(id=g["id"], name=g["name"], pos=tuple(m["nodes"][g["node"]]), station=tuple(g["station"]))
            for g in m["gates"]]


def layer_info(f):
    layers = f.Layers
    n = len(layers)
    path = [layers[i].FullPath for i in range(n)]
    by_id = {str(layers[i].Id): i for i in range(n)}
    visible = []
    for i in range(n):
        v, L, guard = True, layers[i], 0
        while L is not None and guard < 20:
            v = v and L.Visible
            pid = str(L.ParentLayerId)
            L = layers[by_id[pid]] if pid in by_id else None
            guard += 1
        visible.append(v)
    return path, visible, [layers[i].Color for i in range(n)], [layers[i].RenderMaterialIndex for i in range(n)]


def mesh_arrays(meshes):
    """rhino3dm 网格（可多个）→ 顶点 (N×3，毫米) 与三角形 (M×3)。四边形拆成两个三角形。"""
    vs, fs, base = [], [], 0
    for m in meshes:
        pts = m.Vertices.ToPoint3fArray()
        if not pts:
            continue
        vs.append(np.array([(p.X, p.Y, p.Z) for p in pts], dtype=np.float64))
        F = m.Faces
        tri = []
        for j in range(F.Count):
            a, b, c, d = F[j]
            tri.append((a + base, b + base, c + base))
            if c != d:
                tri.append((a + base, c + base, d + base))
        fs.append(np.array(tri, dtype=np.int64).reshape(-1, 3))
        base += len(pts)
    if not vs:
        return None, None
    return np.vstack(vs), np.vstack(fs)


def extrusion_box(g):
    """没有渲染网格的 Extrusion → 定向长方体（毫米），轴线沿拉伸方向，截面取轮廓的外接矩形。"""
    d = np.array([g.PathEnd.X - g.PathStart.X, g.PathEnd.Y - g.PathStart.Y, g.PathEnd.Z - g.PathStart.Z])
    w = d / (np.linalg.norm(d) or 1.0)
    pl = g.GetPathPlane(0.0)
    u = np.array([pl.XAxis.X, pl.XAxis.Y, pl.XAxis.Z])
    v = np.cross(w, u)
    pts = []
    for s in (0.0, 1.0):
        for k in range(g.ProfileCount):
            crv = g.Profile3d(k, s).ToNurbsCurve()
            pts += [(p.X, p.Y, p.Z) for p in crv.Points]
    P = np.array(pts)
    lo = np.array([P @ u, P @ v, P @ w]).min(axis=1)
    hi = np.array([P @ u, P @ v, P @ w]).max(axis=1)
    corners = np.array([[(hi if i & 1 else lo)[0], (hi if i & 2 else lo)[1], (hi if i & 4 else lo)[2]] for i in range(8)])
    verts = corners @ np.array([u, v, w])
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    tris = [t for a, b, c, e in quads for t in ((a, b, c), (a, c, e))]
    return verts, np.array(tris)


def object_color(f, a, layer_col, layer_mat):
    """物体的颜色 → (材质名, (r, g, b), alpha)。先看渲染材质，没有再用显示颜色。"""
    src = str(a.MaterialSource)
    mi = a.MaterialIndex if src.endswith("MaterialFromObject") else layer_mat[a.LayerIndex]
    if mi is not None and 0 <= mi < len(f.Materials):
        m = f.Materials[mi]
        col = m.DiffuseColor
        name = re.sub(r"\s*\[导入的\]$", "", m.Name).replace("驿站 · ", "")
        return name or "material", (col[0], col[1], col[2]), round(1.0 - float(m.Transparency), 2)
    col = a.ObjectColor if str(a.ColorSource).endswith("ColorFromObject") else layer_col[a.LayerIndex]
    return "color", (col[0], col[1], col[2]), 1.0


def read_parts(path, gates, need_mesh=True):
    f = rhino3dm.File3dm.Read(str(path))
    if f is None:
        sys.exit(f"读不出 {path}")
    if str(f.Settings.ModelUnitSystem) != "UnitSystem.Millimeters":
        sys.exit(f"单位不是毫米：{f.Settings.ModelUnitSystem}")
    lpath, lvis, lcol, lmat = layer_info(f)
    dim = f.DimStyles[0] if len(f.DimStyles) else None
    parts = []
    for o in f.Objects:
        g, a = o.Geometry, o.Attributes
        typ = type(g).__name__
        layer = lpath[a.LayerIndex]
        top, _, sub = layer.partition("::")
        try:
            bb = g.GetBoundingBox()
        except TypeError:               # 文字要给标注样式
            bb = g.GetBoundingBox(dim)
        lo = to_map([(bb.Min.X, bb.Max.Y, bb.Min.Z)])[0]
        hi = to_map([(bb.Max.X, bb.Min.Y, bb.Max.Z)])[0]
        p = Part(oid=str(a.Id), layer=layer, top=top, sub=sub, name=a.Name or "", typ=typ,
                 bb=[*lo, *hi], text=getattr(g, "PlainText", None) if typ == "Text" else None)
        cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
        d = {gt["id"]: math.hypot(cx - gt["pos"][0], cy - gt["pos"][1]) for gt in gates}
        near = min(d, key=d.get)
        p.dist = d[near]
        p.gate = near if d[near] <= GATE_RADIUS else None
        # 分类：第一个命中的规则生效
        if typ in SKIP_TYPES:
            p.role, p.why = "skip", SKIP_TYPES[typ]
        elif any(layer == k or layer.startswith(k + "::") for k in EXCLUDE_LAYERS):
            k = next(k for k in EXCLUDE_LAYERS if layer == k or layer.startswith(k + "::"))
            p.role, p.why = "skip", f"图层 {k}：{EXCLUDE_LAYERS[k]}"
        elif SKIP_HIDDEN_LAYERS and not lvis[a.LayerIndex]:
            p.role, p.why = "skip", f"图层 {layer} 在 Rhino 里是关着的"
        elif p.name in LETTERING:
            p.role, p.why = "skip", f"立体字「{p.name}」：{LETTERING[p.name]}"
        elif p.gate is None:
            p.role, p.why = "skip", f"离最近的门（{near}）{p.dist:.0f} m，不属于任何一个门"
        elif top in KIT_LAYERS:
            p.role = "robot" if ROBOT_SUBLAYER in sub else "kit"
        elif sub == TREE_LAYER and p.name in TREE_PARTS:
            p.role = "tree"
        else:
            p.role = "arch"
        if typ not in ("Brep", "Extrusion", "Mesh"):
            p.tris = np.zeros((0, 3), dtype=np.int64)
            parts.append(p)
            continue
        p.mat = object_color(f, a, lcol, lmat)
        p.closed = bool(g.IsClosed if typ == "Mesh" else g.IsSolid)
        # 机器人只要外壳和前保险杠（定泊位和车头朝向），其余不读网格，省时间
        want = need_mesh and p.role != "skip" and (p.role != "robot" or p.name in ("机器人主体外壳", "前部防撞胶条"))
        meshes = []
        if typ == "Brep":
            for i in range(len(g.Faces)):
                m = g.Faces[i].GetMesh(rhino3dm.MeshType.Render)
                if m is not None:
                    meshes.append(m)
        elif typ == "Extrusion":
            m = g.GetMesh(rhino3dm.MeshType.Render)
            if m is not None:
                meshes.append(m)
        else:
            meshes.append(g)
        if not want:
            p.tris = np.zeros((sum(m.Faces.TriangleCount + 2 * m.Faces.QuadCount for m in meshes), 3), dtype=np.int64)
            parts.append(p)
            continue
        if meshes:
            V, T = mesh_arrays(meshes)
        else:
            V, T = (extrusion_box(g) if typ == "Extrusion" else (None, None))
            p.nomesh = True
        if V is None:
            p.tris = np.zeros((0, 3), dtype=np.int64)
        else:
            p.verts, p.tris = to_map(V), T
        parts.append(p)
    return parts


# ---------------------------------------------------------------- 清单（--list）


def list_parts(parts, only=None):
    gates = sorted({p.gate for p in parts if p.gate}) + [None]
    for gid in gates:
        if only and gid != only:
            continue
        sel = [p for p in parts if p.gate == gid]
        print(f"\n======== {gid or '不属于任何门（> %.0f m）' % GATE_RADIUS}：{len(sel)} 个物体，"
              f"{sum(p.ntris for p in sel)} 个三角形")
        rows = defaultdict(lambda: [0, 0, Counter(), [1e9, 1e9, 1e9, -1e9, -1e9, -1e9], Counter()])
        for p in sel:
            key = (p.role, p.layer)
            r = rows[key]
            r[0] += 1
            r[1] += p.ntris
            r[2][p.typ] += 1
            r[3] = [min(r[3][i], p.bb[i]) for i in range(3)] + [max(r[3][i], p.bb[i]) for i in range(3, 6)]
            r[4][p.name] += 1
        for (role, layer), (n, t, typs, b, names) in sorted(rows.items()):
            print(f"  [{role:5s}] {layer}  ×{n}  {t} 三角形  {dict(typs)}  "
                  f"x {b[0]:.1f}–{b[3]:.1f}  y {b[1]:.1f}–{b[4]:.1f}  z {b[2]:.2f}–{b[5]:.2f}")
            for nm, c in names.most_common():
                tri = sum(p.ntris for p in sel if p.layer == layer and p.name == nm and p.role == role)
                print(f"        {nm or '(无名)'} ×{c}  {tri} 三角形")
    texts = [p for p in parts if p.typ == "Text"]
    if texts:
        print("\n平面文字（全部去掉）：" + "、".join(f"{p.text}（{p.gate}）" for p in texts))


# ---------------------------------------------------------------- 建筑网格 → GLB


def cluster_materials(groups, limit):
    """groups: {(名, rgb, alpha): 表面积} → {原键: 合并后的键}。透明和不透明分开合并，按颜色（Lab）就近合并，
    面积小的颜色先并（面积大的颜色基本保持原样）。"""
    def lab(rgb):
        c = np.array([srgb_to_linear(v) for v in rgb])
        M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
        xyz = M @ c / np.array([0.9505, 1.0, 1.089])
        fx = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
        return np.array([116 * fx[1] - 16, 500 * (fx[0] - fx[1]), 200 * (fx[1] - fx[2])])

    clusters = []      # [members(list of keys), weight, rgb(float), alpha, name]
    for k, w in groups.items():
        clusters.append([[k], w, np.array(k[1], dtype=float), k[2], k[0]])
    while len(clusters) > limit:
        best = None
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                a, b = clusters[i], clusters[j]
                if (a[3] < 0.99) != (b[3] < 0.99):
                    continue
                d = np.linalg.norm(lab(a[2]) - lab(b[2])) + 100 * abs(a[3] - b[3])
                cost = d * min(a[1], b[1]) ** 0.5
                if best is None or cost < best[0]:
                    best = (cost, i, j)
        if best is None:
            break
        _, i, j = best
        a, b = clusters[i], clusters[j]
        w = a[1] + b[1]
        rgb = (a[2] * a[1] + b[2] * b[1]) / w
        alpha = (a[3] * a[1] + b[3] * b[1]) / w
        name = a[4] if a[1] >= b[1] else b[4]
        clusters[i] = [a[0] + b[0], w, rgb, alpha, name]
        clusters.pop(j)
    out = {}
    for mem, w, rgb, alpha, name in clusters:
        key = (name, tuple(int(round(v)) for v in rgb), round(float(alpha), 2))
        for k in mem:
            out[k] = key
    return out


def weld(verts, tris):
    """按 WELD_MM 焊接顶点，去掉退化三角形和完全重复（同绕向）的三角形。"""
    q = np.round(verts * (1000.0 / WELD_MM)).astype(np.int64)
    uq, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    nv = np.zeros((len(uq), 3))
    np.add.at(nv, inv, verts)
    nv /= np.bincount(inv, minlength=len(uq))[:, None]
    t = inv[tris]
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    t = t[ok]
    r = np.argmin(t, axis=1)                     # 转到最小下标打头（保持绕向），正反两面不算重复
    key = np.stack([t[np.arange(len(t)), (r + k) % 3] for k in range(3)], axis=1)
    _, first = np.unique(key, axis=0, return_index=True)
    t = t[np.sort(first)]
    return nv, t


def write_glb(path, prims, materials, name):
    """最小的 GLB 写法：一个节点、一个网格，每种材质一个 primitive；只有 POSITION 和索引。

    prims: [(positions N×3 float, indices M×3 int, material 序号)]；materials: [(名, (r,g,b) 0–255, alpha)]
    """
    blob = bytearray()
    views, accessors, primitives = [], [], []

    def add_view(data, target):
        while len(blob) % 4:
            blob.append(0)
        views.append(dict(buffer=0, byteOffset=len(blob), byteLength=len(data), target=target))
        blob.extend(data)
        return len(views) - 1

    for pos, idx, mi in prims:
        pos = np.asarray(pos, dtype=np.float32)
        v = add_view(pos.tobytes(), 34962)
        accessors.append(dict(bufferView=v, componentType=5126, count=len(pos), type="VEC3",
                              min=[float(x) for x in pos.min(axis=0)], max=[float(x) for x in pos.max(axis=0)]))
        a_pos = len(accessors) - 1
        small = len(pos) < 65536
        flat = np.asarray(idx, dtype=np.uint16 if small else np.uint32).reshape(-1)
        v = add_view(flat.tobytes(), 34963)
        accessors.append(dict(bufferView=v, componentType=5123 if small else 5125, count=len(flat), type="SCALAR"))
        primitives.append(dict(attributes=dict(POSITION=a_pos), indices=len(accessors) - 1, material=mi, mode=4))
    mats = []
    for nm, rgb, alpha in materials:
        m = dict(name=nm, pbrMetallicRoughness=dict(
            baseColorFactor=[round(srgb_to_linear(c), 4) for c in rgb] + [round(alpha, 2)],
            metallicFactor=0.0, roughnessFactor=0.85))
        if alpha < 0.99:
            m["alphaMode"] = "BLEND"
            m["doubleSided"] = True      # 玻璃大多是单片面，两面都要看得见
        mats.append(m)
    gltf = dict(asset=dict(version="2.0", generator="tools/gate_models.py"), scene=0,
                scenes=[dict(nodes=[0])], nodes=[dict(name=name, mesh=0)],
                meshes=[dict(name=name, primitives=primitives)], materials=mats,
                accessors=accessors, bufferViews=views, buffers=[dict(byteLength=len(blob))])
    js = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    while len(blob) % 4:
        blob.append(0)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, total))
        fh.write(struct.pack("<I4s", len(js), b"JSON"))
        fh.write(js)
        fh.write(struct.pack("<I4s", len(blob), b"BIN\x00"))
        fh.write(bytes(blob))
    return total


def glb_local(verts, ox, oy):
    """地图坐标 (x, y 朝南, h) → GLB 局部 (X, Y 朝上, Z)。"""
    return np.column_stack([verts[:, 0] - ox, verts[:, 2], verts[:, 1] - oy])


def signed_volume(v, t):
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def surface_area(v, t):
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    return float(np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2.0)


def footprint(v, t):
    """零件的占地面积（米²）：各三角形水平投影面积之和的一半（一块板上下两面各算一次）。"""
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    cz = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    return float(np.abs(cz).sum() / 4.0)


def ground_level(arch):
    """门区铺装的典型顶面标高（米）：铺地、铺装类零件（不含门卫地坪、岗亭基座）的顶面标高，按占地面积加权取中位数。"""
    vals = []
    for p in arch:
        if re.search(r"铺地|铺装|地面|前场|专道", p.name + "|" + p.sub) and not re.search(r"基座|地坪", p.name):
            area = footprint(p.verts, p.tris)
            if area > 1.0 and p.bb[5] - p.bb[2] < 0.3:
                vals.append((p.bb[5], area))
    if not vals:
        return 0.0
    vals.sort()
    half, acc = sum(a for _, a in vals) / 2, 0.0
    for z, a in vals:
        acc += a
        if acc >= half:
            return z
    return vals[-1][0]


def merge_rects(items, limit, free_waste, near=1.0):
    """把定向矩形贪心合并（每次合并多占面积最少的一对），直到不超过 limit 个、且再合并都要多占 free_waste 以上。
    tier 不同的（落地 / 架空）不合并。

    items: [dict(h=凸包点, z0, z1, tier, src)] → [dict(r=矩形, z0, z1, tier, n=合并了几个, src=Counter)]
    """
    cl = []
    for it in items:
        r = min_rect(it["h"])
        cl.append(dict(h=convex_hull(it["h"]), r=r, z0=it["z0"], z1=it["z1"], tier=it["tier"], n=1,
                       src=Counter([it["src"]]), area=r["size"][0] * r["size"][1], alive=True))

    def diag(c):
        return math.hypot(*c["r"]["size"])

    def cost(i, j):
        a, b = cl[i], cl[j]
        h = np.vstack([a["h"], b["h"]])
        r = min_rect(h)
        return r["size"][0] * r["size"][1] - a["area"] - b["area"], r, h

    heap = []

    def push_pairs(i, cand):
        for j in cand:
            if j == i or not cl[j]["alive"] or cl[j]["tier"] != cl[i]["tier"]:
                continue
            w, _, _ = cost(i, j)
            heapq.heappush(heap, (w, min(i, j), max(i, j)))

    def near_of(i, reach):
        ci = np.array(cl[i]["r"]["c"])
        out = []
        for j, c in enumerate(cl):
            if j != i and c["alive"] and np.hypot(*(np.array(c["r"]["c"]) - ci)) <= (diag(cl[i]) + diag(c)) / 2 + reach:
                out.append(j)
        return out

    C = np.array([c["r"]["c"] for c in cl]) if cl else np.zeros((0, 2))
    D = np.array([diag(c) for c in cl])
    for i in range(len(cl)):
        d = np.hypot(C[:, 0] - C[i, 0], C[:, 1] - C[i, 1])
        push_pairs(i, [j for j in np.nonzero(d <= (D[i] + D) / 2 + near)[0] if j > i])
    alive = len(cl)
    reach = near
    while alive > 1:
        if not heap:
            if alive <= limit or reach > 1e4:
                break
            reach *= 3                     # 附近都并完了还是太多：放宽“附近”的范围
            for i, c in enumerate(cl):
                if c["alive"]:
                    push_pairs(i, [j for j in near_of(i, reach) if j > i])
            continue
        w, i, j = heapq.heappop(heap)
        if not (cl[i]["alive"] and cl[j]["alive"]):
            continue
        if alive <= limit and w > free_waste:
            break
        _, r, h = cost(i, j)
        a, b = cl[i], cl[j]
        a["alive"] = b["alive"] = False
        cl.append(dict(h=convex_hull(h), r=r, z0=min(a["z0"], b["z0"]), z1=max(a["z1"], b["z1"]), tier=a["tier"],
                       n=a["n"] + b["n"], src=a["src"] + b["src"], area=r["size"][0] * r["size"][1], alive=True))
        alive -= 1
        k = len(cl) - 1
        push_pairs(k, near_of(k, reach))
    return [c for c in cl if c["alive"]]


def equip_kind(name):
    for kind, pat in EQUIP_KINDS:
        if re.search(pat, name):
            return kind
    return "other"


def kit_points(ps):
    pts = []
    for p in ps:
        if p.verts is not None and len(p.verts):
            pts.append(p.verts[:, :2])
        else:                       # 没读网格的（机器人零件）用包围盒四角
            b = p.bb
            pts.append(np.array([[b[0], b[1]], [b[3], b[1]], [b[3], b[4]], [b[0], b[4]]]))
    return np.vstack(pts)


def build_equipment(ps, yaw, in_glb=()):
    """一套设备的非机器人部件 → 方盒列表。归为 other 的零件（灯带、柜门、屏、触点……）落在某个大部件的
    方盒里、或者本身很小（EQUIP_TINY），就不单列；其余照样列成 other。"""
    comps = []
    for p in ps:
        if p.verts is None or not len(p.verts):
            continue
        r = min_rect(p.verts, prefer=yaw)
        z0, z1 = float(p.verts[:, 2].min()), float(p.verts[:, 2].max())
        comps.append(dict(r=r, z0=z0, z1=z1, name=p.name, kind=equip_kind(p.name), sub=p.sub or p.layer,
                          in_glb=id(p) in in_glb))
    big = [c for c in comps if c["kind"] != "other"]
    absorbed, loose = Counter(), []
    pad = EQUIP_HOST_PAD
    for c in comps:
        if c["kind"] != "other":
            continue
        corners = rect_corners(c["r"])
        host = None
        for b in big:
            box = rect_corners(dict(c=b["r"]["c"], size=[b["r"]["size"][0] + 2 * pad, b["r"]["size"][1] + 2 * pad],
                                    yaw=b["r"]["yaw"]))
            if all(pt_in_poly(q, box) for q in corners) and c["z0"] >= b["z0"] - pad and c["z1"] <= b["z1"] + pad:
                host = b
                break
        if host is None and max(*c["r"]["size"], c["z1"] - c["z0"]) >= EQUIP_TINY:
            loose.append(c)
        else:
            absorbed[c["name"]] += 1
    out = []
    for c in big + loose:
        e = dict(kind=c["kind"], **rect_json(c["r"], c["z0"], c["z1"]), src=f"{c['sub']} · {c['name']}")
        if c["in_glb"]:
            e["in_glb"] = True
        out.append(e)
    out.sort(key=lambda e: (e["kind"], e["c"][1], e["c"][0]))
    return out, absorbed


def pt_in_poly(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def build_berths(robots, src):
    """停在设备里的机器人 → 泊位：中心、车头朝向（从车身中心指向前保险杠，yaw 从 +x 转向 +y）、
    车身外壳的长宽、车底（轮子最低点）标高 z（东南门的双层架上二层约 1.6 m）。"""
    shells = [p for p in robots if p.name == "机器人主体外壳" and p.verts is not None]
    bumpers = [(np.array(min_rect(b.verts)["c"] + [float(b.verts[:, 2].mean())]))
               for b in robots if b.name == "前部防撞胶条" and b.verts is not None]
    out = []
    for s in shells:
        r = min_rect(s.verts)
        c = np.array(r["c"])
        sz0, sz1 = float(s.verts[:, 2].min()), float(s.verts[:, 2].max())
        yaw = r["yaw"]
        if bumpers:
            c3 = np.array([*c, (sz0 + sz1) / 2])
            bc = min(bumpers, key=lambda q: np.linalg.norm(q - c3))
            if np.linalg.norm(bc - c3) < 1.0:
                d = bc[:2] - c
                cand = [yaw, yaw + math.pi / 2, yaw + math.pi, yaw - math.pi / 2]
                yaw = max(cand, key=lambda a: math.cos(a) * d[0] + math.sin(a) * d[1])
        size = list(r["size"])
        if abs(math.sin(yaw - r["yaw"])) > 0.7:      # 车头在长边上：长宽对调，size 仍是 [沿 yaw, 垂直]
            size.reverse()
        yaw = (yaw + math.pi) % (2 * math.pi) - math.pi
        # 这台车的轮子：平面上离车身中心 0.6 m 以内、紧挨车身底下（双层架上下两台平面位置相同，要按高度分开）
        same = [p.bb[2] for p in robots if "轮" in p.name and sz0 - 0.5 < p.bb[2] < sz0 + 0.1
                and math.hypot((p.bb[0] + p.bb[3]) / 2 - c[0], (p.bb[1] + p.bb[4]) / 2 - c[1]) < 0.6]
        out.append(dict(c=[r2(c[0]), r2(c[1])], yaw=round(yaw, 3), size=[r2(size[0]), r2(size[1])],
                        z=r2(min(same + [sz0])), src=src))
    out.sort(key=lambda b: (b["c"][1], b["c"][0]))
    return out


def build_trees(trees):
    """乔木零件 → [[x, y, 树高]]：每根主干一棵树，树高取主干 4 m 以内树冠、分枝的最高点。"""
    out = []
    for t in (p for p in trees if p.name == TREE_TRUNK):
        cx, cy = (t.bb[0] + t.bb[3]) / 2, (t.bb[1] + t.bb[4]) / 2
        top = max(p.bb[5] for p in trees if math.hypot((p.bb[0] + p.bb[3]) / 2 - cx, (p.bb[1] + p.bb[4]) / 2 - cy) < 4.0)
        out.append([r2(cx), r2(cy), r2(top)])
    return sorted(out, key=lambda v: (v[1], v[0]))


def build_gate(gate, parts, out_dir, write=True):
    gid = gate["id"]
    ox, oy = gate["pos"]
    mine = [p for p in parts if p.gate == gid]
    arch = [p for p in mine if p.role == "arch" and p.ntris]
    rep = dict(id=gid, name=gate["name"], dropped=[], skipped=Counter(), nomesh=[])
    for p in mine:
        if p.role == "skip":
            rep["skipped"][p.why] += 1
    keep = []
    for p in arch:
        if p.nomesh:
            rep["nomesh"].append(f"{p.layer} · {p.name}")
        if p.size < MIN_PART:
            rep["dropped"].append(("短于 5 cm", p))
        else:
            keep.append(p)
    rep["open"] = Counter(p.name for p in keep if not p.closed)
    rep["inflated"] = 0
    for p in keep:
        if DETAIL_SUBLAYER in p.sub:
            lo, hi = p.verts.min(axis=0), p.verts.max(axis=0)
            c, ext = (lo + hi) / 2, np.maximum(hi - lo, 1e-6)
            p.verts = c + (p.verts - c) * (1 + 2 * DETAIL_INFLATE / ext)
            rep["inflated"] += 1
    for p in keep:                 # 不封闭的面（东北门拱券内弧的 6 片石材收边）正反两面都要，材质才能保持单面
        if not p.closed:
            p.tris = np.vstack([p.tris, p.tris[:, ::-1]])
    total = sum(p.ntris for p in keep)
    if total > TRI_BUDGET:
        # 同名的零件（一扇门上的一组花饰、一排充电针……）一起去，免得只剩半组；组的大小取成员对角线的中位数
        groups = defaultdict(list)
        for p in keep:
            groups[p.name].append(p)
        order = sorted((g for g in groups.values() if sum(p.ntris for p in g) > BOX_TRIS * len(g)),
                       key=lambda g: (float(np.median([p.diag for p in g])), -sum(p.ntris for p in g)))
        for g in order:
            if total <= TRI_BUDGET:
                break
            for p in g:
                keep.remove(p)
                total -= p.ntris
                rep["dropped"].append(("超出三角形预算", p))
    ground = ground_level(keep)
    # 绕向检查：在 GLB 坐标里，封闭零件的有向体积应为正（三角形逆时针朝外）
    vol = Counter()
    for p in keep:
        if not p.closed:
            continue
        v = signed_volume(glb_local(p.verts, ox, oy), p.tris)
        vol["正" if v > 1e-9 else "负" if v < -1e-9 else "≈0（开放面）"] += 1
    rep["volume_sign"] = dict(vol)
    # 材质
    groups = Counter()
    for p in keep:
        groups[p.mat] += surface_area(p.verts, p.tris)
    remap = cluster_materials(groups, MAX_MATERIALS)
    weight = Counter()
    for k, w in groups.items():
        weight[remap[k]] += w
    mats = [k for k, _ in weight.most_common()]
    rep["materials"] = [(k[0], "#%02x%02x%02x" % k[1], k[2], sum(p.ntris for p in keep if remap[p.mat] == k),
                         sorted({kk[0] for kk in groups if remap[kk] == k})) for k in mats]
    prims, ntri, top = [], 0, 0.0
    for mi, key in enumerate(mats):
        V, T, base = [], [], 0
        for p in keep:
            if remap[p.mat] != key:
                continue
            V.append(glb_local(p.verts, ox, oy))
            T.append(p.tris + base)
            base += len(p.verts)
        v, t = weld(np.vstack(V), np.vstack(T))
        prims.append((v, t, mi))
        ntri += len(t)
        top = max(top, float(v[:, 1].max()))
    glb = out_dir / "gates" / f"{gid}.glb"
    nbytes = write_glb(glb, prims, mats, f"gate_{gid}") if write else 0
    allv = np.vstack([p.verts for p in keep])
    bbox = [r2(allv[:, 0].min()), r2(allv[:, 1].min()), r2(allv[:, 0].max()), r2(allv[:, 1].max())]
    rep.update(tris=ntri, bytes=nbytes, verts=sum(len(v) for v, _, _ in prims), ground=ground,
               zmin=float(allv[:, 2].min()), top=top)
    # 实体占地
    items = [dict(h=p.verts[:, :2], z0=float(p.verts[:, 2].min()), z1=float(p.verts[:, 2].max()), src=p.name,
                  tier=int(p.verts[:, 2].min() - ground > SOLID_MIN_H))
             for p in keep if p.verts[:, 2].max() - ground > SOLID_MIN_H]
    solids = merge_rects(items, MAX_SOLIDS, SOLID_FREE_WASTE)
    rep["solids_from"] = len(items)
    # 停泊设备、泊位、门站位置
    kit_parts = defaultdict(list)
    for p in mine:
        if p.role in ("kit", "robot"):
            kit_parts[p.top].append(p)
    embedded = [p for p in arch if p.layer in EMBEDDED_KIT_LAYERS]
    equipment, berths, kits = [], [], {}
    for kit in KIT_LAYERS:
        ps = kit_parts.get(kit)
        if not ps:
            continue
        hull_pts = kit_points(ps + (embedded if kit != "四机停泊" else []))
        kr = min_rect(hull_pts)
        kits[kit] = kr
        eq, absorbed = build_equipment([p for p in ps if p.role == "kit"], kr["yaw"])
        equipment += eq
        rep.setdefault("absorbed", Counter()).update(absorbed)
        berths += build_berths([p for p in ps if p.role == "robot"], kit)
    if embedded:
        yaw = kits["三机门站"]["yaw"] if "三机门站" in kits else None
        eq, absorbed = build_equipment(embedded, yaw, in_glb={id(p) for p in keep})
        equipment += eq
        rep.setdefault("absorbed", Counter()).update(absorbed)
    main = kits.get("三机门站") or kits.get("六机门站")
    station = [r2(main["c"][0]), r2(main["c"][1])]
    rep["kits"] = {k: dict(c=[r2(v["c"][0]), r2(v["c"][1])], size=[r2(v["size"][0]), r2(v["size"][1])],
                           yaw=round(math.degrees(v["yaw"]), 1)) for k, v in kits.items()}
    trees = build_trees([p for p in mine if p.role == "tree"])
    rep["tree_tris"] = sum(p.ntris for p in mine if p.role == "tree")
    entry = dict(file=f"gates/{gid}.glb", origin=[r2(ox), r2(oy)], tris=ntri, bytes=nbytes, top=r2(top),
                 ground=r2(ground), bbox=bbox,
                 solids=[rect_json(c["r"], c["z0"], c["z1"]) for c in sorted(solids, key=lambda c: -c["area"])],
                 station=station)
    if "四机停泊" in kits:
        entry["reserve"] = [r2(kits["四机停泊"]["c"][0]), r2(kits["四机停泊"]["c"][1])]
    entry.update(equipment=equipment, berths=berths, trees=trees)
    rep["station_old"] = list(gate["station"])
    rep["station"] = station
    return entry, rep


# ---------------------------------------------------------------- 报告与入口


def print_report(rep, entry):
    print(f"\n======== {rep['id']} {rep['name']}")
    print(f"  GLB：{rep['tris']} 个三角形，{rep['verts']} 个顶点，{rep['bytes'] / 1024:.0f} KB；"
          f"最高 {rep['top']:.2f} m，最低 {rep['zmin']:.2f} m；铺装顶面 {rep['ground']:.3f} m")
    print(f"  材质 {len(rep['materials'])} 种：")
    for nm, hexc, a, w, members in rep["materials"]:
        print(f"    {nm:10s} {hexc} α={a:.2f}  {w} 三角形  ← {'、'.join(members)}")
    print(f"  绕向（封闭零件在 GLB 坐标里的有向体积）：{rep['volume_sign']}；不封闭、做成双面的：{dict(rep['open'])}；"
          f"细部零件每边胀出 {DETAIL_INFLATE * 1000:.0f} mm：{rep['inflated']} 个")
    if rep["nomesh"]:
        print(f"  没有渲染网格、用定向长方体代替：{len(rep['nomesh'])} 个 {Counter(rep['nomesh'])}")
    by = defaultdict(Counter)
    for why, p in rep["dropped"]:
        by[why][f"{p.name or '(无名)'}"] += p.ntris
    for why, c in by.items():
        n = sum(1 for w, _ in rep["dropped"] if w == why)
        print(f"  去掉（{why}）：{n} 个，{sum(c.values())} 个三角形：" +
              "、".join(f"{k} {v}" for k, v in c.most_common()))
    for why, n in sorted(rep["skipped"].items(), key=lambda kv: -kv[1]):
        print(f"  排除 ×{n}：{why}")
    print(f"  乔木：{len(entry['trees'])} 棵写进清单（原网格 {rep['tree_tris']} 个三角形不导出）")
    up = sum(1 for s_ in entry["solids"] if s_["z"][0] - entry["ground"] > SOLID_MIN_H)
    print(f"  solids：{rep['solids_from']} 个高于地面 {SOLID_MIN_H} m 的零件 → 合并成 {len(entry['solids'])} 个矩形"
          f"（落地 {len(entry['solids']) - up}，架空 {up}）")
    kinds = Counter(e["kind"] for e in entry["equipment"])
    ab = rep.get("absorbed", Counter())
    print(f"  设备方盒 {len(entry['equipment'])} 个 {dict(kinds)}；并进大部件的小零件 {sum(ab.values())} 个："
          + "、".join(f"{k} {v}" for k, v in ab.most_common()))
    for k, v in rep["kits"].items():
        print(f"    {k}：中心 {v['c']}，{v['size'][0]} × {v['size'][1]} m，方向 {v['yaw']}°")
    print(f"  泊位 {len(entry['berths'])} 个；门站 {rep['station_old']} → {rep['station']}"
          + (f"；备用停泊 {entry['reserve']}" if "reserve" in entry else ""))


def dump_manifest(m):
    """清单 JSON：每个方盒 / 矩形 / 树一行，便于看 diff。"""
    one = lambda v: json.dumps(v, ensure_ascii=False, separators=(", ", ": "))
    lines = ["{"]
    top = [k for k in m if k != "gates"]
    for k in top:
        lines.append(f" {one(k)}: {one(m[k])},")
    lines.append(' "gates": {')
    gids = list(m["gates"])
    for gi, gid in enumerate(gids):
        g = m["gates"][gid]
        lines.append(f"  {one(gid)}: {{")
        keys = list(g)
        for ki, k in enumerate(keys):
            v, end = g[k], "," if ki < len(keys) - 1 else ""
            if isinstance(v, list) and v and isinstance(v[0], (dict, list)):
                lines.append(f"   {one(k)}: [")
                lines += [f"    {one(x)}" + ("," if xi < len(v) - 1 else "") for xi, x in enumerate(v)]
                lines.append(f"   ]{end}")
            else:
                lines.append(f"   {one(k)}: {one(v)}{end}")
        lines.append("  }" + ("," if gi < len(gids) - 1 else ""))
    lines += [" }", "}", ""]
    out = "\n".join(lines)
    json.loads(out)
    return out


def main():
    ap = argparse.ArgumentParser(description="把 双清苑门站1124.3dm 转成三维画面用的门站 GLB 和 gates.json")
    ap.add_argument("--3dm", dest="src", default=str(SRC_3DM), help="Rhino 文件")
    ap.add_argument("--out", default=str(OUT_DIR), help="输出目录（里面写 gates/*.glb 和 gates.json）")
    ap.add_argument("--list", action="store_true", help="只列出各门的图层、物体名、类型、三角形数、范围")
    ap.add_argument("--gate", help="和 --list 一起用：只列这个门（NE / NW / SW / SE；写 none 列不属于任何门的）")
    args = ap.parse_args()
    src = Path(args.src).expanduser()
    if not src.exists():
        sys.exit(f"找不到 {src}")
    gates = load_gates()
    parts = read_parts(src, gates, need_mesh=not args.list)
    if args.list:
        only = None if not args.gate else (None if args.gate.lower() == "none" else args.gate.upper())
        if args.gate and args.gate.lower() == "none":
            parts = [p for p in parts if p.gate is None]
        list_parts(parts, only)
        return
    out = Path(args.out).expanduser()
    (out / "gates").mkdir(parents=True, exist_ok=True)
    manifest = dict(source=src.name, generated=datetime.date.today().isoformat(),
                    transform="x = x_3dm/1000 + 20, y = 520 - y_3dm/1000, h = z_3dm/1000",
                    glb_local="GLB (X, Y, Z) = (x - origin[0], h, y - origin[1])，米，Y 朝上",
                    notes={
                        "坐标": "x、y 都是地图米（y 朝南），h / z 是 Rhino 里的标高（米）；yaw 从 +x 转向 +y（弧度），"
                                "方盒的 size = [沿 yaw 的长, 垂直方向的宽]",
                        "ground": "门区铺装顶面的典型标高；GLB 里铺装就在这个高度，三维画面按自己的地面层抬高或压低整个模型",
                        "bbox": "GLB 里建筑的平面范围（不含 equipment、trees）",
                        "solids": "GLB 里顶部高出 ground 0.5 m 以上的零件合并成的定向矩形；z[0] 也高出 0.5 m 的是架空的"
                                  "（屋顶、雨棚），其余落地",
                        "station": "设计的门站位置：三机 / 六机门站设备的中心（东南门是驿站里双层停泊架的中心）",
                        "reserve": "东北门另有一套四机停泊（备用车）的中心",
                        "equipment": "停泊设备拆成的方盒（网格不导出，由画面画方盒）；in_glb 表示这一块已经在 GLB 里了",
                        "berths": "设备里停着的机器人：中心、车头朝向 yaw、车身长宽、车底标高 z",
                        "trees": "乔木 [x, y, 树高]：GLB 不带树，画面在这些位置种自己的树",
                    },
                    gates={})
    for gate in gates:
        entry, rep = build_gate(gate, parts, out)
        manifest["gates"][gate["id"]] = entry
        print_report(rep, entry)
    texts = [p for p in parts if p.typ == "Text"]
    print("\n平面文字（全部去掉）：" + "、".join(f"{p.text}（{p.gate}）" for p in texts))
    lett = Counter(p.name for p in parts if p.name in LETTERING)
    print("立体字（全部去掉）：" + "、".join(f"{k} ×{v}" for k, v in lett.items()))
    far = Counter(p.layer for p in parts if p.gate is None and p.role == "skip" and "不属于" in (p.why or ""))
    print("不属于任何门：" + "、".join(f"{k} ×{v}" for k, v in far.items()))
    (out / "gates.json").write_text(dump_manifest(manifest), encoding="utf-8")
    print(f"\n写出 {out / 'gates.json'}")


if __name__ == "__main__":
    main()
