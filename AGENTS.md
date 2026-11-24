# AGENTS.md

小区配送机器人调度沙盘。Python 仿真核心 + FastAPI/WebSocket + 单页 Canvas/ECharts 前端。一个服务里有两套沙盘：
- **真实小区 · 门站制**（默认页 `/`，`sim/station.py`）：按双清苑 CAD 总图运行（真实轮廓、路网、单元门、层数、户数）。页面的任务是「设几个条件 → 算出四个门站各要几台机器人 → 说明原因 → 演示」，不是盯着一堆实时指标看。真实订单流仍是合成的（按户数分配），外卖量由使用者自己填。
- **抽象网格 · 待命策略对照**（`/abstract`，`sim/sim.py`）：原 Demo 的闭环 + 配对实验，保持可用，不再扩展。

## 运行与验证（在仓库根目录）
- macOS/Linux：首次运行 `python3 -m venv .venv`、`.venv/bin/pip install -r requirements.txt`；以下使用 `.venv/bin/python`。Windows 用 `py` 替换它，保留 `-X utf8` 避免中文乱码。
- 启动：`.venv/bin/python -X utf8 -m sim.server` → http://127.0.0.1:8000；需要持续预览时后台运行。端口冲突先用 `lsof -nP -iTCP:8000 -sTCP:LISTEN` 确认进程，不要盲杀；可改用 `.venv/bin/python -X utf8 -c "from sim.server import main; main(8002)"`。
- 回归：`.venv/bin/python -X utf8 tests/ws_smoke.py`。这是普通脚本，不是 pytest；无需启动服务，覆盖两套沙盘的 WS 协议与控制（`/ws`、`/ws/abstract`）、门站仿真的分段自洽、CAD 地图的约束（轮廓、单元、户数份额、不接单的楼、连通）、订单落点与配对、车队测算（`sim.sizing` 与逐一扫描对照、`POST /site/size`，约 20 秒）、`/guide`、三维画面要用的东西（楼栋分段 `segments`、`/static/scene3d.js` 导出 `createScene3D`、`/static/models.json`、`/static/models/…`、`/vendor/three/…`，页面里的 import map 和「平面 | 三维」切换），以及 `/analysis`、`/report.html`、`/export`、实验状态端点，但不实际跑批量实验。脚本没有 `__main__` 保护，里面直接调 `size_fleet` 时必须 `workers=1`。它不执行页面里的 JS：改了 `web/index.html` 要用真实浏览器看一遍（见「工作流」）。
- 无头仿真：`.venv/bin/python -X utf8 -m sim.station`（真实小区，三档各跑一晚）；`.venv/bin/python -X utf8 -m sim.sim`（抽象沙盘，跑到第 2 天 19:30 并检查 KPI/导出）。
- 耗时模拟：`.venv/bin/python -X utf8 -m sim.lastmile`（约两分半钟；`--workers 1` 串行、`--no-sweep` 跳过车队扫描、`--no-scan` 跳过需求—车数扫描、`--scan-demands 50,75,…` 改扫描网格，`--out 路径/results.json` 改输出位置）→ `机器人设计/期中后深化/沙盘/results.json`；再 `.venv/bin/python -X utf8 -m sim.lastmile_report` 写《耗时模拟结论.md》和图 2–7b（PNG + 同名 SVG；需要 matplotlib；`--no-figs` 只写结论，`--no-svg` 只出 PNG）。图 1、图 1b 是真实页面截图，需另行用 headless Chrome 截。
- 车队测算：`.venv/bin/python -X utf8 -m sim.sizing --demand 150`（其它条件 `--set cap=3 --set road_speed=0.8`，`--json` 输出完整结果，`--seeds 5` 改种子数）。默认 10 个种子，需求 50–300 单/h 约 1–2.5 秒。
- 配对实验：`.venv/bin/python -X utf8 -m sim.experiment --policies off,gate --seeds 1,2,3`；`--workers 1` 可串行排查。输出 `data/experiment_results.json`（已 gitignore）；服务端以当前 Python 解释器的子进程调用此 CLI。保留 `__main__` 保护以支持 Windows ProcessPool。
- 无 lint/typecheck/CI 或前端构建链。内联 JS 语法检查（`web/abstract.html`、`web/guide.html` 同理；跳过 `type="importmap"`，那是 JSON）：`node -e 'const fs=require("fs"),cp=require("child_process"); const s=fs.readFileSync("web/index.html","utf8"); for(const m of s.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)){if(/importmap/.test(m[1]))continue; if(m[2].trim())cp.execFileSync(process.execPath,["--check"],{input:m[2],stdio:["pipe","inherit","inherit"]});}'`（macOS/Linux）；PowerShell 提取脚本时必须 UTF-8 读取，避免 GBK 导致假语法错误。三维画面的 ES 模块：`node --input-type=module --check < web/scene3d.js`（PowerShell：`Get-Content web/scene3d.js -Raw -Encoding UTF8 | node --input-type=module --check`）。**不要用 `node --check web/scene3d.js`**：Node 22 对带 `import`/`export` 的 `.js` 文件会静默通过，语法错了也不报。

