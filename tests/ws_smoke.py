"""WS 冒烟测试：收 world/state，验证控制指令在下一条快照生效。"""
import sys
import time
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from sim.server import app


def wait_state(ws, pred, timeout=8):
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = ws.receive_json()["data"]
        if pred(s):
            return s
    raise AssertionError("控制指令未生效")


with TestClient(app) as client:
    with client.websocket_connect("/ws") as ws:
        kinds = {}
        deadline = time.time() + 5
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

        ws.send_json({"type": "rebalance"})
        s = wait_state(ws, lambda s: s["rebalance_on"] is False)
        print("再平衡开关生效: rebalance_on =", s["rebalance_on"])

        ws.send_json({"type": "skip_idle"})
        s = wait_state(ws, lambda s: s["skip_idle"] is False)
        print("跳过闲时开关生效: skip_idle =", s["skip_idle"])

        ws.send_json({"type": "pause"})  # 恢复
        s = wait_state(ws, lambda s: s["paused"] is False)
        ws.send_json({"type": "reset"})
        s = wait_state(ws, lambda s: s["created"] == 0)
        print("reset 生效: created =", s["created"])
        assert "insight" in s
        print("快照含实时结论 insight:", s["insight"]["match"], "命中 | τ =", s["insight"]["tau"])
print("WS 冒烟测试全部通过")

# ---- 导出端点测试 ----
with TestClient(app) as client:
    r = client.get("/export")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert r.content[:2] == b"PK", "zip 魔数校验失败"
    import io as _io, zipfile as _zf
    names = _zf.ZipFile(_io.BytesIO(r.content)).namelist()
    print("导出 zip 内容:", names, f"({len(r.content)} bytes)")
    assert names == ["orders.csv", "metrics.csv", "analysis.json", "结论分析.md"]
print("导出端点测试通过")
