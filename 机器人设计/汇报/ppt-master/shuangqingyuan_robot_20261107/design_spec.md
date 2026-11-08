<!-- ppt-master-schema: design-spec/v1 -->
# 双清苑社区配送机器人汇报 - Design Spec

## I. Project Information

| Item | Value |
| --- | --- |
| Project Name | 双清苑社区配送机器人服务系统 · 阶段汇报 |
| Canvas Format | PPT 16:9 (ppt169), 1280 × 720 |
| Page Count | 16 |
| Primary Language | zh-CN |
| Target Audience | 建筑与自动化方向的老师：熟悉空间设计与机器人系统，但不了解双清苑现场和本项目细节 |
| Communication Intent | 先用问卷把居民需求讲清，再展示四座门站的节点设计与配送机器人，最后说明服务分区与调度思路，并交代下一步细化计划 |
| Desired Audience Outcome | 老师能看懂需求如何推出“四座门站 + 一车三用机器人”，认可节点与调度的逻辑，并就下一步细化给出意见 |
| Core Message / Ask / Action | 四个人行门各设一座双面门站：外侧骑手存件、居民取件，内侧机器人送到入户门外；同一台车按排班兼做随行与巡逻，按路网就近分区调度 |
| Delivery Context | 主要为主讲人现场汇报约 12 分钟，用 WPS 放映，不需要动画；次要为会后传阅 |
| Artifact Afterlife | 作为本阶段研究记录和后续细化设计的基线 |
| Reading Mode | presentation |
| Content Strategy | balanced default — 内容沿用 v0.4 汇报稿（删去原第 2 页“项目进度”），只做版式与图像升级；v3（2026-11-08）按用户反馈缩小字号、加大留白，新增 P12 机器人参数页，机器人按前期设计方案外廓 ≈500×600×1080 mm 重画 |
| Design Style | 留白建筑（custom：pyramid + swiss-minimal + photo-editorial） |
| AI Image Acquisition Path | host-native（浏览器中调用 ChatGPT 生图） |
| Generation Mode | continuous |
| Spec Refinement | disabled |
| Speaker Notes | enabled — final Stage-2 proactive policy |
| Custom Animations | disabled — final Stage-2 proactive policy（用户：ppt 不需要有动画） |
| Narration Audio | disabled — final Stage-2 proactive policy |
| Created Date | 2026-11-07 |

## II. Canvas Specification

| Property | Value |
| --- | --- |
| Format | PPT 16:9 |
| Dimensions | 1280 × 720 |
| viewBox | `0 0 1280 720` |
| Margins | left/right 80, top 52, bottom 40 |
| Content Area | x 80–1200, y 200–628（标题区 y 52–156，页脚 y 666–686） |

## III. Visual Theme

### Theme Style

- **Mode**: custom
- **Mode References**: pyramid
- **Mode Behavior**: 以 pyramid 为基底：每页标题写成判断句，先给结论再给证据；问卷两页用“图表 + 一句结论”，设计页用“一张主图 + 一句说明”，从需求一路推到门站、机器人与调度，最后收在下一步。
- **Visual style**: custom
- **Visual Style References**: swiss-minimal, photo-editorial
- **Visual Style Behavior**: swiss-minimal 负责 12 栏栅格、方角与大留白，photo-editorial 负责满版或半版真实照片和细线图注；页面只用发丝线和大块平面分区，不用卡片阴影，紫色只出现在关键数字、页码编号和一条强调线上。
- **Theme**: 白底建筑作品集 — 真实摄影 + 细线矢量图纸，深紫只做点睛
- **Tone**: 安静、精确、可信；文字极少，图先说话

### Color Scheme

| Role | HEX | Purpose |
| --- | --- | --- |
| Background | #FFFFFF | 全部页面底色 |
| Secondary background | #F5F4F2 | 大块平面分区、图纸底板、表格隔行 |
| Primary | #3B1F4A | 标题、图中主体线与主要色块 |
| Accent | #8A4FA3 | 关键数字、强调线、页码编号、机器人与路径高亮 |
| Secondary accent | #C8B7D2 | 次级数据、浅色区域、非强调柱 |
| Body text | #222222 | 正文与图注主文字 |
| Secondary text | #6E6A72 | 副标题、来源、页脚、次要标注 |
| Divider | #DCD8DE | 发丝线、边框、网格线 |

### AI Image Strategy