## 架构
- 仿真核心不依赖 Web；`sim/server.py` 用 `_lock` 协调线程与请求。全局 `_site`（门站制 `StationSim`）服务 `/` + `/ws`；全局 `_state`（抽象主仿真 + 同参数/种子的对照 twin）服务 `/abstract` + `/ws/abstract`，且只在该页面有连接时推进。`reset`/`set_params` 重建仿真并解除暂停；抽象沙盘相同策略不建 twin。
- **必须通过 `sim.server.main()` 启动**：后台推进线程不在 FastAPI lifespan 中；直接 `uvicorn sim.server:app` 或 TestClient 只提供接口，不推进时钟。页面刷新不重置仿真：`/` 打开时用服务端正在演示的条件填表单并自动测算一次，只有测算出的 `live_params` 与正在演示的参数不同才发 `set_params`。
- 静态文件只开四处，不是整个 `web/`：`/vendor`（`web/vendor/`）、`/static/scene3d.js`（`web/scene3d.js`，三维画面的 ES 模块）、`/static/models/…`（`web/models/`，可选的 `robot.glb` / `station.glb` 和四个门的设计模型 `gates.json` + `gates/*.glb`，要求见该目录 README；没有就返回 404，页面用内置的简化形状）、`/static/models.json`（`sim/server.py` 的 `MODEL_FILES` 这三个文件在不在，三维画面先问它）。后三处带 `Cache-Control: no-cache`，改了文件刷新页面就生效；`sim/server.py` 给 `.js` 固定了 JavaScript 的 MIME 类型（浏览器不执行类型不对的模块），`.glb` 是 `model/gltf-binary`。world 首包（`SiteMap.static()`）里给三维画面的数据：`buildings[].segments`（厘米精度）、`backdrop.redline / control`，其余沿用二维画面已有的字段。
- `_site` 是全局唯一的一份演示，所有打开 `/` 的窗口共用。页面发现演示参数与自己的测算结果不一致时只提示，由人点按钮对齐；不要改成自动抢回（两个窗口会互相重置）。

