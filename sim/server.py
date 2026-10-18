"""FastAPI + WebSocket：仿真状态推送给前端，接收控制指令。

仿真在后台线程持续推进（页面刷新也不停），WS 只负责
1) 首次下发静态世界数据  2) ~20fps 推送状态快照  3) 接收控制指令。

运行：py -m sim.server  →  http://127.0.0.1:8000
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import report
from . import world
from .sim import Simulation

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
WEB_INDEX = WEB_DIR / "index.html"
VENDOR_DIR = WEB_DIR / "vendor"

app = FastAPI()
app.mount("/vendor", StaticFiles(directory=VENDOR_DIR), name="vendor")
sim = Simulation()
_lock = threading.Lock()


def control(msg: dict):
    kind = msg.get("type")
    with _lock:
        if kind == "set_speed":
            sim.set_speed(int(msg.get("value", 20)))
        elif kind == "pause":
            sim.toggle_pause()
        elif kind == "rebalance":
            sim.toggle_rebalance()
        elif kind == "skip_idle":
            sim.toggle_skip()
        elif kind == "reset":
            sim.reset()


def run_loop():
    last = time.monotonic()
    while True:
        now = time.monotonic()
        dt = now - last
        last = now
        with _lock:
            if not sim.paused:
                sim.advance(min(dt, 0.5) * sim.speed)
        time.sleep(0.02)


@app.get("/")
async def index():
    return FileResponse(WEB_INDEX)


@app.get("/export")
async def export():
    """导出 zip：orders.csv + metrics.csv + analysis.json + 结论分析.md。"""
    with _lock:
        data = sim.export_zip()
    ts = time.strftime("%Y%m%d-%H%M%S")
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="sandbox_export_{ts}.zip"'},
    )


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    await websocket.send_text(json.dumps({"kind": "world", "data": world.world_static()},
                                         ensure_ascii=False))
    try:
        while True:
            try:
                raw = await asyncio.wait_for(websocket.receive_text(), timeout=0.03)
                try:
                    control(json.loads(raw))
                except Exception:
                    pass  # 忽略非法控制消息
            except asyncio.TimeoutError:
                pass
            with _lock:
                snap = sim.snapshot()
            await websocket.send_text(json.dumps({"kind": "state", "data": snap},
                                                 ensure_ascii=False))
            await asyncio.sleep(0.05)
    except WebSocketDisconnect:
        pass


def main(port: int = 8000):
    threading.Thread(target=run_loop, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
