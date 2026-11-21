"""世界：地图、路网图、楼栋、大门、区域、最短路径。

楼栋按 4 列 × 3 行 均匀网格分布，3 个区域各含 4 栋。
节点用字符串 id；边为 (a, b, length)。启动时 Floyd-Warshall 预计算
全源最短距离 dist 与下一跳 nxt，供派单与再平衡使用。

文件前半是抽象网格地图（/abstract 旧版对照实验用）；后半的 `SiteMap` / `load_site()` 是真实小区
（双清苑）地图，数据来自 CAD 总图，见文件后半的说明。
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


# =====================================================================
# 真实小区地图（双清苑，门站制沙盘用）
# =====================================================================
# 地图数据是 sim/maps/shuangqingyuan.json，由 tools/build_site_map.py 从 CAD 总图生成
# （sim/maps/src/ 里是抽取结果、人工判断 overrides.json 和核对表）。不要手改地图文件。
# 坐标单位就是米（units = "m"，meters_per_px = 1.0），y 轴朝下；比例是量出来的，不是估算。
# 上面的抽象网格地图保持不变，只给 /abstract 旧版对照实验使用。

import json
from pathlib import Path

from . import config as C

SITE_FILE = Path(__file__).resolve().parent / "maps" / "shuangqingyuan.json"
EDGE_CLASSES = ("road", "path", "crowd")   # 主路 / 宅前路 / 门区（人多处）


class SiteMap:
    """真实小区地图：坐标单位米；按「行驶时间」预计算全源最短路。

    scale_factor 是后台用的整体缩放倍率（StationParams.scale）：1.0 = CAD 的真实尺寸。
    它只是留给后台做对照试验的旋钮，不代表比例有不确定性。

    每栋楼（self.buildings 的一项）：
      orders      接不接外卖订单（14、24 号楼为 False，订单权重 0）
      households  户数（不接单的楼为 None）
      poly        轮廓（米）
      segments    按层数分的段 [{poly, floors}]：只给三维画面把楼拉高用，模拟不读。各单元层数相同的楼整栋一段；
                  poly 不重复收尾点。由 tools/build_site_map.py 生成并检查（核对表第九节）。
      units       各单元入口：pos 单元门、foot 单元门在最近道路中心线上的垂足、floors 层数、
                  per_floor 每层户数、households 户数、off 从上路点沿路到 foot 的里程（带正负号）、
                  setback 单元门到 foot 的距离。算法见 tools/build_site_map.py 的文件头。
    每个门（self.gates 的一项）：share 到站份额（= 片区户数占比）、share_planned 队友的规划权重（只作对照）。
    """

    def __init__(self, data: dict, speeds: dict[str, float], scale_factor: float = 1.0):
        if data.get("units") != "m":
            raise ValueError("地图文件不是米制的 CAD 地图；请用 tools/build_site_map.py 重新生成")
        self.name = data["name"]
        self.scale = scale_factor
        k = self.k = data["meters_per_px"] * scale_factor      # 地图坐标 → 米（默认就是 1.0）
        self.source = data.get("source", "")
        self.scale_note = data.get("scale_note", "")
        self.raw = data
        pt = lambda p: (p[0] * k, p[1] * k)
        self.nodes = {nid: pt(xy) for nid, xy in data["nodes"].items()}
        self.ids = sorted(self.nodes)
        self.idx = {nid: i for i, nid in enumerate(self.ids)}
        self.speeds = dict(speeds)
        self.edges = []
        for a, b, cls in data["edges"]:
            (x1, y1), (x2, y2) = self.nodes[a], self.nodes[b]
            self.edges.append((a, b, math.hypot(x2 - x1, y2 - y1), cls))
        self.edge_info = {}
        for a, b, length, cls in self.edges:
            self.edge_info[(a, b)] = self.edge_info[(b, a)] = (length, speeds[cls])
        self.gates = [dict(g, pos=self.nodes[g["node"]], station=pt(g["station"])) for g in data["gates"]]
        self.gate_by_id = {g["id"]: g for g in self.gates}
        self.buildings = []
        for b in data["buildings"]:
            units = [dict(pos=pt(u["pos"]), foot=pt(u["foot"]), floors=u["floors"], per_floor=u["per_floor"],
                          households=u["households"], off=u["off"] * k, setback=u["setback"] * k)
                     for u in b["units"]]
            self.buildings.append(dict(
                id=b["id"], name=b["name"], gate=b["gate"], node=b["node"], orders=b["orders"],
                households=b["households"], floors=b["floors"], floors_inferred=b["floors_inferred"],
                poly=[pt(p) for p in b["poly"]], axis=[pt(p) for p in b["axis"]], units=units,
                segments=[dict(poly=[pt(p) for p in sg["poly"]], floors=sg["floors"]) for sg in b["segments"]]))
        self.building_by_id = {b["id"]: b for b in self.buildings}
        xs = [p[0] * k for p in data["boundary"]]
        ys = [p[1] * k for p in data["boundary"]]
        self.extent = (max(xs) - min(xs), max(ys) - min(ys))   # 用地边界外包：东西、南北（米）
        self._solve()

    def _solve(self):
        n = len(self.ids)
        t = [[math.inf] * n for _ in range(n)]
        d = [[math.inf] * n for _ in range(n)]
        nxt = [[None] * n for _ in range(n)]
        for i in range(n):
            t[i][i] = d[i][i] = 0.0
        for a, b, length, cls in self.edges:
            i, j = self.idx[a], self.idx[b]
            t[i][j] = t[j][i] = length / self.speeds[cls]
            d[i][j] = d[j][i] = length
            nxt[i][j], nxt[j][i] = j, i
        for m in range(n):
            tm, dm = t[m], d[m]
            for i in range(n):
                tim = t[i][m]
                if tim == math.inf:
                    continue
                ti, di, ni, dim = t[i], d[i], nxt[i], d[i][m]
                for j in range(n):
                    v = tim + tm[j]
                    if v < ti[j]:
                        ti[j] = v
                        di[j] = dim + dm[j]
                        ni[j] = ni[m]
        self._t, self._d, self._nxt = t, d, nxt
        bad = [nid for nid in self.ids if t[self.idx[self.gates[0]["node"]]][self.idx[nid]] == math.inf]
        if bad:
            raise ValueError(f"地图不连通，孤立节点：{bad}")

    def travel_time(self, a: str, b: str) -> float:
        return self._t[self.idx[a]][self.idx[b]]

    def dist(self, a: str, b: str) -> float:
        """沿最快路径的里程（米）。"""
        return self._d[self.idx[a]][self.idx[b]]

    def path(self, a: str, b: str) -> list[str]:
        i, j = self.idx[a], self.idx[b]
        out = [a]
        while i != j:
            i = self._nxt[i][j]
            out.append(self.ids[i])
        return out

    def static(self) -> dict:
        """供前端一次性渲染（单位米）。"""
        k = self.k
        raw = self.raw
        sc = lambda pts: [[round(x * k, 1), round(y * k, 1)] for x, y in pts]
        r1 = lambda xy: [round(xy[0], 1), round(xy[1], 1)]
        decor = []
        for dcr in raw.get("decor", []):
            item = dict(kind=dcr["kind"], name=dcr.get("name", ""))
            for key in ("rect", "ellipse", "pos"):
                if key in dcr:
                    item[key] = [round(v * k, 1) for v in dcr[key]]
            if "poly" in dcr:
                item["poly"] = sc(dcr["poly"])
            decor.append(item)
        bd = raw["backdrop"]
        lines = lambda key: [sc(pl) for pl in bd[key]]
        backdrop = dict(walls=lines("walls"), greens=lines("greens"), kerbs=lines("kerbs"),
                        redline=lines("redline"), control=lines("control"),
                        streets=[sc(pl) for pl in bd["streets"]["lines"]])
        return dict(
            site=True, name=self.name, units="m", scale=self.scale, source=self.source,
            map_size=[round(raw["map_size"][0] * k, 1), round(raw["map_size"][1] * k, 1)],
            extent=[round(self.extent[0], 1), round(self.extent[1], 1)],
            households_total=sum(b["households"] for b in self.buildings if b["orders"]),
            node_ids=self.ids,
            nodes={nid: [round(x, 1), round(y, 1)] for nid, (x, y) in self.nodes.items()},
            edges=[[a, b, cls] for a, b, _, cls in self.edges],
            boundary=sc(raw["boundary"]),
            outer_roads=[dict(name=r["name"], line=sc(r["line"]), width=round(r["width"] * k, 1),
                              label=sc([r["label"]])[0]) for r in raw["outer_roads"]],
            decor=decor,
            backdrop=backdrop,
            gates=[dict(id=g["id"], no=g["no"], name=g["name"], node=g["node"], share=g["share"],
                        share_planned=g["share_planned"], households=g["households"],
                        pos=r1(g["pos"]), station=r1(g["station"]), buildings=g["buildings"])
                   for g in self.gates],
            buildings=[dict(id=b["id"], name=b["name"], gate=b["gate"], node=b["node"], orders=b["orders"],
                            households=b["households"], floors=b["floors"],
                            poly=[r1(p) for p in b["poly"]], axis=[r1(p) for p in b["axis"]],
                            units=[dict(pos=r1(u["pos"]), floors=u["floors"], households=u["households"])
                                   for u in b["units"]],
                            # 分段保留厘米精度：生成时按厘米检查过不自相交，取到 0.1 m 可能把小台阶压成重复点
                            segments=[dict(floors=sg["floors"], poly=[[round(x, 2), round(y, 2)] for x, y in sg["poly"]])
                                      for sg in b["segments"]])
                       for b in self.buildings],
        )


def load_site(path: str | Path | None = None, speeds: dict[str, float] | None = None,
              scale_factor: float = 1.0) -> SiteMap:
    """加载真实小区地图（默认双清苑）。speeds 为各类道路的行驶速度（m/s），不给就用 config.SITE_SPEEDS。"""
    data = json.loads(Path(path or SITE_FILE).read_text(encoding="utf-8"))
    return SiteMap(data, C.SITE_SPEEDS if speeds is None else speeds, scale_factor)
