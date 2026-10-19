"""WS / API 冒烟测试：状态流、控制指令、参数切换、分析、导出、实验端点。

运行（无需启动服务）：py -X utf8 tests\\ws_smoke.py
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


with TestClient(app) as client:
    with client.websocket_connect("/ws") as ws:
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

print("WS 冒烟测试通过")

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
