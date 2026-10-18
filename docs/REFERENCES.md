# 参考项目与借鉴点

上一会话调研（session.v4.jsonl 第 1 轮）列出的现有项目，本 Demo 对应模块的借鉴关系如下。
Demo 原则：**只借思路与评估口径，不引入外部依赖**（单进程、零依赖前端）。

| Demo 模块 | 借鉴项目 | 借鉴了什么 | Demo 实现（最简替身） | 真实版升级方向 |
|---|---|---|---|---|
| 需求预测 `sim/forecast.py` | [Michaelrobins938/demand-forecasting](https://github.com/Michaelrobins938/demand-forecasting)（Prophet/ARIMA/LSTM + H3 网格） | 时空网格化需求估计 + 冷启动先验 + 排序相关度评估口径 | 滑动 2h 窗口计数 + 均匀先验 | 时段序列模型 / 时空图模型 |
| 再平衡 `sim/rebalance.py` | [DeepPool](https://www.cdl.uni-saarland.de/posters/poster316.pdf)、[i-Rebalance (AAAI'24)](https://paperswithcode.com/paper/i-rebalance-personalized-vehicle) | 供需份额驱动的空闲车辆 repositioning、开/关对照实验设计 | 区域供需份额 + 最大余数分配 + 待命点 | 优化 / 强化学习（MFRL） |
| 任务分配 `sim/dispatch.py` | [kefli](https://github.com/ipeglin/kefli)（CBAA/CBBA）、[alizangeneh/multi-agent-auction-task-allocation](https://github.com/alizangeneh/multi-agent-auction-task-allocation) | "成本评分函数 + 就近匹配"的任务分配范式 | 贪心最小服务时间（CBBA 评分的退化版） | 拍卖机制 / 匈牙利全局指派 / CBBA |
| 车队与分区架构 | [openTCS](https://github.com/opentcs/opentcs)、[Open-RMF](https://github.com/open-rmf/rmf)、[free_fleet](https://github.com/open-rmf/free_fleet) | 区域/点位概念、车辆状态机、任务全生命周期管理 | 三区域 + 待命点 + 五态状态机 + 订单全生命周期日志 | 真实车队接入、路口交通管理 |
| 结论分析 `sim/report.py` | demand-forecasting / MRTASim 等项目的评估章节 | 识别命中率、排序相关度（Kendall τ）、学习曲线 | orders_log 回放重建学习过程 → 自动生成结论报告 | 与真实运营数据对比评估 |

## 评估口径（写进导出报告）

1. **热门楼识别**：学习排序 Top4 与真实热度 Top4 的命中数（真值仅用于生成订单，系统不可见）。
2. **排序相关度**：窗口热度排序 vs 真实热度排序的 Kendall τ，随样本积累应趋近 1——这是"样本数动态调整分布"的量化证据。
3. **供需偏差**：各区域 |当前机器人数 − 期望机器人数| 的均值，再平衡开/关分段对比。
4. **再平衡效果**：开/关两段各自累计的平均等待与平均响应，输出改善百分比。