- **Image Rendering**: custom
- **Image Rendering References**: corporate-photo, minimalist-swiss
- **Image Rendering Behavior**: 以 corporate-photo 为摄影基底，minimalist-swiss 负责构图里的留白和水平线秩序；柔和漫射光、真实材质、轻微景深，色调偏中性冷灰，深紫与浅紫只作为环境中的小面积色彩呼应。
- **Visual**: 阴天柔光下的门站与机器人：白色和浅灰材质、干净的水平构图、真实材质纹理，紫色只在机器人灯带等小细节出现
- **Mood**: 像建筑事务所作品集里的竣工照片，安静、精确、可信

## IV. Typography System

### Font Plan

| Role | Character (Reference) | Primary | English if non-English | Fallback tail |
| --- | --- | --- | --- | --- |
| Title | 无衬线黑体，粗 | Microsoft YaHei | Times New Roman | PingFang SC, sans-serif |
| Body | 无衬线黑体，常规 | Microsoft YaHei | Times New Roman | PingFang SC, sans-serif |
| Display | 衬线数字（大号数字与编号） | Microsoft YaHei | Times New Roman | PingFang SC, serif |

- **Title stack**: "Times New Roman", "Microsoft YaHei", "PingFang SC", sans-serif
- **Body stack**: "Times New Roman", "Microsoft YaHei", "PingFang SC", sans-serif
- **Display stack**: "Times New Roman", "Microsoft YaHei", "PingFang SC", serif

### Font Size Hierarchy

| Purpose | Anchor Size (px) |
| --- | ---: |
| Body | 15 |
| Title | 30 |
| Subtitle | 16 |
| Annotation | 13 |
| Caption | 12 |
| Display | 44 |

v3 调整：用户反馈原字号过大、页面没有留白，整体下调约 40%；图中标注 12–13 px，栏目小标题 18 px 粗体。

## V. Layout Principles

### Deck-wide Direction

- **Hierarchy direction**: 左上眉题（章节编号 + 名称）→ 判断句标题 → 一句副标题 → 主图；视线从左上进入，停在主图
- **Composition tendency**: 12 栏栅格；设计页一张主图占满内容区或 8 栏 + 4 栏图注；问卷页三栏等宽，每栏“问题 → 图表 → 一句结论”；照片满版或半版出血，无圆角无阴影
- **Cross-page continuity**: 每页同一标题区位置、同一眉题与页脚（左来源、右页码）；同一套线宽（图纸 1–1.5 px，发丝线 1 px）与紫色强调规则；封面与门站效果页用同一张门站内侧照片呼应
- **Spacing posture**: open — 宁可留白，不加装饰
- **Spacing anchors**: page margin 80 · block gap 40 · column gutter 40–56 · corner radius 0 · body leading 1.4

## VI. Icon Usage Specification

- **Primary bundled library**: tabler-outline
- **Stroke Width**: 1.5

