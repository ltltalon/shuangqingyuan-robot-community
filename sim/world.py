"""世界：地图、路网图、楼栋、大门、区域、最短路径。

楼栋按 4 列 × 3 行 均匀网格分布，3 个区域各含 4 栋。
节点用字符串 id；边为 (a, b, length)。启动时 Floyd-Warshall 预计算
全源最短距离 dist 与下一跳 nxt，供派单与再平衡使用。

真实版升级方向：`load_geojson(path)` 读真实楼栋/大门/路网坐标，
`RouteProvider.get_route(a, b)` 替换内置 Dijkstra（见 docs/PLAN.md §8）。
"""
from __future__ import annotations

import math

NODES: dict[str, tuple[float, float]] = {}
EDGES: list[tuple[str, str, float]] = []


def _node(nid: str, x: float, y: float) -> str:
    NODES[nid] = (x, y)
    return nid


def _edge(a: str, b: str) -> None:
    (x1, y1), (x2, y2) = NODES[a], NODES[b]
    EDGES.append((a, b, math.hypot(x2 - x1, y2 - y1)))


# ---- 大门（入口） ----
GATES = [
    dict(id="A", node="GA", name="A门·北", pos=(500, 0)),
    dict(id="B", node="GB", name="B门·东", pos=(1000, 350)),
    dict(id="C", node="GC", name="C门·西", pos=(0, 525)),
]
for g in GATES:
    _node(g["node"], *g["pos"])

# ---- 路口 / 道路端点 ----
for nid, xy in [
    ("n250_175", (250, 175)), ("n500_175", (500, 175)), ("n750_175", (750, 175)),
    ("n250_350", (250, 350)), ("n500_350", (500, 350)), ("n750_350", (750, 350)),
    ("n250_525", (250, 525)), ("n500_525", (500, 525)), ("n750_525", (750, 525)),
    ("w175", (0, 175)), ("e175", (1000, 175)), ("w350", (0, 350)), ("e525", (1000, 525)),
]:
    _node(nid, *xy)

# ---- 楼栋门下交付点（在道路上，4 列 × 3 行均匀分布） ----
DOOR_POS = {
    1: (85, 175),  2: (335, 175),  3: (585, 175),  4: (835, 175),
    5: (85, 350),  6: (335, 350),  7: (585, 350),  8: (835, 350),
    9: (85, 525),  10: (335, 525), 11: (585, 525), 12: (835, 525),
}
for b, (x, y) in DOOR_POS.items():
    _node(f"b{b}", x, y)

# ---- 道路边（网格路网：3 纵 3 横） ----
def _chain(*nids: str) -> None:
    for a, b in zip(nids, nids[1:]):
        _edge(a, b)

_chain("n250_175", "n250_350", "n250_525")                                     # 纵 250
_chain("GA", "n500_175", "n500_350", "n500_525")                               # 纵 500
_chain("n750_175", "n750_350", "n750_525")                                     # 纵 750
_chain("w175", "b1", "n250_175", "b2", "n500_175", "b3", "n750_175", "b4", "e175")   # 横 175
_chain("w350", "b5", "n250_350", "b6", "n500_350", "b7", "n750_350", "b8", "GB")     # 横 350
_chain("GC", "b9", "n250_525", "b10", "n500_525", "b11", "n750_525", "b12", "e525")  # 横 525

# ---- 楼栋（4 列 × 3 行，均匀分布） ----
BUILDINGS = [
    dict(id=1,  name="1号楼",  rect=(50, 105, 70, 50),  door="b1",  zone=1),
    dict(id=2,  name="2号楼",  rect=(300, 105, 70, 50), door="b2",  zone=1),
    dict(id=3,  name="3号楼",  rect=(550, 105, 70, 50), door="b3",  zone=2),
    dict(id=4,  name="4号楼",  rect=(800, 105, 70, 50), door="b4",  zone=2),
    dict(id=5,  name="5号楼",  rect=(50, 280, 70, 50),  door="b5",  zone=1),
    dict(id=6,  name="6号楼",  rect=(300, 280, 70, 50), door="b6",  zone=1),
    dict(id=7,  name="7号楼",  rect=(550, 280, 70, 50), door="b7",  zone=2),
    dict(id=8,  name="8号楼",  rect=(800, 280, 70, 50), door="b8",  zone=2),
    dict(id=9,  name="9号楼",  rect=(50, 455, 70, 50),  door="b9",  zone=3),
    dict(id=10, name="10号楼", rect=(300, 455, 70, 50), door="b10", zone=3),
    dict(id=11, name="11号楼", rect=(550, 455, 70, 50), door="b11", zone=3),
    dict(id=12, name="12号楼", rect=(800, 455, 70, 50), door="b12", zone=3),
]

