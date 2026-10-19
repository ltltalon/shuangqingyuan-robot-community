# AGENTS.md

小区配送机器人调度沙盘（Demo）。Python 仿真核心 + FastAPI/WebSocket + 单页 Canvas 前端。范围：**只做闭环跑通 + 可视化**；真实地图/路线/订单属于第二阶段（docs/PLAN.md §8），除非用户要求，否则不要实现。

## 环境 / 命令（Windows + PowerShell）
- 这台机器上 `python` 不在 PATH 里，要用 `py`（Python 3.14）。
- 凡是会打印中文的命令都加 `-X utf8`，否则控制台输出是乱码。
- 启动服务：`py -X utf8 -m sim.server` → http://127.0.0.1:8000（只绑定 127.0.0.1，端口写死为 8000）。要用后台方式运行；重启前先杀掉占用 8000 端口的进程：
  `Get-NetTCPConnection -LocalPort 8000 -State Listen | % { Stop-Process -Id $_.OwningProcess -Force }`
- 无头冒烟测试（不启动 Web）：`py -X utf8 -m sim.sim`（跑 6 个仿真小时，打印指标、洞察和导出大小）。
- 回归测试：`py -X utf8 tests\ws_smoke.py`（普通脚本，不是 pytest；会自己把仓库根目录加入 sys.path；要用 httpx/TestClient；不需要先启动服务）。
- 没有 lint、typecheck 和 CI。前端 JS 检查方法：用 **UTF-8** 读取方式（`Get-Content -Raw -Encoding UTF8`）取出 `web/index.html` 里的内联 `<script>`，再执行 `node --check`；默认的 GBK 读取会造成假的语法错误。

## 架构要点
- `sim/` 不能 import Web 代码；`sim/server.py` 是唯一的 Web 层（一个全局 `Simulation` 实例、`_lock`、后台线程负责推进时间、WS 负责推送快照和接收控制消息，另有 `GET /export`）。
- 每个 tick 的闭环在 `Simulation.tick`（`sim/sim.py`）里：订单 → 移动/状态机 → 派单 → 再平衡 → 预测更新 → 每 60 仿真秒记录一次指标。
- `Simulation.snapshot()` 返回的字段是和 `web/index.html` 之间的接口约定。改名或删除字段时，两边要同步修改。
- WS 控制消息的 `type`：`set_speed|pause|rebalance|skip_idle|reset`。开关类消息是*切换*当前状态，不是直接设置。
- `config.BUILDING_RATES` 是**真实需求（ground truth）**：只能由 `orders.py` 用来生成订单，并由 `insight()` 和 `sim/report.py` 用来做评估。调度、预测、再平衡都不能读它。
- 导出的 zip 由 `sim/report.py` 生成，文件固定为：`orders.csv`、`metrics.csv`、`analysis.json`、`结论分析.md`。测试会断言这个顺序。CSV 带 BOM 写出，方便 Excel 打开。

## 陷阱
- 区域边界正好落在道路上（y=350 那条走廊）。`world.zone_of` 规定 `y<=350` 属于北区，用 x 坐标区分西/东。待命点和楼门必须严格落在所属区域内部，否则供需统计会悄悄算错（这个 bug 以前出过）。
- 路网改动后，最短路径会在 import 时由 Floyd–Warshall 预先计算好；节点或边必须在 `world.py` 的模块级定义。
- 「跳过闲时」（默认开启）会让时间直接跳到下一个高峰，同时把在途和排队中的订单就地结算（`resolved_by=timejump`）。测仿真时长或订单数的测试要考虑这一点。
- 修改 `BUILDING_RATES` 会改变负载。按 20 台机器人校准时，系统要保持在负载之内，否则不会有空闲机器人可供再平衡，再平衡就看不出效果。
- 前端依赖放在 `web/vendor/` 里（Bootstrap 5.3、Bootstrap Icons、ECharts 5.5），通过 `/vendor` 提供，也会提交进仓库。不要换成运行时 CDN（要求离线可用）。docs/REFERENCES.md 里写的"零依赖前端"已经过时。
- 前端布局刻意采用三栏正常文档流（左栏、地图、右栏）。用户明确拒绝过悬浮面板压在地图上的做法。

## 工作流
- 用户希望每一批改动都**先验证**（冒烟测试 + 服务端点检查），再作为一个新的本地 git commit 提交；没有 remote。做完 UI 改动后，要重启服务并用浏览器打开 http://127.0.0.1:8000 给用户看。