| Icon Path | Suitable Scenarios |
| --- | --- |

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Image pattern | Crop Policy | Acquire Via | Status | Reference | text_policy | page_role |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| photo_inside.png | 1536x1024 | 3:2 | 封面主视觉；P08 内侧视图 | Photography | 封面满版出血，左侧留出标题区；P08 半版 | adaptive | ai | Generated | 门站内侧（小区侧）实景：柜体沿边界，三个洞口中两台机器人背面朝镜头停靠、第三个洞口闸板关闭，右侧东墙前四台机器人背靠墙竖排充电、正面朝院内，地面停靠位标线，柜顶雨棚；后场无人；构图与 img/gen/cover.png 一致 | none | hero_page |
| photo_outside.png | 1536x1024 | 3:2 | P08 外侧视图 | Photography | 与 photo_inside 左右并置，同高 | adaptive | ai | Generated | 门站外侧（街道侧）实景：两翼外卖柜与各一块操作屏，中间三个洞口露出机器人屏幕和三个舱门（第三个闸板关闭），骑手在洞口前操作机器人屏幕放外卖，居民在柜格前取件，路边短停电动车，左侧人行门与门卫亭，柜体两端接原围栏；构图与 img/gen/outside.png 一致 | none | local |
| photo_loading.png | 1536x1024 | 3:2 | P09 骑手装车近景 | Photography | 右侧半版，与左侧立面图并置 | adaptive | ai | Generated | 洞口近景：骑手隔着洞口在机器人顶部屏幕上点选，屏幕下第一个小舱门侧开露出托盘，骑手正把外卖纸袋放入；洞口边框、顶部收起的卷帘、两侧柜格；背景浅色院内无人；构图与 img/gen/loading.png 一致 | none | local |
| photo_robot.png | 1024x1536 | 2:3 | P11 配送机器人产品照 | Photography | 左侧竖幅主图，右侧为三视图矢量 | adaptive | ai | Generated | 配送机器人 3/4 产品照：腰高低重心白色箱体约 0.5×0.6×1.08 m，正面从上到下为上倾屏幕、紫色灯带、两个并排小舱门、一个通宽大舱门，顶部小摄像头圆罩，四个小轮；上面小舱门半开露出托盘、杯托与饮料；浅灰无缝背景、地面柔和投影；与 img/gen/robot.png 造型一致 | none | local |
| photo_mode_delivery.png | 1024x1536 | 2:3 | P13 配送模式 | Photography | 四联竖幅第一格，与另两个模式同机位高度 | adaptive | ai | Generated | 住宅楼电梯厅/入户门外，同一台配送机器人正面朝住户，住户从弹开的上层小舱取出外卖袋；明亮柔光室内 | none | local |
| photo_mode_escort.png | 1024x1536 | 2:3 | P13 随行模式 | Photography | 四联竖幅第二格 | adaptive | ai | Generated | 社区步道白天，同一台机器人伴随一位老人慢行，大舱门半开露出购物袋；树与矮灌木，柔和阴天光 | none | local |
| photo_mode_patrol.png | 1024x1536 | 2:3 | P13 巡逻模式 | Photography | 四联竖幅第三格 | adaptive | ai | Generated | 傍晚蓝调时刻社区道路，同一台机器人独自巡逻，顶部摄像头圆罩亮淡紫光、屏幕显示简单盾牌图形，路灯光圈，远处住宅楼，无人 | none | local |
| photo_clean.png | 1024x1536 | 2:3 | P13 清扫车（沿用现有设计） | Photography | 四联竖幅第四格，以竖线与前三格分开 | adaptive | ai | Generated | 清扫机器人产品照，严格保持 img/gen/clean.png 的造型与 3/4 视角：圆角前车身、带屏幕的圆润头部与光环、后部翻盖箱体、四个大轮、前滚刷与两个侧刷、底部拖布盘；白色机身，原蓝色部件改为浅紫；浅灰无缝背景 | none | local |
| iso_system.png | 1536x1024 | 3:2 | P05 系统总览轴测图 | Illustration | 左侧主图，叠编号标记，右侧编号图例 | no-crop | ai | Generated | 轴测（约 50° 俯角、旋转 45°）真实质感渲染：沿斜轴从街道、柜体墙、机器人后场、社区道路到三层住宅楼（电梯与楼层剖切）；机器人为 0.5×0.6×1.08 m 腰高款；无文字；构图参考 gen3/iso_guide.png，生成后做白底校正与边缘渐隐 | none | local |
| site_plan.jpg | 1385x1600 | 0.87:1 | P02、P06 总平面底图 | Drawing | 竖幅底图，上叠矢量标注 | no-crop | user | Existing | 1021 汇报框架总平面（双清苑） | none | local |
| site_location.jpg | 999x705 | 1.42:1 | P02 区位图 | Drawing | 小幅插图，配图注 | adaptive | user | Existing | 1021 汇报框架区位图 | none | local |
| site_plan_heat.jpg | 1385x1600 | 0.87:1 | P14 分区与辐射范围底图 | Drawing | 左侧竖幅底图，上叠楼栋徽标 | adaptive | user | Existing | 由 site_plan.jpg 经脚本叠加各门站路网距离热力并去掉原楼号文字、右侧图例 | none | local |
| gate1_ne.jpg | 632x517 | 1.22:1 | P06 ① 东北口现状 | Photography | 小幅照片格，与其余三门同尺寸 | adaptive | user | Existing | 2026.11 调研现场照片 | none | local |
| gate3_sw.jpg | 632x517 | 1.22:1 | P06 ③ 西南口现状 | Photography | 小幅照片格 | adaptive | user | Existing | 2026.11 调研现场照片 | none | local |
| gate4_se.jpg | 632x517 | 1.22:1 | P06 ④ 东南口现状 | Photography | 小幅照片格 | adaptive | user | Existing | 2026.11 调研现场照片 | none | local |

