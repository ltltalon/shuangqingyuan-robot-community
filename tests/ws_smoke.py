"""WS / API 冒烟测试。

1) 真实小区门站制沙盘：`/`、`/ws`（world 首包 + 状态流 + 控制 + 参数切换）、`/lastmile/results`、
   CAD 地图的字段与约束（轮廓、单元、户数份额、不接单的楼、连通）、订单落点与配对、
   车队测算（`sim.sizing` 与逐一扫描对照、`POST /site/size`）、使用手册 `/guide`、每门车数上限、
   三维画面要用的东西（楼栋按层数分的段 `segments`、`/static/scene3d.js` 导出的工厂、`/static/models.json`、`/static/models/…`、
   `/vendor/three/…`、页面里的 import map 和「平面 | 三维」切换）
2) 旧版抽象沙盘：`/abstract`、`/ws/abstract`、分析、导出、实验端点

运行（无需启动服务）：.venv/bin/python -X utf8 tests/ws_smoke.py
TestClient 不启动后台推进线程，所以这里只验证协议与控制，不验证时钟推进。
"""
import io
import json
import pathlib
import sys
import time
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from sim.server import app


def ring_area(r):
    """多边形面积（带符号；地图 y 朝下，轮廓和各段的面积都是正的）。收尾重复一个点不影响结果。"""
    return sum(r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1] for i in range(len(r))) / 2


def check_segments(buildings):
    """楼栋分段（三维画面按层数拉高用）：各段拼起来是整栋轮廓，层数和各单元对得上。返回不等高的楼各段的层数。"""
    for b in buildings:
        segs, foot = b["segments"], ring_area(b["poly"])
        assert segs and foot > 100, b["id"]
        for sg in segs:
            pts = [tuple(p) for p in sg["poly"]]
            assert len(pts) >= 3 and len(set(pts)) == len(pts) and ring_area(pts) > 1, (b["id"], sg["floors"])
        assert abs(sum(ring_area(sg["poly"]) for sg in segs) - foot) < 0.005 * foot, b["id"]
        assert max(sg["floors"] for sg in segs) == b["floors"], b["id"]
        if b["units"]:
            assert {sg["floors"] for sg in segs} == {u["floors"] for u in b["units"]}, b["id"]
    return {b["id"]: [sg["floors"] for sg in b["segments"]] for b in buildings if len(b["segments"]) > 1}


STEPPED = {2: [32, 10], 4: [17, 18, 32], 5: [13, 14, 32], 6: [18, 32], 11: [27, 26], 19: [32, 26]}   # 自西向东