### 真实小区 · 门站制
- 地图 `sim/maps/shuangqingyuan.json` 是**生成物，不要手改**。流水线：`机器人设计/基础资料/双清苑总平面图.dwg`（用户未纳入版本管理）→（`tools/dwg_extract.mjs`，离线一次性，Node + 仓库外装的 `@mlightcad/libredwg-web`，用法见脚本头）→ `sim/maps/src/shuangqingyuan_dwg.json` →（`tools/build_site_map.py` + 人工判断 `sim/maps/src/overrides.json`）→ 地图、`sim/maps/src/核对表.md`、`preview/*.png`。要改地图就改 `overrides.json`（每条带 why），再跑 `.venv/bin/python -X utf8 tools/build_site_map.py`（`--no-preview` 不出图），然后重跑 `ws_smoke` 和批量模拟。不要用 GUI 程序打开 DWG。
- 地图单位是米（`units:"m"`、`meters_per_px:1.0`，CAD 实测，不是估算），y 朝下。内容：节点、道路边（`road`/`path`/`crowd`，按路缘间距分类）、四个门（`share` 到站份额、`share_planned` 队友规划权重、`households`）、楼栋（`poly` 轮廓、`axis`、`node` 上路点、`gate`、`orders`、`floors`、`households`、`units`）、`backdrop`（围墙 / 绿地 / 路缘 / 城市道路线稿，只给画面用）。每个单元 `units[i]`：`pos` 单元门、`floors`、`per_floor`、`households`、`foot`（单元门在最近道路中心线上的垂足）、`setback`（单元门到 foot）、`off`（上路点沿中心线到 foot 的里程，带正负号）。每栋楼（含 14、24 号）另有 `segments: [{poly, floors}]`：按层数分的段，**只给三维画面把楼拉高用，模拟不读**；各单元层数相同的楼整栋一段，不等高的 6 栋（2、4、5、6、11、19 号）由 `build_site_map.building_segments()` 用垂直于轴线的直线切开（切在 CAD 两段轮廓的接缝上；11、19 号楼图上是一整圈，位置写在 `overrides.json` 的 `segment_cuts`），`poly` 是厘米精度、不重复收尾点的简单多边形，`check_contract` 有硬性检查，结果见核对表第九节。`world.load_site()` 读它并按行驶时间预计算最短路；不给 `speeds` 就用 `config.SITE_SPEEDS`。`StationParams.scale` 是后台的整体缩放倍率（默认 1.0 = 真实尺寸），页面不提供。
- **用户定的，不要改**：楼栋分区（哪栋楼归哪个门）；四门到站份额 = 片区户数 ÷ 全小区户数（脚本算，不是手填；队友的规划权重 35/13/22/30 只留在 `share_planned` 作对照，任何代码都不得使用）；订单在门内按各楼户数、楼内按各单元户数分配，楼层在所在单元的实际层数内均匀抽取；14 号楼（无户数）和 24 号楼（幼儿园）`orders=false`，不接单但留在地图和片区里；7 栋推算层数（2、3、11、12、13、14、15 号楼）和 16 号楼 170 户照用。`build_site_map.check_contract` 对分区、份额、接单楼栋的单元数据有硬性检查。
- 行驶时间模型（`StationSim._leg` / `_depart`）：门站 ↔ 楼 = 路网上门节点 ↔ 上路点的最快时间 + (|off| + setback) ÷ 宅前路速度；不同楼之间两端各加一次；同一栋楼的两个单元之间 = |off 之差| ÷ 宅前路速度。每栋楼只有一个上路点，朝门一侧的单元会被算成先到上路点再折回（按户数加权平均单程多走约 19 m，最大 83 m，见核对表第八节）；要消除它得把各单元的垂足做成路网节点，属于改图结构，先问用户。
- `sim/config.py` 末尾的 `SITE_*` 常量和 `StationParams` 集中了全部门站参数，注释里标了来源：〔存量〕队友测算、〔汇报〕最终汇报稿、〔假设〕无实测。候梯、交付等楼内时间都是假设，新增假设要同步写进 `lastmile.assumptions()` 和 `docs/GUIDE.md` A6；路程、退距、楼层、户数来自地图〔CAD〕，不是假设（`StationParams.floors` 只是某个单元缺层数时的备用值，现在用不到）。院内行驶速度默认 1.2 m/s 是用户设定（汇报稿 v9 写 0.8，不改）：`road_speed` 管主路、`path_speed` 管宅前路和沿楼那一段，页面一个输入框同时改两个；门区 0.3、单元内 0.5 不变。参数依据表在 `lastmile.parameter_basis()` 和 GUIDE A6 各有一份，要同步改，不要添加没核对过的引用。
- `StationSim.tick`（步长 1 s）：骑手到站 → 在途机器人推进 → 各门站补位 / 装舱 / 发车 → 每分钟采样 → 结束判定。订单流和楼内随机量在 `_generate()` 里用两个独立 RNG 预生成（`rng_a`：到站时刻、门、楼栋；`rng_b`：单元、楼层、无人在家、候梯、停靠、交付），只由 seed、需求和楼内参数决定；换车队、舱数、行驶速度、备用车策略时订单完全相同（配对，`ws_smoke` 有断言）。
- 默认参数是「自定义、100 单/h」（用户设定：真实需求未知，由使用者自己填）；默认车队 8 / 4 / 6 / 7 只是实时画面的起始车队。`level` 为 low / mid / high 时 `from_dict` 用队友那一档覆盖需求和车队，其它一律是 custom。批量模拟 `sim.lastmile` 显式写三档，不依赖默认值。
- 车队测算 `sim/sizing.py`：`size_fleet(params, seeds)` 返回四个门各要几台车。「够用」判据（每门、多种子合并：排队 P90 ≤ 120 秒且 19:30 积压平均 ≤ 2 单）只在 `sizing.is_adequate` 定义，`sim.lastmile` 的车队扫描也用它；`run_one` / `aggregate` 也在这里，两边共用。所需运营车数 = 从 1 台往上数第一个够用的车数，备用车不上线时每站另加 1 台。四个门不共用车、订单流不随车队变，所以一次仿真给四个门各设一个车数（`fleet_exact`，不受 `from_dict` 的车数上限限制）；先用每门 1 台量出单车最大运力定起点，再各门独立上下试，答案下方要连续确认到「明显不够」（指标超过判据 2 倍）才停，上限 60 台（超过报 `hit_limit`）。改搜索逻辑后要保证与逐一扫描一致（`ws_smoke` 有对照）。门的编号、名称、份额从地图读，不要写死。队友的低 / 中 / 高三档车队是按规划权重分到各门的，和按户数的到站份额不一致（西北门最紧），三档只作对照。
- `POST /site/size`：请求体是 `StationParams` 的字段（都可省略；`fleet_*`、`seed` 不参与），另可带 `seeds`（个数或列表，最多 20）。超范围的值按 `from_dict` 夹取并在 `params` 里回显；不认识的字段、非数字返回 400，请求体不是 JSON 对象返回 422。服务端在线程池里起子进程 `python -m sim.sizing --stdin`（子进程自带进程池），不占事件循环、不拿 `_lock`、不动 `_site`；同时只跑一个，后到的请求排队（最多等 60 秒，否则 503）。返回字段见 `docs/GUIDE.md` A8，时间单位都是秒。
- 规则：每站 `slots=2` 台接单中；一单一舱，`cap` 满或收到第一单满 `max_wait_s` 即发车；多单按总行驶时间最短排序。备用车（每站 1 台）默认不上线，`spare_active` 才参与。
- 口径：总时长 = 到站 → 入户门外（`Order.door`），不含交付；完整周转 = 收到第一单 → 回站。批量结果只统计 18:00–19:30 到站的订单 / 发车的车次。`order_rows()` 的五段之和必须等于 total，`ws_smoke` 有断言。
- `/ws` 快照：robots 为 `[id,x,y,state,gate_idx,舱内单数,path_node_indices]`（米；节点索引对应 world 首包的 `node_ids`），state ∈ SPARE/IDLE/LOADING/OUT/INDOOR/BACK；修改需同步 `web/index.html` 与 `ws_smoke`。页面只用 robots、`gates[].queue/fleet/operating`、buildings、`created/delivered/waiting`、`params`、`hour/t/phase/paused/finished/speed`；快照里的 `kpi`、`assumed`、`state_counts` 和各门的分段指标页面已不显示（`ws_smoke` 仍断言它们存在）。
- `/ws` 的 `set_params` 把每门车数夹在 1–`config.SITE_FLEET_MAX`（61 = `sizing.SIZE_MAX` 60 台出车 + 1 台备用），保证测算出的车队能原样演示；改 `SIZE_MAX` 要同步改它（`ws_smoke` 有断言）。