v3 重生图：photo_inside / outside / loading / robot / mode_delivery / mode_escort / mode_patrol 按机器人真实尺度（顶部到成人髋部、肘部）和新正面（两个小舱并排）重新生成，参考图为按比例绘制的人与机器人三视图；photo_clean 不变。

## IX. Content Outline

### Part 1: 开场

#### Slide 01 - 封面

- **Audience move**: 不了解项目 → 一眼看到方案主体：门站 + 一车三用机器人
- **Relationships**: 主标题统领副标题；汇报信息三项并列
- **Composition**: 门站内侧照片满版出血，左侧白色渐隐区承载标题；无其他装饰
- **Cover impact**: 用真实质感的门站后场照片直接给出方案，标题即结论
- **Title**: 四座门站与一车三用的配送机器人
- **Core message**: 方案就是四座门站加一车三用的配送机器人
- **Content**:
  - 主标题：四座门站与一车三用的配送机器人
  - 副标题：双清苑社区配送机器人服务系统
  - 汇报人： / 指导老师： / 日期：（三项值留空，人工补充）
- **Images**: photo_inside.png

#### Slide 02 - 四个人行门

- **Audience move**: 不了解现场 → 知道外卖交接天然发生在四个人行门
- **Relationships**: 区位（四条道路围合）包含总平面；七个出入口分两类：①–④人行门 vs ⑤–⑦消防/车库口
- **Composition**: 左 7 栏总平面（四个人行门紫圈编号），右 5 栏区位小图 + 两行图例
- **Title**: 四个人行门，是外卖进入小区的必经节点
- **Core message**: 七个出入口中①–④是人行门，骑手只能在门口交接
- **Content**:
  - 副标题：七个出入口中①–④为人行门，骑手需换车或步行进入
  - 区位：八家东西线、双清路、大华电子厂中路、双清西一路围合
  - 图例：紫圈 人行门 · 灰圈 消防通道、车库口
  - 来源：1021 汇报框架（区位图、总平面）
- **Images**: site_plan.jpg, site_location.jpg

### Part 2: 一 · 问卷分析

#### Slide 03 - 送到哪里、送什么

- **Audience move**: 不知道居民要什么 → 接受“两种交付 + 独立舱 + 大小两种舱门”
- **Relationships**: 三个问题并列，各自由数据推出一条结论；三条结论合起来决定交付方式与舱门
- **Composition**: 三栏等宽：问题（题号）→ 图表 → 一句结论；结论用紫色细线隔开
- **Title**: 送到哪里、送什么，决定交付方式与舱门
- **Core message**: 家门口 79.5%、独立舱 74.1%、生鲜 83.6% 推出两种交付与大小两种舱
- **Content**:
  - 副标题：问卷 26 份（双清苑 4、跨地区 22），另访谈安保、物业、居委会
  - 送到哪里？Q16：家门口 79.5% · 本层电梯间 33.6% · 单元门口 9.1% · 社区指定点 9.1%；选指定点的 5 人全部希望配取件柜 → 在家：机器人送到入户门外；不在家：存门口外卖柜
  - 能接受一车多户吗？Q18：独立舱才接受 74.1% · 完全接受 25.9% → 不同住户不混舱，一单可占多个舱
  - 送什么、多重？Q11：生鲜果蔬 83.6% · 餐饮外卖 62.7% · 日用品 53.6% · 药品 24.1% · 鲜花蛋糕 18.6%；65.0% 单份 2–5 kg → 舱门只分大、小两种：大舱装生鲜、日用品，小舱装外卖
  - 来源：社区机器人服务体系调研问卷（2026.11），加权 = 双清苑 60% + 跨地区 40%
- **Visualization**: q16-bar（横向条形，4 类）· q18-donut（环形，2 类，中心大号 74.1%）· q11-bar（横向条形，5 类）
- **Native-ready**: q16-bar=yes; q18-donut=yes; q11-bar=yes

#### Slide 04 - 要什么服务、何时运行、担心什么

