"""FastAPI + WebSocket：仿真状态推送给前端，接收控制指令。

- 主仿真 + 对照仿真（同一参数与种子，不同策略）并行推进，形成实时配对对比。
- 仿真在后台线程持续推进（页面刷新也不停）。
- /export 导出 zip；/analysis 实时分析；/report.html 离线报告。
- /experiment/* 启动并查询批量网格实验（子进程运行 sim.experiment）。

运行：py -X utf8 -m sim.server  →  http://127.0.0.1:8000
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config as C
from . import report
from . import world
from .sim import Simulation

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
WEB_INDEX = WEB_DIR / "index.html"
VENDOR_DIR = WEB_DIR / "vendor"
DATA_DIR = ROOT / "data"

app = FastAPI()
app.mount("/vendor", StaticFiles(directory=VENDOR_DIR), name="vendor")

_lock = threading.Lock()
_state = {"params": C.Params(), "sim": None, "twin": None}


def _build(params: C.Params):
    sim = Simulation(params)
    twin = None
    if params.compare != params.policy:
        twin_params = C.Params(**{**params.to_dict(), "policy": params.compare,
                                  "compare": params.policy})
        twin = Simulation(twin_params)
    _state.update(params=params, sim=sim, twin=twin)


_build(C.Params())


def _advance(dt_sim: float):
    _state["sim"].advance(dt_sim)
    tw = _state["twin"]
    if tw is not None:
        tw.advance(dt_sim)


def run_loop():
    last = time.monotonic()
    while True:
        now = time.monotonic()
        dt = min(now - last, 0.5)
        last = now
        with _lock:
            sim = _state["sim"]
            if not sim.paused:
                speed = sim.speed
                if sim.skip_idle and not C.is_peak(sim.hour):
                    speed = max(speed, C.FAST_FORWARD_SPEED)
                _advance(dt * speed)
        time.sleep(0.02)


def _snapshot() -> dict:
    sim = _state["sim"]
    snap = sim.snapshot()
    tw = _state["twin"]
    if tw is not None:
        k = tw.stats.recent_metrics(tw.t)
        snap["twin"] = dict(
            policy=tw.params.policy,
            kpi=tw.kpi(),
            kpi_window=dict(n=k["n"], wait_p50=k["wait_p50"],
                            to_gate_p50=k["to_gate_p50"], to_gate_p90=k["to_gate_p90"]),
        )
    return snap


def control(msg: dict):
    kind = msg.get("type")
    with _lock:
        sim = _state["sim"]
        if kind == "set_speed":
            sim.set_speed(int(msg.get("value", 20)))
        elif kind == "pause":
            sim.paused = not sim.paused
        elif kind == "skip_idle":
            sim.skip_idle = not sim.skip_idle
        elif kind == "reset":
            _build(_state["params"])
        elif kind == "set_params":
            p = C.Params.from_dict(msg.get("params") or {})
            p.compare = msg.get("params", {}).get("compare", p.compare)
            _build(p)


@app.get("/")
async def index():
    return FileResponse(WEB_INDEX)


@app.get("/analysis")
async def analysis():
    with _lock:
        data = report.analyze(_state["sim"], _state["twin"])
    return JSONResponse(data)


@app.get("/report.html")
async def report_html():
    with _lock:
        a = report.analyze(_state["sim"], _state["twin"])
    return HTMLResponse(report.render_html(a))


@app.get("/export")
async def export():
    with _lock:
        data = _state["sim"].export_zip(_state["twin"])
    ts = time.strftime("%Y%m%d-%H%M%S")
    return Response(
        content=data, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="sandbox_export_{ts}.zip"'},
    )


# ---------------- 批量实验（子进程） ----------------
_exp = {"proc": None, "status": "idle", "done": 0, "total": 0,
        "error": None, "started": None}
EXP_FILE = DATA_DIR / "experiment_results.json"


def _watch_experiment(proc: subprocess.Popen):
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("PROGRESS "):
            try:
                done, total = line.split()[1].split("/")
                _exp.update(done=int(done), total=int(total))
            except ValueError:
                pass
    code = proc.wait()
    if code == 0:
        _exp.update(status="done", error=None)
    else:
        _exp.update(status="failed", error=f"退出码 {code}")


@app.post("/experiment/run")
async def experiment_run(payload: dict | None = None):
    proc = _exp["proc"]
    if proc is not None and proc.poll() is None:
        return {"ok": False, "error": "已有实验在运行"}
    body = payload or {}
    policies = ",".join(p for p in body.get("policies", ["off", "gate"]) if p in C.POLICIES)
    seeds = ",".join(str(int(s)) for s in body.get("seeds", [1, 2, 3]))
    robots = int(body.get("robots", 100))
    load = float(body.get("load", 0.8))
    scenario = body.get("scenario", "shift")
    if scenario not in C.SCENARIOS:
        scenario = "shift"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-X", "utf8", "-m", "sim.experiment",
           "--robots", str(robots), "--loads", str(load),
           "--policies", policies, "--seeds", seeds,
           "--scenario", scenario, "--out", str(EXP_FILE)]
    flags = 0x08000000 if os.name == "nt" else 0     # CREATE_NO_WINDOW
    proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            bufsize=1, creationflags=flags)
    _exp.update(proc=proc, status="running", done=0, total=0, error=None,
                started=time.strftime("%H:%M:%S"))
    threading.Thread(target=_watch_experiment, args=(proc,), daemon=True).start()
    return {"ok": True}


@app.get("/experiment/status")
async def experiment_status():
    return {"status": _exp["status"], "done": _exp["done"], "total": _exp["total"],
            "error": _exp["error"], "started": _exp["started"]}


@app.get("/experiment/result")
async def experiment_result():
    if EXP_FILE.exists():
        return JSONResponse(json.loads(EXP_FILE.read_text(encoding="utf-8")))
    return JSONResponse({"error": "尚未生成结果"}, status_code=404)


# ---------------- WebSocket ----------------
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
                except Exception as e:
                    print("control error:", e, file=sys.stderr)
            except asyncio.TimeoutError:
                pass
            with _lock:
                snap = _snapshot()
            await websocket.send_text(json.dumps({"kind": "state", "data": snap},
                                                 ensure_ascii=False))
            await asyncio.sleep(0.06)
    except WebSocketDisconnect:
        pass


def main(port: int = 8000):
    threading.Thread(target=run_loop, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
