# 生图提示词记录

- 工具：ChatGPT 网页版 ·「创建图像」· 模型 GPT-6（生成时的默认最新模型）
- 生成日期：2026-11-03
- 上限：全部生成（含重试）不超过 15 张；下表逐张计数
- 一致性做法：每款机器人单独开一个对话，先出主视图，再在同一对话里基于上一张改出状态图与场景图
- 所有图片均为 AI 概念图，外观为原创设计，不含任何厂商标识；原型参照见 `../现场调研/1028/双清苑社区配送机器人_PRD.html`（擎朗 BUTLERBOT W3、普渡 FlashBot Max）

| # | 文件 | 机型 | 用途 | 结果 |
|---|---|---|---|---|
| 1 | `images/01_delivery_hero.png` | SQY-D1 到户配送款 | 产品主视图 | 一次通过 |
| 2 | `images/02_delivery_states.png` | SQY-D1 到户配送款 | 四种工作状态 | 一次通过 |
| 3 | `images/03_delivery_scene.png` | SQY-D1 到户配送款 | 红砖步道场景 | 一次通过 |
| 4 | `images/04_patrol_hero.png` | SQY-P1 巡检安防款 | 产品主视图 | 一次通过（应急舱生成在侧面，说明书按“侧后应急舱”描述） |
| 5 | `images/05_patrol_states.png` | SQY-P1 巡检安防款 | 四种工作状态 | 一次通过 |
| 6 | `images/06_patrol_scene.png` | SQY-P1 巡检安防款 | 夜间消防通道场景 | 一次通过 |
| 7 | `images/07_care_hero.png` | SQY-C1 适老关怀款 | 产品主视图 | 一次通过（抽屉实际约 380–530 mm，说明书参数已按图修正） |
| 8 | `images/08_care_states.png` | SQY-C1 适老关怀款 | 四种工作状态 | 一次通过 |
| 9 | `images/09_care_scene.png` | SQY-C1 适老关怀款（v0.2 改为随行关怀款） | 户门口送药场景 | 一次通过 |
| 10 | `images/10_clean_hero.png` | SQY-S1 社区清扫款（v0.2 新增） | 产品主视图 | 一次通过（机身偏长，参数按图取 L = 860 mm） |
| 11 | `images/11_clean_states.png` | SQY-S1 社区清扫款 | 四种工作状态 | 一次通过 |
| 12 | `images/12_clean_scene.png` | SQY-S1 社区清扫款 | 红砖步道扫落叶场景 | 一次通过 |

合计 **12 张**（上限 15 张，无重试）。所有图片尺寸 1536 × 1024 PNG。

## 提示词原文

### #1 · 到户配送款 · 产品主视图

```
Photorealistic industrial-design product render of an ORIGINAL community last-mile delivery robot (no logos, no brand names, no text anywhere). Design language inspired by indoor hotel delivery robots: an upright rounded capsule-shaped column with stacked compartments, but make it sturdier for outdoor brick paths. Proportions: 500 mm wide, 600 mm long, 1080 mm tall. Body: matte warm-white shell with terracotta orange (#d97757) accent bands; three stacked independent compartments with rounded-rectangle doors and slim handles; the lowest door has a tiny snowflake pictogram (cold chain), the middle door a tiny steam pictogram (insulated hot food). Head: a slightly tilted 10-inch rounded display showing a minimal friendly face (two blue dot eyes); a thin 360-degree LED light ring under the head glowing soft blue. Base: chunky chassis with four large 220 mm soft rubber tires with tread and visible independent suspension, black rubber bumper strip, small front lidar window and cliff sensors. 3/4 front view, seamless warm ivory studio background (#faf9f5), soft contact shadow, premium consumer product photography, crisp detail, landscape 3:2.
```

### #2 · 到户配送款 · 状态图（同一对话，接 #1）