- **Audience move**: 知道送什么 → 接受“配送车兼巡查随行、清扫车独立”与运行规则
- **Relationships**: 三个问题并列，各推一条结论；Q8 从属于“担心什么”一栏
- **Composition**: 三栏等宽：Q3 条形 | Q4 时段热度表 | Q6 条形 + Q8 小条形；底部各一句结论
- **Title**: 服务、时段与顾虑，决定分工和运行规则
- **Core message**: 配送与清洁并列第一，巡查、随行由配送车错峰承担；居民先乘梯、低噪、集中充电
- **Content**:
  - 副标题：配送与清洁并列第一，巡查、随行由配送车错峰承担
  - 要哪些服务？Q3：物品配送 92.7% · 公共清洁 92.7% · 巡查与报修 74.1% · 辅助随行 60.9% · 垃圾转运 59.1% · 信息指引 51.8% · 交流陪伴 31.4% → 配送车兼做巡查、随行，清扫车独立
  - 什么时段可以运行？Q4 加权 %（行：巡查/随行/清洁；列：早高峰/午休/晚高峰/夜间/平峰）：巡查 16/35/18/35/54 · 随行 39/31/33/9/45 · 清洁 5/11/4/46/61；标出本方案采用时段（随行平峰、巡逻夜间、清扫平峰）；配送按订单运行 → 平峰随行 · 夜间巡逻 · 清扫在平峰
  - 担心什么？Q6：占用电梯 66.8% · 运行噪声 65.0% · 故障堵塞通道 59.1% · 丢失或错送 57.3% · 隐私与门禁 53.6%；Q8 充电存放：物业用房 55.5% · 单元门厅 16.4% → 居民先乘梯 · 低噪运行 · 异常回门卫；集中充电，不进单元门厅
  - 来源：同上
- **Visualization**: q3-bar（横向条形，7 类）· q4-table（3×5 文本表，单元格按数值深浅着色，采用时段加紫框）· q6-bar（横向条形，5 类）· q8-bar（横向条形，2 类）
- **Native-ready**: q3-bar=yes; q4-table=yes; q6-bar=yes; q8-bar=yes

### Part 3: 二 · 节点设计

#### Slide 05 - 系统总览轴测

- **Audience move**: 有了需求 → 一张轴测图看懂整个系统：街道、柜体、机器人后场、社区道路、楼栋
- **Relationships**: 沿一条斜轴依次为 外侧街道 → 柜体（代替围栏）→ 内侧机器人后场 → 社区道路 → 楼栋（乘梯、入户门外）；两种交付：不在家存柜（居民外侧自取）vs 在家机器人上门；同一台车一车三用
- **Composition**: 左侧 720×480 轴测图（真实质感渲染）叠 6 个编号标记；右侧编号图例（标题 + 一行说明）；右下三行结论（在家 / 不在家 / 一车三用）
- **Title**: 四座门站，两种交付，一车三用
- **Core message**: 柜体代替围栏：外侧人工存取，内侧由机器人送到入户门外
- **Content**:
  - 副标题：柜体代替围栏：外侧人工存取，内侧由机器人送到入户门外
  - ① 骑手装车：在洞口的机器人屏幕上选门牌号、舱型
  - ② 存柜取件：不在家：存入两翼外卖柜，居民外侧凭码取件（灰色标记）
  - ③ 机器人后场：装好出站，其余沿东墙充电候车
  - ④ 社区道路：机器人沿路前往楼栋
  - ⑤ 乘梯：居民先乘梯，机器人再上
  - ⑥ 入户门外：住户在机器人屏幕上输码取件
  - 在家：机器人送到入户门外 / 不在家：存柜，居民外侧自取 / 一车三用：配送 · 随行 · 巡逻
  - 脚注：示意：机器人约 1.08 m 高，到成人腰部；楼栋为示意
- **Images**: iso_system.png
- **Visualization**: 轴测示意图（定性结构，非数据图）

#### Slide 06 - 四座门站的位置

- **Audience move**: 理解单站 → 看到四门各一站、同一模块按现状适配
- **Relationships**: 四个门站并列，各对应一张现状照片；同一标准模块适配四门
- **Composition**: 中间总平面，四角四张现状照片（① 东北 右上、② 西北 左上、③ 西南 左下、④ 东南 右下）以细引线连到门位
- **Title**: 四个人行门各设一座门站
- **Core message**: 同一标准模块，按各门宽度与岗亭位置适配
- **Content**:
  - 副标题：同一标准模块，按各门宽度与岗亭位置适配
  - ① 东北口 · ② 西北口（照片留空，人工补充）· ③ 西南口 · ④ 东南口；门站 ①–④ 标在总平面上
  - 来源：总平面引自 1021 汇报框架；现状照片为 2026.11 调研
