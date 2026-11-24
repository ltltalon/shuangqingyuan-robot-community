#!/usr/bin/env node
// 一次性离线工具：把《双清苑总平面图.dwg》里选定的图层抽成一份小 JSON，
// 供 tools/build_site_map.py 生成沙盘地图。运行沙盘本身不需要 Node，也不需要这个脚本。
//
// 依赖（装在仓库之外，不进 requirements / 不进仓库）：
//   npm install --prefix ~/.cache/dwg-reader @mlightcad/libredwg-web@0.7.9
// 运行（Node ≥ 20，在仓库根目录）：
//   LIBREDWG_WEB_DIR=~/.cache/dwg-reader node tools/dwg_extract.mjs
//   node tools/dwg_extract.mjs --lib <装包的目录> [--dwg 机器人设计/基础资料/双清苑总平面图.dwg] [--out sim/maps/src/shuangqingyuan_dwg.json]
//
// 关于这张图（已核对）：
//   * 文件头 INSUNITS=4（毫米），但几何是按「米」画的（19 号楼轮廓 917 单位² ↔ 标注 926 m²）。
//     这里不做任何 ×0.001 / ×1000 换算。
//   * 图中约 996 个天正（TCH_*）自定义对象 LibreDWG 读不出来（坐标标注、部分文字、指北针），
//     读文件时报非致命错误 68；普通线、弧、多段线、文字不受影响。
//   * 图层 0 里有一大块周边现状底图（噪声），只取其中的出入口 / 门卫文字。
//
// 输出坐标：米，局部原点，y 轴朝下（与前端画布一致）：
//   x = X_dwg − ORIGIN.x      y = ORIGIN.y − Y_dwg
// 弧和带凸度的多段线都打散成折线；超出 CLIP 范围的部分被裁掉。
import crypto from 'node:crypto'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const READER = '@mlightcad/libredwg-web'

// DWG 坐标下的取图范围（米）：住宅用地四周各留出一条城市道路的宽度。
const CLIP = { xmin: 498480, ymin: 315880, xmax: 498990, ymax: 316420 }
const ORIGIN = { x: CLIP.xmin, y: CLIP.ymax } // 局部原点 = 取图范围的左上角

// 图层 → 取什么。tol 是折线抽稀容差（米，Douglas–Peucker），0 表示不抽稀；
// sag 是弧打散成折线时允许的弦高（米）。
const LAYERS = {
  建筑物轮廓线: { geom: true, tol: 0, sag: 0.01 },
  派出所楼号: { text: true }, // 沙盘用的楼号（1号楼…24号楼）
  AN_mark: { text: true }, // 层数、檐高、出入口、门卫等标注
  AN_text: { text: true }, // 城市道路名称
  '楼面积、户数': { text: true },
  建筑入口标识: { solid: true }, // 单元入口小三角
  道路中心线: { geom: true, tol: 0, sag: 0.01 },
  道路: { geom: true, tol: 0.05, sag: 0.03 }, // 路缘线（自行车块等 INSERT 不取）
  消防环路: { geom: true, tol: 0.05, sag: 0.03 },
  绿化道路: { geom: true, tol: 0.05, sag: 0.03 },
  AG_street: { geom: true, text: true, tol: 0.1, sag: 0.05 },
  用地红线: { geom: true, tol: 0, sag: 0.02 },
  围墙: { geom: true, tol: 0.02, sag: 0.02 },
  建筑控制线: { geom: true, tol: 0.02, sag: 0.02 },
  实土绿地: { geom: true, tol: 0.2, sag: 0.1 },
  覆土绿地: { geom: true, tol: 0.2, sag: 0.1 },
  绿地: { geom: true, tol: 0.2, sag: 0.1 },
  下凹绿地: { geom: true, tol: 0.2, sag: 0.1 },
  0: { text: true, textFilter: /出入口|门卫/ }
}

