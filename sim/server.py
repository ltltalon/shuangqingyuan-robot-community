"""FastAPI + WebSocket：仿真状态推送给前端，接收控制指令。

两套沙盘共用一个服务：
- `/` + `/ws`：真实小区（双清苑）门站制沙盘（sim/station.py），默认页面。
  `/guide` 使用手册（docs/GUIDE.md 排成网页），`/guide.md` 是原文。
  `/static/scene3d.js` 三维画面的脚本（web/scene3d.js），`/static/models/…` 可选的三维模型（web/models/），
  `/static/models.json` 哪些可选模型在（三维画面先问它，缺文件时控制台不留 404）。
  `/lastmile/results` 返回批量耗时模拟结果（sim.lastmile 生成的 results.json）。
  `POST /site/size` 车队测算：给定需求和条件，返回四个门各要几台车（子进程运行 sim.sizing）。
- `/abstract` + `/ws/abstract`：旧版抽象网格沙盘（待命策略对照实验）。
  主仿真 + 对照仿真（同一参数与种子，不同策略）并行推进；只有该页面有连接时才推进时钟。
  /export 导出 zip；/analysis 实时分析；/report.html 离线报告；
  /experiment/* 启动并查询批量网格实验（子进程运行 sim.experiment）。
- 仿真在后台线程持续推进（页面刷新也不停）。

运行：py -X utf8 -m sim.server  →  http://127.0.0.1:8000
"""
from __future__ import annotations

import asyncio
import json
import mimetypes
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
from . import sizing
from . import world
from .sim import Simulation
from .station import StationSim

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
WEB_INDEX = WEB_DIR / "index.html"
WEB_ABSTRACT = WEB_DIR / "abstract.html"
WEB_GUIDE = WEB_DIR / "guide.html"
GUIDE_FILE = ROOT / "docs" / "GUIDE.md"
LASTMILE_FILE = ROOT / "机器人设计" / "期中后深化" / "沙盘" / "results.json"
VENDOR_DIR = WEB_DIR / "vendor"
WEB_SCENE3D = WEB_DIR / "scene3d.js"                # 三维画面（ES 模块，页面按需加载）
MODELS_DIR = WEB_DIR / "models"                     # 可选的三维模型（robot.glb、station.glb、gates.json + gates/*.glb），没有也能跑
DATA_DIR = ROOT / "data"

# 浏览器只肯执行 MIME 类型是 JavaScript 的 ES 模块；Windows 上 mimetypes 会读注册表，.js 可能被认成 text/plain
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("model/gltf-binary", ".glb")
NO_CACHE = {"Cache-Control": "no-cache"}            # 浏览器每次都回来问服务器，不直接用旧缓存：改了文件，刷新页面就生效


class FreshStaticFiles(StaticFiles):
    """静态目录，带 NO_CACHE；文件不存在照常返回 404。"""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers.update(NO_CACHE)
        return resp


app = FastAPI()
app.mount("/vendor", StaticFiles(directory=VENDOR_DIR), name="vendor")
app.mount("/static/models", FreshStaticFiles(directory=MODELS_DIR, check_dir=False), name="models")

_lock = threading.Lock()
_state = {"params": C.Params(), "sim": None, "twin": None}
_site = {"sim": StationSim(C.StationParams())}     # 真实小区门站制沙盘
_abstract_clients = 0                               # 旧版页面的在线连接数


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
            site = _site["sim"]
            if not site.paused and not site.finished:
                site.advance(dt * site.speed)
            sim = _state["sim"]
            if _abstract_clients > 0 and not sim.paused:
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


def site_control(msg: dict):
    kind = msg.get("type")
    with _lock:
        sim = _site["sim"]
        if kind == "set_speed":
            sim.set_speed(int(msg.get("value", C.DEFAULT_SPEED)))
        elif kind == "pause":
            sim.paused = not sim.paused
        elif kind == "reset":
            speed = sim.speed
            _site["sim"] = StationSim(sim.params)
            _site["sim"].speed = speed
        elif kind == "set_params":
            speed = sim.speed
            _site["sim"] = StationSim(C.StationParams.from_dict(msg.get("params") or {}))
            _site["sim"].speed = speed


@app.get("/")
async def index():
    return FileResponse(WEB_INDEX)


@app.get("/abstract")
async def abstract():
    return FileResponse(WEB_ABSTRACT)


@app.get("/guide")
async def guide():
    """使用手册：web/guide.html 在浏览器里把 docs/GUIDE.md 排成网页（不依赖第三方库）。"""
    return FileResponse(WEB_GUIDE)


@app.get("/guide.md")
async def guide_md():
    return Response(GUIDE_FILE.read_text(encoding="utf-8"), media_type="text/markdown; charset=utf-8")