- **Images**: site_plan.jpg, gate1_ne.jpg, gate3_sw.jpg, gate4_se.jpg；② 西北口位置画一个与其余三张同尺寸的空白矢量框（浅灰底 + “② 西北口”标签），由用户在 PPT 中自行插入照片，不作为图片资源

#### Slide 07 - 门站平面

- **Audience move**: 看过位置 → 读懂门站内部分区：外侧存取、内侧机器人
- **Relationships**: 柜体（边界）分开外侧存取区与内侧机器人后场；三个洞口居中，停靠位正对洞口；充电候车位沿东墙竖排；门卫紧邻人行门，异常位从属于门卫
- **Composition**: 全宽平面图（矢量），上为街侧、下为院内；右侧东墙竖排充电；比例尺与尺度人；图例压在右上角
- **Title**: 外侧存取，内侧全部留给机器人
- **Core message**: 柜体代替原围栏作为边界，充电候车位沿东墙竖排
- **Content**:
  - 副标题：柜体代替原围栏作为边界，充电候车位沿东墙竖排
  - 平面要素：街侧（外）骑手短停 · 存取区（骑手存件、居民取件）· 原围栏 · 人行门 · 门卫 · 柜体（两翼外卖柜 + 柜体操作屏）· 洞口 1/2/3 · 停靠位（对准洞口）· 补位 · 充电候车（沿东墙竖排，背靠充电触点）· 异常位 · 机器人专用（居民不进入）· 小区内部道路 · 出站 / 回站
  - 尺度：0–1 m 比例尺，尺度人
- **Visualization**: 平面图（定性空间结构）

#### Slide 08 - 门站效果

- **Audience move**: 读过平面 → 看到建成后的真实样子
- **Relationships**: 外侧视图与内侧视图对照（同一门站的两面）
- **Composition**: 左右两张等高照片几乎铺满内容区，各一行图注
- **Title**: 街侧是一面取件墙，院内是机器人后场
- **Core message**: 外侧骑手与居民存取，内侧机器人停靠、补位与充电
- **Content**:
  - 副标题：外侧骑手与居民存取，内侧机器人停靠、补位与充电
  - 图注：外侧 · 街道视角 / 内侧 · 小区视角
- **Images**: photo_outside.png, photo_inside.png

#### Slide 09 - 外侧一面墙

- **Audience move**: 看到效果 → 理解洞口如何工作
- **Relationships**: 一面墙完成三件事（存件、取件、装车）；柜格由两翼柜体屏控制，装车由机器人自带屏幕控制；洞口四个状态依次推进
- **Composition**: 左 7 栏外立面（矢量，A–F 标注），右 5 栏装车近景照片；下方一行四格洞口状态
- **Title**: 一面墙完成存件、取件、装车
- **Core message**: 柜格用两翼操作屏，装车用机器人自带屏幕，闸板只在车停稳锁定后打开
- **Content**:
  - 副标题：柜格用两翼操作屏，装车用机器人屏幕，车停稳才开闸板
  - 立面标注：A 柜体操作屏（两翼各一）· B 小格 · 外卖 / 大格 · 生鲜、日用品 · C 洞口：机器人自带屏幕与舱门 · D 闸板（无车时关闭）· E 存件 · 取件 · F 雨棚；人物：居民、骑手
  - 洞口状态：① 无车 · 闸板关闭 → ② 车到位锁定 · 闸板打开，屏幕朝外 → ③ 在机器人屏幕上操作 · 选门牌号、舱型，放入 → ④ 装载完毕 · 闸板关闭，出站，下一台补位
- **Images**: photo_loading.png
- **Visualization**: 立面图 + 四格状态示意（定性）

#### Slide 10 - 一单的完整流程

- **Audience move**: 理解门站 → 看懂一单从骑手到户再回站的闭环与异常处理
- **Relationships**: 分流：骑手按用户备注判断在家/不在家；在家支路进入机器人一圈（洞口装载 → 出站、下一台补位 → 居民先乘梯、乘梯到户 → 入户门外交付、住户在屏幕输码 → 返程 → 充电候车）；不在家支路（柜体屏选格存入 → 系统发取件码 → 居民回家外侧凭码取件）；异常支路（无人取件/超时 → 机器人回门卫 → 停在异常位 → 保安取出转存外卖柜 → 居民回家外侧凭码取件）
- **Composition**: 三列泳道：左分流、中机器人一圈（环形）、右异常；全稿唯一流程图
- **Title**: 一单的完整流程
- **Core message**: 按备注分流，机器人一圈闭环，异常件回门卫转存外卖柜
- **Content**:
  - 副标题：按备注分流，机器人一圈闭环，异常件回门卫转存外卖柜
  - 节点文字见 Relationships
