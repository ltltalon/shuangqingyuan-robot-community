# 参考项目与借鉴点

上一会话调研（`机器人设计/早期实验/session.v4.jsonl` 第 1 轮）列出的现有项目，本 Demo 对应模块的借鉴关系。
Demo 原则：**借思路与评估口径，不引入运行时服务依赖**（单进程、本地打包前端资源）。

| Demo 模块 | 借鉴项目 | 借鉴了什么 | Demo 实现 | 真实版升级方向 |
|---|---|---|---|---|
| 需求预测 `sim/forecast.py` | [Michaelrobins938/demand-forecasting](https://github.com/Michaelrobins938/demand-forecasting)（Prophet/ARIMA/LSTM + H3 网格） | 时空网格化需求估计、冷启动先验、排序相关度评估 | 近期指数衰减 + 每日 30 分钟时段曲线（跨天 EWMA）+ 15 分钟前瞻 | 时段序列模型 / 时空图模型 |
| 再平衡 `sim/rebalance.py` | [DeepPool](https://www.cdl.uni-saarland.de/posters/poster316.pdf)、[i-Rebalance (AAAI'24)](https://paperswithcode.com/paper/i-rebalance-personalized-vehicle) | 供需份额驱动的空闲车辆 repositioning、开/关对照实验设计 | **大门待命**：按学到的大门份额布点；送完按「份额/距离」回门；回滞阈值防抖 | 优化 / 强化学习（MFRL） |
| 任务分配 `sim/dispatch.py` | [kefli](https://github.com/ipeglin/kefli)（CBAA/CBBA）、[alizangeneh/multi-agent-auction-task-allocation](https://github.com/alizangeneh/multi-agent-auction-task-allocation) | "成本评分函数 + 就近匹配"的分配范式 | 贪心最小空驶时间（CBBA 评分退化版），调度途中可打断接单 | 拍卖机制 / 匈牙利全局指派 / CBBA |
| 车队与分区架构 | [openTCS](https://github.com/opentcs/opentcs)、[Open-RMF](https://github.com/open-rmf/rmf)、[free_fleet](https://github.com/open-rmf/free_fleet) | 区域/点位概念、车辆状态机、订单全生命周期管理 | 大门待命区 + 五态状态机 + 订单五段生命周期日志 | 真实车队接入、路口交通管理 |
| 结论分析 `sim/report.py` / `sim/experiment.py` | demand-forecasting / MRTASim 等项目的评估章节 | 识别命中、排序相关（Kendall τ）、学习曲线、配对实验 | 订单流回放重建学习曲线；同种子配对 + 多种子 95% CI；自动生成 md/html 报告 | 与真实运营数据对比评估 |

## 评估口径（写进导出报告）

1. **到门时长**：下单 → 机器人抵达取餐大门（P50/P90）。这是待命策略的核心收益指标，比"送达时长"敏感得多（后者被门→楼配送段稀释）。
2. **热门楼识别**：学习排序 Top4 与真实热度 Top4 的命中数（真值仅用于生成订单，系统不可见）。
3. **排序相关度**：窗口热度排序 vs 真实热度排序的 Kendall τ，随样本积累应趋近 1。
4. **大门份额误差**：预测份额与真值份额的平均绝对误差。
5. **需求突变自适应时间**：τ 连续 5 个采样点 ≥ 0.7 所需时间（脚本化 `adaptation_seconds`）。
6. **代价指标**：空驶里程 / 单（去取餐 + 回场调度）与占用率；再平衡收益必须与代价同表评估。
7. **配对实验**：相同种子 = 完全相同的订单流；多种子聚合 + 95% 置信区间；剔除第 1 天午高峰冷启动。

## 前端资源

- ECharts 5.5（`web/vendor/echarts.min.js`）与 Poppins/Lora 字体（`web/vendor/fonts/`）**本地打包、随仓库提交**，需求离线可用。
- 视觉风格遵循 Anthropic 品牌规范（象牙 `#faf9f5` / 墨 `#141413` / 橙 `#d97757` / 蓝 `#6a9bcc` / 绿 `#788c5d`，标题 Poppins、正文 Lora）。
- 早期版本曾使用 Bootstrap 5（暗色）与零依赖 Canvas；现已统一为上述方案，旧描述作废。