### 页面 `web/index.html`（四步单页）
- 从上往下：开头一句话 +「它模拟什么」四格 → 第一步设定条件（外卖量 / 每台几单 / 速度，折叠的「更多假设」）→ 第二步结果（共需几台 + 四个门 + 一张小表）→ 第三步为什么（一句总结 + 四点 + 每门一张「少一台会怎样」小图）→ 第四步演示（地图、图例、时间轴；顶栏「平面 | 三维」切换，三维时多一行视角按钮，见下一节）→ 页脚（假设、使用手册 `/guide`、`/lastmile/results` 下载、`/abstract`）。这个结构是用户批准的：不要加回实时 KPI 栏、车队状态条、各门指标卡、大表格或标签页。
- 第二、三步的数全部来自一次 `POST /site/size` 的返回（`renderResult` / `renderWhy`），页面不自己算指标；一个速度输入同时写 `road_speed` 和 `path_speed`。算完用返回的 `live_params` 让演示换成同一支车队。队友三档（world 首包的 `levels`）只借用外卖量做三个快捷按钮，不用它的车队。
- 状态都要有着落：计算中、条件改了没重算（结果变灰并提示，不把旧数当现数）、输入越界（页面先拦，不发请求）、400 / 503 / 504 / 连不上、`hit_limit`（红底说明超出范围）、WS 断开、一晚送完、演示与结果不一致。
- **文字规则（用户定，严格）**：读者是第一次接触这个项目的人。页面上不出现 P50 / P90 / 周转 / 运力 / 样本 / 积压峰值 / 接单位 / 种子 / 档位，改说它的意思（「九成订单在 X 分钟内送到」「一趟来回」「排队等车的外卖」）；不用 初期 / 试点 / 首期 / 试走；不加英文副标题。每个数都要有新手看得懂的名字，要一段话才能解释的数不放页面。页面源码的注释里也别写这些词（接口字段名如 `queue_p90` 除外），方便 grep 自查。
- `/guide` 由 `web/guide.html` 在浏览器里把 `docs/GUIDE.md`（`/guide.md`）排成网页，自带一个只认手册现有写法的小解析器（标题、段落、列表、表格、引用、代码块、加粗、行内代码、链接）；手册里用别的 Markdown 写法前先看它认不认。