- **Visualization**: 流程图（定性）

#### Slide 11 - 配送机器人

- **Audience move**: 理解流程 → 认识机器人：每个部件做什么
- **Relationships**: 正面（摄像头、屏幕、灯带、两个并排小舱、大舱、底盘）服务装车与取件；背面（充电触点、把手与急停）服务充电与失能移离
- **Composition**: 左 3 栏竖幅产品照；中间正面、背面两视图（同比例矢量）配编号；右 3 栏编号图例，每项一行功能
- **Title**: 三个舱、一块屏，全部在同一面
- **Core message**: 腰高 1.08 m 的低重心分舱车：正面装车与取件，背面充电与移离
- **Content**:
  - 1 摄像头圆罩：巡逻取证、行进避障
  - 2 屏幕 · 上倾约 15°：骑手选门牌号与舱型，住户输码取件
  - 3 状态灯带：行进 / 交付 / 回站
  - 4 小舱 ×2 · 并排：外卖；一单一舱，凭码只开本舱
  - 5 大舱：生鲜、日用品；重物放低
  - 6 底盘与轮组：轮径约 220 mm，带悬挂，低速静音
  - 7 充电触点 · 背面：倒车靠东墙，自动对接充电
  - 8 把手与急停 · 背面：失能时就地停车，可手动推离
- **Images**: photo_robot.png
- **Visualization**: 正面、背面两视图（矢量，按外廓比例）

#### Slide 12 - 机器人参数

- **Audience move**: 认识部件 → 看懂尺度与动作范围
- **Relationships**: 立面：1.70 m 成人与机器人正面、侧面同比例，标外廓与舱位高度；俯视：车体、开舱范围、取件人站位、原地转向圆、失能时通行带
- **Composition**: 左半立面（人 + 正面 + 侧面 + 尺寸线）；右半俯视包络；底部一排四个关键参数
- **Title**: 按人和通道定尺度：腰高 1.08 m，占地 0.3 m²
- **Core message**: 外廓约 500 × 600 × 1080 mm；舱位高度、转向直径由外廓推算
- **Content**:
  - 外廓 500 × 600 × 1080 mm（取自前期《社区机器人设计方案》，概念值）
  - 屏幕 0.87–1.01 m · 小舱 0.56–0.83 m · 大舱 0.27–0.54 m
  - 原地转向直径 ≈ 780 mm（外廓对角线）
  - 开舱范围 ≤ 420 · 取件人站位 600 × 450 · 失能时留通行带（现场实测）
  - 限速三档 0.8 / 0.5 / 0.3 m/s（辅助 PRD）· 单舱载重按 5 kg 设计（Q12 单份 2–5 kg）
- **Visualization**: 尺度立面 + 俯视包络（矢量）

#### Slide 13 - 一车三用

- **Audience move**: 认识机器人 → 理解同一台车按排班切换三种任务，清扫车另设
- **Relationships**: 24 小时排班条决定模式；三种模式并列（配送、随行、巡逻），各配屏幕显示内容；清扫车与配送车分开
- **Composition**: 上方一条 24 h 排班细条；下方四联竖幅照片（配送、随行、巡逻 | 清扫），每张下一行屏幕显示文字
- **Title**: 同一台车按排班切换配送、随行、巡逻
- **Core message**: 外形不变，屏幕显示当前任务；清扫车沿用现有设计
- **Content**:
  - 副标题：外形不变，屏幕显示当前任务；清扫车沿用现有设计
  - 排班（0–24 h）：0–6 巡逻 · 轮流充电 / 午餐 全员配送 / 平峰 随行 + 配送 / 晚餐 全员配送 / 晚间 平峰配送 / 夜间 巡逻（时段边界沿用 v0.4 稿）
  - 屏幕显示：配送 · 门牌号 3-2-501 / 请输入取件码；随行 · 随行中 → 前往 16 号楼；巡逻 · 巡逻中 · 路线 3/8 · 异常即上报；清扫车 · 沿用现有设计
- **Images**: photo_mode_delivery.png, photo_mode_escort.png, photo_mode_patrol.png, photo_clean.png
- **Visualization**: 24 h 排班条（按时段绘制的定性日程带）

