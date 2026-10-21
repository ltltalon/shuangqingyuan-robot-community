# AGENTS.md

小区配送机器人调度沙盘（Demo）。Python 仿真核心 + FastAPI/WebSocket + 单页 Canvas/ECharts 前端。范围：**闭环 + 可视化 + 配对实验**；真实地图/路线/订单属第二阶段（docs/PLAN.md §8），除非用户要求，否则不要实现。

## 环境 / 命令（Windows + PowerShell）
- 这台机器上 `python` 不在 PATH，用 `py`（Python 3.14）。
- 打印中文的命令加 `-X utf8`，否则输出乱码。
- 启动：`py -X utf8 -m sim.server` → http://127.0.0.1:8000（绑定 127.0.0.1，端口写死 8000）。后台运行；重启前杀端口：
  `Get-NetTCPConnection -LocalPort 8000 -State Listen | % { Stop-Process -Id $_.OwningProcess -Force }`
- 无头自检：`py -X utf8 -m sim.sim`；回归：`py -X utf8 tests\ws_smoke.py`（普通脚本非 pytest，自己加 sys.path，无需先启动服务）。
- 批量实验：`py -X utf8 -m sim.experiment --policies off,gate --seeds 1,2,3`（ProcessPool，Windows 必须经 `__main__` 保护，现有实现已满足）。
- macOS/Linux：没有 `py`，用项目内 `.venv`（已 gitignore）：`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`，上面命令里的 `py` 换成 `.venv/bin/python`；8000 被别的进程占用时（先 `lsof -nP -iTCP:8000 -sTCP:LISTEN` 看清是谁，别误杀）用 `.venv/bin/python -X utf8 -c "from sim.server import main; main(8002)"`。
- 无 lint/typecheck/CI。前端 JS 检查：**UTF-8** 读取（`Get-Content -Raw -Encoding UTF8`）提取内联 `<script>` 后 `node --check`；GBK 读取会造成假语法错误。

## 架构
- `sim/` 不依赖 Web；`sim/server.py` 是唯一 Web 层：全局 `_state`（主仿真 + 对照 twin）、`_lock`、后台线程推进、WS 推快照/收控制，另有 `/analysis`、`/report.html`、`/export`、`/experiment/*`。
- `Simulation.tick`（`sim/sim.py`）：订单到达 → 移动/状态机（改道不瞬移）→ 派单 → 策略 tick → 60s 指标采样。**步长随阶段自适应**：高峰 0.5s / 闲时 2.0s。
- `Simulation.snapshot()` 的字段是与 `web/index.html` 的接口契约；robots/orders 是紧凑数组（`[id,x,y,state,dest,gx,gy,path_node_idx]`）。改名/删字段两边同步。
- 控制消息：`set_speed|pause|skip_idle|reset|set_params`；`set_params` 会重建主/对照仿真并解除暂停。
- 策略在 `sim/rebalance.py`：`off/nearest/zone/gate`，`gate` 为默认。**待命点必须在大门**（取餐发生处）——旧 `zone` 语义已证明无效，仅保留作对照。
- 负载定标在 `sim/orders.py:service_seconds()`：按"空驶去门 + 取送 + 两次交接"估容量，ρ 是晚高峰利用率基准。改地图/速度会改变实际负载。
- 预测 `sim/forecast.py`：近期指数衰减 + 每日 30 分钟时段曲线（跨天 EWMA）+ 15 分钟前瞻。参数 `half_life_min`、`profile_weight` 在 `Params`。
- 导出由 `sim/report.py` 生成，固定 5 个文件：`orders.csv`、`metrics.csv`、`analysis.json`、`结论分析.md`、`report.html`（测试断言顺序）。CSV 带 BOM。
- `sim/experiment.py` 是批量实验 CLI：同种子配对、多种子 95% CI、写入 `data/experiment_results.json`（data/ 已 gitignore）。服务端 `/experiment/run` 以子进程调用它。

## 陷阱
- `config.BUILDING_WEIGHTS`/`SHIFT_WEIGHTS` 是**需求真值**：只给 `orders.py` 生成订单、`insight()`/`report.py` 评估用；调度、预测不得读取（`Simulation.truth_weights` 是唯一评估入口）。
- 区域边界压在道路上（y=350 走廊）：`world.zone_of` 规定 `y<=350` 归北区、按 x 分东西。区域现在只用于地图展示；待命点在大门，别再按区域中心布点。
- 再平衡阈值 `_thresholds()` 是 P90 与空驶的平衡点（8%/5%、每轮 1 台）。调松会导致大门间反复搬运（曾把空驶拉到 850m/单）。
- 「跳过闲时」是 600× 真实快进，不是瞬移结算；不要恢复 `resolved_by=timejump` 的旧行为。
- 前端资源在 `web/vendor/`（ECharts 5.5 + Poppins/Lora 字体，均已提交），通过 `/vendor` 提供，要求离线可用；不要换运行时 CDN。Bootstrap 已移除，勿再引入。
- 布局是三栏正常文档流（左 KPI / 中地图 / 右控制），**用户明确拒绝悬浮面板遮挡地图**。视觉风格为 Anthropic 品牌配色（象牙 `#faf9f5`、墨 `#141413`、橙 `#d97757`、蓝 `#6a9bcc`、绿 `#788c5d`）+ Poppins/Lora。
- 图表在隐藏标签页初始化时宽度为 0，切页后必须 `chart.resize()`（现有切换逻辑已处理）。
- `requirements.txt` 必须含 `websockets`：缺失时 uvicorn 对 `/ws` 返回 404、页面一直断线，而 `ws_smoke` 用 TestClient 测不出来——改依赖后要用真实浏览器连一次。
- 地图画布由 `ResizeObserver` 跟随 `#stage` 尺寸重算，并按 `devicePixelRatio` 做 `setTransform`；机器人方阵打散后的位置存在 `S.robotPos`，绘制与悬停命中共用，别各算各的。

## 工作流
- 每批改动先验证（`ws_smoke` + 端点检查 + `node --check`），再作为新的本地 commit 提交；无 remote。
- UI 改动后重启服务并打开 http://127.0.0.1:8000 给用户看。
- `docs/GUIDE.md` 是面向用户的中文手册：增删页面参数、指标口径或图表时同步更新它（用户明确要求"小白也能看懂"）。