```
Generate a new image: a product STATE SHEET of the exact same robot from the previous image (identical shape, proportions, warm-white and terracotta colors, three compartments, head display, LED ring, wheels and suspension). Show four identical copies standing evenly spaced in one row, straight front view, on the same seamless warm ivory background, same soft studio lighting. Each copy shows a different working state ONLY through the head screen and the LED ring color: (1) Standby / ready to load: LED ring soft green, screen shows a green check-mark pictogram. (2) Driving: LED ring blue, screen shows the friendly blue dot eyes looking forward. (3) Yielding / waiting for the elevator: LED ring amber, screen shows an amber pause pictogram (two vertical bars). (4) Arrived, waiting for pickup: LED ring orange, the top compartment door is open showing a paper takeaway bag inside, screen shows an orange unlocked-padlock pictogram. No text, no letters, no numbers, no labels anywhere. Wide landscape 3:2.
```

### #3 · 到户配送款 · 场景图（同一对话，接 #2）

```
Generate a new image: the exact same delivery robot (identical design to the previous images, LED ring glowing blue, screen showing the blue dot eyes) driving along a narrow red-brick pedestrian path inside an older Chinese residential community from the 1990s: six-storey red-brick and beige apartment blocks, mature trees, a row of parked bicycles and electric scooters along one side of the path, a unit entrance door with a small ramp in the background, a resident walking past at a respectful distance. Late afternoon warm sunlight, realistic architectural photography, eye-level camera about 1.2 m high, shallow depth of field, the robot sharp and occupying about one third of the frame. No text, no signs with readable words, no logos. Landscape 3:2.
```

### #4 · 巡检安防款 · 产品主视图（新对话）

```
Photorealistic industrial-design product render of an ORIGINAL residential-community security patrol robot (no logos, no brand names, no text anywhere). It belongs to the same product family as a capsule-shaped community delivery robot: rounded upright column body with large corner radii, a slightly tilted rounded head display, a thin 360-degree LED light ring under the head, chunky chassis with four large soft rubber tires and visible independent suspension. Differences for patrol duty: deep slate blue-grey (#3b4a5c) matte shell with light-grey and soft white accent bands; lower and wider stance for stability: body 540 mm wide, 650 mm long, 980 mm tall, plus a slim telescopic sensor mast rising from the top to 1450 mm total height, carrying a dark glass 360-degree camera dome and a small soft-white LED floodlight; no stacked cargo compartments, instead a smooth front panel with two speaker grilles and a thermal camera window, and one small rear hatch for an emergency kit marked with a simple heart pictogram; 250 mm tires with deeper all-terrain tread; the head display shows a blue radar-sweep pictogram; the LED ring glows blue. 3/4 front view, seamless warm ivory studio background (#faf9f5), soft contact shadow, premium consumer product photography, crisp detail, landscape 3:2.
```

### #5 · 巡检安防款 · 状态图（同一对话，接 #4）

```
Generate a new image: a product STATE SHEET of the exact same patrol robot from the previous image (identical shape, proportions, slate blue-grey colors, telescopic mast with camera dome and floodlight, head display, LED ring, front panel, side hatch, all-terrain wheels). Show four identical copies standing evenly spaced in one row, straight front view, on the same seamless warm ivory background, same soft studio lighting. Each copy shows a different working state through the head screen, the LED ring and the mast light: (1) Patrolling: LED ring blue, screen shows the blue radar-sweep pictogram, mast at mid height. (2) Anomaly detected: LED ring amber, screen shows an amber warning-triangle pictogram, mast fully raised. (3) Night escort lighting: LED ring soft white, mast fully raised with the floodlight on casting a warm white beam forward, screen shows a white crescent-moon pictogram. (4) Charging: LED ring cyan, mast fully retracted, robot parked on a low flat charging pad, screen shows a cyan battery pictogram with a lightning bolt. No text, no letters, no numbers, no labels anywhere. Wide landscape 3:2.
```

### #6 · 巡检安防款 · 场景图（同一对话，接 #5）

