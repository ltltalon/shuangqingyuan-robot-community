# AGENTS.md

小区配送机器人调度沙盘。Python 仿真核心 + FastAPI/WebSocket + 单页 Canvas/ECharts 前端。一个服务里有两套沙盘：
- **真实小区 · 门站制**（默认页 `/`，`sim/station.py`）：按双清苑真实总图运行，输出最后一公里配送耗时。真实地图已接入（用户要求）；真实订单流仍是合成的。
- **抽象网格 · 待命策略对照**（`/abstract`，`sim/sim.py`）：原 Demo 的闭环 + 配对实验，保持可用，不再扩展。

## 运行与验证（在仓库根目录）
- macOS/Linux：首次运行 `python3 -m venv .venv`、`.venv/bin/pip install -r requirements.txt`；以下使用 `.venv/bin/python`。Windows 用 `py` 替换它，保留 `-X utf8` 避免中文乱码。
- 启动：`.venv/bin/python -X utf8 -m sim.server` → http://127.0.0.1:8000；需要持续预览时后台运行。端口冲突先用 `lsof -nP -iTCP:8000 -sTCP:LISTEN` 确认进程，不要盲杀；可改用 `.venv/bin/python -X utf8 -c "from sim.server import main; main(8002)"`。
- 回归：`.venv/bin/python -X utf8 tests/ws_smoke.py`。这是普通脚本，不是 pytest；无需启动服务，覆盖两套沙盘的 WS 协议与控制（`/ws`、`/ws/abstract`）、门站仿真的分段自洽、车队测算（`sim.sizing` 与逐一扫描对照、`POST /site/size`，约 20 秒），以及 `/analysis`、`/report.html`、`/export`、实验状态端点，但不实际跑批量实验。脚本没有 `__main__` 保护，里面直接调 `size_fleet` 时必须 `workers=1`。
- 无头仿真：`.venv/bin/python -X utf8 -m sim.station`（真实小区，三档各跑一晚）；`.venv/bin/python -X utf8 -m sim.sim`（抽象沙盘，跑到第 2 天 19:30 并检查 KPI/导出）。
- 耗时模拟：`.venv/bin/python -X utf8 -m sim.lastmile`（约一分半钟，`--workers 1` 串行、`--no-sweep` 跳过车队扫描，`--out 路径/results.json` 改输出位置）→ `机器人设计/期中后深化/沙盘/results.json`；再 `.venv/bin/python -X utf8 -m sim.lastmile_report` 写《耗时模拟结论.md》和图 2–6（需要 matplotlib；`--no-figs` 只写结论）。图 1、图 1b 是真实页面截图，需另行用 headless Chrome 截。
- 车队测算：`.venv/bin/python -X utf8 -m sim.sizing --demand 150`（其它条件 `--set cap=3 --set road_speed=0.8`，`--json` 输出完整结果，`--seeds 5` 改种子数）。默认 10 个种子，需求 50–300 单/h 约 1–2.5 秒。
- 配对实验：`.venv/bin/python -X utf8 -m sim.experiment --policies off,gate --seeds 1,2,3`；`--workers 1` 可串行排查。输出 `data/experiment_results.json`（已 gitignore）；服务端以当前 Python 解释器的子进程调用此 CLI。保留 `__main__` 保护以支持 Windows ProcessPool。
- 无 lint/typecheck/CI 或前端构建链。内联 JS 语法检查（`web/abstract.html` 同理）：`node -e 'const fs=require("fs"),cp=require("child_process"); const s=fs.readFileSync("web/index.html","utf8"); for(const m of s.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)){if(m[1].trim())cp.execFileSync(process.execPath,["--check"],{input:m[1],stdio:["pipe","inherit","inherit"]});}'`（macOS/Linux）；PowerShell 提取脚本时必须 UTF-8 读取，避免 GBK 导致假语法错误。

## 架构
- 仿真核心不依赖 Web；`sim/server.py` 用 `_lock` 协调线程与请求。全局 `_site`（门站制 `StationSim`）服务 `/` + `/ws`；全局 `_state`（抽象主仿真 + 同参数/种子的对照 twin）服务 `/abstract` + `/ws/abstract`，且只在该页面有连接时推进。`reset`/`set_params` 重建仿真并解除暂停；抽象沙盘相同策略不建 twin。
- **必须通过 `sim.server.main()` 启动**：后台推进线程不在 FastAPI lifespan 中；直接 `uvicorn sim.server:app` 或 TestClient 只提供接口，不推进时钟。页面刷新不重置仿真。

