"""WS / API 冒烟测试。

1) 真实小区门站制沙盘：`/`、`/ws`（world 首包 + 状态流 + 控制 + 参数切换）、`/lastmile/results`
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
        for r in s["robots"]:
            assert len(r) == 7 and r[3] in ("SPARE", "IDLE", "LOADING", "OUT", "INDOOR", "BACK")
            assert all(0 <= i < len(w["node_ids"]) for i in r[6])
        print("默认中位：机器人", len(s["robots"]), "| 状态", s["state_counts"])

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