```
Generate a new image: the exact same patrol robot (identical design to the previous images) at night inside an older Chinese residential community: it has stopped beside a fire-access lane that is blocked by several parked electric scooters and bicycles; its mast is fully raised, the camera dome pointing at the blocked lane, the small floodlight casting a soft white beam on the scooters, the LED ring glowing amber and the head screen showing the amber warning-triangle pictogram. Background: six-storey red-brick apartment blocks with a few lit windows, a dim street lamp, wet red-brick pavement with subtle reflections, a painted yellow no-parking hatch on the ground (no words). Cinematic but realistic night photography, cool blue ambient light with warm accents, eye-level camera, the robot sharp and occupying about one third of the frame. No text, no readable signs, no logos, no people. Landscape 3:2.
```

### #7 · 适老关怀款 · 产品主视图（新对话）

```
Photorealistic industrial-design product render of an ORIGINAL elderly-care companion and medicine-delivery robot for residential communities (no logos, no brand names, no text anywhere). It belongs to the same product family as a capsule-shaped community delivery robot: rounded upright column body with large corner radii, a slightly tilted rounded head display, a thin 360-degree LED light ring under the head, four-wheel chassis with suspension. Differences for senior care: softer, friendlier and lower: 480 mm wide, 560 mm long, 950 mm tall; matte ivory-white shell with sage green (#788c5d) accents and a warm light-grey fabric-textured front panel with a hidden speaker; a large 13-inch display angled upward at seated eye level showing a big, warm, smiling face; a padded sage-green handrail ring wrapping around the upper body just below the display; a large round red emergency call button on top of the head (no text or symbols on it); one lockable drawer at mid-height (about 700 mm) marked with a simple pill pictogram; the LED ring glows soft green; the wheels are fully enclosed by a rounded body skirt so no wheel or suspension is exposed. 3/4 front view, seamless warm ivory studio background (#faf9f5), soft contact shadow, premium consumer product photography, crisp detail, landscape 3:2.
```

### #8 · 适老关怀款 · 状态图（同一对话，接 #7）

```
Generate a new image: a product STATE SHEET of the exact same care robot from the previous image (identical shape, proportions, ivory-white and sage-green colors, fabric front panel, handrail ring, pill drawer, red top button, large display, LED ring, enclosed skirt). Show four identical copies standing evenly spaced in one row, straight front view, on the same seamless warm ivory background, same soft studio lighting. Each copy shows a different working state through the screen, the LED ring and small physical changes: (1) Companion standby: LED ring soft green, screen shows the big warm smiling face. (2) Medication reminder: LED ring warm yellow, screen shows a large yellow pill pictogram next to a clock pictogram, the pill drawer is slid half open showing a small pill organizer. (3) Emergency call: LED ring bright red, the red top button glowing, screen shows a large red phone-handset pictogram. (4) Charging: LED ring cyan, the robot parked on a low round charging base, screen shows a cyan battery pictogram with a lightning bolt. No text, no letters, no numbers, no labels anywhere. Wide landscape 3:2.
```

### #9 · 适老关怀款 · 场景图（同一对话，接 #8）

```
Generate a new image: the exact same care robot (identical design to the previous images) in the narrow corridor of an older Chinese residential building, parked beside an open apartment front door; an elderly Chinese woman with grey hair sitting in a wheelchair in the doorway is taking a small pill box from the robot's half-open drawer; the robot's LED ring glows warm yellow and the screen shows the yellow pill and clock pictograms. The corridor has worn terrazzo floor, pale green painted lower walls, a metal security door, and a red fire-hose cabinet on the wall that is left completely unobstructed by the robot. Warm, gentle, respectful mood, natural window light, realistic documentary photography, eye-level camera about 1.1 m high. No text, no readable signs, no logos. Landscape 3:2.
```

---

## 第二轮（2026-11-04）：按问卷结果新增「社区清扫款」

问卷中「公共清洁」与「物品配送」并列第一（双清苑权重 60% 时均为 92.7%），因此新增清扫款。设计回应问卷对清洁机器人的三大顾虑：地面残留污水打滑、清洁不到位需人工补做、作业噪声影响休息。

### #10 · 社区清扫款 · 产品主视图（新对话）

