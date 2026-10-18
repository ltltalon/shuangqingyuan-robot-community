"""世界：地图、路网图、楼栋、大门、区域、最短路径。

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
    dict(id="C", node="GC", name="C门·西", pos=(0, 550)),
]
for g in GATES:
    _node(g["node"], *g["pos"])

# ---- 路口 / 道路端点 ----
for nid, xy in [
    ("n200_150", (200, 150)), ("n200_350", (200, 350)), ("n200_550", (200, 550)),
    ("n500_150", (500, 150)), ("n500_350", (500, 350)), ("n500_550", (500, 550)),
    ("n500_700", (500, 700)),
    ("n800_150", (800, 150)), ("n800_350", (800, 350)), ("n800_550", (800, 550)),
    ("n800_700", (800, 700)),
]:
    _node(nid, *xy)

# ---- 楼栋门下交付点（在道路上） ----
DOOR_POS = {
    1: (200, 220), 2: (200, 300), 3: (110, 150), 4: (350, 150),
    5: (800, 220), 6: (800, 300), 7: (650, 150), 8: (800, 310),
    9: (200, 420), 10: (200, 480), 11: (500, 620), 12: (800, 620),
}
for b, (x, y) in DOOR_POS.items():
    _node(f"b{b}", x, y)

# ---- 道路边（网格路网） ----
def _chain(*nids: str) -> None:
    for a, b in zip(nids, nids[1:]):
        _edge(a, b)

_chain("n200_150", "b1", "b2", "n200_350", "b9", "b10", "n200_550")            # 纵 200
_chain("GA", "n500_150", "n500_350", "n500_550", "b11", "n500_700")            # 纵 500
_chain("n800_150", "b5", "b6", "b8", "n800_350", "n800_550", "b12", "n800_700")  # 纵 800
_chain("b3", "n200_150", "b4", "n500_150", "b7", "n800_150")                   # 横 150
_chain("n200_350", "n500_350", "n800_350", "GB")                               # 横 350
_chain("GC", "n200_550", "n500_550", "n800_550")                               # 横 550

# ---- 楼栋 ----
BUILDINGS = [
    dict(id=1,  name="1号楼",  rect=(130, 190, 60, 45), door="b1",  zone=1),
    dict(id=2,  name="2号楼",  rect=(130, 270, 60, 45), door="b2",  zone=1),
    dict(id=3,  name="3号楼",  rect=(60, 170, 60, 45),  door="b3",  zone=1),
    dict(id=4,  name="4号楼",  rect=(310, 170, 60, 45), door="b4",  zone=1),
    dict(id=5,  name="5号楼",  rect=(860, 190, 60, 45), door="b5",  zone=2),
    dict(id=6,  name="6号楼",  rect=(860, 270, 60, 45), door="b6",  zone=2),
    dict(id=7,  name="7号楼",  rect=(600, 170, 60, 45), door="b7",  zone=2),
    dict(id=8,  name="8号楼",  rect=(900, 310, 60, 45), door="b8",  zone=2),
    dict(id=9,  name="9号楼",  rect=(130, 390, 60, 45), door="b9",  zone=3),
    dict(id=10, name="10号楼", rect=(130, 460, 60, 45), door="b10", zone=3),
    dict(id=11, name="11号楼", rect=(430, 590, 60, 45), door="b11", zone=3),
    dict(id=12, name="12号楼", rect=(740, 590, 60, 45), door="b12", zone=3),
]

# ---- 每栋楼 → 大门偏好分布（用于生成订单的门字段） ----
GATE_PREFS = {
    1:  {"A": 0.60, "B": 0.30, "C": 0.10},
    2:  {"A": 0.50, "B": 0.35, "C": 0.15},
    3:  {"A": 0.55, "B": 0.25, "C": 0.20},
    4:  {"A": 0.60, "B": 0.30, "C": 0.10},
    5:  {"A": 0.20, "B": 0.70, "C": 0.10},
    6:  {"A": 0.15, "B": 0.75, "C": 0.10},
    7:  {"A": 0.25, "B": 0.60, "C": 0.15},
    8:  {"A": 0.10, "B": 0.85, "C": 0.05},
    9:  {"A": 0.30, "B": 0.20, "C": 0.50},
    10: {"A": 0.25, "B": 0.20, "C": 0.55},
    11: {"A": 0.15, "B": 0.30, "C": 0.55},
    12: {"A": 0.20, "B": 0.45, "C": 0.35},
}

# ---- 区域（服务分区） ----
# 注意：待命点必须严格落在本区内部（y=350 / x=500 是区域边界，边界归属右侧/下侧）
ZONES = [
    dict(id=1, name="北区·西", rect=(0, 0, 500, 350), staging="n200_150", color=(255, 168, 112)),
    dict(id=2, name="北区·东", rect=(500, 0, 500, 350), staging="n800_150", color=(122, 172, 255)),
    dict(id=3, name="南区", rect=(0, 350, 1000, 350), staging="n500_550", color=(140, 214, 128)),
]
ZONE_BY_ID = {z["id"]: z for z in ZONES}
BUILDING_BY_ID = {b["id"]: b for b in BUILDINGS}
GATE_BY_ID = {g["id"]: g for g in GATES}
STAGING_BY_ZONE = {z["id"]: z["staging"] for z in ZONES}


def zone_of(x: float, y: float) -> int:
    """按坐标判定所在区域。

    y=350 是北/南分界主干道：该走廊按 x 归北区东/西（y<350 判北），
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
                    color=list(z["color"])) for z in ZONES],
    )