### 真实小区 · 门站制
- 地图数据 `sim/maps/shuangqingyuan.json`：节点、道路边（`road`/`path`/`crowd`）、楼栋（轴线 + 进深 + 上路点 + 所属门）、四个门站，坐标是总图 `site_plan.jpg` 的像素；`world.load_site()` 按 `meters_per_px` 换算成米并按行驶时间预计算最短路。**比例尺 0.37 m/像素是估算值**（依据写在 JSON 的 `scale_note`），改它会改变所有耗时结论；`StationParams.scale` 是倍率。
- 楼栋分区（哪栋楼归哪个门）和四门份额是用户定的，不要改。
- `sim/config.py` 末尾的 `SITE_*` 常量和 `StationParams` 集中了全部门站参数，注释里标了来源：〔存量〕队友测算、〔汇报〕最终汇报稿、〔假设〕无实测。楼层、候梯、交付等都是假设，新增假设要同步写进 `lastmile.assumptions()` 和 `docs/GUIDE.md` A6。院内行驶速度默认 1.2 m/s 是用户设定（汇报稿 v9 写 0.8，不改）：`road_speed` 管主路、`path_speed` 管宅前路和沿楼那一段，页面一个输入框同时改两个；门区 0.3、单元内 0.5 不变。参数依据表在 `lastmile.parameter_basis()` 和 GUIDE A6 各有一份，要同步改，不要添加没核对过的引用。
- `StationSim.tick`（步长 1 s）：骑手到站 → 在途机器人推进 → 各门站补位 / 装舱 / 发车 → 每分钟采样 → 结束判定。订单流和楼内随机量在 `_generate()` 里用两个独立 RNG 预生成，只由 seed 与需求参数决定；换车队、舱数、备用车策略时订单完全相同（配对）。
- 默认参数是「自定义、100 单/h」（用户设定：真实需求未知，由使用者自己填）；默认车队 8 / 4 / 6 / 7 只是实时画面的起始车队。`level` 为 low / mid / high 时 `from_dict` 用队友那一档覆盖需求和车队，其它一律是 custom。批量模拟 `sim.lastmile` 显式写三档，不依赖默认值。
- 车队测算 `sim/sizing.py`：`size_fleet(params, seeds)` 返回四个门各要几台车。「够用」判据（每门、多种子合并：排队 P90 ≤ 120 秒且 19:30 积压平均 ≤ 2 单）只在 `sizing.is_adequate` 定义，`sim.lastmile` 的车队扫描也用它；`run_one` / `aggregate` 也在这里，两边共用。所需运营车数 = 从 1 台往上数第一个够用的车数，备用车不上线时每站另加 1 台。四个门不共用车、订单流不随车队变，所以一次仿真给四个门各设一个车数（`fleet_exact`，不受 1–40 台的页面限制）；先用每门 1 台量出单车最大运力定起点，再各门独立上下试，答案下方要连续确认到「明显不够」（指标超过判据 2 倍）才停，上限 60 台（超过报 `hit_limit`）。改搜索逻辑后要保证与逐一扫描一致（`ws_smoke` 有对照）。门的编号、名称、份额从地图读，不要写死。
- `POST /site/size`：请求体是 `StationParams` 的字段（都可省略；`fleet_*`、`seed` 不参与），另可带 `seeds`（个数或列表，最多 20）。超范围的值按 `from_dict` 夹取并在 `params` 里回显；不认识的字段、非数字返回 400，请求体不是 JSON 对象返回 422。服务端在线程池里起子进程 `python -m sim.sizing --stdin`（子进程自带进程池），不占事件循环、不拿 `_lock`、不动 `_site`；同时只跑一个，后到的请求排队（最多等 60 秒，否则 503）。返回字段见 `docs/GUIDE.md` A8，时间单位都是秒。
- 规则：每站 `slots=2` 台接单中；一单一舱，`cap` 满或收到第一单满 `max_wait_s` 即发车；多单按总行驶时间最短排序。备用车（每站 1 台）默认不上线，`spare_active` 才参与。
- 口径：总时长 = 到站 → 入户门外（`Order.door`），不含交付；完整周转 = 收到第一单 → 回站。批量结果只统计 18:00–19:30 到站的订单 / 发车的车次。`order_rows()` 的五段之和必须等于 total，`ws_smoke` 有断言。
- `/ws` 快照：robots 为 `[id,x,y,state,gate_idx,舱内单数,path_node_indices]`（米；节点索引对应 world 首包的 `node_ids`），state ∈ SPARE/IDLE/LOADING/OUT/INDOOR/BACK；修改需同步 `web/index.html` 与 `ws_smoke`。

### 抽象网格（旧）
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
- `机器人设计/期中后深化/沙盘/` 下的 `results.json`、结论和图 2–6 都是脚本生成物：改模型后重跑 `sim.lastmile` + `sim.lastmile_report`，不要手改数字。
- 地图画布由 `ResizeObserver` 跟随 `#stage` 尺寸重算，并按 `devicePixelRatio` 做 `setTransform`；机器人方阵打散后的位置存在 `S.robotPos`，绘制与悬停命中共用，别各算各的。

## 工作流
- 每批改动先验证（`ws_smoke` + 端点检查 + `node --check`），再作为新的本地 commit 提交；无 remote。
- UI 改动后重启服务并打开实际监听地址给用户看（默认 http://127.0.0.1:8000）。
- `docs/GUIDE.md` 是面向用户的中文手册：增删页面参数、指标口径或图表时同步更新它（用户明确要求"小白也能看懂"）。
- `docs/PLAN.md` 是抽象沙盘的历史设计（旧区域策略、默认规模等），当前行为以代码为准；§8 的真实地图接入点已由 `world.load_site()` 实现，真实订单流仍未接入。
- 只提交自己改的文件；仓库根目录和 `机器人设计/` 下有很多用户未跟踪的 pptx / pdf，不要 `git add`。