### Part 4: 三 · 辐射范围与调度

#### Slide 14 - 四站分区与辐射范围

- **Audience move**: 理解单车 → 看到四站各服务哪些楼、辐射范围多大
- **Relationships**: 每栋楼归一个门站（路网距离最近，22、23 号楼人工调整给西南口）；热力表示从各门站沿路网到达的快慢；四个分区并列
- **Composition**: 左侧总平面（裁去右侧空白）叠热力底色与楼栋编号徽标；右侧 2×2 四站楼栋数（大号数字）与楼号列表；右下角热力图例
- **Title**: 四站分区与辐射范围
- **Core message**: 按路网距离分区，22、23 号楼划给西南口；底色越深，机器人从门站出发到达越快
- **Content**:
  - 门站 ② 西北口 6 栋：2、3、4、10、11、12 号楼
  - 门站 ① 东北口 5 栋：5、6、7、8、9 号楼
  - 门站 ③ 西南口 6 栋：13、14、15、16、22、23 号楼
  - 门站 ④ 东南口 6 栋：17–21、24 号楼
  - 图例：辐射范围 近→远；色调 = 所属门站，深浅 = 路网距离
  - 依据：1021 汇报框架总平面，沿道路计算各楼到四站的距离；22、23 号楼按调整划入西南口；热力为路网距离示意，非实测
- **Images**: site_plan_heat.jpg
- **Visualization**: 路网距离热力（脚本由 site_plan.jpg 生成，pages 脚本 heat.py）；四站楼栋数（文本数字，不画图表）

#### Slide 15 - 调度两层

- **Audience move**: 看到分区 → 理解调度的两层结构
- **Relationships**: 排班层（按时段分配配送/随行/巡逻/充电比例）在上，订单层（谁来装、何时走、怎么走、回哪里四个决策）在下；订单层从属于排班层
- **Composition**: 上半排班层：六个时段的堆叠柱（比例示意）；下半订单层：四个编号决策横排
- **Title**: 排班层定车做什么，订单层定四件事
- **Core message**: 在调度沙盘基础上接入真实总图与门站流程
- **Content**:
  - 副标题：在调度沙盘基础上接入真实总图与门站流程
  - 排班层：按时段分配 配送 · 随行 · 巡逻 · 充电；时段 夜间 · 早间平峰 · 午餐 · 午后平峰 · 晚餐 · 晚间；柱高表示各模式占全站车辆的比例（沿用 v0.4 稿比例）
  - 订单层：1 谁来装（队首、电量够的车补位）· 2 何时走（满舱、等待到上限或顺路）· 3 怎么走（按楼栋顺路，居民先乘梯）· 4 回哪里（电量低充电，余缺跨站调拨）
  - 基础：调度沙盘（门站待命、按需求份额调拨）
- **Visualization**: 排班比例堆叠柱（示意比例，Data class: scenario）

### Part 5: 收尾

#### Slide 16 - 下一步

- **Audience move**: 理解方案 → 知道接下来细化什么，可给出意见
- **Relationships**: 五项细化设计并列，各配成果
- **Composition**: 五栏等宽，大号编号 01–05 + 名称 + 成果两行；大量留白
- **Closing impact**: 用五个编号把“接下来做什么”收束成清单
- **Title**: 接下来把门站、机器人、调度各做深一层
- **Core message**: 五项细化设计及其成果
- **Content**:
  - 副标题：五项细化设计及其成果
  - 01 门站：四门适配的平立剖 · 柜体、闸板、东墙充电
  - 02 机器人与交互：样机尺寸与屏幕界面 · 舱体按餐袋、生鲜袋实测
  - 03 楼内段：门禁、梯控与停靠 · 单元门、电梯、入户门外
  - 04 调度：四站分区与车数 · 真实总图路网，重写代码
  - 05 清扫：清扫路线与排班 · 与配送车错峰

## X. Speaker Notes Requirements

- **Generation**: enabled
- **Filename**: match each SVG filename under `notes/`
- **Content**: 沿用 v0.4 汇报稿（sources/shuangqingyuan_report.md）各页 Speaker Notes，按新页序重排；删除原第 2 页（项目进度）的备注；保留“备答”提示
- **Total duration**: 约 12 分钟
- **Notes style**: conversational
- **Presentation purpose**: 先用问卷把居民需求讲清，再展示四座门站的节点设计与配送机器人，最后说明服务分区与调度思路，并交代下一步细化计划