function parseArgs(argv) {
  const out = {}
  for (let i = 2; i < argv.length; i++) {
    const m = /^--(lib|dwg|out)$/.exec(argv[i])
    if (!m || i + 1 >= argv.length) {
      console.error('用法：node tools/dwg_extract.mjs [--lib 目录] [--dwg 文件] [--out 文件]')
      process.exit(2)
    }
    out[m[1]] = argv[++i]
  }
  return out
}

function expandHome(p) {
  return p.startsWith('~') ? path.join(os.homedir(), p.slice(1)) : p
}

async function loadReader(dir) {
  if (!dir) {
    console.error(
      `找不到 DWG 读取库。先安装：\n  npm install --prefix ~/.cache/dwg-reader ${READER}@0.7.9\n` +
        '再用 --lib ~/.cache/dwg-reader 或环境变量 LIBREDWG_WEB_DIR 指给本脚本。'
    )
    process.exit(2)
  }
  const base = path.resolve(expandHome(dir))
  const candidates = [path.join(base, 'node_modules', READER), base]
  for (const pkgDir of candidates) {
    const entry = path.join(pkgDir, 'dist', 'libredwg-web.js')
    if (fs.existsSync(entry)) {
      const mod = await import(pathToFileURL(entry).href)
      const version = JSON.parse(fs.readFileSync(path.join(pkgDir, 'package.json'), 'utf8')).version
      return { mod, version }
    }
  }
  console.error(`在 ${base} 下没有找到 ${READER}（期望 node_modules/${READER}/dist/libredwg-web.js）。`)
  process.exit(2)
}

// ---------- 几何 ----------
function arcPoints(cx, cy, r, a0, sweep, sag) {
  // 从角度 a0 起、逆时针转 sweep（可为负）的圆弧，含两端点
  const step = 2 * Math.acos(Math.max(0, 1 - sag / Math.max(r, sag)))
  const n = Math.max(2, Math.ceil(Math.abs(sweep) / Math.max(step, 1e-3)))
  const pts = []
  for (let i = 0; i <= n; i++) {
    const a = a0 + (sweep * i) / n
    pts.push([cx + r * Math.cos(a), cy + r * Math.sin(a)])
  }
  return pts
}

function polylinePoints(e, sag) {
  const v = e.vertices
  const closed = (e.flag & 1) === 1
  const pts = []
  const n = v.length
  for (let i = 0; i < n; i++) {
    const a = v[i]
    pts.push([a.x, a.y])
    const b = i + 1 < n ? v[i + 1] : closed ? v[0] : null
    if (b && a.bulge) {
      const dx = b.x - a.x
      const dy = b.y - a.y
      const d = Math.hypot(dx, dy)
      if (d > 1e-9) {
        const theta = 4 * Math.atan(a.bulge) // 圆心角，逆时针为正
        const r = d / (2 * Math.sin(theta / 2))
        const h = r * Math.cos(theta / 2)
        const cx = (a.x + b.x) / 2 - (dy / d) * h
        const cy = (a.y + b.y) / 2 + (dx / d) * h
        const a0 = Math.atan2(a.y - cy, a.x - cx)
        const arc = arcPoints(cx, cy, Math.abs(r), a0, theta, sag)
        pts.push(...arc.slice(1, -1))
      }
    }
  }
  if (closed && n > 2) pts.push([v[0].x, v[0].y])
  return pts
}

function entityPoints(e, sag) {
  switch (e.type) {
    case 'LINE':
      return [
        [e.startPoint.x, e.startPoint.y],
        [e.endPoint.x, e.endPoint.y]
      ]
    case 'LWPOLYLINE':
      return polylinePoints(e, sag)
    case 'ARC': {
      let sweep = e.endAngle - e.startAngle
      while (sweep <= 0) sweep += 2 * Math.PI
      return arcPoints(e.center.x, e.center.y, e.radius, e.startAngle, sweep, sag)
    }
    case 'CIRCLE':
      return arcPoints(e.center.x, e.center.y, e.radius, 0, 2 * Math.PI, sag)
    default:
      return null
  }
}

