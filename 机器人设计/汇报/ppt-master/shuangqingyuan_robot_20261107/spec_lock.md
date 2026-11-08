<!-- ppt-master-schema: spec-lock/v1 -->
# Execution Lock

## canvas
- viewBox: 0 0 1280 720
- format: PPT 16:9

## communication
- primary_language: zh-CN
- audience: 建筑与自动化方向的老师：熟悉空间设计与机器人系统，但不了解双清苑现场和本项目细节
- objective: 先讲清问卷需求，再展示四座门站与配送机器人，最后说明分区调度与下一步，使老师看懂需求如何推出“四座门站 + 一车三用机器人”并给出细化意见
- core_message: 四个人行门各设一座双面门站：外侧骑手存件、居民取件，内侧机器人送到入户门外；同一台车按排班兼做随行与巡逻，按路网就近分区调度

## mode
- mode: custom
- mode_references: pyramid
- mode_behavior: 以 pyramid 为基底：每页标题写成判断句，先给结论再给证据；问卷两页用“图表 + 一句结论”，设计页用“一张主图 + 一句说明”，从需求一路推到门站、机器人与调度，最后收在下一步。

## visual_style
- visual_style: custom
- visual_style_references: swiss-minimal, photo-editorial
- visual_style_behavior: swiss-minimal 负责 12 栏栅格、方角与大留白，photo-editorial 负责满版或半版真实照片和细线图注；页面只用发丝线和大块平面分区，不用卡片阴影，紫色只出现在关键数字、页码编号和一条强调线上。

## colors
- background: #FFFFFF
- secondary_bg: #F5F4F2
- primary: #3B1F4A
- accent: #8A4FA3
- secondary_accent: #C8B7D2
- body_text: #222222
- secondary_text: #6E6A72
- divider: #DCD8DE
- image_rendering: custom
- image_rendering_references: corporate-photo, minimalist-swiss
- image_rendering_behavior: 以 corporate-photo 为摄影基底，minimalist-swiss 负责构图里的留白和水平线秩序；柔和漫射光、真实材质、轻微景深，色调偏中性冷灰，深紫与浅紫只作为环境中的小面积色彩呼应。

## typography
- font_family: "Times New Roman", "Microsoft YaHei", "PingFang SC", sans-serif
- title_family: "Times New Roman", "Microsoft YaHei", "PingFang SC", sans-serif
- body_family: "Times New Roman", "Microsoft YaHei", "PingFang SC", sans-serif
- display_family: "Times New Roman", "Microsoft YaHei", "PingFang SC", serif
- body: 15
- title: 30
- subtitle: 16
- annotation: 13
- caption: 12
- display: 44

## icons
- library: tabler-outline
- stroke_width: 1.5
- inventory: none

## images
- photo_inside: images/photo_inside.png | source=ai | crop=adaptive
- photo_outside: images/photo_outside.png | source=ai | crop=adaptive
- photo_loading: images/photo_loading.png | source=ai | crop=adaptive
- photo_robot: images/photo_robot.png | source=ai | crop=adaptive
- photo_mode_delivery: images/photo_mode_delivery.png | source=ai | crop=adaptive
- photo_mode_escort: images/photo_mode_escort.png | source=ai | crop=adaptive
- photo_mode_patrol: images/photo_mode_patrol.png | source=ai | crop=adaptive
- photo_clean: images/photo_clean.png | source=ai | crop=adaptive
- iso_system: images/iso_system.png | source=ai | crop=no-crop
- site_plan: images/site_plan.jpg | source=user | crop=no-crop
- site_plan_heat: images/site_plan_heat.jpg | source=user | crop=adaptive
- site_location: images/site_location.jpg | source=user | crop=adaptive
- gate1_ne: images/gate1_ne.jpg | source=user | crop=adaptive
- gate3_sw: images/gate3_sw.jpg | source=user | crop=adaptive
- gate4_se: images/gate4_se.jpg | source=user | crop=adaptive

## page_rhythm
- P01: anchor
- P02: breathing
- P03: dense
- P04: dense
- P05: anchor
- P06: dense
- P07: dense
- P08: breathing
- P09: dense
- P10: dense
- P11: anchor
- P12: dense
- P13: dense
- P14: dense
- P15: dense
- P16: breathing

## pptx_structure
- mode: flat

## forbidden
- `mask`, `<style>`, `class`, external CSS, `<foreignObject>`, `textPath`, `@font-face`, `<animate*>`, `<set>`, `<script>` / event attributes, `<iframe>`
- HTML named entities in text; write typography as raw Unicode and escape XML reserved characters
- ppt不需要有动画 (user)
- 画面不要太繁杂 (user)
- 图中不出现任何文字或标志 (user)
