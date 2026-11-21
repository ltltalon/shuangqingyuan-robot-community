"""WS / API 冒烟测试。

1) 真实小区门站制沙盘：`/`、`/ws`（world 首包 + 状态流 + 控制 + 参数切换）、`/lastmile/results`、
   车队测算（`sim.sizing` 与逐一扫描对照、`POST /site/size`）
2) 旧版抽象沙盘：`/abstract`、`/ws/abstract`、分析、导出、实验端点

运行（无需启动服务）：.venv/bin/python -X utf8 tests/ws_smoke.py
TestClient 不启动后台推进线程，所以这里只验证协议与控制，不验证时钟推进。
"""
import io
import pathlib
import sys
import time
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from sim.server import app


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
    with client.websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["kind"] == "world"
        w = first["data"]
        assert w["site"] is True and len(w["gates"]) == 4 and len(w["buildings"]) == 23
        assert {b["id"] for b in w["buildings"]} == set(range(2, 25))
        assert sorted(sum((g["buildings"] for g in w["gates"]), [])) == list(range(2, 25))
        assert abs(sum(g["share"] for g in w["gates"]) - 1.0) < 1e-9
        assert set(w["levels"]) == {"low", "mid", "high"}
        print("world: 门", [g["name"] for g in w["gates"]], "| 楼栋", len(w["buildings"]),
              "| 节点", len(w["nodes"]), "| 比例", w["m_per_px"], "m/px")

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

# 仿真核心：整晚跑完、订单全部送达、时间分段自洽（不依赖 Web）
from sim import config as C
from sim.station import StationSim

sim = StationSim(C.StationParams.from_dict({"level": "low", "seed": 3})).run()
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

# 主路 / 宅前路速度是两个独立参数：默认都是 1.2；各自夹在 0.3–3.0；门区、单元内不受影响
d = C.StationParams()
assert d.road_speed == d.path_speed == C.SITE_SPEEDS["road"] == C.SITE_SPEEDS["path"] == 1.2
assert C.SITE_SPEEDS["crowd"] == 0.3 and C.SITE_UNIT_SPEED == 0.5
p = C.StationParams.from_dict({"road_speed": 0.8})
assert (p.road_speed, p.path_speed) == (0.8, 1.2)
p = C.StationParams.from_dict({"path_speed": 0.1, "road_speed": 9})
assert (p.road_speed, p.path_speed) == (3.0, 0.3) and p.to_dict()["path_speed"] == 0.3
slow_path = StationSim(C.StationParams.from_dict({"level": "low", "seed": 3, "path_speed": 0.6}))
assert slow_path.site.speeds == dict(road=1.2, path=0.6, crowd=0.3)
assert slow_path.pending[0].t == sim.pending[0].t and len(slow_path.pending) == len(sim.pending)   # 订单流不随速度变
o1 = next(o for o in sim.pending if abs(o.off) > 1)
leg = lambda s: s._leg(None, o1.off, None, o1.off + 12.0, True)      # 沿楼从一个单元到另一个单元
assert abs(leg(sim) - 12.0 / 1.2) < 1e-9 and abs(leg(slow_path) - 12.0 / 0.6) < 1e-9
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