@app.get("/static/scene3d.js")
async def scene3d_js():
    """三维画面的脚本。/static/ 下只开放它、/static/models.json 和 /static/models/，不是整个 web/ 目录。"""
    return FileResponse(WEB_SCENE3D, media_type="text/javascript", headers=NO_CACHE)


MODEL_FILES = ("robot.glb", "station.glb", "gates.json")   # 三维画面认的可选模型（见 web/models/README.md）；gates.json 列出 gates/ 下四个门的 GLB


@app.get("/static/models.json")
async def models_json():
    """哪些可选模型在：三维画面先问这里，只去取存在的文件。直接试探会让浏览器控制台留下一条 404。"""
    return JSONResponse({name: (MODELS_DIR / name).is_file() for name in MODEL_FILES}, headers=NO_CACHE)


@app.get("/lastmile/results")
async def lastmile_results():
    if LASTMILE_FILE.exists():
        return JSONResponse(json.loads(LASTMILE_FILE.read_text(encoding="utf-8")))
    return JSONResponse({"error": "尚未生成结果，先运行 python -m sim.lastmile"}, status_code=404)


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


# ---------------- 车队测算（子进程） ----------------
_size_lock = threading.Lock()      # 一次只跑一个测算；后到的请求排队等前一个跑完
SIZE_WAIT_S = 60.0                 # 排队最多等这么久，等不到返回 503
SIZE_LIMIT_S = 60.0                # 单次测算的时间上限（sim.sizing 自己在两轮之间检查），超过返回 504


@app.post("/site/size")
def site_size(payload: dict | None = None):
    """车队测算：请求体是 StationParams 的字段（都可省略；fleet_* 和 seed 不参与），另可带 seeds。

    普通（非 async）函数：FastAPI 把它放到线程池里跑，不占事件循环，实时画面照常推送；
    仿真在子进程（sim.sizing 自带进程池）里跑，不碰 _lock，也不动正在运行的 _site。
    """
    try:
        params, seeds = sizing.parse_request(payload)
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    if not _size_lock.acquire(timeout=SIZE_WAIT_S):
        return JSONResponse({"ok": False, "error": "前面的测算还没跑完，请稍后再试"}, status_code=503)
    try:
        cmd = [sys.executable, "-X", "utf8", "-m", "sim.sizing", "--stdin", "--time-limit", str(SIZE_LIMIT_S)]
        flags = 0x08000000 if os.name == "nt" else 0     # CREATE_NO_WINDOW
        proc = subprocess.run(cmd, cwd=str(ROOT), input=json.dumps(dict(params, seeds=seeds)),
                              capture_output=True, text=True, encoding="utf-8",
                              timeout=SIZE_LIMIT_S + 60.0, creationflags=flags)
    except subprocess.TimeoutExpired:
        return JSONResponse({"ok": False, "error": "测算超时"}, status_code=504)
    finally:
        _size_lock.release()
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        tail = (proc.stderr or "").strip().splitlines()[-1:] or [f"退出码 {proc.returncode}"]
        return JSONResponse({"ok": False, "error": "测算失败：" + tail[0]}, status_code=500)
    if not data.get("ok"):
        return JSONResponse(data, status_code=504 if data.get("timeout") else 400)
    return JSONResponse(data)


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
async def _serve_ws(websocket: WebSocket, first: dict, handler, snap_fn):
    await websocket.accept()
    await websocket.send_text(json.dumps({"kind": "world", "data": first}, ensure_ascii=False))
    try:
        while True:
            try:
                raw = await asyncio.wait_for(websocket.receive_text(), timeout=0.03)
                try:
                    handler(json.loads(raw))
                except Exception as e:
                    print("control error:", e, file=sys.stderr)
            except asyncio.TimeoutError:
                pass
            with _lock:
                snap = snap_fn()
            await websocket.send_text(json.dumps({"kind": "state", "data": snap},
                                                 ensure_ascii=False))
            await asyncio.sleep(0.06)
    except WebSocketDisconnect:
        pass


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    """真实小区门站制沙盘。"""
    with _lock:
        first = dict(_site["sim"].site.static(), levels=C.SITE_LEVELS, speeds=C.SPEEDS,
                     peak=list(C.SITE_PEAK), t0=C.SITE_T0, arrival_end=C.SITE_ARRIVAL_END,
                     berths=C.SITE_BERTHS, speed_limits=dict(C.SITE_SPEEDS, unit=C.SITE_UNIT_SPEED))
    await _serve_ws(websocket, first, site_control, lambda: _site["sim"].snapshot())


@app.websocket("/ws/abstract")
async def ws_abstract(websocket: WebSocket):
    """旧版抽象网格沙盘。"""
    global _abstract_clients
    _abstract_clients += 1
    try:
        await _serve_ws(websocket, world.world_static(), control, _snapshot)
    finally:
        _abstract_clients -= 1


def main(port: int = 8000):
    threading.Thread(target=run_loop, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