```
Photorealistic industrial-design product render of an ORIGINAL residential-community cleaning robot (no logos, no brand names, no text anywhere). It belongs to the same product family as a capsule-shaped community delivery robot: rounded upright column body with large corner radii, a slightly tilted rounded head display, a thin 360-degree LED light ring under the head, chunky chassis with four large soft rubber tires and visible independent suspension. Differences for cleaning duty: matte warm-white shell with calm sky-blue (#6a9bcc) accent panels; lower and longer stance: 560 mm wide, 720 mm long, 980 mm tall; at the front, two rotating disc side brushes at the lower corners and a wide roller-brush intake under a soft black bumper; at the rear underside a curved rubber squeegee with suction slot that leaves the floor dry; on the upper rear body a sealed waste bin with a smooth hinged lid and a small odor-filter grille; a side panel with a recessed handle for staff; the head display shows a blue sparkle pictogram; the LED ring glows blue. 3/4 front view, seamless warm ivory studio background (#faf9f5), soft contact shadow, premium consumer product photography, crisp detail, landscape 3:2.
```

### #11 · 社区清扫款 · 状态图（同一对话，接 #10）

```
Generate a new image: a product STATE SHEET of the exact same cleaning robot from the previous image (identical shape, proportions, warm-white and sky-blue colors, head display, LED ring, front side brushes and roller brush, rear sealed waste bin with lid, wheels and suspension). Show four identical copies standing evenly spaced in one row, straight front view, on the same seamless warm ivory background, same soft studio lighting. Each copy shows a different working state through the head screen, the LED ring and small physical changes: (1) Cleaning: LED ring blue, screen shows the blue sparkle pictogram, side brushes lowered and spinning with slight motion blur. (2) Person nearby, paused to give way: LED ring amber, screen shows an amber pause pictogram (two vertical bars), side brushes raised and stopped. (3) Night quiet mode: LED ring dim soft white, screen shows a white crescent-moon pictogram, brushes raised, the robot looks calm and dim. (4) Docked: LED ring cyan, the robot parked against a compact matching base station that empties its waste bin, screen shows a cyan battery pictogram with a lightning bolt. No text, no letters, no numbers, no labels anywhere. Wide landscape 3:2.
```

### #12 · 社区清扫款 · 场景图（同一对话，接 #11）

```
Generate a new image: the exact same cleaning robot (identical design to the previous images, LED ring glowing blue, screen showing the blue sparkle pictogram, side brushes lowered and spinning) sweeping fallen autumn leaves along a red-brick pedestrian path inside an older Chinese residential community on a quiet mid-morning: six-storey red-brick apartment blocks, mature trees, a few parked bicycles at the side; behind the robot a clearly visible clean, completely dry swept strip of brick, in front of it scattered leaves; an elderly resident walking past at a comfortable distance on the cleaned side. Soft morning sunlight, realistic documentary photography, eye-level camera about 1.2 m high, the robot sharp and occupying about one third of the frame. No text, no readable signs, no logos, no puddles. Landscape 3:2.
```

---

## 第三轮（2026-11-04）：对齐《双清苑社区机器人服务体系研究》

研究报告推演结论为“有人监管的机器清洁 + 人工补做”，原场景图（#12，无人作业）与之不符，补一张监管作业场景。图片额度不再设上限，按需生成。

### #13 · 社区清扫款 · 有人监管作业场景（同一对话，接 #12）

```
Generate a new image: the exact same cleaning robot (identical design to the previous images, LED ring glowing blue, screen showing the blue sparkle pictogram, side brushes lowered) doing SUPERVISED cleaning of one short marked-off segment of a red-brick path inside an older Chinese residential community in the late morning. A property-management staff member in a plain grey work vest stands a few meters behind the robot holding a small handheld tablet, watching it and ready to pause or take over. Two low, light portable fold-out barriers (plain, no text) mark the short work segment on one half of the path, leaving a continuous, completely dry walking lane for residents on the other half, where a young mother pushes a stroller past without slowing down. The strip the robot has already cleaned is dry; no puddles anywhere. Six-storey red-brick apartment blocks, mature trees, soft daylight, realistic documentary photography, eye-level camera about 1.2 m high, the robot sharp and occupying about one third of the frame. No text, no readable signs, no logos. Landscape 3:2.
```