function clipSegment(p, q) {
  // Liang–Barsky：返回线段落在 CLIP 内的部分，或 null
  let t0 = 0
  let t1 = 1
  const dx = q[0] - p[0]
  const dy = q[1] - p[1]
  const tests = [
    [-dx, p[0] - CLIP.xmin],
    [dx, CLIP.xmax - p[0]],
    [-dy, p[1] - CLIP.ymin],
    [dy, CLIP.ymax - p[1]]
  ]
  for (const [pp, qq] of tests) {
    if (pp === 0) {
      if (qq < 0) return null
    } else {
      const t = qq / pp
      if (pp < 0) {
        if (t > t1) return null
        if (t > t0) t0 = t
      } else {
        if (t < t0) return null
        if (t < t1) t1 = t
      }
    }
  }
  return [
    [p[0] + t0 * dx, p[1] + t0 * dy],
    [p[0] + t1 * dx, p[1] + t1 * dy]
  ]
}

function clipPolyline(pts) {
  const out = []
  let cur = null
  for (let i = 0; i + 1 < pts.length; i++) {
    const c = clipSegment(pts[i], pts[i + 1])
    if (!c) {
      cur = null
      continue
    }
    const last = cur && cur[cur.length - 1]
    if (last && Math.abs(last[0] - c[0][0]) < 1e-9 && Math.abs(last[1] - c[0][1]) < 1e-9) {
      cur.push(c[1])
    } else {
      cur = [c[0], c[1]]
      out.push(cur)
    }
  }
  return out
}

function simplify(pts, tol) {
  if (tol <= 0 || pts.length < 3) return pts
  const keep = new Uint8Array(pts.length)
  keep[0] = keep[pts.length - 1] = 1
  const stack = [[0, pts.length - 1]]
  while (stack.length) {
    const [a, b] = stack.pop()
    const [ax, ay] = pts[a]
    const [bx, by] = pts[b]
    const dx = bx - ax
    const dy = by - ay
    const len = Math.hypot(dx, dy)
    let worst = -1
    let idx = -1
    for (let i = a + 1; i < b; i++) {
      const d =
        len < 1e-12
          ? Math.hypot(pts[i][0] - ax, pts[i][1] - ay)
          : Math.abs((pts[i][0] - ax) * dy - (pts[i][1] - ay) * dx) / len
      if (d > worst) {
        worst = d
        idx = i
      }
    }
    if (worst > tol) {
      keep[idx] = 1
      stack.push([a, idx], [idx, b])
    }
  }
  return pts.filter((_, i) => keep[i])
}

const r2 = (v) => Math.round(v * 100) / 100
const toLocal = ([x, y]) => [r2(x - ORIGIN.x), r2(ORIGIN.y - y)]
const inClip = (x, y) => x >= CLIP.xmin && x <= CLIP.xmax && y >= CLIP.ymin && y <= CLIP.ymax

// ---------- 主流程 ----------
const args = parseArgs(process.argv)
const dwgPath = path.resolve(args.dwg || path.join(ROOT, '机器人设计', '基础资料', '双清苑总平面图.dwg'))
const outPath = path.resolve(args.out || path.join(ROOT, 'sim', 'maps', 'src', 'shuangqingyuan_dwg.json'))
const { mod, version } = await loadReader(args.lib || process.env.LIBREDWG_WEB_DIR)

const buf = fs.readFileSync(dwgPath)
const lib = await mod.LibreDwg.create()
// 库自己会打印 “Open dwg file with error code: 68”，这是读不出天正对象的非致命错误。
const dwg = lib.dwg_read_data(
  buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength),
  mod.Dwg_File_Type.DWG
)
const db = lib.convert(dwg)

const layers = {}
const stats = {}
for (const name of Object.keys(LAYERS)) {
  layers[name] = {}
  stats[name] = { read: 0, lines: 0, points: 0, texts: 0, solids: 0 }
}