### 三维画面 `web/scene3d.js`
- 第四步顶栏「平面 | 三维」切换，选择记在 `localStorage` 的 `sqy-view`（读写包 try/catch）。第一次切到三维才 `import("/static/scene3d.js")`，three.js 由 `<head>` 里的 import map 解析；平面图下一个 three.js 文件都不请求。没有 WebGL 2、或模块载入失败：`#note3d` 给一句白话说明，留在平面图。三维时多一栏 `.viewbar`（俯视 / 斜视 / 复位、楼体半透明；下面单占一行的是「跟车看一趟」按钮和一句说明），都在文档流里，不浮在地图上。
- 页面和三维画面只通过工厂返回的对象打交道：`createScene3D(container, world, { STATE, GATE_COLOR, font, onUserMove, onFollow })` → `update(snap)`、`setVisible(bool)`、`resize()`、`setRoutes(bool)`、`setGhost(bool)`、`setView("top" | "oblique" | "reset")`、`pick(x, y)`、`setHover(h)`、`follow(id | null)`、`dispose()`、`ready`（第一帧画完）。`onUserMove` 只在真的拖动（按住移动超过 4 像素）或滚轮缩放时调用，单击不算。`pick` 返回和平面图 `hitTest` 同样的 `{ r }` / `{ g, gi }` / `{ b }`，悬停提示的文字只在 `tipHtml()` 一处。`_debug` 只给自动化检查用（镜头、控制器、状态计数、屏幕坐标）。两种画面共用 `#stage`、控制、三个数、时间轴、图例和 `#chkPath`；切回平面不销毁三维，只停画。
- 坐标：地图米制，x 朝东、y 朝南；三维里是 (x, 高度, y)，北是 −z。住宅楼高 = `floors × 2.9`，按 `segments` 分段拉高，段与段的公共墙只做高出相邻段的部分；红砖贴图和窗都在代码里画（一张贴图 = 一层楼高），uv 按墙长和高度给，不拉伸。14、24 号楼和配套建筑是浅色体块；配套建筑没有层数，高度是示意（商业 12.6 m，其余 7.2 m），有路穿过的体块首层让出通道（东北门）。
- 要和平面图一起改的：状态颜色 `STATE`、门的颜色 `GATE_COLOR`（页面传进去）；门站排车顺序 LOADING → IDLE → SPARE、列数 `max(3, ceil(√车数))`（`layoutTargets` 对应 `layoutRobots`；有设计模型的门三维里列数可在 2–5 之间挑，见下）；楼内的机器人停在单元门外、同一个门的并排；`tipHtml`。快照里 robots 的字段改了，`layoutTargets` 要同步改。
- 机器人的放大倍数跟着镜头到观察点的距离走（`robotMag`）：300 m 以外 5 倍，30 m（跟车）约 1.5 倍，中间按距离的对数过渡，平时和跟车都一样；脚下状态色圆环按每台车到镜头的距离放大，保证至少约 16 像素。车上几单、楼上未送达、门牌是固定像素大小的 Sprite。两帧快照之间沿路网插值（中间经过的节点取上一帧的 path），时长按实测的快照间隔，不越过目标。
- 绘制按需：只有三维可见、页面在前台、第四步在视口里（IntersectionObserver）时才跑 rAF，而且只在镜头在动、插值没走完、快照变了时重画；像素比上限 2。阴影 `renderer.shadowMap.autoUpdate = false`，静态场景变了（门站亭子挪位、半透明开关、模型载入）才设 `needsUpdate`；机器人不投影。PCFSoftShadowMap 在 r185 已废弃（会出警告），用 PCFShadowMap + `shadow.radius`。
- 地面各层靠真实高差分开（常量 `LV`，相邻层至少约 5 cm，镜头近裁剪面 3 m），**不要用 `polygonOffsetFactor`**：远看时它按斜率折成半米以上的深度，曾把整片草地盖在铺地下面。只在贴在面上的窗、门、地面文字上用少量 `polygonOffsetUnits`。
- 镜头：OrbitControls，距离 60–900 m，镜头仰角 8°–85°，观察点每帧夹在用地范围内（y = 0），平移贴地面（`screenSpacePanning = false`）。滚轮只在三维画布上缩放，不滚页面。
- 跟车（第四步「跟车看一趟」，或在三维里点一台车）：`follow(id)` 把镜头放在车身后约 30 m、仰角 25°，每帧用 `1 - e^(−dt·k)` 平滑（转向更慢）；车和镜头之间隔着楼（含配套建筑、门的落地实体）时把镜头拉近；树冠挡在镜头和车之间、或离镜头不到 10 m 的树暂时缩成 0 藏起来（`cutFollowTrees`，带回差，不重画阴影图），镜头移开、不跟了就放回。只在跟车时把最近距离放到 6 m、滚轮改调跟车距离（12–120 m），不夹观察点；结束后飞回斜视全景，最近距离等动画走完再恢复。离开过门站又回到 IDLE / LOADING（一趟跑完）、车 id 消失、快照时间倒退（重新开始、换条件）时自动结束；拖动、换视角、切回平面也结束。阶段和几号楼都从快照推（OUT 时路线最后一个节点 = 该楼上路点，INDOOR 位置 = 单元门；楼前那一小段路线为空，沿用上一次的楼），不改 WS 协议。`onFollow(info)` 约每秒一次、换阶段立刻报，字段见 `followInfo` 的注释；页面只把它写成一句话（`followText`），放在视角那一栏单独一行。播放速度大家共用，跟车从不自动改速度，太快时只给「调到 5 倍速看」按钮。
- 可选模型：先 `GET /static/models.json`，文件在才用 GLTFLoader 取（直接试探会在控制台留一条 404），按内置形状的占地自动缩放；材质名带 `body` 的部分按状态着色。
- 四个门的设计模型 `web/models/gates/{NE,NW,SW,SE}.glb` + 清单 `web/models/gates.json`（字段含义在清单的 `notes` 里）是 `tools/gate_models.py` 从《双清苑门站1124.3dm》（`机器人设计/期中后深化/`，用户未纳入版本管理，只用 rhino3dm 读，不要用 GUI 程序打开）离线生成的，**不要手改**；重跑：`~/.cache/gate-tools/bin/python -X utf8 tools/gate_models.py`（rhino3dm 装在仓库外的 venv，见脚本头）。门站设备（三机 / 六机门站、备用架）网格太大没导出，清单 `equipment` 记的是从设计里量出的方盒尺寸。地图的门站点（`overrides.json` 的 `station`）已按设计改到设备中心，平面图门站方框跟着走（东北门在门廊西拱里，东南门在驿站房里）；门站点只影响画面，不影响测算。
- 三维里怎么用它（`loadGates` / `addGateModel`，第一帧画完才取，约 2 MB）：模型整体抬高 `GATE_LIFT` 0.03 m（模型铺装顶面到 0.064 m，和小区铺地、草地、路缘、路面、门区都错开 5 cm 以上，逐个三角形核对过；小区的路、门区、草地从模型底下穿过的地方盖住模型铺装）。有模型的门：藏起内置门柱横梁和小亭子；门牌抬到附近实体顶上 1.5 m（东北门挪到 12.25 m 高的门廊正中上方，其余门的模型不到 4 m，门牌照旧）；`equipment` 按原尺寸画成方盒（金属 / 柜体 / 顶棚三种材质，顶棚外沿一圈门的颜色，`in_glb` 的不重画）；`solids` 和 `equipment` 进 `obstacleScore`，车位仍是格子、机器人不进设备泊位，由 `layoutModelled` 在门站周围 ±26 m 找空地（不压实体、设备、楼、路，不出小区，和门站之间不隔围墙，不放到门站朝街一侧，列数在 2–5 里挑；东南门近处放不下，车位在门区路对面约 28 m 处）；≥ 6 m 高、≥ 30 m² 的实体（东北门门廊）把「1号楼商业中心」体块正对它的那一段切掉（`buildDecor`，只有那一段整个在门廊宽度内才切，切掉 27.5 × 8.4 m），门廊跟着「楼体半透明」一起透明；设计里的乔木用画面的圆冠树按清单 `trees` 的树高种上，落在实体、设备、车位上的程序树藏起来（`hideTrees`）；落地、高过 2.5 m 的实体做成方盒加进跟车的挡镜头判断。模拟里车在门节点（街边）装外卖、出发、回来，车位却在门里：`padHold` 让刚出发的车先留在车位上，模拟里离「路上离车位最近的点」还剩多远，画面上就离那一点多远时才从车位开过去；回来的车开过那一点就停进车位，等模拟里开到门口（车位离路超过 25 m 不处理，只对有模型的门）。没有清单、清单或某个 GLB 读不了：那个门保持内置的样子，不报错。西南门的车库坡道下到 −2.5 m，被底座盖住，不处理。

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
- three.js 也在 `web/vendor/three/`（**0.185.1 / r185**，npm 包原样复制：`three.module.min.js` + 它引入的 `three.core.min.js`，`addons/` 下是 OrbitControls、GLTFLoader（连同它引入的 BufferGeometryUtils、SkeletonUtils）、Line2 一组；清单见该目录 README）。页面必须先声明 import map：`{"imports": {"three": "/vendor/three/three.module.min.js", "three/addons/": "/vendor/three/addons/"}}`，同样要求离线可用、不走 CDN。0.186 起 npm 包不再带 `*.min.js`，升级前先看清楚。用 headless Chrome 截三维画面时**不要带 `--disable-gpu`**（WebGL 建不出来）：`--headless=new` 单独用即可（本机走 ANGLE Metal），要软件渲染就再加 `--enable-unsafe-swiftshader`。
- 真实小区页面保持「四步单页」的正常文档流（见上）；抽象沙盘页保持三栏（左 KPI / 中地图 / 右控制）。用户明确拒绝悬浮面板遮挡地图：图例、控制、提示条都放在地图旁边或上方的文档流里，只有悬停提示框可以浮在地图上。沿用现有 Anthropic 配色与 Poppins/Lora。
- 图表在隐藏的容器里初始化时宽度为 0，显示后必须 `chart.resize()`（抽象沙盘的切页逻辑已处理）。真实小区页面的小图在结果到达、容器可见时才创建，窗口尺寸变化时对 `S.charts` 统一 resize；重算前先 `dispose` 旧图。
- `requirements.txt` 必须含 `websockets`：缺失时 uvicorn 对 `/ws` 返回 404、页面一直断线，而 `ws_smoke` 用 TestClient 测不出来——改依赖后要用真实浏览器连一次。
- `机器人设计/期中后深化/沙盘/` 下的 `results.json`、结论和图 2–7b 都是脚本生成物：改模型后重跑 `sim.lastmile` + `sim.lastmile_report`，不要手改数字。
- `results.json` 除 `meta / scenarios / sweep / fitted_fleet / whatif` 外还有：`demand_scan`（需求 × 速度 / 舱数 → 各门所需车数，每个点在子进程里串行调用 `size_fleet(workers=1)`，不嵌套进程池；`checks` 记录它和逐台扫描的对照）、`seed_ci`（各方案每个种子的均值及其 95% t 区间）、`fleet_robustness`（前一半 / 后一半 / 留一法重算的车数）、`criterion`（够用判据）。新增内容只能加新的顶层键，已有键的结构不要动。
- 《耗时模拟结论.md》的结构是：一、一句话结论；二、要点；三、怎么读这些数；四节起是附录。章节编号集中在 `lastmile_report.SEC`，正文里的数字全部从 results.json 算出，不要写死；图 7 / 7b 来自 `demand_scan`。
- `lastmile.fleet_by_seed_subsets()` 为了快，自己按 `aggregate` 的口径重算了「够用」（排队 P90、19:30 积压先四舍五入到 0.1 再判）；全种子的结果会和 `fitted_fleet` 核对，对不上直接报错。改 `sizing.aggregate` 的口径时要同步改它。
- 地图画布由 `ResizeObserver` 跟随 `#stage` 尺寸重算，并按 `devicePixelRatio` 做 `setTransform`；机器人方阵打散后的位置存在 `S.robotPos`，绘制与悬停命中共用，别各算各的。门站方框的列数随该门车数变（`layoutRobots`），并夹在画布内。
- CSS 类名别和状态类撞车：连接状态用 `.chip.live`，所以地图两栏叫 `.livegrid`（曾因叫 `.live` 把顶栏的状态标签撑宽）。
- 真实小区页的底图（CAD 线稿、路面、路名）画在离屏画布上（`staticLayer()`），只在窗口或取景变化时重画；`drawStatic()` 通过全局 `ctx` 画图，调用时 `ctx` 被临时换成离屏 context。取景范围由 `fitView()` 从地图数据（用地边界、门、门站、路名位置）算，不要写死偏移。楼栋、单元门、机器人每帧重画。