# ---- 每栋楼 → 大门偏好分布（用于生成订单的门字段） ----
GATE_PREFS = {
    1:  {"A": 0.55, "B": 0.15, "C": 0.30},
    2:  {"A": 0.50, "B": 0.15, "C": 0.35},
    3:  {"A": 0.50, "B": 0.35, "C": 0.15},
    4:  {"A": 0.40, "B": 0.50, "C": 0.10},
    5:  {"A": 0.35, "B": 0.15, "C": 0.50},
    6:  {"A": 0.40, "B": 0.15, "C": 0.45},
    7:  {"A": 0.35, "B": 0.50, "C": 0.15},
    8:  {"A": 0.30, "B": 0.60, "C": 0.10},
    9:  {"A": 0.10, "B": 0.35, "C": 0.55},
    10: {"A": 0.15, "B": 0.35, "C": 0.50},
    11: {"A": 0.10, "B": 0.50, "C": 0.40},
    12: {"A": 0.10, "B": 0.60, "C": 0.30},
}

# ---- 区域（服务分区：北区西 / 北区东 / 南区） ----
# 待命点必须严格落在本区内部（y=350 走廊按 x 归北区，见 zone_of）
ZONES = [
    dict(id=1, name="北区·西", rect=(0, 0, 500, 350), staging="n250_350", label_pos=(250, 12), color=(255, 168, 112)),
    dict(id=2, name="北区·东", rect=(500, 0, 500, 350), staging="n750_350", label_pos=(750, 12), color=(122, 172, 255)),
    dict(id=3, name="南区", rect=(0, 350, 1000, 350), staging="n500_525", label_pos=(500, 362), color=(140, 214, 128)),
]
ZONE_BY_ID = {z["id"]: z for z in ZONES}
BUILDING_BY_ID = {b["id"]: b for b in BUILDINGS}
GATE_BY_ID = {g["id"]: g for g in GATES}
STAGING_BY_ZONE = {z["id"]: z["staging"] for z in ZONES}


def zone_of(x: float, y: float) -> int:
    """按坐标判定所在区域。

    y=350 是北/南分界主干道：该走廊按 x 归北区东/西（y<=350 判北），
    避免主干道上的在途机器人被误计入南区。
    """
    if y <= 350:
        return 1 if x < 500 else 2
    return 3


def gate_node(gate_id: str) -> str:
    return GATE_BY_ID[gate_id]["node"]


# ---- 全源最短路径（Floyd-Warshall） ----
_ids = sorted(NODES)
_IDX = {nid: i for i, nid in enumerate(_ids)}
_dist = [[math.inf] * len(_ids) for _ in range(len(_ids))]
_nxt = [[None] * len(_ids) for _ in range(len(_ids))]
for i in range(len(_ids)):
    _dist[i][i] = 0.0
for a, b, w in EDGES:
    i, j = _IDX[a], _IDX[b]
    _dist[i][j] = _dist[j][i] = w
    _nxt[i][j], _nxt[j][i] = j, i
for k in range(len(_ids)):
    for i in range(len(_ids)):
        dik = _dist[i][k]
        if dik == math.inf:
            continue
        for j in range(len(_ids)):
            nd = dik + _dist[k][j]
            if nd < _dist[i][j]:
                _dist[i][j] = nd
                _nxt[i][j] = _nxt[i][k]


def dist(a: str, b: str) -> float:
    return _dist[_IDX[a]][_IDX[b]]


def path(a: str, b: str) -> list[str]:
    """返回从 a 到 b 的节点序列（含两端）。"""
    i, j = _IDX[a], _IDX[b]
    if _nxt[i][j] is None:
        return [a]
    out = [a]
    while i != j:
        i = _nxt[i][j]
        out.append(_ids[i])
    return out


def world_static() -> dict:
    """供前端一次性渲染的静态数据。"""
    return dict(
        map_size=(1000, 700),
        edges=[(a, b) for a, b, _ in EDGES],
        nodes={nid: list(xy) for nid, xy in NODES.items()},
        gates=[dict(id=g["id"], name=g["name"], node=g["node"], pos=list(g["pos"])) for g in GATES],
        buildings=[dict(id=b["id"], name=b["name"], rect=list(b["rect"]), door=b["door"], zone=b["zone"])
                   for b in BUILDINGS],
        zones=[dict(id=z["id"], name=z["name"], rect=list(z["rect"]), staging=z["staging"],
                    label_pos=list(z["label_pos"]), color=list(z["color"])) for z in ZONES],
    )
