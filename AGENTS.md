# AGENTS.md

小区配送机器人调度沙盘（Demo）。Python 仿真核心 + FastAPI/WebSocket + 单页 Canvas/ECharts 前端。范围：**闭环 + 可视化 + 配对实验**；真实地图/路线/订单属第二阶段（docs/PLAN.md §8），除非用户要求，否则不要实现。

## 运行与验证（在仓库根目录）
- macOS/Linux：首次运行 `python3 -m venv .venv`、`.venv/bin/pip install -r requirements.txt`；以下使用 `.venv/bin/python`。Windows 用 `py` 替换它，保留 `-X utf8` 避免中文乱码。
- 启动：`.venv/bin/python -X utf8 -m sim.server` → http://127.0.0.1:8000；需要持续预览时后台运行。端口冲突先用 `lsof -nP -iTCP:8000 -sTCP:LISTEN` 确认进程，不要盲杀；可改用 `.venv/bin/python -X utf8 -c "from sim.server import main; main(8002)"`。
- 回归：`.venv/bin/python -X utf8 tests/ws_smoke.py`。这是普通脚本，不是 pytest；无需启动服务，覆盖 WS 控制及 `/analysis`、`/report.html`、`/export`、实验状态端点，但不实际跑批量实验。
- 无头仿真：`.venv/bin/python -X utf8 -m sim.sim`，跑到第 2 天 19:30 并检查 KPI/导出。
- 配对实验：`.venv/bin/python -X utf8 -m sim.experiment --policies off,gate --seeds 1,2,3`；`--workers 1` 可串行排查。输出 `data/experiment_results.json`（已 gitignore）；服务端以当前 Python 解释器的子进程调用此 CLI。保留 `__main__` 保护以支持 Windows ProcessPool。
- 无 lint/typecheck/CI 或前端构建链。内联 JS 语法检查：`node -e 'const fs=require("fs"),cp=require("child_process"); const s=fs.readFileSync("web/index.html","utf8"); for(const m of s.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)){if(m[1].trim())cp.execFileSync(process.execPath,["--check"],{input:m[1],stdio:["pipe","inherit","inherit"]});}'`（macOS/Linux）；PowerShell 提取脚本时必须 UTF-8 读取，避免 GBK 导致假语法错误。

## 架构
- 仿真核心不依赖 Web；`sim/server.py` 用全局 `_state`（主仿真 + 同参数/种子的对照 twin）和 `_lock` 协调线程与请求。`reset`/`set_params` 重建两组并解除暂停；相同策略不建 twin。
- **必须通过 `sim.server.main()` 启动**：后台推进线程不在 FastAPI lifespan 中；直接 `uvicorn sim.server:app` 或 TestClient 只提供接口，不推进时钟。页面刷新不重置仿真。
- `Simulation.tick`：订单到达/预测观测 → 移动/状态机 → FIFO 派单 → 策略 → 60s 指标采样。再平衡途中的机器人也可接单；改道不能瞬移。`advance()` 使用高峰（含爬坡）0.5s / 闲时 2.0s 步长。
- `Simulation.snapshot()` 与 `web/index.html` 共享紧凑数组协议：robots 为 `[id,x,y,state,dest,gx,gy,path_node_indices]`，orders 为 `[id,building,gate,is_unassigned]`。节点索引对应排序后的节点 ID；修改需同步前后端。WS 首包 `kind=world`，后续 `kind=state`。
- `sim/rebalance.py` 默认 `gate` 在取餐大门待命；`zone` 故意保留区域中心待命作为旧版对照，不要统一成大门策略。
- `sim/orders.py` 用独立种子 RNG 按分钟生成订单，不依赖 tick 或策略；保持相同需求参数/种子下的配对订单流。ρ 按 `service_seconds()` 的空驶去门 + 送餐 + 两次交接定标；改地图/速度也会改变需求量。
- 批量实验到第 3 天 13:00；`kpi(exclude_warmup=True)` 按订单创建时间排除第 1 天午高峰。实时 `kpi_window` 是近 30 分钟，不能与累计 KPI 混用。
- 导出由 `sim/report.py` 生成，固定 5 个文件：`orders.csv`、`metrics.csv`、`analysis.json`、`结论分析.md`、`report.html`（测试断言顺序）。CSV 带 BOM。

## 陷阱
- `config.BUILDING_WEIGHTS`/`SHIFT_WEIGHTS` 是**需求真值**：只给 `orders.py` 生成订单、`insight()`/`report.py` 评估用；调度、预测不得读取（`Simulation.truth_weights` 是唯一评估入口）。
- 区域边界压在道路上：`world.zone_of` 将 `y<=350` 归北区、按 x 分东西；旧 `zone` 对照仍依赖此边界。
- `_thresholds()` 用 8%/5% 阈值（最少 4/3 台）、每轮 `max(1, pool_size // 100)` 台预算抑制反复搬运；调参要同时检查到门 P90 与空驶/单。
- 「跳过闲时」是 600× 真实快进，不是瞬移结算；不要恢复 `resolved_by=timejump` 的旧行为。
- 前端资源在 `web/vendor/`（ECharts 5.5 + Poppins/Lora 字体，均已提交），通过 `/vendor` 提供，要求离线可用；不要换运行时 CDN。Bootstrap 已移除，勿再引入。
- 保持三栏正常文档流（左 KPI / 中地图 / 右控制）；用户明确拒绝悬浮面板遮挡地图。沿用现有 Anthropic 配色与 Poppins/Lora。
- 图表在隐藏标签页初始化时宽度为 0，切页后必须 `chart.resize()`（现有切换逻辑已处理）。
- `requirements.txt` 必须含 `websockets`：缺失时 uvicorn 对 `/ws` 返回 404、页面一直断线，而 `ws_smoke` 用 TestClient 测不出来——改依赖后要用真实浏览器连一次。
- 地图画布由 `ResizeObserver` 跟随 `#stage` 尺寸重算，并按 `devicePixelRatio` 做 `setTransform`；机器人方阵打散后的位置存在 `S.robotPos`，绘制与悬停命中共用，别各算各的。

## 工作流
- 每批改动先验证（`ws_smoke` + 端点检查 + `node --check`），再作为新的本地 commit 提交；无 remote。
- UI 改动后重启服务并打开实际监听地址给用户看（默认 http://127.0.0.1:8000）。
- `docs/GUIDE.md` 是面向用户的中文手册：增删页面参数、指标口径或图表时同步更新它（用户明确要求"小白也能看懂"）。
- `docs/PLAN.md` 前半部分含历史设计（旧区域策略、默认规模等），当前行为以代码为准；§8 仅说明未来真实环境接入范围。