for (const e of db.entities) {
  const cfg = LAYERS[e.layer]
  if (!cfg) continue
  const L = layers[e.layer]
  const st = stats[e.layer]
  st.read++
  if (cfg.geom) {
    const pts = entityPoints(e, cfg.sag)
    if (pts) {
      for (const piece of clipPolyline(pts)) {
        const local = simplify(piece, cfg.tol).map(toLocal)
        // 抽稀、取整后可能出现重复点
        const dedup = local.filter((p, i) => i === 0 || p[0] !== local[i - 1][0] || p[1] !== local[i - 1][1])
        if (dedup.length < 2) continue
        ;(L.lines ||= []).push(dedup)
        st.lines++
        st.points += dedup.length
      }
      continue
    }
  }
  if (cfg.text && (e.type === 'TEXT' || e.type === 'MTEXT')) {
    const p = e.startPoint || e.insertionPoint
    const s = typeof e.text === 'string' ? e.text.trim() : ''
    if (!p || !s || !inClip(p.x, p.y)) continue
    if (cfg.textFilter && !cfg.textFilter.test(s)) continue
    const rot = (((e.rotation || 0) * 180) / Math.PI) % 360
    ;(L.texts ||= []).push({ s, p: toLocal([p.x, p.y]), h: r2(e.textHeight || 0), rot: r2(rot) })
    st.texts++
    continue
  }
  if (cfg.solid && e.type === 'SOLID') {
    const tri = [e.corner1, e.corner2, e.corner3].map((c) => [c.x, c.y])
    if (!tri.some(([x, y]) => inClip(x, y))) continue
    ;(L.solids ||= []).push(tri.map(toLocal))
    st.solids++
  }
}

const out = {
  name: '双清苑总平面图（选定图层）',
  source: path.basename(dwgPath),
  source_sha256: crypto.createHash('sha256').update(buf).digest('hex'),
  reader: `${READER} ${version}`,
  units: 'm',
  note:
    '坐标单位米，y 轴朝下。DWG 文件头写的是毫米（INSUNITS=4），但图是按米画的，未做单位换算。' +
    '弧已打散成折线；路缘、绿地做过抽稀；天正自定义对象读不出，不在此文件内。' +
    'rot 是 DWG 里文字的逆时针转角（度）。',
  transform: {
    formula: 'x = X_dwg - origin_dwg[0]; y = origin_dwg[1] - Y_dwg',
    origin_dwg: [ORIGIN.x, ORIGIN.y],
    y_down: true,
    rotation_deg: 0,
    scale: 1
  },
  clip_dwg: [CLIP.xmin, CLIP.ymin, CLIP.xmax, CLIP.ymax],
  size: [r2(CLIP.xmax - CLIP.xmin), r2(CLIP.ymax - CLIP.ymin)],
  stats,
  layers
}

fs.mkdirSync(path.dirname(outPath), { recursive: true })
// 一条折线 / 一条文字占一行，方便 diff
let json = JSON.stringify(out)
json = json
  .replace(/("lines":\[|"texts":\[|"solids":\[)/g, '$1\n')
  .replace(/\]\],\[\[/g, ']],\n[[')
  .replace(/\},\{"s"/g, '},\n{"s"')
  .replace(/("layers":\{|\},"[^"]+":\{(?="(?:lines|texts|solids)"))/g, (m) => m.replace(/,"/, ',\n"'))
fs.writeFileSync(outPath, json + '\n')
console.log(`写出 ${path.relative(ROOT, outPath)}  ${(fs.statSync(outPath).size / 1024).toFixed(0)} KB`)
for (const [name, st] of Object.entries(stats)) {
  console.log(`  ${name}: 读到 ${st.read} 个对象 → 折线 ${st.lines}（${st.points} 点） 文字 ${st.texts} 三角 ${st.solids}`)
}