def wait_state(ws, pred, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = ws.receive_json()["data"]
        if pred(s):
            return s
    raise AssertionError("等待状态超时")


# ---------------- 真实小区 · 门站制 ----------------
with TestClient(app) as client:
    r = client.get("/")
    assert r.status_code == 200 and "双清苑" in r.text
    # 页面是「设条件 → 算台数 → 解释 → 演示」一页四步：入口按钮和它调用的接口都在
    assert "计算所需机器人" in r.text and "/site/size" in r.text and 'id="stage"' in r.text
    r = client.get("/guide")                              # 使用手册：网页壳 + 手册原文
    assert r.status_code == 200 and "/guide.md" in r.text
    r = client.get("/guide.md")
    assert r.status_code == 200 and "双清苑" in r.text and r.headers["content-type"].startswith("text/markdown")
    with client.websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["kind"] == "world"
        w = first["data"]
        assert w["site"] is True and len(w["gates"]) == 4 and len(w["buildings"]) == 23
        assert {b["id"] for b in w["buildings"]} == set(range(2, 25))
        assert sorted(sum((g["buildings"] for g in w["gates"]), [])) == list(range(2, 25))
        assert abs(sum(g["share"] for g in w["gates"]) - 1.0) < 1e-9
        assert set(w["levels"]) == {"low", "mid", "high"}
        # CAD 地图：单位米、真实轮廓、单元入口、底图图层；页面不再拿到「估算比例」之类的字段
        assert w["units"] == "m" and w["scale"] == 1.0 and "m_per_px" not in w and "scale_note" not in w
        assert all(430 <= v <= 470 for v in w["extent"]), w["extent"]
        assert all(len(b["poly"]) >= 5 and b["poly"][0] == b["poly"][-1] and len(b["axis"]) == 2 for b in w["buildings"])
        assert {b["id"] for b in w["buildings"] if not b["orders"]} == {14, 24}
        assert all(b["units"] and all(u["floors"] >= 1 and u["households"] >= 1 and len(u["pos"]) == 2 for u in b["units"])
                   and sum(u["households"] for u in b["units"]) == b["households"]
                   for b in w["buildings"] if b["orders"])
        hh = {g["id"]: sum(b["households"] for b in w["buildings"] if b["gate"] == g["id"] and b["orders"]) for g in w["gates"]}
        assert sum(hh.values()) == w["households_total"] == 3394
        for g in w["gates"]:
            assert abs(g["share"] - hh[g["id"]] / w["households_total"]) < 1e-12 and g["households"] == hh[g["id"]]
        assert {g["id"]: g["share_planned"] for g in w["gates"]} == dict(NE=0.35, NW=0.13, SW=0.22, SE=0.30)   # 只作对照
        assert {"walls", "greens", "kerbs", "streets"} <= set(w["backdrop"]) and len(w["backdrop"]["kerbs"]) > 100
        assert len(w["boundary"]) >= 4 and len(w["outer_roads"]) == 4 and all(len(r["label"]) == 2 for r in w["outer_roads"])
        # 三维画面用：每栋楼按层数分的段（14、24 号楼也有），以及用地红线、建筑控制线
        assert check_segments(w["buildings"]) == STEPPED
        assert sum(len(b["segments"]) for b in w["buildings"]) == 31 and len(w["map_size"]) == 2
        assert {"redline", "control"} <= set(w["backdrop"]) and w["backdrop"]["redline"] and w["backdrop"]["control"]
        assert all(len(g["pos"]) == 2 and len(g["station"]) == 2 for g in w["gates"])
        assert any(d["kind"] == "block" and len(d["poly"]) >= 4 for d in w["decor"])
        print("world: 门", [f"{g['name']} {g['share']:.1%}" for g in w["gates"]], "| 楼栋", len(w["buildings"]),
              "| 单元", sum(len(b["units"]) for b in w["buildings"]), "| 节点", len(w["nodes"]),
              "| 用地", w["extent"], "m")

        s = wait_state(ws, lambda s: True)
        assert len(s["robots"]) == 25 and len(s["gates"]) == 4
        assert s["state_counts"]["SPARE"] == 4, s["state_counts"]
        assert s["params"]["level"] == "custom" and s["params"]["demand"] == 100, s["params"]
        for r in s["robots"]:
            assert len(r) == 7 and r[3] in ("SPARE", "IDLE", "LOADING", "OUT", "INDOOR", "BACK")
            assert all(0 <= i < len(w["node_ids"]) for i in r[6])
        print("默认 100 单/h（自定义）：机器人", len(s["robots"]), "| 状态", s["state_counts"])

        ws.send_json({"type": "set_speed", "value": 60})
        s = wait_state(ws, lambda s: s["speed"] == 60)
        ws.send_json({"type": "pause"})
        s = wait_state(ws, lambda s: s["paused"] is True)
        print("set_speed / pause 生效: speed =", s["speed"], "| paused =", s["paused"])

        ws.send_json({"type": "set_params", "params": {"level": "high"}})
        s = wait_state(ws, lambda s: s["params"]["level"] == "high")
        assert len(s["robots"]) == 35 and s["params"]["demand"] == 290 and s["paused"] is False
        ws.send_json({"type": "set_params", "params": {
            "level": "custom", "demand": 150, "fleet_ne": 9, "fleet_nw": 3, "fleet_sw": 5,
            "fleet_se": 6, "cap": 3, "spare_active": True, "road_speed": 1.0, "path_speed": 0.6}})
        s = wait_state(ws, lambda s: s["params"]["level"] == "custom")
        assert len(s["robots"]) == 23 and s["state_counts"]["SPARE"] == 0 and s["params"]["cap"] == 3
        assert s["params"]["road_speed"] == 1.0 and s["params"]["path_speed"] == 0.6   # 两个速度各管各的
        print("set_params 生效: 高位 35 台 → 自定义", len(s["robots"]), "台，备用上线，3 单/趟")

        # 测算出的车队要能原样演示：每门最多 60 台出车 + 1 台备用（以前页面只收 1–40 台）
        ws.send_json({"type": "set_params", "params": {"demand": 800, "fleet_ne": 61, "fleet_nw": 46, "fleet_sw": 999, "fleet_se": 0}})
        s = wait_state(ws, lambda s: s["params"]["demand"] == 800)
        assert [g["fleet"] for g in s["gates"]] == [61, 46, 61, 1] and len(s["robots"]) == 169, [g["fleet"] for g in s["gates"]]
        print("set_params: 每门车数夹到 1–61，测算上限内的车队都放得进演示")

        ws.send_json({"type": "set_params", "params": {"level": "mid"}})
        s = wait_state(ws, lambda s: s["params"]["level"] == "mid" and len(s["robots"]) == 25)
        assert s["params"]["road_speed"] == s["params"]["path_speed"] == 1.2          # 不传就回到默认
        ws.send_json({"type": "reset"})
        s = wait_state(ws, lambda s: s["created"] == 0 and s["hour"] == "17:30:00")
        assert {"kpi", "gates", "buildings", "assumed"} <= set(s)
        print("reset 生效 | 快照字段完整")

    r = client.get("/lastmile/results")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert {"meta", "scenarios"} <= set(r.json())
    print("lastmile/results:", r.status_code)

    # 三维画面的静态文件：/static/ 下只有 scene3d.js 和 models/；three.js 在 /vendor/three/（离线，不走 CDN）
    web = pathlib.Path(__file__).resolve().parent.parent / "web"
    r = client.get("/static/scene3d.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"], r.headers
    assert r.headers["cache-control"] == "no-cache" and "export" in r.text       # 改了文件，刷新页面就要生效
    assert "export function createScene3D(" in r.text                          # 页面调用的工厂函数
    assert 'from "three"' in r.text and "three/addons/controls/OrbitControls.js" in r.text   # 经 import map 解析，不走 CDN
    assert "http://" not in r.text and "https://" not in r.text
    models = client.get("/static/models.json")                                  # 三维画面先问哪些模型在，缺文件时不发请求
    assert models.status_code == 200 and models.headers["cache-control"] == "no-cache"
    assert models.json() == {n: (web / "models" / n).is_file() for n in ("robot.glb", "station.glb", "gates.json")}, models.json()
    for name in ("robot.glb", "station.glb", "gates.json"):                      # 可选模型：没有就是 404，页面用内置形状
        r = client.get(f"/static/models/{name}")
        assert r.status_code == (200 if (web / "models" / name).exists() else 404), (name, r.status_code)
    # 四个门的设计模型：清单里每个门的 GLB 都在、MIME 对（不是 HTML、不是 text/plain），原点和地图的门节点一致
    n_gate_glb = 0
    if models.json()["gates.json"]:
        man = client.get("/static/models/gates.json").json()
        from sim import world as _world
        nodes = {g["id"]: g["pos"] for g in _world.load_site().static()["gates"]}
        for gid, gm in man["gates"].items():
            r = client.get(f"/static/models/{gm['file']}")
            assert r.status_code == 200 and r.headers["content-type"] == "model/gltf-binary", (gid, r.status_code, r.headers["content-type"])
            assert r.content[:4] == b"glTF" and len(r.content) == gm["bytes"] and r.headers["cache-control"] == "no-cache", gid
            assert max(abs(gm["origin"][k] - nodes[gid][k]) for k in (0, 1)) < 0.05, (gid, gm["origin"], nodes[gid])   # 局部原点 = 门节点
            assert len(gm["station"]) == 2 and isinstance(gm["solids"], list) and isinstance(gm["equipment"], list), gid
            n_gate_glb += 1
        assert client.get("/static/models/gates/XX.glb").status_code == 404
    # 页面：声明了 import map，第四步有「平面 | 三维」切换；three.js 只在切到三维时用 import() 加载，打开页面时不加载
    page = client.get("/").text
    assert '<script type="importmap">' in page and page.index('<script type="importmap">') < page.index("<script>")
    imap = page.split('<script type="importmap">', 1)[1].split("</script>", 1)[0]
    assert json.loads(imap) == {"imports": {"three": "/vendor/three/three.module.min.js", "three/addons/": "/vendor/three/addons/"}}
    assert 'id="segMode"' in page and 'data-v="2d"' in page and 'data-v="3d"' in page and ">三维</button>" in page
    assert 'import("/static/scene3d.js")' in page and 'type="module"' not in page and "/vendor/three/" not in page.replace(imap, "")
    assert 'id="stage3d"' in page and 'id="segCam"' in page and 'id="chkGhost"' in page
    # 跟车看一趟：视角那一行里的按钮、一行说明、调慢速度的按钮；三维画面提供 follow / onFollow
    assert 'id="followBar"' in page and 'id="btnFollow"' in page and 'id="followMsg"' in page and 'id="btnFollowSlow"' in page
    assert page.index('id="viewbar"') < page.index('id="btnFollow"') < page.index('id="stage"')      # 在地图上方的文档流里，不浮在地图上
    js3d = client.get("/static/scene3d.js").text
    assert "setHover, follow, dispose" in js3d and "opts.onFollow(" in js3d
    for missing in ("/static/models/no-such-model.glb", "/static/models/%2e%2e/index.html", "/static/index.html",
                    "/static/models/gates/%2e%2e/%2e%2e/index.html", "/static/models/gates/",
                    "/static/vendor/echarts.min.js", "/static/"):
        assert client.get(missing).status_code == 404, missing
    three = ["three.module.min.js", "three.core.min.js"] + ["addons/" + f for f in (
        "controls/OrbitControls.js", "loaders/GLTFLoader.js", "utils/BufferGeometryUtils.js", "utils/SkeletonUtils.js",
        "lines/Line2.js", "lines/LineSegments2.js", "lines/LineGeometry.js", "lines/LineSegmentsGeometry.js",
        "lines/LineMaterial.js")]
    assert sorted(str(f.relative_to(web / "vendor" / "three")) for f in (web / "vendor" / "three").rglob("*.js")) == sorted(three)
    for f in three:
        r = client.get("/vendor/three/" + f)
        assert r.status_code == 200 and "javascript" in r.headers["content-type"] and len(r.content) > 1000, f
    assert 'from"./three.core.min.js"' in client.get("/vendor/three/three.module.min.js").text
    assert 'const t="185"' in client.get("/vendor/three/three.core.min.js").text            # three.js r185（0.185.1）
    assert client.get("/vendor/three/LICENSE").status_code == 200
    print("三维画面: scene3d.js 导出 createScene3D | models.json + 缺文件 404 | 门的模型", n_gate_glb, "个 GLB | 页面 import map + 平面/三维切换 | three.js r185", len(three), "个文件")

# 仿真核心：整晚跑完、订单全部送达、时间分段自洽（不依赖 Web）
from sim import config as C
from sim.station import StationSim

# 车队按 110 单/h 配够（各门到站份额按户数；队友的低位 17 台是按另一套权重分的，西北门送不完）
ENOUGH = {"demand": 110, "fleet_ne": 9, "fleet_nw": 8, "fleet_sw": 7, "fleet_se": 8, "seed": 3}
sim = StationSim(C.StationParams.from_dict(ENOUGH)).run()
rows = sim.order_rows(peak_only=False)
assert sim.finished and len(rows) == sim.created > 0 and sim.undelivered(False) == 0
for x in rows:
    parts = x["queue"] + x["cabin"] + x["drive"] + x["pre_indoor"] + x["indoor_up"]
    assert abs(parts - x["total"]) < 1e-6 and min(x["queue"], x["cabin"], x["drive"]) >= -1e-9, x
for tr in sim.trips_log:
    assert 1 <= tr["n"] <= 2
    assert abs(tr["load_wait"] + tr["drive"] + tr["indoor"] + tr["handover"] + tr["ret"] - tr["turnaround"]) < 1e-6
    assert tr["load_wait"] <= 300 + C.SITE_LOAD_S * 2 + C.SITE_TICK
for g in sim.site.gates:
    assert all(sim.site.building_by_id[o.building]["gate"] == g["id"] for o in sim.pending if o.gate == g["id"])
print("门站仿真自洽: 订单", len(rows), "| 车次", len(sim.trips_log), "| 结束", sim.snapshot()["hour"])

# ---------------- CAD 地图与订单落点 ----------------
from collections import Counter
from types import SimpleNamespace

from sim import world

site = sim.site
assert site.k == 1.0 and site.scale == 1.0 and site.raw["units"] == "m" and site.raw["meters_per_px"] == 1.0
assert all(430 <= v <= 470 for v in site.extent), site.extent            # 用地东西 / 南北（米）
assert len(site.buildings) == 23 and all(len(b["poly"]) >= 5 for b in site.buildings)
ordering = [b for b in site.buildings if b["orders"]]
assert {b["id"] for b in site.buildings} - {b["id"] for b in ordering} == {14, 24}
for b in ordering:      # 接单的楼：每个单元都有层数、户数、沿路偏移和退距，户数加起来等于整栋楼
    assert b["units"] and sum(u["households"] for u in b["units"]) == b["households"] > 0, b["id"]
    for u in b["units"]:
        assert u["floors"] >= 1 and u["households"] == u["floors"] * u["per_floor"] and u["per_floor"] in (2, 4)
        assert 3.0 <= u["setback"] <= 25.0 and abs(u["off"]) <= 60.0, (b["id"], u)
assert [u["floors"] for u in site.building_by_id[4]["units"]] == [17, 17, 18, 18, 32]
# 楼栋分段：地图文件里的原始数据和 SiteMap 里的一致；4 号楼三段（17 / 18 / 32 层），塔楼那段和 2 号楼的塔楼一样大
assert check_segments(site.raw["buildings"]) == check_segments(site.buildings) == STEPPED
tower = lambda bid: ring_area(next(sg["poly"] for sg in site.building_by_id[bid]["segments"] if sg["floors"] == 32))
assert all(abs(tower(bid) - 457.7) < 1.0 for bid in (2, 4, 5, 6)), [tower(bid) for bid in (2, 4, 5, 6)]
assert all(len(b["segments"]) == 1 and len(b["segments"][0]["poly"]) == len(b["poly"]) - 1
           for b in site.buildings if b["id"] not in STEPPED)                # 等高的楼：整栋一段
assert site.building_by_id[16]["households"] == 170 and site.building_by_id[14]["households"] is None
total_hh = sum(b["households"] for b in ordering)
assert abs(sum(g["share"] for g in site.gates) - 1.0) < 1e-9
for g in site.gates:    # 到站份额 = 片区户数占比；分区是用户定的
    zone = sum(site.building_by_id[b]["households"] for b in g["buildings"] if site.building_by_id[b]["orders"])
    assert abs(g["share"] - zone / total_hh) < 1e-12, g["id"]
    for b in site.buildings:                                             # 每个门都能到每栋楼的上路点
        assert site.travel_time(g["node"], b["node"]) < float("inf") and site.dist(g["node"], b["node"]) < 900
assert {g["id"]: g["buildings"] for g in site.gates} == dict(
    NE=[5, 6, 7, 8, 9], NW=[2, 3, 4, 10, 11, 12], SW=[13, 14, 15, 16, 22, 23], SE=[17, 18, 19, 20, 21, 24])
assert world.load_site().speeds == C.SITE_SPEEDS                         # 不给速度就用 config 的，没有另一套默认值

# 订单：只落在接单的楼；楼属于它的门；单元真实存在；楼层不超过该单元的层数
big = [StationSim(C.StationParams.from_dict({"demand": 800, "seed": sd})) for sd in (1, 2, 3)]
orders = [o for s in big for o in s.pending]
for o in orders:
    b = site.building_by_id[o.building]
    u = b["units"][o.unit]
    assert b["orders"] and b["gate"] == o.gate and o.building not in (14, 24)
    assert 1 <= o.floor <= u["floors"] and (o.off, o.setback, o.pos) == (u["off"], u["setback"], u["pos"])
n = len(orders)
by_gate, by_bld = Counter(o.gate for o in orders), Counter(o.building for o in orders)
for g in site.gates:    # 抽样频率 ≈ 户数占比（3 个种子、约 5000 单，容差 2 个百分点）
    assert abs(by_gate[g["id"]] / n - g["share"]) < 0.02, (g["id"], by_gate[g["id"]] / n, g["share"])
for b in ordering:
    assert abs(by_bld[b["id"]] / n - b["households"] / total_hh) < 0.02, b["id"]
u4 = Counter(o.unit for o in orders if o.building == 4)                  # 4 号楼 32 层的塔楼单元占 128/268
assert abs(u4[4] / sum(u4.values()) - 128 / 268) < 0.06 and max(o.floor for o in orders if o.building == 4 and o.unit == 4) > 18
assert max(o.floor for o in orders if o.building == 4 and o.unit == 0) <= 17
assert max(o.floor for o in orders if o.building in (18, 20)) <= 7
print("订单落点: ", n, "单 | 各门", {g: round(c / n, 3) for g, c in sorted(by_gate.items())}, "| 14、24 号楼 0 单")

# 配对：订单流只由 seed、需求和楼内参数决定，与车队、舱数、速度、备用车、floors 备用值无关
sig = lambda s: [(o.t, o.gate, o.building, o.unit, o.floor, o.absent, o.wait_up, o.wait_down, o.ride, o.hand_s) for o in s.pending]
base = sig(StationSim(C.StationParams.from_dict({"demand": 150, "seed": 5})))
for other in ({"fleet_ne": 20, "fleet_nw": 1}, {"cap": 3}, {"spare_active": True}, {"road_speed": 0.6, "path_speed": 2.0},
              {"slots": 1, "max_wait_s": 0}, {"floors": 3}):
    assert sig(StationSim(C.StationParams.from_dict(dict({"demand": 150, "seed": 5}, **other)))) == base, other
assert sig(StationSim(C.StationParams.from_dict({"demand": 150, "seed": 6}))) != base
print("订单流配对: 换车队 / 舱数 / 速度 / 备用车 / floors 备用值，订单完全相同")

# 主路 / 宅前路速度是两个独立参数：默认都是 1.2；各自夹在 0.3–3.0；门区、单元内不受影响
d = C.StationParams()
assert d.road_speed == d.path_speed == C.SITE_SPEEDS["road"] == C.SITE_SPEEDS["path"] == 1.2
assert C.SITE_SPEEDS["crowd"] == 0.3 and C.SITE_UNIT_SPEED == 0.5
p = C.StationParams.from_dict({"road_speed": 0.8})
assert (p.road_speed, p.path_speed) == (0.8, 1.2)
p = C.StationParams.from_dict({"path_speed": 0.1, "road_speed": 9})
assert (p.road_speed, p.path_speed) == (3.0, 0.3) and p.to_dict()["path_speed"] == 0.3
slow_path = StationSim(C.StationParams.from_dict(dict(ENOUGH, path_speed=0.6)))
assert slow_path.site.speeds == dict(road=1.2, path=0.6, crowd=0.3)
assert slow_path.pending[0].t == sim.pending[0].t and len(slow_path.pending) == len(sim.pending)   # 订单流不随速度变
o1 = next(o for o in sim.pending if abs(o.off) > 1)
o2 = SimpleNamespace(off=o1.off + 12.0, setback=o1.setback)
leg = lambda s: s._leg(None, o1, None, o2, True)                     # 沿楼从一个单元到另一个单元
assert abs(leg(sim) - 12.0 / 1.2) < 1e-9 and abs(leg(slow_path) - 12.0 / 0.6) < 1e-9
gnode, bnode = site.gate_by_id[o1.gate]["node"], site.building_by_id[o1.building]["node"]
for s_, v in ((sim, 1.2), (slow_path, 0.6)):                         # 门站 → 单元门：路网时间 + (|off| + 退距) ÷ 宅前路速度
    want = s_.site.travel_time(gnode, bnode) + (abs(o1.off) + o1.setback) / v
    assert abs(s_._leg(gnode, None, bnode, o1, False) - want) < 1e-9
    assert abs(s_._leg(bnode, o1, gnode, None, False) - want) < 1e-9
k_fast, k_slow = sim.kpi(), slow_path.run().kpi()
assert k_slow["turn_mean"] > k_fast["turn_mean"], (k_slow["turn_mean"], k_fast["turn_mean"])
print("path_speed 独立生效: 周转", round(k_fast["turn_mean"] / 60, 1), "→", round(k_slow["turn_mean"] / 60, 1), "分钟（宅前路 1.2 → 0.6）")

# 默认值自洽：自定义 100 单/h；只有显式选三档之一才套用队友的需求和车队
assert d.level == "custom" and d.demand == 100 and d.fleet() == dict(NE=8, NW=4, SW=6, SE=7)
assert C.StationParams.from_dict({}) == d and C.StationParams.from_dict({"level": "nonsense"}) == d
p = C.StationParams.from_dict({"demand": 150})
assert (p.level, p.demand, p.fleet()) == ("custom", 150, d.fleet())
p = C.StationParams.from_dict({"level": "mid", "demand": 150})
assert (p.level, p.demand, sum(p.fleet().values())) == ("mid", 200, 25)

# ---------------- 车队测算 ----------------
from sim import sizing

assert C.SITE_FLEET_MAX == sizing.SIZE_MAX + 1          # 实时演示的每门车数上限 = 测算上限 + 1 台备用

# 向下确认的规则：够用与否不单调时（5 台够、6 台不够、7 台又够），从哪一档起步都要回到 5
def check_wanted(p90s):
    pt = lambda n: dict(operating=n, queue_p90=p90s[n - 1], queue_at_peak_end=0,
                        adequate=sizing.is_adequate(p90s[n - 1], 0))
    truth = sizing.first_adequate(pt(n) for n in range(1, len(p90s) + 1))
    for start in range(1, len(p90s) + 1):
        tried = {start: pt(start)}
        while want := sizing._wanted(tried, len(p90s)):
            assert not set(want) & set(tried) and min(want) >= 1 and max(want) <= len(p90s)
            tried.update({n: pt(n) for n in want})
        assert sorted(tried) == list(range(min(tried), max(tried) + 1))
        assert sizing.first_adequate(tried.values()) == truth, (p90s, start)
    return truth

assert check_wanted([900, 700, 500, 300, 100, 130, 60, 20, 5, 1, 1, 1]) == 5
assert check_wanted([900, 400, 119, 121, 119, 30, 1, 1]) == 3
assert check_wanted([1, 1, 1, 1]) == 1 and check_wanted([900, 1, 1]) == 2
assert check_wanted([900] * 8) is None and check_wanted([None, None, 500, 90]) == 4


def scan_fleet(params, seeds, n_top):
    """对照用：四个门都放 n 台（备用车上线），n 从 1 逐一试到 n_top，取每个门第一个够用的 n。"""
    points = {g: [] for g in C.SITE_GATES}
    for n in range(1, n_top + 1):
        fl = {f"fleet_{g.lower()}": n for g in C.SITE_GATES}
        runs = [sizing.run_one((n, dict(params, level="custom", spare_active=True, seed=sd, **fl))) for sd in seeds]
        agg = sizing.aggregate(runs, "", by_building=False)
        for g in C.SITE_GATES:
            points[g].append(sizing.sweep_point(agg["gates"][g], n))
    return {g: sizing.first_adequate(points[g]) for g in C.SITE_GATES}


SIZE_KEYS = {"ok", "params", "seeds", "elapsed_s", "simulations", "criterion", "spare_policy", "max_operating",
             "gates", "overall", "verified", "live_params"}
GATE_KEYS = {"id", "name", "no", "share", "orders_per_h", "orders_per_h_sim", "operating", "spare", "total",
             "hit_limit", "adequate", "lower_bound", "capacity_per_robot_h", "per_trip", "turnaround",
             "delivery", "queue_p90", "queue_at_peak_end", "curve"}


def check_size(res, spare):
    assert SIZE_KEYS <= set(res) and res["ok"] and res["verified"], sorted(res)
    assert res["criterion"]["queue_p90_max_s"] == 120 and res["criterion"]["queue_at_peak_end_max"] == 2
    assert [g["id"] for g in res["gates"]] == [g["id"] for g in sim.site.gates]
    assert abs(sum(g["orders_per_h"] for g in res["gates"]) - res["params"]["demand"]) < 0.2
    for g in res["gates"]:
        assert GATE_KEYS <= set(g), sorted(GATE_KEYS - set(g))
        n, curve = g["operating"], {x["operating"]: x for x in g["curve"]}
        assert n >= 1 and g["adequate"] and not g["hit_limit"] and g["spare"] == spare and g["total"] == n + spare
        assert curve[n]["adequate"] and g["queue_p90"] == curve[n]["queue_p90"] <= 120
        assert n == 1 or not curve[n - 1]["adequate"], (g["id"], n)            # 少一台就不够
        assert not any(x["adequate"] for k, x in curve.items() if k < n)
        assert set(range(max(1, n - 2), n + 3)) <= set(curve), (g["id"], n, sorted(curve))
        assert 1 <= g["lower_bound"] <= n, (g["id"], g["lower_bound"], n)
        t, dv = g["turnaround"], g["delivery"]
        assert abs(t["load_wait"] + t["drive_out"] + t["indoor"] + t["handover"] + t["drive_back"] - t["mean"]) < 0.5
        assert abs(dv["queue"] + dv["cabin"] + dv["drive"] + dv["pre_indoor"] + dv["indoor_up"] - dv["mean"]) < 0.5
        assert abs(g["capacity_per_robot_h"] - g["per_trip"] * 3600 / t["mean"]) < 0.02
    o = res["overall"]
    assert o["operating"] == sum(g["operating"] for g in res["gates"]) and not o["hit_limit"]
    assert o["total"] == o["operating"] + o["spare"] == sum(g["total"] for g in res["gates"])
    assert {"turnaround", "delivery", "capacity_per_robot_h"} <= set(o) and o["undelivered"] == 0
    lp = res["live_params"]
    assert all(lp[f"fleet_{g['id'].lower()}"] == g["total"] for g in res["gates"]) and lp["level"] == "custom"
    return {g["id"]: g["operating"] for g in res["gates"]}


# 测试里串行跑（workers=1）：本脚本没有 __main__ 保护，不能在这里开进程池
SEEDS3 = (1, 2, 3)
t0 = time.time()
for params in ({"demand": 100}, {"demand": 200}, {"demand": 100, "cap": 3}):
    res = sizing.size_fleet(params, seeds=SEEDS3, workers=1)
    need = check_size(res, spare=1)
    brute = scan_fleet(params, SEEDS3, max(need.values()) + 2)
    assert need == brute, (params, need, brute)
    print("车队测算", params, "→ 运营", need, "| 含备用", res["overall"]["total"], "台 |", res["simulations"],
          "次仿真 | 与逐一扫描一致")
on = sizing.size_fleet({"demand": 100, "cap": 3, "spare_active": True}, seeds=SEEDS3, workers=1)
assert check_size(on, spare=0) == need and on["overall"]["total"] == res["overall"]["operating"]   # 备用车上线：不另加
try:
    sizing.size_fleet({"demand": 100}, seeds=SEEDS3, workers=1, time_limit_s=0.0)
    raise AssertionError("超时应当抛 TimeoutError")
except TimeoutError:
    pass
for bad in ({"demand": "abc"}, {"demand": float("nan")}, {"cap": 2.5}, {"spare_active": "maybe"}, {"level": 3},
            {"demnad": 100}, {"seeds": 0}, {"seeds": [1, 1]}, {"seeds": "3"}, [1, 2]):
    try:
        sizing.parse_request(bad)
        raise AssertionError(f"应当拒绝 {bad}")
    except ValueError:
        pass
assert sizing.parse_request(None) == ({}, list(sizing.SIZE_SEEDS))
assert sizing.parse_request({"demand": "150", "cap": 3.0, "spare_active": "on", "seed": None, "seeds": 4}) == \
    ({"demand": 150.0, "cap": 3, "spare_active": True}, [1, 2, 3, 4])
print(f"车队测算自检通过（{time.time() - t0:.0f} 秒）")

# /site/size：真的起子进程 + 进程池；不动正在运行的实时仿真
import sim.server as server

with TestClient(app) as client:
    live, live_params = server._site["sim"], server._site["sim"].params.to_dict()
    t0 = time.time()
    r = client.post("/site/size", json={"demand": 60, "cap": 9, "fleet_ne": 40, "seed": 99, "seeds": 2})
    assert r.status_code == 200, r.text
    res = r.json()
    check_size(res, spare=1)
    assert res["params"]["demand"] == 60 and res["params"]["cap"] == 3 and res["seeds"] == [1, 2]   # cap 夹到 3
    assert "seed" not in res["params"] and not any(k.startswith("fleet_") for k in res["params"])
    assert server._site["sim"] is live and live.params.to_dict() == live_params
    print("POST /site/size: 200 |", {g["id"]: g["total"] for g in res["gates"]}, "| 合计", res["overall"]["total"],
          f"台 | 子进程内 {res['elapsed_s']} 秒 / 请求 {time.time() - t0:.1f} 秒")
    r = client.post("/site/size")                         # 空请求体 = 全部默认（100 单/h、10 个种子）
    assert r.status_code == 200 and r.json()["params"]["demand"] == 100 and len(r.json()["seeds"]) == 10
    for bad in ({"demand": "abc"}, {"demnad": 100}, {"seeds": 99}, {"cap": 2.5}):
        r = client.post("/site/size", json=bad)
        assert r.status_code == 400 and r.json()["ok"] is False and r.json()["error"], (bad, r.text)
    assert client.post("/site/size", json=[1, 2]).status_code == 422
    assert client.post("/site/size", content=b"{not json", headers={"content-type": "application/json"}).status_code == 422
    print("POST /site/size: 错误输入 400 / 422")
print("真实小区冒烟测试通过")

# ---------------- 旧版抽象沙盘 ----------------
with TestClient(app) as client:
    assert client.get("/abstract").status_code == 200
    with client.websocket_connect("/ws/abstract") as ws:
        kinds = {}
        deadline = time.time() + 6
        while time.time() < deadline and kinds.get("state", 0) < 3:
            m = ws.receive_json()
            kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
        print("消息类型统计:", kinds)
        assert kinds["world"] == 1

        ws.send_json({"type": "set_speed", "value": 60})
        s = wait_state(ws, lambda s: s["speed"] == 60)
        print("set_speed 生效: speed =", s["speed"])

        ws.send_json({"type": "pause"})
        s = wait_state(ws, lambda s: s["paused"] is True)
        print("pause 生效: paused =", s["paused"])

        ws.send_json({"type": "skip_idle"})
        s = wait_state(ws, lambda s: s["skip_idle"] is False)
        print("跳过闲时开关生效: skip_idle =", s["skip_idle"])

        ws.send_json({"type": "set_params", "params": {
            "robots": 30, "load": 0.8, "policy": "gate",
            "compare": "off", "scenario": "stationary"}})
        s = wait_state(ws, lambda s: s["params"]["robots"] == 30 and len(s["robots"]) == 30)
        print("set_params 生效: robots =", len(s["robots"]),
              "| policy =", s["params"]["policy"], "| compare =", s["twin"]["policy"])
        assert "insight" in s and "kpi_window" in s
        assert len(s["gate_supply"]) == 3 and len(s["gate_target"]) == 3
        print("快照字段完整: insight/tau =", s["insight"]["tau"], "| 大门待命",
              s["gate_supply"], "→", s["gate_target"])

        ws.send_json({"type": "reset"})
        wait_state(ws, lambda s: s["created"] <= 2 and s["paused"] is False)
        print("reset 生效")

print("旧版 WS 冒烟测试通过")

with TestClient(app) as client:
    # 参数化重置到 30 台，保证导出样本量可控
    r = client.get("/analysis")
    assert r.status_code == 200
    a = r.json()
    print("analysis: kpi keys =", sorted(a["kpi"].keys())[:6], "... | 学习曲线点",
          len(a["learning"]["curve"]))
    assert "params" in a and "staging" in a

    r = client.get("/report.html")
    assert r.status_code == 200 and "结论分析报告" in r.text
    print("report.html: OK,", len(r.text), "chars")

    r = client.get("/export")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    print("导出 zip 内容:", names, f"({len(r.content)} bytes)")
    assert names == ["orders.csv", "metrics.csv", "analysis.json", "结论分析.md", "report.html"]

    st = client.get("/experiment/status").json()
    print("experiment/status:", st)
    assert st["status"] in ("idle", "running", "done", "failed")

print("API 冒烟测试全部通过")