## 工作流
- 每批改动先验证（`ws_smoke` + 端点检查 + `node --check`），再作为新的本地 commit 提交。远程仓库 `origin` 是 GitHub 私有仓库 `ltltalon/shuangqingyuan-robot-community`，**只在用户要求时推送**。
- 本仓库用 GitHub 账号 `ltltalon`：本机 `.git/config` 里设了提交身份（noreply 邮箱）和取凭据的方式，`git push` / `git pull` 自动用它。本机 `gh` 的默认账号是另一个，在这里跑 `gh`（建 PR、看仓库等）要加前缀 `GH_TOKEN="$(gh auth token -h github.com -u ltltalon)"`；不要用 `gh auth switch` 改默认账号（其他仓库要用）。
- UI 改动后重启服务并打开实际监听地址给用户看（默认 http://127.0.0.1:8000）。真实小区页面改动后至少用真实浏览器过一遍：自动测算出结果、改条件重算、1440 和 900 宽都没有横向滚动条、控制台没有报错；页面上的台数要和 `sim.sizing` 同条件的输出一致。改了 `web/scene3d.js` 还要切到三维看一遍（headless Chrome 不带 `--disable-gpu`）：默认斜视、俯视、门站近景、半透明，控制台没有错误和警告（three.js 的废弃警告也算）。
- `docs/GUIDE.md` 是面向用户的中文手册，页面上的「使用手册」（`/guide`）打开的就是它：增删页面参数、指标口径或图表时同步更新它（用户明确要求"小白也能看懂"）。
- `docs/PLAN.md` 是抽象沙盘的历史设计（旧区域策略、默认规模等），当前行为以代码为准；§8 的真实地图接入点已由 `world.load_site()` 实现，真实订单流仍未接入。
- 只提交自己改的文件；`机器人设计/` 下有很多用户未跟踪的 pptx / pdf / mp4 / dwg / 问卷结果，不要 `git add`。
- 仓库根目录只放程序和说明（`sim/`、`web/`、`tools/`、`tests/`、`docs/`、README、AGENTS、requirements）；课程资料按阶段放在 `机器人设计/`（基础资料 / 早期实验 / 现场调研 / 问卷结果 / 机器人形态 / 汇报 / 期中后深化，说明见 `机器人设计/README.md`），新资料也放进去，不要散放在根目录。旧版本放各自的 `历史版本/`。`机器人设计/期中后深化/沙盘/` 是代码写死的输出位置（`sim/lastmile.py` 的 `OUT_DIR`、`sim/server.py` 的 `LASTMILE_FILE`），不要挪。
