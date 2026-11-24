// 三维画面：把真实小区总图（world 首包）做成一个三维沙盘模型，机器人用和平面图同一份快照（kind=state）。
// 页面第一次切到「三维」时才用 import() 加载本文件和 three.js（见 index.html 的 import map）。
//
// 与页面的约定：页面只通过 createScene3D() 返回的这几个方法和三维画面打交道
//   update(snap)        新的一帧快照
//   setVisible(bool)    显示 / 隐藏（隐藏时停止绘制）
//   resize()            容器尺寸变了（内部也有 ResizeObserver）
//   setRoutes(bool)     显示 / 隐藏机器人要走的虚线
//   setGhost(bool)      楼体半透明
//   setView(name)       "top" 俯视 | "oblique" 斜视 | "reset" 复位
//   pick(x, y)          容器内的像素坐标 → { r } 机器人 | { g, gi } 门 | { b } 楼 | null（和平面图 hitTest 同样的结构）
//   setHover(h)         高亮 pick 的结果（null 取消）
//   follow(id | null)   镜头跟着这台机器人看一趟（null 停止）；返回是否跟上了
//   dispose()           释放全部资源
//   ready               第一帧画出来以后 resolve 的 Promise
// 选项 opts.onFollow(info)：跟车时大约每秒一次、换阶段时马上调用；跟车结束时 info.ended 写原因（见 followInfo）。
// 选项 opts.onUserMove()：人拖动了画面或用滚轮缩放（单击不算）。
//
// 坐标：地图单位是米，x 朝东、y 朝南；三维里 x → x，y → z，高度是 y（朝上）。所以北是 −z。
// 要和平面图保持一致的东西：状态颜色（opts.STATE）、门的颜色（opts.GATE_COLOR）、门站排车的规则（layoutTargets）。
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

/* ======================== 常量 ======================== */
const FLOOR_H = 2.9;                    // 每层高度（米）：楼高 = 层数 × 2.9
// 机器人放大倍数（真实约 0.5 × 0.6 米）：内置形状按 5 倍画；镜头拉近时缩小，近处（跟车时）约 1.5 倍、和门站一样接近真实比例
const ROBOT_GEO = 5;                    // 内置形状（和可选的 robot.glb）按这个倍数做的
const ROBOT_FAR = 5, ROBOT_NEAR = 1.5;  // 远看、近看的倍数
const ROBOT_D_FAR = 300, ROBOT_D_NEAR = 30;   // 镜头到观察点多远（米）算远、算近，中间按距离的对数过渡
const DIST_MIN = 60, DIST_MAX = 900;    // 镜头离观察点的距离范围（米）
// 跟车：镜头在机器人身后约 30 米、高出地面约 25°；滚轮可在 12–120 米之间调
const FOLLOW = { dist: 30, distMin: 12, distMax: 120, elev: 25, near: 6, aim: 1.2 };
const ELEV_MIN = 8, ELEV_MAX = 85;      // 镜头高出地面的角度范围（度）
const FOV = 36;
const DEG = Math.PI / 180;
// 各层地面的高度（米）：互相错开，远看也不闪
const LV = { base: -0.6, walk: -0.32, street: -0.16, streetLine: -0.06, paving: 0, lawn: 0.22, kerb: 0.3, road: 0.38,
             crowd: 0.46, pad: 0.52, route: 1.0 };
const ROAD_W = { road: 6, path: 4, crowd: 6 };        // 路宽，与平面图一致
const PAL = {
  sky: "#f3f1ec", base: "#e4e2dc", paving: "#efede7", walk: "#dddad3", street: "#a9a69f", streetLine: "#f4f2ee",
  road: "#b1aea7", kerb: "#fbfaf7", crowd: "#f0c8b4", lawn: "#b4c49b", lawnSide: "#98a783",
  trunk: "#8a7b6e", crowns: ["#93aa7b", "#86a06f", "#9fb487", "#8ca676", "#a8bb90"], conifer: ["#78926a", "#829b72"],
  roof: "#dcd8d0", massing: "#ebe8e2", massingRoof: "#e0ddd6", wall: "#d6d0c6", wallCap: "#c4bcb0",
  mortar: "#d3c7ba", plinth: "#cdc5ba", canopy: "#f3f0ea", kiosk: "#f5f3ee", glass: "#46525a", dark: "#3b3b39",
  ink: "#141413", label: "#3d3d3a", muted: "#8a877d", orange: "#d97757", danger: "#b3402c",
};
const STATION = { cellU: 3.9, cellV: 3.6, kioskU: 3.6, kioskV: 6.4, gap: 0.9 };    // 门站：车位、亭子（米）

/* ======================== 小工具 ======================== */
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
function rng(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6D2B79F5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function hash2(a, b) {
  let h = Math.imul(a + 0x9e37, 374761393) ^ Math.imul(b + 0x85eb, 668265263);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
function signedArea(r) {
  let a = 0;
  for (let i = 0; i < r.length; i++) { const p = r[i], q = r[(i + 1) % r.length]; a += p[0] * q[1] - q[0] * p[1]; }
  return a / 2;
}
function openRing(poly) {
  const n = poly.length;
  return n > 1 && poly[0][0] === poly[n - 1][0] && poly[0][1] === poly[n - 1][1] ? poly.slice(0, -1) : poly.slice();
}
/* 让环的方向满足：边 p→q 的外法线是 (−dz, dx)，墙面三角形 (p0, q0, q1) 朝外 */
const outwardRing = r => (signedArea(r) > 0 ? r.slice().reverse() : r.slice());
function inPoly(x, y, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
function distSeg(px, py, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], L = dx * dx + dy * dy;
  const t = L ? clamp(((px - a[0]) * dx + (py - a[1]) * dy) / L, 0, 1) : 0;
  return Math.hypot(px - a[0] - t * dx, py - a[1] - t * dy);
}
function angleTo(a, b) { let d = (b - a) % (Math.PI * 2); if (d > Math.PI) d -= Math.PI * 2; if (d < -Math.PI) d += Math.PI * 2; return d; }
function makeCanvas(w, h) { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; }
/* 镜头到观察点 d 米时机器人放大几倍：近处 ROBOT_NEAR，远处 ROBOT_FAR，中间按距离的对数过渡 */
function robotMag(d) {
  const t = clamp(Math.log(Math.max(1, d) / ROBOT_D_NEAR) / Math.log(ROBOT_D_FAR / ROBOT_D_NEAR), 0, 1);
  return ROBOT_NEAR + (ROBOT_FAR - ROBOT_NEAR) * t;
}

/* 一个简单的几何体拼装器：非索引三角形，带法线，可选 uv、顶点色 */
class Geo {
  constructor(uv = false, color = false) { this.p = []; this.n = []; this.uv = uv ? [] : null; this.c = color ? [] : null; }
  v(x, y, z, nx, ny, nz, u = 0, w = 0, col = null) {
    this.p.push(x, y, z); this.n.push(nx, ny, nz);
    if (this.uv) this.uv.push(u, w);
    if (this.c) this.c.push(col ? col[0] : 1, col ? col[1] : 1, col ? col[2] : 1);
  }
  get empty() { return this.p.length === 0; }
  build() {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(this.p, 3));
    g.setAttribute("normal", new THREE.Float32BufferAttribute(this.n, 3));
    if (this.uv) g.setAttribute("uv", new THREE.Float32BufferAttribute(this.uv, 2));
    if (this.c) g.setAttribute("color", new THREE.Float32BufferAttribute(this.c, 3));
    g.computeBoundingSphere();
    return g;
  }
}
/* 竖直墙面：地图上的边 p→q（外法线 (−dz, dx)），从 y0 到 y1；u 按沿边的里程，v 按高度 */
function wallQuad(geo, p, q, y0, y1, s0 = 0, uS = 1, vS = 1, col0 = null, col1 = null) {
  const dx = q[0] - p[0], dz = q[1] - p[1], L = Math.hypot(dx, dz);
  if (L < 1e-4 || y1 - y0 < 1e-4) return;
  const nx = -dz / L, nz = dx / L, u0 = s0 / uS, u1 = (s0 + L) / uS, v0 = y0 / vS, v1 = y1 / vS;
  geo.v(p[0], y0, p[1], nx, 0, nz, u0, v0, col0); geo.v(q[0], y0, q[1], nx, 0, nz, u1, v0, col0); geo.v(q[0], y1, q[1], nx, 0, nz, u1, v1, col1);
  geo.v(p[0], y0, p[1], nx, 0, nz, u0, v0, col0); geo.v(q[0], y1, q[1], nx, 0, nz, u1, v1, col1); geo.v(p[0], y1, p[1], nx, 0, nz, u0, v1, col1);
}
/* 水平多边形（朝上），uvS > 0 时按世界坐标给 uv */
function flatPoly(geo, ring, y, uvS = 0, col = null) {
  const pts = ring.map(p => new THREE.Vector2(p[0], p[1]));
  const tris = THREE.ShapeUtils.triangulateShape(pts, []);
  for (const [a, b, c] of tris) {
    const A = ring[a], B = ring[b], C = ring[c];
    const up = (B[1] - A[1]) * (C[0] - A[0]) - (B[0] - A[0]) * (C[1] - A[1]) > 0;
    for (const P of up ? [A, B, C] : [A, C, B]) geo.v(P[0], y, P[1], 0, 1, 0, uvS ? P[0] / uvS : 0, uvS ? -P[1] / uvS : 0, col);
  }
}
function flatQuad(geo, a, b, c, d, y, col = null) {      // a→b→c→d 任意方向，自动朝上
  for (const tri of [[a, b, c], [a, c, d]]) {
    const [A, B, C] = tri;
    const up = (B[1] - A[1]) * (C[0] - A[0]) - (B[0] - A[0]) * (C[1] - A[1]) > 0;
    for (const P of up ? [A, B, C] : [A, C, B]) geo.v(P[0], y, P[1], 0, 1, 0, 0, 0, col);
  }
}
function flatTri(geo, A, B, C, y, col = null) {
  const up = (B[1] - A[1]) * (C[0] - A[0]) - (B[0] - A[0]) * (C[1] - A[1]) > 0;
  for (const P of up ? [A, B, C] : [A, C, B]) geo.v(P[0], y, P[1], 0, 1, 0, 0, 0, col);
}
function disc(geo, c, r, y, seg = 20, col = null) {
  for (let i = 0; i < seg; i++) {
    const a0 = i / seg * Math.PI * 2, a1 = (i + 1) / seg * Math.PI * 2;
    flatTri(geo, c, [c[0] + Math.cos(a0) * r, c[1] + Math.sin(a0) * r], [c[0] + Math.cos(a1) * r, c[1] + Math.sin(a1) * r], y, col);
  }
}
/* 一条线段上的长方体（围墙、门柱），合并进同一个几何体 */
function boxAlong(list, a, b, thick, y0, y1) {
  const dx = b[0] - a[0], dz = b[1] - a[1], L = Math.hypot(dx, dz);
  if (L < 0.05) return;
  const g = new THREE.BoxGeometry(L, y1 - y0, thick);
  g.rotateY(-Math.atan2(dz, dx));
  g.translate((a[0] + b[0]) / 2, (y0 + y1) / 2, (a[1] + b[1]) / 2);
  list.push(g.index ? g.toNonIndexed() : g);
}
function boxAt(list, cx, cz, sx, sz, y0, y1, rotY = 0) {
  const g = new THREE.BoxGeometry(sx, y1 - y0, sz);
  if (rotY) g.rotateY(rotY);
  g.translate(cx, (y0 + y1) / 2, cz);
  list.push(g.index ? g.toNonIndexed() : g);
}
function merged(list) {
  if (!list.length) return null;
  for (const g of list) { g.deleteAttribute("uv"); }
  const m = mergeGeometries(list, false);
  list.forEach(g => g.dispose());
  return m;
}
/* 环向里缩 w 米（斜接，尖角处限长）。环的方向按 outwardRing 约定 */
function insetRing(ring, w) {
  const n = ring.length, out = [];
  for (let i = 0; i < n; i++) {
    const a = ring[(i - 1 + n) % n], p = ring[i], b = ring[(i + 1) % n];
    const l1 = Math.hypot(p[0] - a[0], p[1] - a[1]) || 1, l2 = Math.hypot(b[0] - p[0], b[1] - p[1]) || 1;
    const n1 = [(p[1] - a[1]) / l1, -(p[0] - a[0]) / l1], n2 = [(b[1] - p[1]) / l2, -(b[0] - p[0]) / l2];   // 朝里的法线
    let m = [n1[0] + n2[0], n1[1] + n2[1]]; const ml = Math.hypot(m[0], m[1]);
    if (ml < 1e-6) m = n1; else m = [m[0] / ml, m[1] / ml];
    const k = w / Math.max(0.35, m[0] * n1[0] + m[1] * n1[1]);
    out.push([p[0] + m[0] * k, p[1] + m[1] * k]);
  }
  return out;
}
/* Sutherland–Hodgman：多边形和半平面 n·p ≥ c 的交 */
function clipHalf(poly, n, c) {
  const out = [];
  for (let i = 0; i < poly.length; i++) {
    const P = poly[i], Q = poly[(i + 1) % poly.length];
    const dp = n[0] * P[0] + n[1] * P[1] - c, dq = n[0] * Q[0] + n[1] * Q[1] - c;
    if (dp >= 0) out.push(P);
    if ((dp >= 0) !== (dq >= 0)) { const t = dp / (dp - dq); out.push([P[0] + (Q[0] - P[0]) * t, P[1] + (Q[1] - P[1]) * t]); }
  }
  return out.length >= 3 && Math.abs(signedArea(out)) > 0.5 ? out : null;
}

/* ======================== 贴图（全部在代码里画） ======================== */
function canvasTex(c, renderer, { repeat = false, mips = true } = {}) {
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  if (!mips) { t.generateMipmaps = false; t.minFilter = THREE.LinearFilter; }
  return t;
}
/* 红砖：一张贴图 = 一层楼高（2.9 m）× 2.9 m 宽，40 皮砖、每皮 12 块；最下面一条浅色的楼板线 */
function brickTexture(renderer) {
  const S = 1024, c = makeCanvas(S, S), g = c.getContext("2d");
  const rows = 40, cols = 12, ch = S / rows, cw = S / cols, m = Math.max(2, Math.round(ch * 0.16));
  g.fillStyle = PAL.mortar; g.fillRect(0, 0, S, S);
  for (let r = 0; r < rows; r++) {
    const off = r % 2 ? cw / 2 : 0;
    for (let k = -1; k < cols; k++) {
      const id = (k + cols) % cols, t = hash2(r, id), t2 = hash2(id + 31, r + 7);
      const L = 45 + (t - 0.5) * 7 - (t2 > 0.9 ? 5 : 0), Hh = 13 + (t2 - 0.5) * 4, Sat = 42 + (t - 0.5) * 8;
      g.fillStyle = `hsl(${Hh.toFixed(1)},${Sat.toFixed(1)}%,${L.toFixed(1)}%)`;
      g.fillRect(k * cw + off + m / 2, r * ch + m / 2, cw - m, ch - m);
    }
  }
  // 细小的明暗斑点，让砖面不是一片平涂（逐像素随机，天然无缝）
  const img = g.getImageData(0, 0, S, S), d = img.data, rnd = rng(5);
  for (let i = 0; i < d.length; i += 4) { const n = (rnd() - 0.5) * 14; d[i] += n; d[i + 1] += n * 0.8; d[i + 2] += n * 0.7; }
  g.putImageData(img, 0, 0);
  // 楼板线（每层的地面处）
  const band = Math.round(S * 0.11 / FLOOR_H);
  g.fillStyle = "#d9d0c4"; g.fillRect(0, S - band, S, band);
  g.fillStyle = "rgba(60,40,30,0.14)"; g.fillRect(0, S - band - 2, S, 2);
  return canvasTex(c, renderer, { repeat: true });
}
/* 首层：浅灰石材，横缝 + 错缝 */
function plinthTexture(renderer) {
  const S = 512, c = makeCanvas(S, S), g = c.getContext("2d");
  g.fillStyle = PAL.plinth; g.fillRect(0, 0, S, S);
  const rows = 4, rh = S / rows;
  for (let r = 0; r < rows; r++) {
    for (let k = 0; k < 2; k++) {
      const t = hash2(r + 50, k);
      g.fillStyle = `rgba(${t > 0.5 ? "255,255,255" : "80,70,60"},${(0.04 + t * 0.05).toFixed(3)})`;
      g.fillRect(k * S / 2 + (r % 2) * S / 4, r * rh, S / 2, rh);
    }
    g.fillStyle = "rgba(90,80,70,0.32)"; g.fillRect(0, r * rh, S, 2);
    for (let k = 0; k < 2; k++) g.fillRect(((k * S / 2 + (r % 2) * S / 4) % S), r * rh, 2, rh);
  }
  return canvasTex(c, renderer, { repeat: true });
}
function windowTexture(renderer) {
  const S = 128, c = makeCanvas(S, S), g = c.getContext("2d");
  g.fillStyle = "#7a675c"; g.fillRect(0, 0, S, S);                    // 窗洞阴影
  g.fillStyle = "#f1ede5"; g.fillRect(5, 5, S - 10, S - 10);           // 窗框
  const grd = g.createLinearGradient(0, 12, 0, S - 12);
  grd.addColorStop(0, "#8b989f"); grd.addColorStop(0.45, "#66737b"); grd.addColorStop(1, "#4c575e");
  g.fillStyle = grd; g.fillRect(12, 12, S - 24, S - 24);               // 玻璃
  g.fillStyle = "#f1ede5"; g.fillRect(S / 2 - 3, 12, 6, S - 24); g.fillRect(12, 40, S - 24, 5);   // 中梃、横档
  g.fillStyle = "rgba(255,255,255,0.10)"; g.beginPath(); g.moveTo(14, 46); g.lineTo(44, 46); g.lineTo(14, 90); g.fill();
  g.fillStyle = "#f4efe6"; g.fillRect(0, S - 8, S, 8);                  // 窗台
  return canvasTex(c, renderer);
}
function doorTexture(renderer) {
  const W = 96, H = 128, c = makeCanvas(W, H), g = c.getContext("2d");
  g.fillStyle = "#e9e3d8"; g.fillRect(0, 0, W, H);
  g.fillStyle = "#3a4349"; g.fillRect(8, 10, W - 16, H - 10);
  g.fillStyle = "#e9e3d8"; g.fillRect(W / 2 - 2, 10, 4, H - 10);
  g.fillStyle = "rgba(255,255,255,0.12)"; g.fillRect(12, 14, 14, H - 20);
  return canvasTex(c, renderer);
}
/* 门站车位线：一格一个车位 */
function bayTexture(renderer) {
  const S = 128, c = makeCanvas(S, S), g = c.getContext("2d");
  g.fillStyle = "#e7e2d7"; g.fillRect(0, 0, S, S);
  g.strokeStyle = "#fbfaf6"; g.lineWidth = 6; g.strokeRect(3, 3, S - 6, S - 6);
  return canvasTex(c, renderer, { repeat: true });
}
/* 机器人脚下的圆环（白色，用实例颜色染成状态色） */
function ringTexture(renderer, halo = false) {
  // 圆盘 + 外圈，实例颜色把它染成状态色；halo 是垫在下面、略大一圈的白边（和平面图圆点的白描边一样）
  const S = 128, c = makeCanvas(S, S), g = c.getContext("2d");
  if (halo) { g.fillStyle = "rgba(255,255,255,0.95)"; g.beginPath(); g.arc(S / 2, S / 2, S / 2 - 2, 0, Math.PI * 2); g.fill(); }
  else {
    g.fillStyle = "rgba(255,255,255,0.62)"; g.beginPath(); g.arc(S / 2, S / 2, S / 2 - 14, 0, Math.PI * 2); g.fill();
    g.strokeStyle = "#ffffff"; g.lineWidth = 14; g.beginPath(); g.arc(S / 2, S / 2, S / 2 - 9, 0, Math.PI * 2); g.stroke();
  }
  return canvasTex(c, renderer);
}
function lawnTexture(renderer) {
  const S = 256, c = makeCanvas(S, S), g = c.getContext("2d");
  g.fillStyle = "#808080"; g.fillRect(0, 0, S, S);
  const rnd = rng(17);
  for (let i = 0; i < 900; i++) {
    const v = 128 + (rnd() - 0.5) * 34;
    g.fillStyle = `rgb(${v},${v},${v})`; g.globalAlpha = 0.5;
    const x = rnd() * S, y = rnd() * S, r = 2 + rnd() * 7;
    for (const dx of [-S, 0, S]) for (const dy of [-S, 0, S]) { g.beginPath(); g.arc(x + dx, y + dy, r, 0, Math.PI * 2); g.fill(); }
  }
  g.globalAlpha = 1;
  const t = canvasTex(c, renderer, { repeat: true });
  t.colorSpace = THREE.NoColorSpace;
  return t;
}

/* ======================== 文字 ======================== */
function textCanvas(text, { font, px = 64, weight = 600, color = PAL.label, padX = 0.35, alpha = 1 }) {
  const probe = makeCanvas(8, 8).getContext("2d");
  probe.font = `${weight} ${px}px ${font}`;
  const w = Math.ceil(probe.measureText(text).width + px * padX * 2), h = Math.ceil(px * 1.5);
  const c = makeCanvas(w, h), g = c.getContext("2d");
  g.font = `${weight} ${px}px ${font}`; g.textAlign = "center"; g.textBaseline = "middle";
  g.globalAlpha = alpha; g.fillStyle = color; g.fillText(text, w / 2, h / 2 + px * 0.04);
  return c;
}

/* ======================== 主函数 ======================== */
export function createScene3D(container, world, opts = {}) {
  const STATE = opts.STATE, GATE_COLOR = opts.GATE_COLOR, FONT = opts.font || "sans-serif";
  if (!STATE || !GATE_COLOR) throw new Error("createScene3D: 缺少 STATE / GATE_COLOR");

  /* ---------- 渲染器、场景、镜头 ---------- */
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;                // 阴影只在静态场景变了时重算
  const canvas = renderer.domElement;
  canvas.style.display = "block"; canvas.style.width = "100%"; canvas.style.height = "100%";
  canvas.style.outline = "none";
  container.appendChild(canvas);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(PAL.sky);
  scene.fog = new THREE.Fog(PAL.sky, 1400, 4200);
  const camera = new THREE.PerspectiveCamera(FOV, 1, 3, 9000);

  const disposables = [];                                  // 场景外的几何体、材质、贴图
  const track = x => { disposables.push(x); return x; };

  /* ---------- 地图范围 ---------- */
  const nodes = world.nodes, nodeIds = world.node_ids;
  const bx = world.boundary.map(p => p[0]), bz = world.boundary.map(p => p[1]);
  const gz = world.gates.map(g => g.pos[1]);
  const EXT = { x0: Math.min(...bx), x1: Math.max(...bx), z0: Math.min(...bz, ...gz), z1: Math.max(...bz, ...gz) };
  const CEN = new THREE.Vector3((EXT.x0 + EXT.x1) / 2, 0, (EXT.z0 + EXT.z1) / 2);

  /* ---------- 灯光 ---------- */
  const hemi = new THREE.HemisphereLight("#f2f4f6", "#d6d0c4", 1.75);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight("#fff9f0", 2.45);
  // 太阳在西南方向、仰角约 58°：南、西两面受光，东面在阴影里，楼有体积感；仰角够高，路面不被楼影盖满
  const sunDir = new THREE.Vector3(-Math.cos(58 * DEG) * Math.sin(40 * DEG), Math.sin(58 * DEG), Math.cos(58 * DEG) * Math.cos(40 * DEG)).normalize();
  sun.position.copy(CEN).addScaledVector(sunDir, 700);
  sun.target.position.copy(CEN);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  const sc = sun.shadow.camera;
  sc.left = -340; sc.right = 340; sc.top = 340; sc.bottom = -340; sc.near = 300; sc.far = 1150;
  sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.06; sun.shadow.radius = 2.2; sun.shadow.intensity = 0.78;
  scene.add(sun, sun.target);
  const fill = new THREE.DirectionalLight("#eef2f6", 0.5);
  fill.position.copy(CEN).add(new THREE.Vector3(300, 260, -260));
  fill.target.position.copy(CEN);
  scene.add(fill, fill.target);

  /* ---------- 材质 ---------- */
  const std = (color, extra = {}) => track(new THREE.MeshStandardMaterial(Object.assign({ color, roughness: 0.95, metalness: 0 }, extra)));
  const T = {
    brick: brickTexture(renderer), plinth: plinthTexture(renderer), win: windowTexture(renderer), door: doorTexture(renderer),
    bay: bayTexture(renderer), ring: ringTexture(renderer), halo: ringTexture(renderer, true), lawn: lawnTexture(renderer),
  };
  Object.values(T).forEach(track);
  const M = {
    base: std(PAL.base), paving: std(PAL.paving),
    walk: std(PAL.walk), street: std(PAL.street, { roughness: 0.9 }), streetLine: std(PAL.streetLine),
    road: std(PAL.road, { roughness: 0.88 }),
    kerb: std(PAL.kerb),
    crowd: std(PAL.crowd),
    lawn: std(PAL.lawn, { bumpMap: T.lawn, bumpScale: 0.6 }), lawnSide: std(PAL.lawnSide),
    trunk: std(PAL.trunk), crown: std("#ffffff", { flatShading: true, roughness: 1 }),
    brick: std("#ffffff", { map: T.brick, roughness: 0.93 }),
    parapet: std("#ffffff", { map: T.brick, roughness: 0.93, side: THREE.DoubleSide }),
    plinth: std("#ffffff", { map: T.plinth, roughness: 0.9, vertexColors: true }),
    roof: std(PAL.roof, { roughness: 1 }),
    cap: std("#ffffff", { vertexColors: true, roughness: 0.8, side: THREE.DoubleSide }),
    win: std("#ffffff", { map: T.win, roughness: 0.45, metalness: 0.05, polygonOffset: true, polygonOffsetUnits: -2 }),
    door: std("#ffffff", { map: T.door, roughness: 0.5, polygonOffset: true, polygonOffsetUnits: -2 }),
    canopy: std(PAL.canopy),
    massing: std(PAL.massing), massingRoof: std(PAL.massingRoof), massingCap: std("#f3f0ea", { side: THREE.DoubleSide }),
    wall: std(PAL.wall), wallCap: std(PAL.wallCap),
    kiosk: std(PAL.kiosk), glass: std(PAL.glass, { roughness: 0.35, metalness: 0.1 }), post: std("#d9d1c3"), dark: std(PAL.dark, { roughness: 0.7 }),
  };
  const GHOSTABLE = [M.brick, M.parapet, M.plinth, M.roof, M.win, M.door, M.canopy];

  const root = new THREE.Group(); scene.add(root);
  const add = (geo, mat, { cast = true, receive = true, name = "" } = {}) => {
    if (!geo) return null;
    const m = new THREE.Mesh(geo, mat); m.castShadow = cast; m.receiveShadow = receive; m.name = name;
    m.matrixAutoUpdate = false; m.updateMatrix(); root.add(m); return m;
  };

  /* ---------- 底座、小区铺地、城市道路 ---------- */
  {
    const g = new THREE.PlaneGeometry(9000, 9000); g.rotateX(-Math.PI / 2); g.translate(CEN.x, LV.base, CEN.z);
    add(g, M.base, { cast: false });
    const geo = new Geo(); flatPoly(geo, openRing(world.boundary), LV.paving);
    add(geo.build(), M.paving, { cast: false });
  }
  const streets = world.outer_roads.map(r => {
    // 城市道路两端各延长 900 m，消失在远处的雾里，地图边上不留断头路
    const a = r.line[0], b = r.line[r.line.length - 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const d = [(b[0] - a[0]) / L, (b[1] - a[1]) / L];
    return { name: r.name, a: [a[0] - d[0] * 900, a[1] - d[1] * 900], b: [b[0] + d[0] * 900, b[1] + d[1] * 900], d, w: r.width, label: r.label };
  });
  {
    const walk = new Geo(), asph = new Geo(), line = new Geo();
    const band = (geo, a, b, hw, y) => {
      const dx = b[0] - a[0], dz = b[1] - a[1], L = Math.hypot(dx, dz), nx = -dz / L * hw, nz = dx / L * hw;
      flatQuad(geo, [a[0] + nx, a[1] + nz], [b[0] + nx, b[1] + nz], [b[0] - nx, b[1] - nz], [a[0] - nx, a[1] - nz], y);
    };
    for (const s of streets) {
      band(walk, s.a, s.b, s.w / 2 + 4.2, LV.walk);
      band(asph, s.a, s.b, s.w / 2, LV.street);
      // 中心虚线（宽路画两条车道分隔线）
      const L = Math.hypot(s.b[0] - s.a[0], s.b[1] - s.a[1]), offs = s.w >= 20 ? [-s.w / 6, s.w / 6] : [0];
      for (const off of offs) {
        const ox = -s.d[1] * off, oz = s.d[0] * off;
        for (let t = 0; t < L - 6; t += 12) {
          const p = [s.a[0] + s.d[0] * t + ox, s.a[1] + s.d[1] * t + oz], q = [p[0] + s.d[0] * 6, p[1] + s.d[1] * 6];
          band(line, p, q, 0.16, LV.streetLine);
        }
      }
    }
    add(walk.build(), M.walk, { cast: false });
    add(asph.build(), M.street, { cast: false });
    add(line.build(), M.streetLine, { cast: false });
  }

  /* ---------- 小区道路：按路网中心线铺开，节点处用圆盘接缝 ---------- */
  const edgeList = world.edges.map(([a, b, c]) => ({ a: nodes[a], b: nodes[b], c, na: a, nb: b }));
  {
    const kerb = new Geo(), road = new Geo(), crowd = new Geo();
    const rad = { kerb: {}, road: {}, crowd: {} };
    const seg = (geo, a, b, hw, y) => {
      const dx = b[0] - a[0], dz = b[1] - a[1], L = Math.hypot(dx, dz); if (L < 0.01) return;
      const nx = -dz / L * hw, nz = dx / L * hw;
      flatQuad(geo, [a[0] + nx, a[1] + nz], [b[0] + nx, b[1] + nz], [b[0] - nx, b[1] - nz], [a[0] - nx, a[1] - nz], y);
    };
    const bump = (m, id, r) => { m[id] = Math.max(m[id] || 0, r); };
    for (const e of edgeList) {
      const hw = ROAD_W[e.c] / 2;
      seg(kerb, e.a, e.b, hw + 0.38, LV.kerb); bump(rad.kerb, e.na, hw + 0.38); bump(rad.kerb, e.nb, hw + 0.38);
      if (e.c === "crowd") { seg(crowd, e.a, e.b, hw, LV.crowd); bump(rad.crowd, e.na, hw); bump(rad.crowd, e.nb, hw); }
      else { seg(road, e.a, e.b, hw, LV.road); bump(rad.road, e.na, hw); bump(rad.road, e.nb, hw); }
    }
    for (const id in rad.kerb) disc(kerb, nodes[id], rad.kerb[id], LV.kerb, 24);
    for (const id in rad.road) disc(road, nodes[id], rad.road[id], LV.road, 24);
    for (const id in rad.crowd) disc(crowd, nodes[id], rad.crowd[id], LV.crowd, 24);
    add(kerb.build(), M.kerb, { cast: false });
    add(road.build(), M.road, { cast: false });
    add(crowd.build(), M.crowd, { cast: false });
  }

  /* ---------- 掩膜：在一张平面画布上画出草地、路、建筑，用来种树、取机器人脚下的高度 ---------- */
  const MASK_RES = 0.5;                                              // 米 / 像素
  const MW = Math.ceil(world.map_size[0] / MASK_RES), MH = Math.ceil(world.map_size[1] / MASK_RES);
  function rasterize(draw) {
    const c = makeCanvas(MW, MH), g = c.getContext("2d", { willReadFrequently: true });
    g.setTransform(1 / MASK_RES, 0, 0, 1 / MASK_RES, 0, 0);
    g.fillStyle = "#fff"; g.strokeStyle = "#fff"; g.lineCap = "round"; g.lineJoin = "round";
    draw(g);
    const d = g.getImageData(0, 0, MW, MH).data, out = new Uint8Array(MW * MH);
    for (let i = 0; i < out.length; i++) out[i] = d[i * 4 + 3];
    return out;
  }
  const pathOf = (g, pts, close) => { g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); if (close) g.closePath(); };
  const greensClosed = world.backdrop.greens.filter(pl => pl.length > 3 && pl[0][0] === pl[pl.length - 1][0] && pl[0][1] === pl[pl.length - 1][1]).map(openRing);
  const maskLawn = rasterize(g => { for (const r of greensClosed) { pathOf(g, r, true); g.fill(); } });
  const maskRoad = rasterize(g => {
    for (const e of edgeList) { g.lineWidth = ROAD_W[e.c] + 0.8; pathOf(g, [e.a, e.b]); g.stroke(); }
  });
  const maskAt = (m, x, z) => {
    const i = Math.floor(x / MASK_RES), j = Math.floor(z / MASK_RES);
    return i >= 0 && j >= 0 && i < MW && j < MH ? m[j * MW + i] : 0;
  };
  const groundAt = (x, z) => (maskAt(maskRoad, x, z) > 127 ? LV.road : maskAt(maskLawn, x, z) > 127 ? LV.lawn : LV.paving);

  /* ---------- 草地：略高出地面的草皮块 ---------- */
  {
    const top = new Geo(true), side = new Geo();
    for (const r of greensClosed) {
      if (Math.abs(signedArea(r)) < 4) continue;
      flatPoly(top, r, LV.lawn, 9);
      const o = outwardRing(r);
      for (let i = 0; i < o.length; i++) wallQuad(side, o[i], o[(i + 1) % o.length], LV.base, LV.lawn);
    }
    add(top.build(), M.lawn, { cast: false });
    add(side.build(), M.lawnSide, { cast: false });
  }

  /* ---------- 建筑数据 ---------- */
  const bldInfo = new Map();                                 // building id → 三维里用的数据
  const proxies = [];                                        // 拾取用的简化体块（不放进场景）
  let rayTargets = null;                                     // 跟车时查「楼挡住镜头」用的东西：楼的简化体块 + 配套建筑 + 门的实体（变了就置空，用时再拼）
  const doors = new Map();                                   // 单元门（快照坐标）→ 位置、外法线、切线
  const doorKey = (x, z) => Math.round(x * 10) + "," + Math.round(z * 10);
  function nearestEdge(ring, p) {
    let best = null;
    for (let i = 0; i < ring.length; i++) {
      const a = ring[i], b = ring[(i + 1) % ring.length], d = distSeg(p[0], p[1], a, b);
      if (!best || d < best.d) best = { d, a, b };
    }
    const dx = best.b[0] - best.a[0], dz = best.b[1] - best.a[1], L = Math.hypot(dx, dz) || 1;
    const t = [dx / L, dz / L], n = [-dz / L, dx / L];                      // outwardRing 保证 n 朝外
    const s = clamp((p[0] - best.a[0]) * t[0] + (p[1] - best.a[1]) * t[1], 0, L);
    return { t, n, foot: [best.a[0] + t[0] * s, best.a[1] + t[1] * s], L, s, a: best.a, b: best.b };
  }
  function heightAt(info, x, z) {                             // 楼上某点的高度（按所在的段；不在任何段里就取最近的段）
    for (const s of info.segs) if (inPoly(x, z, s.ring)) return s.h;
    let best = info.segs[0], bd = Infinity;
    for (const s of info.segs) {
      const d = Math.min(...s.ring.map((p, i) => distSeg(x, z, p, s.ring[(i + 1) % s.ring.length])));
      if (d < bd) { bd = d; best = s; }
    }
    return best.h;
  }

  /* ---------- 住宅楼：红砖、每层一排窗、首层石材、女儿墙 + 门色压顶、屋面 ---------- */
  const winMats = [], doorMats = [], canopyList = [];
  const resi = { brick: new Geo(true), parapet: new Geo(true), plinth: new Geo(true, true), roof: new Geo(), cap: new Geo(false, true) };
  const nonres = { wall: new Geo(), roof: new Geo() };
  const PARA = 0.62, CAPH = 0.36, CAPW = 0.32;
  for (const b of world.buildings) {
    const segs = b.segments.map(s => ({ ring: outwardRing(s.poly), h: s.floors * FLOOR_H, floors: s.floors }));
    const foot = outwardRing(openRing(b.poly));
    const info = { b, segs, foot, top: Math.max(...segs.map(s => s.h)) };
    bldInfo.set(b.id, info);
    const gcol = new THREE.Color(b.orders ? GATE_COLOR[b.gate] : "#d8d3c9");
    const capCol = [gcol.r, gcol.g, gcol.b];
    const soft = gcol.clone().lerp(new THREE.Color(PAL.roof), 0.22), roofBand = [soft.r, soft.g, soft.b];
    // 段与段的公共边：只在高出相邻段的部分做墙
    const sharedH = (si, p, q) => {
      const mx = (p[0] + q[0]) / 2, mz = (p[1] + q[1]) / 2, L = Math.hypot(q[0] - p[0], q[1] - p[1]);
      let h = -1;
      segs.forEach((o, oi) => {
        if (oi === si) return;
        for (let i = 0; i < o.ring.length; i++) {
          const a = o.ring[i], c = o.ring[(i + 1) % o.ring.length];
          if (distSeg(mx, mz, a, c) > 0.06) continue;
          const dl = Math.hypot(c[0] - a[0], c[1] - a[1]);
          const cos = Math.abs(((q[0] - p[0]) * (c[0] - a[0]) + (q[1] - p[1]) * (c[1] - a[1])) / (L * dl || 1));
          if (cos > 0.999) h = Math.max(h, o.h);
        }
      });
      return h;
    };
    segs.forEach((s, si) => {
      const ring = s.ring, H = s.h;
      let arc = 0;
      for (let i = 0; i < ring.length; i++) {
        const p = ring[i], q = ring[(i + 1) % ring.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]);
        const hn = sharedH(si, p, q), y0 = hn >= 0 ? hn : 0, para = hn < H - 0.01;
        if (b.orders) {
          if (y0 < FLOOR_H) wallQuad(resi.plinth, p, q, y0, Math.min(FLOOR_H, H), arc, FLOOR_H, FLOOR_H, [0.8, 0.79, 0.77], [1, 1, 1]);
          if (H > Math.max(y0, FLOOR_H)) wallQuad(resi.brick, p, q, Math.max(y0, FLOOR_H), H, arc, FLOOR_H, FLOOR_H);
          if (para) {
            wallQuad(resi.parapet, p, q, H, H + PARA, arc, FLOOR_H, FLOOR_H);
            wallQuad(resi.cap, p, q, H + PARA, H + PARA + CAPH, 0, 1, 1, capCol, capCol);
          }
          // 窗：每段墙均匀排，墙角不切半扇；每层一排
          if (L >= 2.6 && H > y0) {
            const n = Math.floor(L / 2.6), dx = (q[0] - p[0]) / L, dz = (q[1] - p[1]) / L;
            for (let k = 0; k < n; k++) {
              const sx = (k + 0.5) * L / n, cx = p[0] + dx * sx, cz = p[1] + dz * sx;
              for (let f = 0; f < s.floors; f++) {
                if (f * FLOOR_H < y0 - 0.01) continue;
                winMats.push({ x: cx - dz * 0.05, z: cz + dx * 0.05, y: f * FLOOR_H + 1.6, nx: -dz, nz: dx, f, b: b.id });
              }
            }
          }
        } else {
          wallQuad(nonres.wall, p, q, y0, H + 0.5);
        }
        arc += L;
      }
      if (b.orders) {
        flatPoly(resi.roof, ring, H + 0.02);
        // 压顶：沿外边往里一条窄带（门的颜色）
        for (let i = 0; i < ring.length; i++) {
          const p = ring[i], q = ring[(i + 1) % ring.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]);
          if (L < 0.05 || sharedH(si, p, q) >= H - 0.01) continue;
          const nx = -(q[1] - p[1]) / L * CAPW, nz = (q[0] - p[0]) / L * CAPW;
          flatQuad(resi.cap, p, q, [q[0] - nx, q[1] - nz], [p[0] - nx, p[1] - nz], H + PARA + CAPH, capCol);
        }
        // 屋面上沿女儿墙内侧再刷一圈门的颜色（约 1.6 m 宽）：远看、俯视时也认得出这栋楼归哪个门
        const inset = insetRing(ring, 1.6);
        for (let i = 0; i < ring.length; i++) {
          const j = (i + 1) % ring.length;
          flatQuad(resi.cap, ring[i], ring[j], inset[j], inset[i], H + 0.08, roofBand);
        }
      } else {
        flatPoly(nonres.roof, ring, H + 0.5);
      }
    });
    // 单元门：门、雨棚；记下外法线，机器人「在楼里」时停在门外
    for (const u of b.units) {
      const e = nearestEdge(foot, u.pos);
      doors.set(doorKey(u.pos[0], u.pos[1]), { pos: e.foot, n: e.n, t: e.t, b: b.id });
      if (!b.orders) continue;
      doorMats.push({ x: e.foot[0] + e.n[0] * 0.06, z: e.foot[1] + e.n[1] * 0.06, nx: e.n[0], nz: e.n[1] });
      const cx = e.foot[0] + e.n[0] * 0.75, cz = e.foot[1] + e.n[1] * 0.75;
      boxAt(canopyList, cx, cz, 3.4, 1.5, 3.05, 3.28, -Math.atan2(e.t[1], e.t[0]));
    }
    // 拾取用的简化体块
    const pg = new Geo();
    for (const s of segs) {
      for (let i = 0; i < s.ring.length; i++) wallQuad(pg, s.ring[i], s.ring[(i + 1) % s.ring.length], 0, s.h + (b.orders ? PARA + CAPH : 0.5));
      flatPoly(pg, s.ring, s.h + (b.orders ? PARA + CAPH : 0.5));
    }
    const proxy = new THREE.Mesh(track(pg.build()), track(new THREE.MeshBasicMaterial()));
    proxy.userData.b = b; proxy.updateMatrixWorld(true); proxies.push(proxy);
  }
  // 门窗：去掉首层单元门两侧的窗
  const doorsArr = [...doors.values()];
  const winList = winMats.filter(w => w.f > 0 || !doorsArr.some(d => Math.hypot(d.pos[0] - w.x, d.pos[1] - w.z) < 2.3));

  /* ---------- 配套建筑（商业楼、配电房等）：浅色体块，高度是示意 ---------- */
  // 单独成一组网格：门的模型载入后要重建（东北门的三拱门廊替掉商业楼正对门的那一段，见 cutBands）
  const decorBlocks = world.decor.filter(d => d.kind === "block");
  for (const d of decorBlocks) d._h = /商业/.test(d.name) ? 12.6 : 7.2;
  let decorMeshes = [];
  function decorBlock(ring, H, geo) {
    const h0 = 4.6;
    // 有路从体块下面穿过（门洞）：首层沿路让出一条通道，上面照常
    const cuts = edgeList.filter(e => {
      for (let i = 0; i < ring.length; i++) {
        const a = ring[i], c = ring[(i + 1) % ring.length];
        const cr = (o, u, v) => (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0]);
        if (cr(a, c, e.a) * cr(a, c, e.b) < 0 && cr(e.a, e.b, a) * cr(e.a, e.b, c) < 0) return true;
      }
      return false;
    });
    let ground = [ring];
    for (const e of cuts) {
      const L = Math.hypot(e.b[0] - e.a[0], e.b[1] - e.a[1]), n = [-(e.b[1] - e.a[1]) / L, (e.b[0] - e.a[0]) / L];
      const c0 = n[0] * e.a[0] + n[1] * e.a[1], hw = ROAD_W[e.c] / 2 + 1.2;
      ground = ground.flatMap(pl => [clipHalf(pl, n, c0 + hw), clipHalf(pl, [-n[0], -n[1]], -(c0 - hw))]).filter(Boolean).map(outwardRing);
    }
    const parts = cuts.length ? [...ground.map(r => [r, 0, h0]), [ring, h0, H]] : [[ring, 0, H]];
    for (const [r, y0, y1] of parts) {
      for (let i = 0; i < r.length; i++) wallQuad(geo.wall, r[i], r[(i + 1) % r.length], y0, y1);
      if (y0 > 0) {                                                    // 门洞顶面（朝下）
        const tmp = new Geo(); flatPoly(tmp, r, y0);
        for (let i = 0; i < tmp.p.length; i += 9) {
          geo.wall.v(tmp.p[i], y0, tmp.p[i + 2], 0, -1, 0); geo.wall.v(tmp.p[i + 6], y0, tmp.p[i + 8], 0, -1, 0); geo.wall.v(tmp.p[i + 3], y0, tmp.p[i + 5], 0, -1, 0);
        }
      }
    }
    flatPoly(geo.roof, ring, H);
    for (let i = 0; i < ring.length; i++) wallQuad(geo.cap, ring[i], ring[(i + 1) % ring.length], H, H + 0.45);
  }
  // cuts：门的模型里又高又大的实体 { c, size: [长, 宽], yaw }。体块上沿它的长边方向、落在它长度范围里的那一条让出来
  // （两边各留一块，切口处补墙）。只有那一条整个都在实体的宽度以内时才切，免得顺带切掉一大片别的楼。
  const decorCutLog = [];
  function buildDecor(cuts = []) {
    for (const m of decorMeshes) { root.remove(m); m.geometry.dispose(); }
    decorCutLog.length = 0;
    const geo = { wall: new Geo(), roof: new Geo(), cap: new Geo() };
    for (const d of decorBlocks) {
      let rings = [outwardRing(openRing(d.poly))];
      for (const so of cuts) {
        const u = [Math.cos(so.yaw), Math.sin(so.yaw)], n = [-u[1], u[0]], mu = [-u[0], -u[1]];
        const cu = u[0] * so.c[0] + u[1] * so.c[1], cn = n[0] * so.c[0] + n[1] * so.c[1];
        const c0 = cu - so.size[0] / 2, c1 = cu + so.size[0] / 2;
        rings = rings.flatMap(r => {
          const half = clipHalf(r, u, c0 + 0.5), mid = half && clipHalf(half, mu, -(c1 - 0.5));   // 量的时候两头各缩 0.5 米，不让切口处几厘米的错位算进来
          if (!mid) return [r];
          const ns = mid.map(p => n[0] * p[0] + n[1] * p[1]);
          if (Math.min(...ns) < cn - so.size[1] / 2 - 1.5 || Math.max(...ns) > cn + so.size[1] / 2 + 1.5) return [r];
          decorCutLog.push({ block: d.name, area: +Math.abs(signedArea(mid)).toFixed(1), across: [+Math.min(...ns).toFixed(2), +Math.max(...ns).toFixed(2)] });
          return [clipHalf(r, u, c1), clipHalf(r, mu, -c0)].filter(Boolean).map(outwardRing);
        });
      }
      for (const r of rings) decorBlock(r, d._h, geo);
    }
    decorMeshes = [add(geo.wall.build(), M.massing), add(geo.roof.build(), M.massingRoof), add(geo.cap.build(), M.massingCap)];
    rayTargets = null;
  }
  buildDecor();

  const meshes = {
    brick: add(resi.brick.build(), M.brick, { name: "resi" }),
    parapet: add(resi.parapet.build(), M.parapet, { name: "resi" }),
    plinth: add(resi.plinth.build(), M.plinth, { name: "resi" }),
    roof: add(resi.roof.build(), M.roof, { name: "resi" }),
    cap: add(resi.cap.build(), M.cap, { name: "resi-cap" }),
    canopy: add(merged(canopyList), M.canopy, { name: "resi" }),
  };
  add(nonres.wall.build(), M.massing);
  add(nonres.roof.build(), M.massingRoof);
  // 窗、门：实例化的贴图面片
  const instQuads = (list, w, h, mat, yOf) => {
    const g = new THREE.PlaneGeometry(w, h);
    const im = new THREE.InstancedMesh(g, mat, list.length);
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), one = new THREE.Vector3(1, 1, 1), pos = new THREE.Vector3();
    list.forEach((it, i) => {
      q.setFromAxisAngle(up, Math.atan2(it.nx, it.nz));
      m4.compose(pos.set(it.x, yOf(it), it.z), q, one); im.setMatrixAt(i, m4);
    });
    im.instanceMatrix.needsUpdate = true; im.computeBoundingSphere();
    im.castShadow = false; im.receiveShadow = true; im.name = "resi";
    root.add(im); return im;
  };
  meshes.win = instQuads(winList, 1.5, 1.5, M.win, it => it.y);
  meshes.door = instQuads(doorMats, 1.9, 2.5, M.door, () => 1.25);

  /* ---------- 围墙 ---------- */
  {
    const list = [], caps = [];
    for (const pl of world.backdrop.walls) for (let i = 0; i + 1 < pl.length; i++) {
      boxAlong(list, pl[i], pl[i + 1], 0.32, 0, 1.55);
      boxAlong(caps, pl[i], pl[i + 1], 0.44, 1.55, 1.72);
    }
    add(merged(list), M.wall);
    add(merged(caps), M.wallCap);
  }

  /* ---------- 树：草地里撒点（随机数固定，每次打开都一样），避开路、楼、单元门、门站 ---------- */
  const garden = world.decor.find(d => d.kind === "green" && /中心花园/.test(d.name));
  const stationsPre = world.gates.map(g => g.station);
  const maskBlock = rasterize(g => {
    for (const b of world.buildings) { pathOf(g, b.poly, true); g.fill(); g.lineWidth = 5.5; g.stroke(); }
    for (const d of decorBlocks) { pathOf(g, d.poly, true); g.fill(); g.lineWidth = 5; g.stroke(); }
    g.lineWidth = 3.2; for (const pl of world.backdrop.walls) { pathOf(g, pl); g.stroke(); }
    for (const d of doors.values()) { g.beginPath(); g.arc(d.pos[0], d.pos[1], 6, 0, Math.PI * 2); g.fill(); }
    for (const p of stationsPre) { g.beginPath(); g.arc(p[0], p[1], 18, 0, Math.PI * 2); g.fill(); }
    for (const gt of world.gates) { g.beginPath(); g.arc(gt.pos[0], gt.pos[1], 9, 0, Math.PI * 2); g.fill(); }
    for (const d of world.decor) if (d.kind === "vgate") { g.beginPath(); g.arc(d.pos[0], d.pos[1], 7, 0, Math.PI * 2); g.fill(); }
  });
  const maskNearRoad = rasterize(g => { for (const e of edgeList) { g.lineWidth = ROAD_W[e.c] + 7.5; pathOf(g, [e.a, e.b]); g.stroke(); } });
  const trees = { round: [], cone: [], small: [] };
  {
    const rnd = rng(20261122), inGarden = (x, z) => garden && ((x - garden.ellipse[0]) / garden.ellipse[2]) ** 2 + ((z - garden.ellipse[1]) / garden.ellipse[3]) ** 2 < 1;
    const ok = (x, z) => maskAt(maskLawn, x, z) > 200 && !maskAt(maskNearRoad, x, z) && !maskAt(maskBlock, x, z);
    // 低频噪声：树成丛，中间留出草坪，不是均匀撒满
    const CELL = 26, smooth = t => t * t * (3 - 2 * t);
    const noise = (x, z) => {
      const i = Math.floor(x / CELL), j = Math.floor(z / CELL), fx = smooth(x / CELL - i), fz = smooth(z / CELL - j);
      const a = hash2(i, j), b = hash2(i + 1, j), c = hash2(i, j + 1), d = hash2(i + 1, j + 1);
      return a + (b - a) * fx + (c - a) * fz + (a - b - c + d) * fx * fz;
    };
    for (let z = 0; z < world.map_size[1]; z += 6) for (let x = 0; x < world.map_size[0]; x += 6) {
      const n = noise(x, z), gd = inGarden(x, z);
      const keep = gd ? (n > 0.45 ? 0.62 : 0.2) : n > 0.6 ? 0.5 : n > 0.42 ? 0.16 : 0.03;
      const r0 = rnd(), px = x + (rnd() - 0.5) * 5, pz = z + (rnd() - 0.5) * 5, k = rnd(), s = 0.92 + rnd() * 0.42, c = Math.floor(rnd() * 5), ro = rnd() * Math.PI * 2;
      if (r0 > keep || !ok(px, pz)) continue;
      const kind = k < 0.64 ? "round" : k < 0.84 ? "cone" : "small";
      trees[kind].push({ x: px, z: pz, s, c, r: ro });
    }
    // 城市道路两侧的行道树（小区外，只沿着地图范围内的一段）
    for (const s of streets) {
      const a = s.a, L = Math.hypot(s.b[0] - a[0], s.b[1] - a[1]);
      for (const side of [-1, 1]) for (let t = 0; t < L; t += 12) {
        const off = side * (s.w / 2 + 2.4), x = a[0] + s.d[0] * t - s.d[1] * off, z = a[1] + s.d[1] * t + s.d[0] * off;
        if (x < -40 || z < -40 || x > world.map_size[0] + 40 || z > world.map_size[1] + 40) continue;
        if (maskAt(maskNearRoad, x, z) || maskAt(maskBlock, x, z)) continue;
        if (streets.some(o => o !== s && distSeg(x, z, o.a, o.b) < o.w / 2 + 5)) continue;
        if (inPoly(x, z, world.boundary)) continue;
        trees.round.push({ x, z, s: 0.78 + rnd() * 0.2, c: Math.floor(rnd() * 5), r: rnd() * 6.28 });
      }
    }
  }
  // 每种树一对实例网格（树冠、树干）；门的模型载入后，落在门卫房、门站设备、车位里的树藏起来（缩成 0），门的设计里的树另种一组。
  // 跟车时挡在镜头和车之间、或者离镜头不到 10 米的树也暂时藏起来（cutFollowTrees），镜头移开、不跟了就放回来
  const treeSets = [], allTreeSets = [];                       // 程序撒的树；所有树（再加上门的设计里的树）
  const CROWN = { round: [4.9, 2.6], cone: [4.6, 3.2], small: [2.7, 1.7] };   // 树冠中心高度、半径（s = 1 时，米）
  const TREE_H = 7.3;                                          // 圆冠树 s = 1 时大约多高（米）
  const treeGeo = (() => {
    const crownR = new THREE.IcosahedronGeometry(2.6, 1); crownR.scale(1, 0.92, 1); crownR.translate(0, 4.9, 0);
    const trunkR = new THREE.CylinderGeometry(0.2, 0.28, 2.8, 6); trunkR.translate(0, 1.4, 0);
    const crownC = new THREE.ConeGeometry(2.1, 6.2, 7); crownC.translate(0, 4.6, 0);
    const trunkC = new THREE.CylinderGeometry(0.18, 0.24, 1.8, 6); trunkC.translate(0, 0.9, 0);
    const crownS = new THREE.IcosahedronGeometry(1.7, 1); crownS.translate(0, 2.7, 0);
    const trunkS = new THREE.CylinderGeometry(0.14, 0.2, 1.4, 6); trunkS.translate(0, 0.7, 0);
    return { round: [crownR, trunkR, PAL.crowns], cone: [crownC, trunkC, PAL.conifer], small: [crownS, trunkS, PAL.crowns] };
  })();
  Object.values(treeGeo).forEach(([a, b]) => { track(a); track(b); });
  const treeTmp = { col: new THREE.Color(), m4: new THREE.Matrix4(), q: new THREE.Quaternion(), v: new THREE.Vector3(), sv: new THREE.Vector3(), up: new THREE.Vector3(0, 1, 0) };
  function setTree(ts, i) {                                    // 藏不藏 = 门的模型要藏 || 跟车要藏
    const t = ts.list[i], T = treeTmp;
    if (ts.base[i] || ts.cut[i]) T.m4.makeScale(0, 0, 0);
    else { T.q.setFromAxisAngle(T.up, t.r); T.m4.compose(T.v.set(t.x, t.y ?? groundAt(t.x, t.z), t.z), T.q, T.sv.set(t.s, t.s * (0.92 + (t.c % 3) * 0.06), t.s)); }
    ts.ic.setMatrixAt(i, T.m4); ts.it.setMatrixAt(i, T.m4);
  }
  function plant(list, kind) {
    if (!list.length) return null;
    const [crown, trunk, palette] = treeGeo[kind], n = list.length, [ch, cr] = CROWN[kind];
    const ts = { list, ic: new THREE.InstancedMesh(crown, M.crown, n), it: new THREE.InstancedMesh(trunk, M.trunk, n),
                 base: new Uint8Array(n), cut: new Uint8Array(n), crown: new Float32Array(n * 4) };
    ts.ic.name = "tree-crown"; ts.it.name = "tree-trunk";
    list.forEach((t, i) => {
      setTree(ts, i); ts.ic.setColorAt(i, treeTmp.col.set(palette[t.c % palette.length]));
      const sy = t.s * (0.92 + (t.c % 3) * 0.06);
      ts.crown.set([t.x, (t.y ?? groundAt(t.x, t.z)) + ch * sy, t.z, cr * t.s], i * 4);
    });
    for (const im of [ts.ic, ts.it]) { im.castShadow = true; im.receiveShadow = true; im.computeBoundingSphere(); root.add(im); }
    allTreeSets.push(ts);
    return ts;
  }
  for (const kind of ["round", "cone", "small"]) { const ts = plant(trees[kind], kind); if (ts) treeSets.push(ts); }
  // hidden(x, z) 为真的树藏起来；改完要重算阴影
  function hideTrees(hidden) {
    for (const ts of treeSets) {
      ts.list.forEach((t, i) => { ts.base[i] = hidden(t.x, t.z) ? 1 : 0; setTree(ts, i); });
      ts.ic.instanceMatrix.needsUpdate = ts.it.instanceMatrix.needsUpdate = true;
    }
  }
  // 跟车：树冠（当成球）离「镜头 → 车」这条线不到半径 + 0.6 米、或者离镜头不到 10 米 + 半径，就先藏起来；
  // 离开到半径 + 1.5 米、10.5 米以外才放回来，免得在边上一闪一闪。只改实例矩阵，阴影图不重画（树影留着）。
  // cam、tgt 是 Vector3；cam 为 null 表示全部放回来。返回有没有树变了
  let cutTreesOn = true;
  function cutFollowTrees(cam, tgt) {
    let any = false;
    const on = !!cam && cutTreesOn;
    const x0 = on ? Math.min(cam.x, tgt.x) - 16 : 0, x1 = on ? Math.max(cam.x, tgt.x) + 16 : 0;
    const z0 = on ? Math.min(cam.z, tgt.z) - 16 : 0, z1 = on ? Math.max(cam.z, tgt.z) + 16 : 0;
    const dx = on ? tgt.x - cam.x : 0, dy = on ? tgt.y - cam.y : 0, dz = on ? tgt.z - cam.z : 0, L2 = dx * dx + dy * dy + dz * dz || 1;
    for (const ts of allTreeSets) {
      let changed = false;
      const C = ts.crown;
      for (let i = 0; i < ts.list.length; i++) {
        const k = i * 4, cx = C[k], cz = C[k + 2];
        let want = 0;
        if (on && cx > x0 && cx < x1 && cz > z0 && cz < z1) {
          const cy = C[k + 1], r = C[k + 3], was = ts.cut[i];
          const t = clamp(((cx - cam.x) * dx + (cy - cam.y) * dy + (cz - cam.z) * dz) / L2, 0, 1);
          const dSeg = Math.hypot(cam.x + dx * t - cx, cam.y + dy * t - cy, cam.z + dz * t - cz);
          const dCam = Math.hypot(cam.x - cx, cam.y - cy, cam.z - cz);
          want = dSeg < r + (was ? 1.5 : 0.6) || dCam < r + (was ? 10.5 : 10) ? 1 : 0;
        }
        if (want !== ts.cut[i]) { ts.cut[i] = want; setTree(ts, i); changed = true; }
      }
      if (changed) { ts.ic.instanceMatrix.needsUpdate = ts.it.instanceMatrix.needsUpdate = true; any = true; }
    }
    return any;
  }

  /* ---------- 文字：路名写在路面上，楼号写在屋顶上 ---------- */
  const flatLabels = [];                       // 随镜头方位转动、始终正着读的平放文字
  function flatText(text, x, y, z, h, { color = PAL.label, weight = 600, alpha = 0.92, follow = true, angle = 0, maxW = 0 } = {}) {
    const c = textCanvas(text, { font: FONT, px: 96, weight, color, alpha });
    const tex = track(canvasTex(c, renderer));
    let w = h * c.width / c.height;
    if (maxW && w > maxW) { h *= maxW / w; w = maxW; }
    const mat = track(new THREE.MeshStandardMaterial({ map: tex, transparent: true, depthWrite: false, roughness: 1,
      polygonOffset: true, polygonOffsetUnits: -3 }));
    const geo = track(new THREE.PlaneGeometry(w, h)); geo.rotateX(-Math.PI / 2);
    const m = new THREE.Mesh(geo, mat); m.receiveShadow = true; m.renderOrder = 2;
    const grp = new THREE.Group(); grp.position.set(x, y, z); grp.rotation.y = angle; grp.add(m); root.add(grp);
    if (follow) flatLabels.push({ grp, mesh: m, base: h });
    return grp;
  }
  // 默认视角（东南往西北看）下读得顺的方向
  const defaultAz = Math.atan2(1, 1);
  for (const s of streets) {
    let ang = Math.atan2(-s.d[1], s.d[0]);                             // 文字沿路
    const upx = -Math.sin(ang), upz = -Math.cos(ang);                  // 文字「上」方向
    if (upx * -Math.sin(defaultAz) + upz * -Math.cos(defaultAz) < 0) ang += Math.PI;
    flatText(s.name, s.label[0], LV.streetLine + 0.02, s.label[1], Math.min(8, s.w * 0.66), { color: "#fbfaf7", weight: 600, alpha: 0.95, follow: false, angle: ang });
  }
  for (const [id, info] of bldInfo) {
    const b = info.b, mid = [(b.axis[0][0] + b.axis[1][0]) / 2, (b.axis[0][1] + b.axis[1][1]) / 2];
    const h = heightAt(info, mid[0], mid[1]);
    info.label = flatText(String(id), mid[0], h + (b.orders ? 0.14 : 0.62), mid[1], b.orders ? 9 : 6.5, { color: b.orders ? "#3a3633" : PAL.muted });
    info.badgeAt = [b.axis[1][0], heightAt(info, b.axis[1][0], b.axis[1][1]) + (b.orders ? PARA + CAPH : 0.5), b.axis[1][1]];
  }
  for (const d of world.decor) {
    if (d.kind === "block" && d.name) {
      const w = Math.min(d.rect[2], d.rect[3]) * 0.95;
      if (w >= 9) flatText(d.name, d.rect[0] + d.rect[2] / 2, d._h + 0.5, d.rect[1] + d.rect[3] / 2, 4.2, { color: PAL.muted, weight: 500, maxW: Math.max(d.rect[2], d.rect[3]) < 40 ? w : 0 });
    } else if (d.kind === "label") {
      const b = world.buildings.find(x => inPoly(d.pos[0], d.pos[1], x.poly));
      const y = b ? bldInfo.get(b.id).top + 0.56 : 0.5;
      flatText(d.name, d.pos[0], y, d.pos[1] - (b ? 7 : 0), 4.5, { color: PAL.muted, weight: 500 });
    } else if (d.kind === "green" && d.name) {
      flatText(d.name, d.ellipse[0], LV.lawn + 0.03, d.ellipse[1], 5.5, { color: "#5f6f4c", weight: 500, alpha: 0.85 });
    } else if (d.kind === "vgate") {                                    // 地库出入口：地面上的小圆牌
      const geo = new Geo(); disc(geo, d.pos, 3.4, LV.road + 0.03, 28);
      add(geo.build(), std("#faf8f3"), { cast: false });
      const ring = new Geo();
      for (let i = 0; i < 28; i++) {
        const a0 = i / 28 * Math.PI * 2, a1 = (i + 1) / 28 * Math.PI * 2, r0 = 3.0, r1 = 3.4, c = d.pos;
        flatQuad(ring, [c[0] + Math.cos(a0) * r0, c[1] + Math.sin(a0) * r0], [c[0] + Math.cos(a0) * r1, c[1] + Math.sin(a0) * r1],
                 [c[0] + Math.cos(a1) * r1, c[1] + Math.sin(a1) * r1], [c[0] + Math.cos(a1) * r0, c[1] + Math.sin(a1) * r0], LV.road + 0.05);
      }
      add(ring.build(), std("#a29e94"), { cast: false });
      flatText(d.name, d.pos[0], LV.road + 0.07, d.pos[1], 3.6, { color: PAL.muted });
    }
  }

  /* ---------- 门：两根门柱 + 横梁；门牌（门号、门名、排队几单）浮在上面 ---------- */
  const gateInfo = world.gates.map(g => {
    const e = edgeList.find(x => x.na === g.node || x.nb === g.node);
    const other = e.na === g.node ? e.b : e.a, L = Math.hypot(other[0] - g.pos[0], other[1] - g.pos[1]);
    const d = [(other[0] - g.pos[0]) / L, (other[1] - g.pos[1]) / L], n = [-d[1], d[0]];
    return { g, d, n, hw: ROAD_W[e.c] / 2 };
  });
  // 每个门单独一组网格：这个门有设计模型（web/models/gates/）时整组藏起来
  for (const gi of gateInfo) {
    const posts = [], beams = [], { g, n, hw } = gi, ang = -Math.atan2(n[1], n[0]);
    for (const s of [-1, 1]) boxAt(posts, g.pos[0] + n[0] * s * (hw + 0.9), g.pos[1] + n[1] * s * (hw + 0.9), 0.9, 0.9, 0, 5.2, ang);
    boxAt(beams, g.pos[0], g.pos[1], 2 * hw + 2.8, 0.7, 5.2, 5.75, ang);
    gi.meshes = [add(merged(posts), M.post), add(merged(beams), M.dark)];
  }

  /* ---------- 门站：小亭子 + 车位 ---------- */
  const roadSegs = edgeList.map(e => ({ a: e.a, b: e.b, hw: ROAD_W[e.c] / 2 }));
  const blockPolys = [...world.buildings.map(b => b.poly), ...decorBlocks.map(d => d.poly)].map(p => {
    const xs = p.map(q => q[0]), zs = p.map(q => q[1]);
    return { p, x0: Math.min(...xs), x1: Math.max(...xs), z0: Math.min(...zs), z1: Math.max(...zs) };
  });
  // 门的设计模型载入后，门卫房、门廊这些实体（solids）和门站设备（equipment）也算障碍：{ c, u: 长边方向, hl, hw, w: 分数 }
  const gateObs = [];
  const inRect = (o, x, z, pad = 0) => {
    const dx = x - o.c[0], dz = z - o.c[1];
    return Math.abs(dx * o.u[0] + dz * o.u[1]) <= o.hl + pad && Math.abs(-dx * o.u[1] + dz * o.u[0]) <= o.hw + pad;
  };
  function obstacleScore(x, z) {
    for (const o of gateObs) if (inRect(o, x, z)) return o.w;
    for (const o of blockPolys) if (x >= o.x0 && x <= o.x1 && z >= o.z0 && z <= o.z1 && inPoly(x, z, o.p)) return 1;
    for (const pl of world.backdrop.walls) for (let i = 0; i + 1 < pl.length; i++) if (distSeg(x, z, pl[i], pl[i + 1]) < 0.9) return 1;
    for (const r of roadSegs) if (distSeg(x, z, r.a, r.b) < r.hw + 0.6) return 0.9;
    for (const s of streets) if (distSeg(x, z, s.a, s.b) < s.w / 2) return 0.45;
    if (maskAt(maskLawn, x, z) > 127) return 0.15;
    return 0;
  }
  const stations = gateInfo.map((gi, idx) => {
    const { g, d, hw } = gi, P = g.station;
    const w = [P[0] - g.pos[0], P[1] - g.pos[1]], along = w[0] * d[0] + w[1] * d[1];
    let u = [w[0] - d[0] * along, w[1] - d[1] * along]; const ul = Math.hypot(u[0], u[1]);
    u = ul > 0.5 ? [u[0] / ul, u[1] / ul] : [-d[1], d[0]];
    const pu = Math.max(w[0] * u[0] + w[1] * u[1], hw + 1.2 + STATION.kioskU / 2);
    return { idx, gi, u, v: d, pu, pv: along, cols: 0, rows: 0, shift: null, kiosk: null, pad: null, model: null };
  });
  const toWorld = (st, a, b) => [st.gi.g.pos[0] + st.u[0] * a + st.v[0] * b, st.gi.g.pos[1] + st.u[1] * a + st.v[1] * b];
  function layoutStation(st, fleet) {
    const cols = Math.max(3, Math.ceil(Math.sqrt(Math.max(1, fleet)))), rows = Math.max(1, Math.ceil(fleet / cols));
    if (st.model) { layoutModelled(st, fleet, cols); return; }
    const ku0 = st.pu - STATION.kioskU / 2, pu0 = ku0 + STATION.kioskU + STATION.gap;
    const depth = Math.max(rows * STATION.cellV, STATION.kioskV), span = pu0 + cols * STATION.cellU - ku0;
    let best = null;
    for (const sh of [0, 1.5, -1.5, 3, -3, 4.5, -4.5, 6, -6, 8, -8, 10, -10, 12, -12]) {
      let score = Math.abs(sh) * 0.04 * span;
      for (let a = 0.5; a < span; a += 1) for (let bb = 0.5; bb < depth; bb += 1) {
        const p = toWorld(st, ku0 + a, st.pv + sh - depth / 2 + bb);
        score += obstacleScore(p[0], p[1]);
      }
      if (!best || score < best.score - 1e-6) best = { score, sh };
    }
    Object.assign(st, { cols, rows, ku0, pu0, shift: best.sh, vc: st.pv + best.sh });
  }
  // 有设计模型的门：没有小亭子；车位在设计的门站设备旁边找一块空地（不压设备、门卫房、楼、路，不出小区，
  // 和门站之间不隔着围墙），在门站周围 ±26 米里逐米试，分数 = 车位上障碍的平均分 + 离门站每米 0.01；
  // 车位也不放到门站朝街的那一侧（沿进门的路往外超过 6 米），那是骑手交外卖的地方
  const crosses = (p, q, a, b) => {
    const cr = (o, u, v) => (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0]);
    return cr(p, q, a) * cr(p, q, b) < 0 && cr(a, b, p) * cr(a, b, q) < 0;
  };
  function obstacleGrid(st) {
    const R = 46, res = 0.75, n = Math.ceil(2 * R / res), c = st.model.station, data = new Float32Array(n * n);
    const walls = [];
    for (const pl of world.backdrop.walls) for (let i = 0; i + 1 < pl.length; i++) walls.push([pl[i], pl[i + 1]]);
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const x = c[0] - R + (i + 0.5) * res, z = c[1] - R + (j + 0.5) * res;
      let v = Math.max(obstacleScore(x, z), inPoly(x, z, world.boundary) ? 0 : 0.5);
      if (walls.some(([a, b]) => crosses(c, [x, z], a, b))) v = Math.max(v, 0.6);
      data[j * n + i] = v;
    }
    return { x0: c[0] - R, z0: c[1] - R, res, n, data };
  }
  // 门站附近地方紧（东南门夹在门区和幼儿园围墙之间）：列数在 2–5 之间也试一试，平常的列数稍微优先
  function layoutModelled(st, fleet, cols0) {
    const g = st.gi.g, P = st.model.station;
    if (!st.grid) st.grid = obstacleGrid(st);
    const G = st.grid, at = (x, z) => {
      const i = Math.floor((x - G.x0) / G.res), j = Math.floor((z - G.z0) / G.res);
      return i < 0 || j < 0 || i >= G.n || j >= G.n ? 1 : G.data[j * G.n + i];
    };
    const w = [P[0] - g.pos[0], P[1] - g.pos[1]], a0 = w[0] * st.u[0] + w[1] * st.u[1], b0 = w[0] * st.v[0] + w[1] * st.v[1];
    let best = null;
    for (const cols of new Set([cols0, 2, 3, 4, 5])) {
      if (cols > Math.max(2, fleet)) continue;
      const rows = Math.max(1, Math.ceil(fleet / cols)), W = cols * STATION.cellU, D = rows * STATION.cellV;
      for (let da = -26; da <= 26; da += 1) for (let db = -26; db <= 26; db += 1) {
        const ac = a0 + da, bc = b0 + db;
        let sum = 0, n = 0;
        for (let i = 0.2; i < W + 0.6; i += 1.1) for (let j = 0.2; j < D + 0.6; j += 1.1) {
          const p = toWorld(st, ac - W / 2 - 0.3 + i, bc - D / 2 - 0.3 + j); sum += at(p[0], p[1]); n++;
        }
        const score = sum / n + 0.01 * Math.hypot(da, db) + (db < -3 ? 0.35 : 0) + (cols === cols0 ? 0 : 0.03);
        if (!best || score < best.score - 1e-9) best = { score, ac, bc, cols, rows, W };
      }
    }
    Object.assign(st, { cols: best.cols, rows: best.rows, pu0: best.ac - best.W / 2, vc: best.bc, shift: 0, padScore: +best.score.toFixed(3) });
  }
  const kioskGroup = new THREE.Group(); root.add(kioskGroup);
  const padGroup = new THREE.Group(); root.add(padGroup);
  let stationModel = null;                                         // 可选的 station.glb
  const bandMats = {};
  function buildKiosk(st) {
    if (st.kiosk) { kioskGroup.remove(st.kiosk); st.kiosk.traverse(o => { if (o.geometry && !stationModel) o.geometry.dispose(); }); st.kiosk = null; }
    if (st.model) return;                                          // 设计模型里有门站设备，不要小亭子
    const grp = new THREE.Group();
    const c = toWorld(st, st.ku0 + STATION.kioskU / 2, st.vc), ang = -Math.atan2(st.v[1], st.v[0]);
    const gid = st.gi.g.id;
    if (!bandMats[gid]) bandMats[gid] = std(GATE_COLOR[gid], { roughness: 0.7 });
    if (stationModel) {
      const m = stationModel.clone(true);
      m.position.set(c[0], 0, c[1]); m.rotation.y = Math.atan2(-st.u[0], -st.u[1]);   // 模型的 +z 朝门前路
      grp.add(m);
    } else {
      const parts = (list, mat) => { const g = merged(list); if (g) { const m = new THREE.Mesh(g, mat); m.castShadow = m.receiveShadow = true; grp.add(m); } };
      const body = [], glass = [], roof = [], band = [], base = [];
      const at = (a, b) => toWorld(st, st.ku0 + a, st.vc + b);
      let p = at(STATION.kioskU / 2, 0); boxAt(base, p[0], p[1], STATION.kioskV + 0.6, STATION.kioskU + 0.6, 0, 0.18, ang);
      boxAt(body, p[0], p[1], STATION.kioskV, STATION.kioskU - 0.4, 0.18, 3.3, ang);
      p = at(0.2, 0); boxAt(glass, p[0], p[1], STATION.kioskV - 1.0, 0.12, 0.95, 2.7, ang);   // 朝门前路的取餐窗口
      p = at(STATION.kioskU - 0.2, 0); boxAt(glass, p[0], p[1], STATION.kioskV - 1.6, 0.12, 0.6, 2.6, ang);   // 朝车位一侧（装外卖）
      p = at(STATION.kioskU / 2, 0); boxAt(roof, p[0], p[1], STATION.kioskV + 1.0, STATION.kioskU + 0.8, 3.3, 3.62, ang);
      // 屋檐一圈门的颜色（只是一道边，不是整块屋顶）
      const RU = STATION.kioskU + 1.24, RV = STATION.kioskV + 1.44, t = 0.22;
      for (const s of [-1, 1]) {
        const q1 = at(STATION.kioskU / 2 + s * (RU - t) / 2, 0); boxAt(band, q1[0], q1[1], RV, t, 3.24, 3.7, ang);
        const q2 = at(STATION.kioskU / 2, s * (RV - t) / 2); boxAt(band, q2[0], q2[1], t, RU, 3.24, 3.7, ang);
      }
      parts(base, M.post); parts(body, M.kiosk); parts(glass, M.glass); parts(roof, M.kiosk);
      parts(band, bandMats[gid]);
    }
    kioskGroup.add(grp); st.kiosk = grp;
  }
  function buildPad(st) {
    if (st.pad) { padGroup.remove(st.pad); st.pad.geometry.dispose(); st.pad.material.map.dispose(); st.pad.material.dispose(); }
    const W = st.cols * STATION.cellU, D = st.rows * STATION.cellV;
    const g = new THREE.PlaneGeometry(W + 0.6, D + 0.6); g.rotateX(-Math.PI / 2);
    const tex = T.bay.clone(); tex.repeat.set((W + 0.6) / STATION.cellU, (D + 0.6) / STATION.cellV); tex.offset.set(-0.3 / STATION.cellU, -0.3 / STATION.cellV); tex.needsUpdate = true;
    const mat = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.95, color: new THREE.Color("#ffffff").lerp(new THREE.Color(GATE_COLOR[st.gi.g.id]), 0.12) });
    const m = new THREE.Mesh(g, mat);
    const c = toWorld(st, st.pu0 + W / 2, st.vc);
    // 平面的本地 x 轴对齐 u（列方向）、本地 z 轴对齐 ±v（行方向）
    m.position.set(c[0], LV.pad, c[1]); m.rotation.y = Math.atan2(-st.u[1], st.u[0]);
    m.receiveShadow = true;
    padGroup.add(m); st.pad = m;
  }
  // 车位中心（世界坐标）：第 i 个，按列先排
  const slotPos = (st, i) => toWorld(st, st.pu0 + (i % st.cols + 0.5) * STATION.cellU, st.vc - st.rows * STATION.cellV / 2 + (Math.floor(i / st.cols) + 0.5) * STATION.cellV);

  /* ---------- 机器人：实例化（车身按状态着色、深色底盘和屏幕、浅色顶盖），脚下一个状态色圆环 ---------- */
  let CAP = 256;
  const robotGeo = (() => {
    // 内置机器人（车头朝 +z）：深色底盘和轮子，车身按状态着色、前上角做圆，前脸一块深色屏幕和两只「眼睛」，
    // 车身底部一圈浅色灯带，顶上一块浅色顶盖。真实约 0.45 × 0.55 × 0.65 米，这里放大约 5 倍
    const W = 2.1, L = 2.6, H = 2.3, rf = 0.6, rb = 0.3, B = 0.08, y0 = 0.78;
    const sh = new THREE.Shape();
    sh.moveTo(-L / 2, 0); sh.lineTo(L / 2, 0); sh.lineTo(L / 2, H - rf); sh.quadraticCurveTo(L / 2, H, L / 2 - rf, H);
    sh.lineTo(-L / 2 + rb, H); sh.quadraticCurveTo(-L / 2, H, -L / 2, H - rb); sh.closePath();
    const body = new THREE.ExtrudeGeometry(sh, { depth: W, bevelEnabled: true, bevelThickness: B, bevelSize: B, bevelSegments: 2, curveSegments: 6 });
    body.translate(0, 0, -W / 2); body.rotateY(-Math.PI / 2); body.translate(0, y0, 0);
    body.clearGroups(); body.deleteAttribute("uv");
    const dark = [], light = [];
    boxAt(dark, 0, 0, W + 0.22, L + 0.2, 0.26, y0, 0);                           // 底盘
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
      const wg = new THREE.CylinderGeometry(0.28, 0.28, 0.24, 12); wg.rotateZ(Math.PI / 2); wg.translate(sx * (W / 2 - 0.12), 0.28, sz * (L / 2 - 0.42));
      dark.push(wg.toNonIndexed());
    }
    boxAt(dark, 0, L / 2 + B + 0.02, 1.5, 0.05, y0 + 1.0, y0 + 1.62, 0);            // 前脸屏幕
    for (const sx of [-1, 1]) boxAt(light, sx * 0.32, L / 2 + B + 0.05, 0.26, 0.03, y0 + 1.33, y0 + 1.41, 0);   // 眼睛
    boxAt(light, 0, 0, W + 2 * B + 0.04, L + 2 * B + 0.04, y0, y0 + 0.14, 0);       // 灯带
    boxAt(light, 0, -0.14, 1.6, 1.5, y0 + H + B, y0 + H + B + 0.1, 0);              // 顶盖
    return { body, dark: merged(dark), light: merged(light) };       // ExtrudeGeometry 本来就是非索引的
  })();
  const robotMats = {
    body: track(new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.55, metalness: 0 })),
    dark: track(new THREE.MeshStandardMaterial({ color: "#2f3033", roughness: 0.6 })),
    light: track(new THREE.MeshStandardMaterial({ color: "#f7f5f0", roughness: 0.5 })),
    ring: track(new THREE.MeshBasicMaterial({ map: T.ring, transparent: true, depthWrite: false, toneMapped: false,
      polygonOffset: true, polygonOffsetUnits: -2 })),
    halo: track(new THREE.MeshBasicMaterial({ map: T.halo, transparent: true, depthWrite: false, toneMapped: false,
      polygonOffset: true, polygonOffsetUnits: -1 })),
  };
  const RING_D = 3.7;                      // 脚下圆环的直径（米），远看时再放大
  const ringGeo = track(new THREE.PlaneGeometry(RING_D, RING_D)); ringGeo.rotateX(-Math.PI / 2);
  const robotLayer = new THREE.Group(); scene.add(robotLayer);
  let robotParts = [];                     // [{ mesh, tint }]
  let ringMesh = null, haloMesh = null;
  function buildRobotMeshes(parts) {
    for (const p of robotParts) { robotLayer.remove(p.mesh); p.mesh.dispose(); }
    for (const m of [ringMesh, haloMesh]) if (m) { robotLayer.remove(m); m.dispose(); }
    haloMesh = new THREE.InstancedMesh(ringGeo, robotMats.halo, CAP);
    haloMesh.count = 0; haloMesh.frustumCulled = false; haloMesh.renderOrder = 0;
    robotLayer.add(haloMesh);
    robotParts = parts.map(({ geo, mat, tint }) => {
      const m = new THREE.InstancedMesh(geo, mat, CAP);
      m.count = 0; m.frustumCulled = false; m.castShadow = false; m.receiveShadow = true;
      if (tint) m.setColorAt(0, new THREE.Color("#ffffff"));
      robotLayer.add(m); return { mesh: m, tint };
    });
    ringMesh = new THREE.InstancedMesh(ringGeo, robotMats.ring, CAP);
    ringMesh.count = 0; ringMesh.frustumCulled = false; ringMesh.renderOrder = 1;
    ringMesh.setColorAt(0, new THREE.Color("#ffffff"));
    robotLayer.add(ringMesh);
  }
  let builtInParts = [
    { geo: track(robotGeo.body), mat: robotMats.body, tint: true },
    { geo: track(robotGeo.dark), mat: robotMats.dark, tint: false },
    { geo: track(robotGeo.light), mat: robotMats.light, tint: false },
  ];
  let currentParts = builtInParts;
  buildRobotMeshes(currentParts);

  // 车上几单：小圆牌（状态色底、白字），固定像素大小
  const digitMats = new Map(), digitPool = [];
  const digitLayer = new THREE.Group(); scene.add(digitLayer);
  function digitMat(state, n) {
    const key = state + n;
    if (!digitMats.has(key)) {
      const S = 64, c = makeCanvas(S, S), g = c.getContext("2d");
      g.fillStyle = STATE[state].color; g.beginPath(); g.arc(S / 2, S / 2, S / 2 - 3, 0, Math.PI * 2); g.fill();
      g.lineWidth = 4; g.strokeStyle = "#ffffff"; g.stroke();
      g.fillStyle = "#ffffff"; g.font = `600 36px ${FONT}`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(String(n), S / 2, S / 2 + 2);
      digitMats.set(key, new THREE.SpriteMaterial({ map: canvasTex(c, renderer, { mips: false }), sizeAttenuation: false, toneMapped: false, fog: false, depthWrite: false }));
    }
    return digitMats.get(key);
  }

  /* ---------- 路线虚线：所有机器人共用一个 LineSegments2 ---------- */
  let routeCap = 4096;
  const routeGeo = new LineSegmentsGeometry();
  let routeBuf = null, routeColBuf = null, routeDistBuf = null;
  function allocRoutes(cap) {
    routeCap = cap;
    routeBuf = new THREE.InstancedInterleavedBuffer(new Float32Array(cap * 6), 6, 1); routeBuf.setUsage(THREE.DynamicDrawUsage);
    routeColBuf = new THREE.InstancedInterleavedBuffer(new Float32Array(cap * 6), 6, 1); routeColBuf.setUsage(THREE.DynamicDrawUsage);
    routeDistBuf = new THREE.InstancedInterleavedBuffer(new Float32Array(cap * 2), 2, 1); routeDistBuf.setUsage(THREE.DynamicDrawUsage);
    routeGeo.setAttribute("instanceStart", new THREE.InterleavedBufferAttribute(routeBuf, 3, 0));
    routeGeo.setAttribute("instanceEnd", new THREE.InterleavedBufferAttribute(routeBuf, 3, 3));
    routeGeo.setAttribute("instanceColorStart", new THREE.InterleavedBufferAttribute(routeColBuf, 3, 0));
    routeGeo.setAttribute("instanceColorEnd", new THREE.InterleavedBufferAttribute(routeColBuf, 3, 3));
    routeGeo.setAttribute("instanceDistanceStart", new THREE.InterleavedBufferAttribute(routeDistBuf, 1, 0));
    routeGeo.setAttribute("instanceDistanceEnd", new THREE.InterleavedBufferAttribute(routeDistBuf, 1, 1));
  }
  allocRoutes(routeCap);
  routeGeo.instanceCount = 0;
  const routeMat = new LineMaterial({ color: 0xffffff, linewidth: 2.6, vertexColors: true, dashed: true, dashSize: 1, gapSize: 0.75,
    transparent: true, opacity: 0.95, depthWrite: false, worldUnits: false, toneMapped: false });
  const routes = new LineSegments2(routeGeo, routeMat);
  routes.frustumCulled = false; routes.renderOrder = 3;
  scene.add(routes);
  let showRoutes = true;

  /* ---------- 楼上「还没送到几单」的橙色圆牌、门牌 ---------- */
  const uiLayer = new THREE.Group(); scene.add(uiLayer);
  const badges = new Map();                                 // building id → { sprite, n, canvas, tex }
  function pxScale(px) { return px * 2 * Math.tan(FOV * DEG / 2) / Math.max(1, size.h); }
  function spriteFrom(c, px, center = [0.5, 0.5]) {
    const tex = canvasTex(c, renderer, { mips: false });
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, sizeAttenuation: false, depthTest: false, depthWrite: false, toneMapped: false, fog: false }));
    s.center.set(center[0], center[1]); s.renderOrder = 10; s.userData.px = px; s.userData.aspect = c.width / c.height;
    return s;
  }
  function badgeCanvas(n) {
    const S = 64, c = makeCanvas(S, S), g = c.getContext("2d");
    g.fillStyle = PAL.orange; g.beginPath(); g.arc(S / 2, S / 2, S / 2 - 3, 0, Math.PI * 2); g.fill();
    g.lineWidth = 3; g.strokeStyle = "#ffffff"; g.stroke();
    g.fillStyle = "#ffffff"; g.font = `600 ${n >= 100 ? 24 : 30}px ${FONT}`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(String(n), S / 2, S / 2 + 1.5);
    return c;
  }
  const CIRCLED = ["", "①", "②", "③", "④"];
  function gateCanvas(g, queue) {
    const scale = 2, h = 22 * scale, f1 = `600 ${12 * scale}px ${FONT}`, f2 = `500 ${11.5 * scale}px ${FONT}`;
    const text = g.name + (queue ? ` · 排队 ${queue} 单` : "");
    const probe = makeCanvas(8, 8).getContext("2d"); probe.font = f2;
    const tw = probe.measureText(text).width, w = Math.ceil(h + 8 * scale + tw + 12 * scale);
    const c = makeCanvas(w, h + 10 * scale), x = c.getContext("2d");
    const bg = queue > 4 ? PAL.danger : PAL.ink;
    x.fillStyle = bg; x.beginPath(); x.roundRect(0, 0, w, h, h / 2); x.fill();
    x.fillStyle = "#faf9f5"; x.beginPath(); x.arc(h / 2, h / 2, h / 2 - 3 * scale, 0, Math.PI * 2); x.fill();
    x.fillStyle = bg; x.font = f1; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(String(g.no), h / 2, h / 2 + scale);
    x.fillStyle = "#faf9f5"; x.font = f2; x.textAlign = "left"; x.fillText(text, h + 4 * scale, h / 2 + scale);
    // 下方的小三角，指向门
    x.fillStyle = bg; x.beginPath(); x.moveTo(h / 2 - 6 * scale, h - 1); x.lineTo(h / 2 + 6 * scale, h - 1); x.lineTo(h / 2, h + 9 * scale); x.fill();
    return c;
  }
  const gateLabels = gateInfo.map(gi => {
    const c = gateCanvas(gi.g, 0);
    const s = spriteFrom(c, c.height / 2, [11 / (c.width / 2), 0]);
    s.position.set(gi.g.pos[0], 6.2, gi.g.pos[1]);
    uiLayer.add(s);
    return { s, text: "", gi };
  });
  function setSpriteCanvas(s, c, px) {
    s.material.map.dispose();
    s.material.map = canvasTex(c, renderer, { mips: false }); s.material.needsUpdate = true;
    s.userData.px = px; s.userData.aspect = c.width / c.height;
  }

  /* ---------- 镜头控制 ---------- */
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true; controls.dampingFactor = 0.09;
  controls.screenSpacePanning = false;                     // 平移贴着地面走
  controls.zoomToCursor = true;
  controls.minDistance = DIST_MIN; controls.maxDistance = DIST_MAX;
  controls.minPolarAngle = (90 - ELEV_MAX) * DEG; controls.maxPolarAngle = (90 - ELEV_MIN) * DEG;
  controls.rotateSpeed = 0.7; controls.zoomSpeed = 0.9; controls.panSpeed = 0.9;
  controls.target.copy(CEN);
  const LIM = { x0: EXT.x0 - 15, x1: EXT.x1 + 15, z0: EXT.z0 - 15, z1: EXT.z1 + 15 };
  function clampTarget() {
    const t = controls.target, cx = clamp(t.x, LIM.x0, LIM.x1), cz = clamp(t.z, LIM.z0, LIM.z1);
    const dx = cx - t.x, dy = -t.y, dz = cz - t.z;
    if (dx || dy || dz) { t.x += dx; t.y += dy; t.z += dz; camera.position.x += dx; camera.position.y += dy; camera.position.z += dz; }
  }
  let userMoved = false, anim = null, dragging = false;
  let F = null;                                            // 正在跟的车（见「跟车」一节）
  // OrbitControls 在按下鼠标时就发 start；单击（比如点一台机器人）不算动了镜头，按住移动超过 4 像素或滚轮缩放才算
  controls.addEventListener("start", () => { dragging = true; kick(); });
  controls.addEventListener("end", () => { dragging = false; });
  controls.addEventListener("change", () => { dirty = true; kick(); });
  function userMove() {
    if (F) endFollow("drag");
    userMoved = true; anim = null;
    if (opts.onUserMove) opts.onUserMove();
    kick();
  }
  let press = null;
  const onDown = ev => { press = { x: ev.clientX, y: ev.clientY, moved: false }; };
  const onMove = ev => {
    if (!press || press.moved || !ev.buttons) return;
    if (Math.hypot(ev.clientX - press.x, ev.clientY - press.y) > 4) { press.moved = true; userMove(); }
  };
  const onUp = () => { press = null; };
  canvas.addEventListener("pointerdown", onDown);
  canvas.addEventListener("pointermove", onMove);
  canvas.addEventListener("pointerup", onUp);
  canvas.addEventListener("pointercancel", onUp);
  // 在三维画面上用滚轮只缩放、不滚动页面（OrbitControls 自己会 preventDefault；这里兜底）。跟车时滚轮调镜头离车多远
  const onWheel = ev => {
    ev.preventDefault();
    if (F) { F.dist = clamp(F.dist * Math.exp(ev.deltaY * 0.0012), FOLLOW.distMin, FOLLOW.distMax); kick(); return; }
    userMove();
  };
  canvas.addEventListener("wheel", onWheel, { passive: false });

  const tmpCam = new THREE.PerspectiveCamera(FOV, 1, 3, 9000);
  const fitPts = [];
  for (const p of world.boundary) fitPts.push(new THREE.Vector3(p[0], 0, p[1]));
  for (const g of world.gates) fitPts.push(new THREE.Vector3(g.pos[0], 8, g.pos[1]));
  for (const [, info] of bldInfo) for (const s of info.segs) for (const p of s.ring) fitPts.push(new THREE.Vector3(p[0], s.h, p[1]));
  function viewSpherical(name) {
    return name === "top" ? { theta: 0, phi: (90 - ELEV_MAX) * DEG } : { theta: defaultAz, phi: (90 - 50) * DEG };
  }
  function placeTmp(theta, phi, target, d) {
    tmpCam.aspect = size.w / Math.max(1, size.h); tmpCam.updateProjectionMatrix();
    tmpCam.position.copy(target).add(new THREE.Vector3().setFromSphericalCoords(d, phi, theta));
    tmpCam.lookAt(target); tmpCam.updateMatrixWorld();
  }
  function fitDistance(theta, phi, target) {
    const v = new THREE.Vector3();
    let lo = 50, hi = 3000;
    for (let i = 0; i < 28; i++) {
      const d = (lo + hi) / 2;
      placeTmp(theta, phi, target, d);
      let ok = true;
      for (const p of fitPts) { v.copy(p).project(tmpCam); if (Math.abs(v.x) > 0.94 || Math.abs(v.y) > 0.9 || v.z > 1) { ok = false; break; } }
      if (ok) hi = d; else lo = d;
    }
    return hi;
  }
  // 整个小区放进画面：观察点挪到使上下、左右留白相等，再定距离
  function fitView(theta, phi) {
    const target = CEN.clone(), v = new THREE.Vector3();
    const fwd = new THREE.Vector3(-Math.sin(theta), 0, -Math.cos(theta)), right = new THREE.Vector3(Math.cos(theta), 0, -Math.sin(theta));
    const elev = Math.PI / 2 - phi, aspect = size.w / Math.max(1, size.h);
    let d = 0;
    for (let it = 0; it < 3; it++) {
      d = fitDistance(theta, phi, target);
      placeTmp(theta, phi, target, d);
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const p of fitPts) { v.copy(p).project(tmpCam); x0 = Math.min(x0, v.x); x1 = Math.max(x1, v.x); y0 = Math.min(y0, v.y); y1 = Math.max(y1, v.y); }
      const halfH = d * Math.tan(FOV * DEG / 2), halfW = halfH * aspect;
      target.addScaledVector(fwd, (y0 + y1) / 2 * halfH / Math.max(0.2, Math.sin(elev)));
      target.addScaledVector(right, (x0 + x1) / 2 * halfW);
    }
    return { target, d: clamp(fitDistance(theta, phi, target), DIST_MIN, DIST_MAX) };
  }
  function goView(name, instant = false) {
    const sp = viewSpherical(name), fit = fitView(sp.theta, sp.phi), target = fit.target, r = fit.d;
    const from = { target: controls.target.clone(), sph: new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target)) };
    const to = { target, sph: new THREE.Spherical(r, sp.phi, sp.theta) };
    if (instant) { applyCam(to.target, to.sph); anim = null; }
    else { anim = { t0: performance.now(), dur: 750, from, to }; }
    kick();
  }
  function applyCam(target, sph) {
    controls.target.copy(target);
    camera.position.copy(target).add(new THREE.Vector3().setFromSpherical(sph));
    camera.lookAt(target);
  }
  function stepAnim(now) {
    if (!anim) return false;
    const k = clamp((now - anim.t0) / anim.dur, 0, 1), e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    const a = anim.from.sph, b = anim.to.sph;
    const sph = new THREE.Spherical(a.radius + (b.radius - a.radius) * e, a.phi + (b.phi - a.phi) * e, a.theta + angleTo(a.theta, b.theta) * e);
    applyCam(anim.from.target.clone().lerp(anim.to.target, e), sph);
    if (k >= 1) anim = null;
    return true;
  }

  /* ---------- 尺寸、显示、绘制循环 ---------- */
  const size = { w: 1, h: 1 };
  function resize() {
    const w = Math.max(1, container.clientWidth), h = Math.max(1, container.clientHeight);
    if (w === size.w && h === size.h) return;
    size.w = w; size.h = h;
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.setSize(w, h, false);
    camera.aspect = w / h; camera.updateProjectionMatrix();
    for (const s of [...gateLabels.map(x => x.s), ...[...badges.values()].map(x => x.s), followTag]) sizeSprite(s);
    if (!userMoved) goView("oblique", true);
    dirty = true; kick();
  }
  function sizeSprite(s) { const k = pxScale(s.userData.px); s.scale.set(k * s.userData.aspect, k, 1); }
  const ro = new ResizeObserver(() => resize());
  ro.observe(container);
  let visible = true, inView = true, raf = 0, dirty = true, disposed = false, lastFrame = 0;
  const io = new IntersectionObserver(es => { inView = es.some(e => e.isIntersecting); kick(); }, { threshold: 0 });
  io.observe(container);
  const onVis = () => kick();
  document.addEventListener("visibilitychange", onVis);
  const canDraw = () => visible && inView && !document.hidden && !disposed && size.w > 1;
  function kick() { if (!raf && canDraw()) raf = requestAnimationFrame(frame); }
  let readyResolve; const ready = new Promise(r => { readyResolve = r; });
  const perf = { frames: 0, renderMs: 0 };
  function frame(now) {
    raf = 0;
    if (!canDraw()) return;
    const dt = lastFrame ? Math.min(0.1, (now - lastFrame) / 1000) : 0.016; lastFrame = now;
    let busy = stepAnim(now);
    if (controls.update(dt)) busy = true;
    if (!F) clampTarget();                               // 跟车时观察点跟着车走，门站可能在用地范围外一点
    const moving = updateRobots(now, dt);
    if (F && stepFollow(dt)) busy = true;
    if (restoreMinDist(dt)) busy = true;
    if (busy || moving || dirty) {
      updateLabels();
      const t0 = performance.now();
      renderer.render(scene, camera);
      perf.renderMs += performance.now() - t0; perf.frames++;
      dirty = false;
      if (readyResolve) { readyResolve(); readyResolve = null; }
    }
    if (busy || moving || anim) kick(); else lastFrame = 0;
  }
  function updateLabels() {
    const az = controls.getAzimuthalAngle(), dist = camera.position.distanceTo(controls.target);
    const k = clamp(dist / 470, 0.5, 1.4);
    for (const l of flatLabels) { l.grp.rotation.y = az; l.mesh.scale.setScalar(k); }
    // 虚线的疏密跟着镜头远近走，屏幕上看起来差不多长
    routeMat.dashScale = 1 / clamp(dist * 0.011, 0.6, 12);
  }

  /* ---------- 机器人：快照 → 目标位置；每帧在两帧快照之间插值 ---------- */
  const R = new Map();                       // robot id → 记录
  let snap = null, lastSnapAt = 0, snapGap = 90, lastSig = "";
  const nodeXY = i => nodes[nodeIds[i]];
  function update(s) {
    if (disposed || !s) return;
    const now = performance.now();
    if (lastSnapAt) snapGap = clamp(snapGap * 0.8 + (now - lastSnapAt) * 0.2, 40, 400);
    lastSnapAt = now;
    const sig = s.t + "|" + s.robots.length + "|" + s.gates.map(g => g.fleet + ":" + g.queue).join(",");
    snap = s;
    updatePads(s);
    updateBadges(s);
    updateGateLabels(s);
    if (sig !== lastSig) { layoutTargets(s, now); lastSig = sig; dirty = true; }
    trackFollow(s);
    kick();
  }
  function updatePads(s) {
    let moved = false, modelled = false;
    stations.forEach((st, gi) => {
      const fleet = s.gates[gi] ? s.gates[gi].fleet : 1;
      if (st.fleet === fleet) return;
      const old = st.kiosk ? st.vc : null;
      st.fleet = fleet; layoutStation(st, fleet); buildPad(st);
      if (st.model) { modelled = true; if (st.kiosk) { buildKiosk(st); moved = true; } }
      else if (old === null || Math.abs(old - st.vc) > 0.01) { buildKiosk(st); moved = true; }
    });
    if (modelled) { hideTrees(treeBlocked); moved = true; }                  // 车位挪了：车位上的树藏起来
    if (moved) renderer.shadowMap.needsUpdate = true;
  }
  // 有设计模型的门：模拟里车在门节点（街边那条线）装外卖、出发和回来，车位却在门里的空地上。
  // 刚出发的车先在车位上等着，模拟里的车离「路上离车位最近的那一点」还剩多远，画面上的车就离那一点多远时才从车位开过去，
  // 两边同时到；回来的车开过那一点就直接停进车位。这样不会从车位一下子穿过门廊、门卫房滑到街边再折回来。
  // 车位离它要走的路超过 25 米的不这样处理。返回 { kind: "depart" | "arrive", j: 路上那一点, remain: 模拟里还要走多远 }
  function padHold(r) {
    const st = stations[r[4]];
    if (!st || !st.model || !st.pad) return null;
    const rec = R.get(r[0]), wasHome = rec && (rec.held || rec.state === "LOADING" || rec.state === "IDLE"), g = st.gi.g;
    // 刚变成「出发」的那一帧模拟还没给路线，车还在门节点上
    if (!r[6].length) return r[3] === "OUT" && wasHome && Math.hypot(r[1] - g.pos[0], r[2] - g.pos[1]) < 2 ? { kind: "depart", j: null, remain: Infinity } : null;
    const W = st.cols * STATION.cellU, c = toWorld(st, st.pu0 + W / 2, st.vc);
    const pts = [[r[1], r[2]], ...r[6].map(nodeXY)];
    let best = { d: Infinity, s: 0, j: null }, acc = 0;
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i], dx = b[0] - a[0], dz = b[1] - a[1], L = Math.hypot(dx, dz);
      const t = L > 1e-6 ? clamp(((c[0] - a[0]) * dx + (c[1] - a[1]) * dz) / (L * L), 0, 1) : 0;
      const j = [a[0] + dx * t, a[1] + dz * t], d = Math.hypot(j[0] - c[0], j[1] - c[1]);
      if (d < best.d - 1e-6) best = { d, s: acc + t * L, j };
      acc += L;
    }
    const homeward = r[3] === "BACK" && nodeIds[r[6][r[6].length - 1]] === g.node;
    if (homeward && rec && rec.held && rec.state === "BACK") return { kind: "arrive", j: null, remain: 0 };   // 已经停进车位了，等模拟里开到门口
    if (best.d > 25) return null;
    if (r[3] === "OUT" && wasHome && best.s > 1.5 && best.s < acc - 1) return { kind: "depart", j: best.j, remain: best.s };
    if (homeward && best.s <= 1.5 && acc <= 45) return { kind: "arrive", j: null, remain: 0 };
    return null;
  }
  function layoutTargets(s, now) {
    const seen = new Set();
    const atGate = stations.map(() => ({ LOADING: [], IDLE: [], SPARE: [], depart: [], arrive: [] })), indoor = new Map();
    const target = new Map(), hold = new Map();
    for (const r of s.robots) {
      const st = r[3];
      if (st === "LOADING" || st === "IDLE" || st === "SPARE") (atGate[r[4]] || atGate[0])[st].push(r);
      else if (st === "INDOOR") { const k = doorKey(r[1], r[2]); if (!indoor.has(k)) indoor.set(k, []); indoor.get(k).push(r); }
      else {
        const h = padHold(r);
        if (h) { atGate[r[4]][h.kind].push(r); hold.set(r[0], h); }
        else target.set(r[0], { x: r[1], z: r[2], rest: null, lane: true });
      }
    }
    // 门站：装外卖的、等着的、备用的依次排进车位，车头朝门前路（和平面图的 layoutRobots 同一顺序）；
    // 刚出发还在车位上等的排最前，开回来直接停进车位的排最后
    stations.forEach((st, gi) => {
      const A = atGate[gi], list = [...A.depart, ...A.LOADING, ...A.IDLE, ...A.SPARE, ...A.arrive], held = new Set([...A.depart, ...A.arrive]);
      const head = Math.atan2(-st.u[0], -st.u[1]);
      list.forEach((r, i) => {
        const p = slotPos(st, i), h = hold.get(r[0]);
        if (h && h.j) {                                      // 正在从车位开到路上：离路上那一点还剩的路程和模拟里一样
          const L0 = Math.hypot(h.j[0] - p[0], h.j[1] - p[1]);
          if (h.remain < L0) {
            const f = h.remain / Math.max(L0, 1e-6);
            target.set(r[0], { x: h.j[0] + (p[0] - h.j[0]) * f, z: h.j[1] + (p[1] - h.j[1]) * f, rest: null, lane: false, held: true });
            return;
          }
        }
        target.set(r[0], { x: p[0], z: p[1], rest: head, y: LV.pad, lane: false, held: held.has(r) });
      });
    });
    // 楼里：停在单元门外，同一个门的几台沿墙排开，面朝门
    for (const [k, list] of indoor) {
      const d = doors.get(k);
      list.forEach((r, i) => {
        if (!d) { target.set(r[0], { x: r[1], z: r[2], rest: null, lane: false }); return; }
        const off = (i - (list.length - 1) / 2) * 3.3;
        const x = d.pos[0] + d.n[0] * 2.5 + d.t[0] * off, z = d.pos[1] + d.n[1] * 2.5 + d.t[1] * off;
        target.set(r[0], { x, z, rest: Math.atan2(-d.n[0], -d.n[1]), lane: false });
      });
    }
    for (const r of s.robots) {
      const id = r[0], tg = target.get(id); seen.add(id);
      let rec = R.get(id);
      const ty = tg.y != null ? tg.y : groundAt(tg.x, tg.z) + 0.04;
      if (!rec) {
        rec = { id, x: tg.x, z: tg.z, y: ty, head: 0, poly: null, fresh: true };
        R.set(id, rec);
      }
      // 路上的车停着时也朝着下一个路口（画面隐藏一阵或暂停后再看，车头方向也是对的）
      let pathHead = null;
      if (r[6].length) { const nx = nodeXY(r[6][0]); if (Math.hypot(nx[0] - tg.x, nx[1] - tg.z) > 0.3) pathHead = Math.atan2(nx[0] - tg.x, nx[1] - tg.z); }
      // 起点 = 现在画面上的位置；中间经过上一帧路线里已经走过的节点
      const cur = currentPos(rec, now);
      const way = [];
      if (!rec.held && !tg.held && rec.path && rec.path.length && (r[3] === "OUT" || r[3] === "BACK" || rec.state === "OUT" || rec.state === "BACK")) {
        const prev = rec.path, nxt = r[6], k = prev.length - nxt.length;
        if (k > 0 && nxt.every((v, i) => prev[k + i] === v)) for (let i = 0; i < k; i++) way.push(nodeXY(prev[i]));
      }
      const pts = [[cur.x, cur.z], ...way, [tg.x, tg.z]], cum = [0];
      for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
      Object.assign(rec, { poly: pts, cum, y0: cur.y, y1: ty, t0: now, dur: snapGap * 1.08, rest: tg.rest, pathHead: tg.held ? null : pathHead, lane: tg.lane,
                           state: r[3], gate: r[4], cargo: r[5], path: r[6], r, held: !!tg.held });
    }
    for (const id of [...R.keys()]) if (!seen.has(id)) R.delete(id);
  }
  function currentPos(rec, now) {
    if (!rec.poly) return { x: rec.x, z: rec.z, y: rec.y, seg: -1 };
    const f = clamp((now - rec.t0) / rec.dur, 0, 1), total = rec.cum[rec.cum.length - 1], d = f * total;
    let i = 1; while (i < rec.cum.length - 1 && rec.cum[i] < d) i++;
    const a = rec.poly[i - 1], b = rec.poly[i], segL = rec.cum[i] - rec.cum[i - 1], t = segL > 1e-6 ? (d - rec.cum[i - 1]) / segL : 1;
    return { x: a[0] + (b[0] - a[0]) * t, z: a[1] + (b[1] - a[1]) * t, y: rec.y0 + (rec.y1 - rec.y0) * f, seg: i, f, dx: b[0] - a[0], dz: b[1] - a[1], segL };
  }
  const m4 = new THREE.Matrix4(), qq = new THREE.Quaternion(), vv = new THREE.Vector3(), ss = new THREE.Vector3(), upY = new THREE.Vector3(0, 1, 0), colTmp = new THREE.Color();
  let hoverId = null, lastRobotsAt = 0;
  function updateRobots(now, dt) {
    if (!snap) return false;
    let moving = false, n = 0, nd = 0, segs = 0;
    const jumpHeads = now - lastRobotsAt > 400;           // 停画了一阵（隐藏、滚出视口、暂停后）再画：车头直接转到位
    lastRobotsAt = now;
    const count = R.size;
    if (count > CAP) { CAP = Math.ceil(count / 64) * 64 + 64; buildRobotMeshes(currentParts); }
    const routeData = [];
    // 放大倍数跟着镜头远近走（远 5 倍、近 1.5 倍）；脚下圆环按每台车到镜头的距离，在屏幕上至少约 16 像素（和平面图的圆点差不多大）
    const base = robotMag(camera.position.distanceTo(controls.target)) / ROBOT_GEO;
    const mppK = 2 * Math.tan(FOV * DEG / 2) / Math.max(1, size.h);
    for (const rec of R.values()) {
      const p = currentPos(rec, now);
      if (p.f !== undefined && p.f < 1) moving = true;
      // 朝向：沿着正在走的那一段；停着时朝停车方向（门站、单元门）或下一个路口
      let want = rec.head;
      if (p.f !== undefined && p.f < 1 && p.segL > 0.25) want = Math.atan2(p.dx, p.dz);
      else if (rec.rest != null) want = rec.rest;
      else if (rec.pathHead != null) want = rec.pathHead;
      const dh = angleTo(rec.head, want);
      if (rec.fresh || jumpHeads) { rec.head = want; rec.fresh = false; }
      else if (Math.abs(dh) > 0.002) { rec.head += dh * (1 - Math.exp(-dt * 11)); moving = true; }
      rec.x = p.x; rec.z = p.z; rec.y = p.y;
      // 同一条路上的几台稍微错开，不完全叠在一起
      let x = p.x, z = p.z;
      if (rec.lane) { const o = ((rec.id * 7) % 5 - 2) * 0.32; x += Math.cos(rec.head) * o; z -= Math.sin(rec.head) * o; }
      rec.dx = x; rec.dz = z;
      const sc = (hoverId === rec.id ? 1.3 : 1) * base;
      rec.sc = sc;
      const ringK = Math.max(1, 16 * mppK * camera.position.distanceTo(vv.set(x, p.y, z)) / (RING_D * base));
      qq.setFromAxisAngle(upY, rec.head);
      m4.compose(vv.set(x, p.y, z), qq, ss.set(sc, sc, sc));
      colTmp.set(STATE[rec.state] ? STATE[rec.state].color : "#888888");
      for (const part of robotParts) { part.mesh.setMatrixAt(n, m4); if (part.tint) part.mesh.setColorAt(n, colTmp); }
      m4.compose(vv.set(x, Math.max(p.y, LV.paving) + 0.03, z), qq, ss.set(sc * ringK, 1, sc * ringK));
      ringMesh.setMatrixAt(n, m4); ringMesh.setColorAt(n, colTmp);
      m4.compose(vv.set(x, Math.max(p.y, LV.paving) + 0.02, z), qq, ss.set(sc * ringK * 1.16, 1, sc * ringK * 1.16));
      haloMesh.setMatrixAt(n, m4);
      // 车上几单
      if (rec.cargo > 0 && rec.state !== "INDOOR") {
        let sp = digitPool[nd];
        if (!sp) { sp = new THREE.Sprite(digitMat(rec.state, rec.cargo)); sp.center.set(0.5, 0); sp.renderOrder = 6; digitLayer.add(sp); digitPool.push(sp); }
        sp.material = digitMat(rec.state, Math.min(9, rec.cargo));
        sp.position.set(x, p.y + 4.3 * sc, z); const k = pxScale(13); sp.scale.set(k, k, 1); sp.visible = true; nd++;
      }
      if (F && F.id === rec.id) { followTag.position.set(x, p.y + 4.3 * sc, z); followTag.visible = true; }   // 和「车上几单」同一个点，往上让开 16 像素
      // 路线：从现在的位置，经过插值里还没走到的点，再沿快照给的路径节点
      if (showRoutes && rec.path && rec.path.length) {
        const pts = [[p.x, p.z]];
        if (rec.poly && p.seg > 0) for (let i = p.seg; i < rec.poly.length; i++) pts.push(rec.poly[i]);
        for (const ni of rec.path) pts.push(nodeXY(ni));
        routeData.push({ pts, col: STATE[rec.state] ? STATE[rec.state].color : "#888888" });
        segs += pts.length - 1;
      }
      n++;
    }
    for (const part of robotParts) { part.mesh.count = n; part.mesh.instanceMatrix.needsUpdate = true; if (part.tint && part.mesh.instanceColor) part.mesh.instanceColor.needsUpdate = true; }
    ringMesh.count = n; ringMesh.instanceMatrix.needsUpdate = true; if (ringMesh.instanceColor) ringMesh.instanceColor.needsUpdate = true;
    haloMesh.count = n; haloMesh.instanceMatrix.needsUpdate = true;
    for (let i = nd; i < digitPool.length; i++) digitPool[i].visible = false;
    // 写路线缓冲
    if (segs > routeCap) allocRoutes(Math.ceil(segs / 1024) * 1024 + 1024);
    const P = routeBuf.array, C = routeColBuf.array, D = routeDistBuf.array;
    let k = 0;
    for (const rd of routeData) {
      colTmp.set(rd.col);
      const pts = rd.pts;
      let rem = 0;
      for (let i = 1; i < pts.length; i++) rem += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i], L = Math.hypot(b[0] - a[0], b[1] - a[1]);
        if (L < 1e-3) continue;
        P[k * 6] = a[0]; P[k * 6 + 1] = LV.route; P[k * 6 + 2] = a[1]; P[k * 6 + 3] = b[0]; P[k * 6 + 4] = LV.route; P[k * 6 + 5] = b[1];
        C[k * 6] = C[k * 6 + 3] = colTmp.r; C[k * 6 + 1] = C[k * 6 + 4] = colTmp.g; C[k * 6 + 2] = C[k * 6 + 5] = colTmp.b;
        D[k * 2] = rem; D[k * 2 + 1] = rem - L; rem -= L;            // 从终点往回量：虚线不跟着车滑动
        k++;
      }
    }
    routeGeo.instanceCount = k;
    routeBuf.needsUpdate = true; routeColBuf.needsUpdate = true; routeDistBuf.needsUpdate = true;
    routes.visible = showRoutes && k > 0;
    return moving;
  }
  function updateBadges(s) {
    const seen = new Set();
    for (const [id, info] of bldInfo) {
      if (!info.b.orders) continue;
      const st = s.buildings[id] || s.buildings[String(id)] || [0, 0], n = st[0];
      let bd = badges.get(id);
      if (n > 0) {
        seen.add(id);
        if (!bd) {
          const c = badgeCanvas(n), sp = spriteFrom(c, 21, [0.5, 0]);
          sp.position.set(info.badgeAt[0], info.badgeAt[1] + 3, info.badgeAt[2]);
          sizeSprite(sp); uiLayer.add(sp); bd = { s: sp, n }; badges.set(id, bd); dirty = true;
        } else if (bd.n !== n) { setSpriteCanvas(bd.s, badgeCanvas(n), 21); sizeSprite(bd.s); bd.n = n; dirty = true; }
        if (!bd.s.visible) { bd.s.visible = true; dirty = true; }
      } else if (bd && bd.s.visible) { bd.s.visible = false; dirty = true; }
    }
  }
  function updateGateLabels(s) {
    gateLabels.forEach((gl, i) => {
      const q = s.gates[i] ? s.gates[i].queue : 0, text = String(q);
      if (gl.text === text) return;
      gl.text = text;
      const c = gateCanvas(gl.gi.g, q);
      setSpriteCanvas(gl.s, c, c.height / 2);
      gl.s.center.set(11 / (c.width / 2), 0);
      sizeSprite(gl.s); dirty = true;
    });
  }

  /* ---------- 拾取（和平面图的 hitTest 同样的结果结构） ---------- */
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), pv = new THREE.Vector3();
  function project(x, y, z) { pv.set(x, y, z).project(camera); return pv.z > 1 ? null : [(pv.x + 1) / 2 * size.w, (1 - pv.y) / 2 * size.h]; }
  function pick(mx, my) {
    if (!snap || dragging) return null;
    let best = null, bd = 12;
    for (const rec of R.values()) {
      const p = project(rec.dx ?? rec.x, rec.y + 1.8 * (rec.sc ?? 1), rec.dz ?? rec.z); if (!p) continue;
      const d = Math.hypot(p[0] - mx, p[1] - my);
      if (d < bd) { bd = d; best = rec; }
    }
    if (best) return { r: best.r };
    for (let i = 0; i < gateLabels.length; i++) {
      const gl = gateLabels[i], g = gl.gi.g, at = gl.at || g.pos, p = project(at[0], gl.h ?? 6.2, at[1]); if (!p) continue;
      const hpx = gl.s.userData.px, wpx = hpx * gl.s.userData.aspect, cx = gl.s.center.x;
      const inLabel = mx >= p[0] - wpx * cx && mx <= p[0] + wpx * (1 - cx) && my <= p[1] && my >= p[1] - hpx;
      const q = project(g.pos[0], 2.5, g.pos[1]);
      if (inLabel || (q && Math.hypot(q[0] - mx, q[1] - my) < 14)) return { g, gi: i };
    }
    ndc.set(mx / size.w * 2 - 1, -(my / size.h) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(proxies, false)[0];
    return hit ? { b: hit.object.userData.b } : null;
  }
  // 悬停高亮：楼描边、机器人放大
  let outline = null, hoverKey = "";
  const outlineMat = new LineMaterial({ color: 0x141413, linewidth: 2, transparent: true, opacity: 0.9, depthTest: true, worldUnits: false });
  function setHover(h) {
    const key = h ? (h.r ? "r" + h.r[0] : h.g ? "g" + h.gi : h.b ? "b" + h.b.id : "") : "";
    if (key === hoverKey) return;
    hoverKey = key;
    hoverId = h && h.r ? h.r[0] : null;
    if (outline) { scene.remove(outline); outline.geometry.dispose(); outline = null; }
    if (h && h.b) {
      const proxy = proxies.find(p => p.userData.b === h.b);
      const eg = new THREE.EdgesGeometry(proxy.geometry, 25);
      const lg = new LineSegmentsGeometry().fromEdgesGeometry(eg); eg.dispose();
      outline = new LineSegments2(lg, outlineMat); outline.renderOrder = 4; scene.add(outline);
    }
    dirty = true; kick();
  }

  /* ---------- 显示控制 ---------- */
  function setVisible(on) {
    visible = !!on;
    if (visible) { resize(); dirty = true; kick(); }
    else {
      if (F) endFollow("hidden");                        // 换回平面图：不再跟车，下次打开三维是斜视全景
      if (raf) { cancelAnimationFrame(raf); raf = 0; }
    }
  }
  function setRoutes(on) { showRoutes = !!on; dirty = true; kick(); }
  let ghost = false;
  function setGhost(on) {
    ghost = !!on;
    for (const m of GHOSTABLE) { m.transparent = ghost; m.opacity = ghost ? 0.2 : 1; m.depthWrite = !ghost; m.needsUpdate = true; }
    meshes.win.visible = meshes.door.visible = !ghost;
    if (meshes.canopy) meshes.canopy.visible = !ghost;
    for (const k of ["brick", "parapet", "plinth", "roof", "cap"]) if (meshes[k]) meshes[k].castShadow = !ghost;
    for (const gm of gateModels) applyGateGhost(gm);
    renderer.shadowMap.needsUpdate = true;
    dirty = true; kick();
  }
  function setView(name) {
    if (F) endFollow("view");
    if (name === "reset") { if (ghost) setGhost(false); userMoved = false; goView("oblique"); return; }
    userMoved = true;
    goView(name === "top" ? "top" : "oblique");
  }

  /* ---------- 跟车：镜头跟着一台机器人看完一趟（装外卖 → 出发 → 在楼里送 → 回门站） ---------- */
  // 阶段：wait 在门站等着轮到自己 | load 在门站装外卖 | out 去楼里（或同一栋楼换单元）| indoor 在楼里送 | back 回门站 | spare 备用。
  // out 时另有 leaving：刚从单元门出来（走回路上，或沿楼走到同一栋楼的下一个单元门），这时还不知道下一站
  const PHASE_OF = { IDLE: "wait", LOADING: "load", SPARE: "spare", OUT: "out", INDOOR: "indoor", BACK: "back" };
  const AT_STATION = new Set(["wait", "load", "spare"]);
  const nodeBld = new Map(world.buildings.map(b => [b.node, b.id]));     // 每栋楼的上路点各不相同
  // 去哪栋楼：路上看路线的最后一个路口；在楼里看停在哪个单元门；楼前那一小段（路线是空的）沿用上一次知道的楼
  function buildingOf(r) {
    if (r[3] === "INDOOR") {
      let d = doors.get(doorKey(r[1], r[2]));
      if (!d) for (const v of doors.values()) if (Math.hypot(v.pos[0] - r[1], v.pos[1] - r[2]) < 1.5) { d = v; break; }
      return d ? d.b : null;
    }
    if (r[3] === "OUT" && r[6].length) return nodeBld.get(nodeIds[r[6][r[6].length - 1]]) ?? null;
    return null;
  }
  function tagCanvas(text) {
    const scale = 2, h = 22 * scale, f = `600 ${12 * scale}px ${FONT}`;
    const probe = makeCanvas(8, 8).getContext("2d"); probe.font = f;
    const w = Math.ceil(probe.measureText(text).width + 22 * scale);
    const c = makeCanvas(w, h + 7 * scale), x = c.getContext("2d");
    x.fillStyle = PAL.ink; x.beginPath(); x.roundRect(0, 0, w, h, h / 2); x.fill();
    x.beginPath(); x.moveTo(w / 2 - 5 * scale, h - 1); x.lineTo(w / 2 + 5 * scale, h - 1); x.lineTo(w / 2, h + 6 * scale); x.fill();
    x.fillStyle = "#faf9f5"; x.font = f; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(text, w / 2, h / 2 + scale);
    return c;
  }
  // 跟着的车头上一块「几号车」的牌子（固定像素大小），底下给「车上几单」的小圆牌留出位置
  const followTag = spriteFrom(tagCanvas("0 号车"), 29);
  followTag.visible = false; uiLayer.add(followTag);
  function setTag(id) {
    const c = tagCanvas(`${id} 号车`), px = c.height / 2;
    setSpriteCanvas(followTag, c, px);
    followTag.center.set(0.5, -16 / px);
    sizeSprite(followTag);
  }
  let lastFollow = null;
  /* 跟车时交给页面的信息（秒都是演示里的时间）：
     id、gate（门的序号）、gateName、phase（见上）、building（几号楼，不知道时 null）、cargo（车上几单）、
     leaving（见上）、elapsed + from：from = "depart" 从离开门站算起，"follow" 从开始跟算起（开始跟时它已经出发了），null 还没出发；
     loadWait（装外卖时：装上第一单多久了）、stops（这一趟依次进过的楼）、paused、t、ended（null 表示还在跟）。
     ended 是结束原因：done 送完回到门站 | stop 页面让停 | drag 人拖动了画面 | view 换了视角 | reset 演示重新开始 |
     gone 这台车不在了 | hidden 换回平面图。done 时另有 total（出发或开始跟 → 回到门站）、loadSecs（装上第一单 → 出发）、
     trip（一趟来回：装上第一单 → 回到门站，和第三步的口径一样；不知道时 null）、delivered（出发时车上几单） */
  function followInfo(ended = null, tEnd = null) {
    const r = F.r, t = tEnd ?? F.lastT ?? F.startT, g = world.gates[r[4]];
    const from = F.departT != null ? "depart" : F.left ? "follow" : null;
    const t0 = from === "depart" ? F.departT : F.startT;
    const info = { id: F.id, gate: r[4], gateName: g ? g.name : "", phase: F.phase, leaving: F.leaving, building: F.building ?? null, cargo: r[5],
                   elapsed: from ? t - t0 : null, from, loadWait: F.loadWait, stops: F.stops.slice(), paused: !!F.paused, t, ended };
    if (ended === "done") {
      info.total = from ? t - t0 : null;
      info.loadSecs = from === "depart" && F.firstLoad != null ? F.departT - F.firstLoad : null;
      info.trip = info.loadSecs != null ? info.loadSecs + info.total : null;
      info.delivered = from === "depart" ? F.cargoOut : null;
    }
    return info;
  }
  function emitFollow() {
    if (!F || !opts.onFollow) return;
    const now = performance.now(), key = [F.phase, F.leaving, F.building, F.r[5], F.paused].join("|");
    if (key === F.key && now - F.emitAt < 1000) return;                 // 大约每秒一次；换阶段、换楼、车上单数变了马上报
    F.key = key; F.emitAt = now;
    opts.onFollow(followInfo());
  }
  // 每来一帧快照：判断阶段、去哪栋楼、这一趟是不是跑完了（回到门站就结束）
  function trackFollow(s) {
    if (!F) return;
    if (F.lastT != null && s.t < F.lastT - 0.5) { endFollow("reset"); return; }     // 时间倒回去了：演示重新开始
    const r = s.robots.find(x => x[0] === F.id);
    if (!r) { endFollow("gone"); return; }
    const ph = PHASE_OF[r[3]] || "out", home = AT_STATION.has(ph);
    const mid = F.lastT != null ? (F.lastT + s.t) / 2 : s.t;           // 两帧快照之间发生的事，记在中间
    F.r = r;
    if (F.left && home) { F.lastT = s.t; endFollow("done", mid); return; }
    if (!home && !F.left) { F.left = true; F.cargoOut = r[5]; if (F.sawHome) F.departT = mid; }
    if (home) F.sawHome = true;
    if (ph === "load") {
      const e = ((s.gates[r[4]] || {}).loading || []).find(x => x[0] === F.id);
      F.loadWait = e && e[2] != null ? e[2] : null;
      if (F.loadWait != null) F.firstLoad = s.t - F.loadWait;
    } else F.loadWait = null;
    if (ph === "out" || ph === "indoor") { const b = buildingOf(r); if (b != null) F.building = b; }
    F.leaving = ph === "out" && !r[6].length && (F.phase === "indoor" || F.leaving);
    if (ph === "indoor" && F.building != null && F.stops[F.stops.length - 1] !== F.building) F.stops.push(F.building);
    F.phase = ph; F.lastT = s.t; F.paused = s.paused;
    emitFollow();
  }
  function follow(id) {
    if (id == null) { if (F) endFollow("stop"); return false; }
    if (disposed || !snap) return false;
    const r = snap.robots.find(x => x[0] === id);
    if (!r) return false;
    if (F && F.id === id) return true;
    // 镜头从现在的位置平滑地飞过去；换一台跟时接着上一台的镜头走
    const sph = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target)), prev = F;
    F = { id, r, startT: snap.t, lastT: null, left: false, sawHome: false, departT: null, firstLoad: null, loadWait: null,
          building: null, stops: [], cargoOut: null, phase: null, leaving: false, paused: false, key: "", emitAt: 0,
          dist: prev ? prev.dist : FOLLOW.dist,
          ct: prev ? prev.ct : controls.target.clone(), cr: prev ? prev.cr : sph.radius,
          cphi: prev ? prev.cphi : sph.phi, ctheta: prev ? prev.ctheta : sph.theta };
    anim = null; userMoved = true;
    controls.minDistance = FOLLOW.near; controls.enableZoom = false;   // 跟车时可以靠得比平时近；滚轮改调跟车距离
    setTag(id);
    trackFollow(snap);
    dirty = true; kick();
    return !!F;
  }
  function endFollow(reason, tEnd = null) {
    if (!F) return;
    const info = followInfo(reason, tEnd);
    F = null; followTag.visible = false;
    cutFollowTrees(null);                                             // 跟车时藏起来的树放回来
    controls.enableZoom = true;
    if (reason === "hidden") { userMoved = false; goView("oblique", true); controls.minDistance = DIST_MIN; }
    else if (reason !== "drag" && reason !== "view") { userMoved = false; goView("oblique"); }   // 飞回斜视全景
    lastFollow = info;
    dirty = true; kick();
    if (opts.onFollow) opts.onFollow(info);
  }
  // 每帧（机器人位置算完之后）：观察点移到车上，镜头放在车身后、高出 25°，用 1 - e^(−dt·k) 平滑；镜头转向比移动更慢
  const fT = new THREE.Vector3(), fDir = new THREE.Vector3(), fSph = new THREE.Spherical(), fRay = new THREE.Raycaster();
  function stepFollow(dt) {
    const rec = R.get(F.id);
    if (!rec || rec.dx == null) return false;
    fT.set(rec.dx, rec.y + FOLLOW.aim, rec.dz);
    const thetaW = rec.head + Math.PI, phiW = (90 - FOLLOW.elev) * DEG;
    // 车和镜头之间隔着楼时，把镜头拉到楼前（只看住宅楼和不接单的楼，树和围墙不挡）。
    // 按镜头现在所在的方向查（镜头转向比车慢，车拐过楼角时挡住它的是现在这个方向上的楼）
    fDir.setFromSphericalCoords(1, F.cphi, F.ctheta);
    fRay.set(fT, fDir); fRay.far = F.dist;
    if (!rayTargets) rayTargets = [...proxies, ...decorMeshes.filter(m => m && m.material === M.massing), ...gateProxies];
    const hit = fRay.intersectObjects(rayTargets, false)[0];
    const dW = hit ? Math.max(8, hit.distance - 1.5) : F.dist;
    const kT = 1 - Math.exp(-dt * 5), kR = 1 - Math.exp(-dt * (dW < F.cr ? 6 : 2.5)), kP = 1 - Math.exp(-dt * 3), kH = 1 - Math.exp(-dt * 1.8);
    const dth = angleTo(F.ctheta, thetaW);
    const busy = F.ct.distanceTo(fT) > 0.01 || Math.abs(dW - F.cr) > 0.02 || Math.abs(dth) > 0.001 || Math.abs(phiW - F.cphi) > 0.001;
    F.ct.lerp(fT, kT);
    F.cr += (dW - F.cr) * kR;
    F.cphi += (phiW - F.cphi) * kP;
    F.ctheta += dth * kH;
    applyCam(F.ct, fSph.set(F.cr, F.cphi, F.ctheta));
    if (cutFollowTrees(camera.position, fT)) dirty = true;           // 挡住车、贴着镜头的树先藏起来
    return busy;
  }
  // 不跟车以后把最近距离恢复成平时的 60 米：飞回全景的动画走完再恢复；人拖着走的时候慢慢往外推，不跳
  function restoreMinDist(dt) {
    if (F || controls.minDistance >= DIST_MIN) return false;
    if (anim) return true;
    const d = camera.position.distanceTo(controls.target), m = Math.max(controls.minDistance, d);
    if (m >= DIST_MIN - 0.5) { controls.minDistance = DIST_MIN; return false; }
    controls.minDistance = Math.min(DIST_MIN, m + (DIST_MIN - m) * (1 - Math.exp(-dt * 4)) + 0.1);
    return true;
  }

  /* ---------- 四个门的设计模型（web/models/gates/*.glb + gates.json，tools/gate_models.py 从门站设计 3dm 生成） ---------- */
  // 地面：模型的铺装顶面在 0.034 m，整个模型抬高 GATE_LIFT 后在 0.064 m，比小区铺地（0）高 6 cm，远看也不闪，
  // 和草地（0.22）、路缘（0.30）、路面（0.38）、门区（0.46）也都错开 5 cm 以上（逐个三角形核对过）。
  // 小区的路、门区、草地从模型底下穿过的地方，模型的铺装被盖住，路照样连着；门卫房、门廊柱的墙脚埋进路面几十厘米，看不出来。
  const GATE_LIFT = 0.03;
  const gateModels = [];                     // { gid, st, box: [x0, z0, x1, z1], keepOut, top, mats, labelH, ... }
  const gateProxies = [];                    // 跟车时「楼挡住镜头」也算上落地的门卫房、门廊柱（简化成方盒）
  const proxyMat = track(new THREE.MeshBasicMaterial());
  const EQ_MAT = {                           // 门站设备的方盒：金属架、柜体、浅色顶棚（再加一圈门的颜色）
    metal: std("#4f5459", { roughness: 0.5, metalness: 0.3, polygonOffset: true, polygonOffsetUnits: -1 }),   // 底座和铺装同高，往前挪一点免得闪
    shell: std("#ebe8e1", { roughness: 0.6 }), light: std("#f7f5f0", { roughness: 0.7 }),
  };
  const rectOf = (c, size, yaw) => ({ c, u: [Math.cos(yaw), Math.sin(yaw)], hl: size[0] / 2, hw: size[1] / 2 });
  // 树要不要藏：落在门的实体、设备上（外扩 1–1.5 米），或者落在这个门的车位上
  function treeBlocked(x, z) {
    for (const gm of gateModels) {
      if (x < gm.box[0] - 40 || x > gm.box[2] + 40 || z < gm.box[1] - 40 || z > gm.box[3] + 40) continue;
      for (const o of gm.keepOut) if (inRect(o, x, z, o.pad)) return true;
      const st = gm.st;
      if (st.pad) {
        const W = st.cols * STATION.cellU, D = st.rows * STATION.cellV;
        if (inRect({ c: toWorld(st, st.pu0 + W / 2, st.vc), u: st.u, hl: W / 2, hw: D / 2 }, x, z, 1.5)) return true;
      }
    }
    return false;
  }
  function applyGateGhost(gm) {                 // 高的门（东北门的门廊）跟着「楼体半透明」一起变透明
    if (!gm.tall) return;
    for (const m of gm.mats) {
      const o = m.userData.orig || (m.userData.orig = { transparent: m.transparent, opacity: m.opacity, depthWrite: m.depthWrite });
      m.transparent = ghost || o.transparent; m.opacity = ghost ? o.opacity * 0.2 : o.opacity; m.depthWrite = ghost ? false : o.depthWrite;
      m.needsUpdate = true;
    }
    gm.group.traverse(o => { if (o.isMesh) o.castShadow = !ghost && !o.material.transparent; });
  }
  function addGateModel(st, gm, model) {
    const gid = st.gi.g.id, L = GATE_LIFT;
    const group = new THREE.Group(); group.name = "gate-" + gid;
    group.position.set(gm.origin[0], L, gm.origin[1]);
    const mats = new Set();
    model.traverse(o => {
      if (!o.isMesh) return;
      const ms = Array.isArray(o.material) ? o.material : [o.material];
      ms.forEach(m => mats.add(m));
      const clear = ms.every(m => m.transparent);
      o.castShadow = !clear; o.receiveShadow = true;
      if (clear) o.renderOrder = 1;                                  // 玻璃在不透明的东西之后画
    });
    group.add(model);
    // 门站设备：清单里的方盒按原尺寸画（已经在 GLB 里的不画），金属 / 柜体 / 顶棚三种材质，顶棚外沿一圈门的颜色
    const lists = { metal: [], shell: [], light: [], band: [] };
    for (const e of gm.equipment || []) {
      if (e.in_glb) continue;
      const kind = e.kind === "canopy" ? "light" : e.kind === "cabinet" && !/DARK/.test(e.src || "") ? "shell" : "metal";
      const y0 = e.z[0] + L, y1 = Math.max(e.z[1] + L, y0 + 0.01), sx = Math.max(e.size[0], 0.01), sz = Math.max(e.size[1], 0.01);
      boxAt(lists[kind], e.c[0], e.c[1], sx, sz, y0, y1, -e.yaw);
      if (e.kind === "canopy") {
        const t = 0.07, Lx = sx + 2 * t, Wz = sz + 2 * t, u = [Math.cos(e.yaw), Math.sin(e.yaw)], n = [-u[1], u[0]];
        for (const sg of [-1, 1]) {
          boxAt(lists.band, e.c[0] + n[0] * sg * (Wz - t) / 2, e.c[1] + n[1] * sg * (Wz - t) / 2, Lx, t, y0 - 0.03, y1 + 0.03, -e.yaw);
          boxAt(lists.band, e.c[0] + u[0] * sg * (Lx - t) / 2, e.c[1] + u[1] * sg * (Lx - t) / 2, t, Wz, y0 - 0.03, y1 + 0.03, -e.yaw);
        }
      }
    }
    if (!bandMats[gid]) bandMats[gid] = std(GATE_COLOR[gid], { roughness: 0.7 });
    const eq = new THREE.Group(); eq.name = "equipment-" + gid;
    for (const [k, mat] of [["metal", EQ_MAT.metal], ["shell", EQ_MAT.shell], ["light", EQ_MAT.light], ["band", bandMats[gid]]]) {
      const geo = merged(lists[k]); if (!geo) continue;
      const m = new THREE.Mesh(geo, mat); m.castShadow = m.receiveShadow = true; eq.add(m);
    }
    root.add(group, eq);
    // 障碍、要藏树的范围、跟车用的挡镜头方盒
    const keepOut = [];
    for (const so of gm.solids || []) {
      const r = rectOf(so.c, so.size, so.yaw), ground = so.z[0] <= 0.5;
      keepOut.push(Object.assign({ pad: ground ? 1.5 : 1 }, r));
      if (so.z[0] <= 2.5) gateObs.push(Object.assign({ w: so.z[0] <= 1.5 ? 1 : 0.7 }, r));   // 门卫房、驿站算满分；2.5 米以上的顶棚底下能停车，不算
      if (ground && so.z[1] >= 2.5 && so.size[0] * so.size[1] >= 0.5) {
        const bg = new THREE.BoxGeometry(so.size[0], so.z[1] - so.z[0], so.size[1]);
        bg.rotateY(-so.yaw); bg.translate(so.c[0], (so.z[0] + so.z[1]) / 2 + L, so.c[1]);
        const px = new THREE.Mesh(track(bg), proxyMat); px.updateMatrixWorld(true); gateProxies.push(px);
      }
    }
    for (const e of gm.equipment || []) {
      const r = rectOf(e.c, e.size, e.yaw);
      gateObs.push(Object.assign({ w: 1 }, r)); keepOut.push(Object.assign({ pad: 1 }, r));
    }
    // 设计里的乔木：种画面自己的圆冠树，按清单的树高缩放
    let planted = 0;
    if (gm.trees && gm.trees.length) {
      const list = gm.trees.map(([x, z, h], i) => ({ x, z, s: h / TREE_H, c: Math.floor(hash2(Math.round(x * 10), Math.round(z * 10)) * 5), r: hash2(i, Math.round(x)) * Math.PI * 2 }));
      if (plant(list, "round")) planted = list.length;
    }
    // 门牌抬到模型顶上：东北门的门廊 12 米多高，门牌挪到门廊正中上方；其余门的模型不到 4 米，门牌照旧在门节点上方 6.2 米
    const gl = gateLabels[st.idx], g = st.gi.g;
    const near = (gm.solids || []).filter(so => Math.hypot(so.c[0] - g.pos[0], so.c[1] - g.pos[1]) < 25 + so.size[0] / 2);
    const tall = near.reduce((a, so) => (!a || so.z[1] > a.z[1] ? so : a), null);
    gl.h = Math.max(6.2, (tall ? tall.z[1] : 0) + L + 1.5);
    gl.at = tall && tall.z[1] > 5 ? [tall.c[0], tall.c[1]] : [g.pos[0], g.pos[1]];
    gl.s.position.set(gl.at[0], gl.h, gl.at[1]);
    // 这个门不要内置的门柱、横梁和小亭子；车位按设计的门站位置重新找地方
    for (const m of st.gi.meshes) if (m) m.visible = false;
    const b = gm.bbox || [gm.origin[0], gm.origin[1], gm.origin[0], gm.origin[1]];
    const rec = { gid, st, group, eq, mats: [...mats], tall: (gm.top || 0) > 6, keepOut, box: b, top: gm.top, tris: gm.tris, labelH: gl.h, trees: planted };
    gateModels.push(rec);
    st.model = { station: gm.station || g.station }; st.grid = null; st.fleet = null;
    applyGateGhost(rec);
    return rec;
  }
  // 东北门的门廊（高 12 m、占地 27.5 × 8.5 m）正好是「1号楼商业中心」体块正对门的那一段：把体块这一段让出来
  let decorCuts = [];
  async function loadGates(load) {
    let man = null;
    try { const r = await fetch("/static/models/gates.json"); if (r.ok) man = await r.json(); } catch (e) { man = null; }
    if (!man || !man.gates || disposed) return;
    const jobs = stations.map(async st => {
      const gm = man.gates[st.gi.g.id];
      if (!gm || !gm.file || !Array.isArray(gm.origin)) return null;
      try { return { st, gm, gl: await load("/static/models/" + gm.file) }; } catch (e) { return null; }   // 读不了这个门就保持内置的样子
    });
    const got = (await Promise.all(jobs)).filter(Boolean);
    if (disposed || !got.length) return;
    const cuts = [];
    for (const { st, gm, gl } of got) {
      addGateModel(st, gm, gl.scene);
      for (const so of gm.solids || []) if (so.z[1] >= 6 && so.size[0] * so.size[1] >= 30) cuts.push(so);
    }
    if (cuts.length) { decorCuts = cuts; buildDecor(cuts); }
    rayTargets = null;
    hideTrees(treeBlocked);
    if (snap) updatePads(snap);
    renderer.shadowMap.needsUpdate = true; dirty = true; kick();
  }

  /* ---------- 可选模型（web/models/robot.glb、station.glb）：先问服务端有没有，没有就不发请求 ---------- */
  (async () => {
    let have = null;
    try { const r = await fetch("/static/models.json"); if (r.ok) have = await r.json(); } catch (e) { have = null; }
    if (!have || disposed || !(have["robot.glb"] || have["station.glb"] || have["gates.json"])) return;
    let GLTFLoader;
    try { ({ GLTFLoader } = await import("three/addons/loaders/GLTFLoader.js")); } catch (e) { return; }
    const loader = new GLTFLoader();
    const load = url => new Promise((res, rej) => loader.load(url, res, undefined, rej));
    // 底面中心放到原点，按占地缩放到 (w, l)
    const normalize = (obj, w, l) => {
      obj.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(obj), sz = box.getSize(new THREE.Vector3());
      const k = Math.min(w / Math.max(sz.x, 1e-3), l / Math.max(sz.z, 1e-3));
      const c = box.getCenter(new THREE.Vector3());
      return new THREE.Matrix4().makeScale(k, k, k).multiply(new THREE.Matrix4().makeTranslation(-c.x, -box.min.y, -c.z));
    };
    if (have["robot.glb"]) {
      try {
        const gl = await load("/static/models/robot.glb"); if (disposed) return;
        const norm = normalize(gl.scene, 2.35, 2.8), parts = [];
        gl.scene.traverse(o => {
          if (!o.isMesh) return;
          const geo = o.geometry.clone().applyMatrix4(new THREE.Matrix4().multiplyMatrices(norm, o.matrixWorld));
          const mats = Array.isArray(o.material) ? o.material : [o.material];
          const tint = mats.some(m => /body|shell|state/i.test(m.name || ""));
          parts.push({ geo: track(geo), mat: Array.isArray(o.material) ? o.material : o.material, tint });
        });
        if (parts.length) { currentParts = parts; buildRobotMeshes(parts); dirty = true; kick(); }
      } catch (e) { /* 模型读不了就继续用内置形状 */ }
    }
    if (have["station.glb"]) {
      try {
        const gl = await load("/static/models/station.glb"); if (disposed) return;
        const norm = normalize(gl.scene, STATION.kioskV, STATION.kioskU);
        const holder = new THREE.Group(); const inner = gl.scene; inner.applyMatrix4(norm);
        inner.traverse(o => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; } });
        holder.add(inner); stationModel = holder;
        stations.forEach(st => { if (st.kiosk) buildKiosk(st); });
        renderer.shadowMap.needsUpdate = true; dirty = true; kick();
      } catch (e) { /* 同上 */ }
    }
    // 门的设计模型：第一帧画出来以后再取（2 MB 左右），不拖慢打开三维画面
    if (have["gates.json"]) { await ready; if (!disposed) await loadGates(load); }
  })();

  /* ---------- 释放 ---------- */
  function dispose() {
    if (disposed) return;
    disposed = true;
    if (raf) cancelAnimationFrame(raf);
    ro.disconnect(); io.disconnect();
    document.removeEventListener("visibilitychange", onVis);
    canvas.removeEventListener("wheel", onWheel);
    canvas.removeEventListener("pointerdown", onDown); canvas.removeEventListener("pointermove", onMove);
    canvas.removeEventListener("pointerup", onUp); canvas.removeEventListener("pointercancel", onUp);
    F = null;
    controls.dispose();
    const mats = new Set(), texs = new Set();
    scene.traverse(o => {
      if (o.geometry) o.geometry.dispose();
      const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : [];
      for (const m of ms) { mats.add(m); for (const k in m) if (m[k] && m[k].isTexture) texs.add(m[k]); }
      if (o.isInstancedMesh) o.dispose();
    });
    for (const m of digitMats.values()) { mats.add(m); texs.add(m.map); }
    for (const x of disposables) { if (x.isTexture) texs.add(x); else if (x.isMaterial) mats.add(x); else if (x.dispose) x.dispose(); }
    mats.forEach(m => m.dispose()); texs.forEach(t => t.dispose());
    routeMat.dispose(); outlineMat.dispose();
    renderer.dispose();
    canvas.remove();
  }

  // 首次：静态阴影、默认视角
  resize();
  goView("oblique", true);
  renderer.shadowMap.needsUpdate = true;
  dirty = true; kick();

  return {
    update, setVisible, resize, setRoutes, setGhost, setView, pick, setHover, follow, dispose, ready,
    // 调试 / 自动化检查用：镜头、控制器、渲染统计、画面里机器人的状态（和快照对照）、某样东西在屏幕上的位置
    _debug: { camera, controls, renderer, scene, perf, clampTarget,
      info: () => ({ windows: winList.length, trees: trees.round.length + trees.cone.length + trees.small.length,
        robots: R.size, calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, stations: stations.map(s => ({ cols: s.cols, rows: s.rows, shift: s.shift })) }),
      robotStates: () => {
        const states = {}, atStation = stations.map(() => 0);
        for (const rec of R.values()) {
          states[rec.state] = (states[rec.state] || 0) + 1;
          if (rec.state === "LOADING" || rec.state === "IDLE" || rec.state === "SPARE") atStation[rec.gate]++;
        }
        return { states, atStation, count: R.size };
      },
      gateTexts: () => gateLabels.map(g => g.text),
      robotRec: id => { const r = R.get(id); return r ? { x: r.x, z: r.z, head: r.head, state: r.state, path: r.path.length, sc: r.sc } : null; },
      // 跟车：正在跟的车（和 onFollow 同样的字段）+ 镜头离观察点多远、机器人现在放大几倍；没在跟时给最后一次的结束信息
      follow: () => {
        const camD = camera.position.distanceTo(controls.target);
        const common = { cameraDistance: +camD.toFixed(1), robotScale: +robotMag(camD).toFixed(2), minDistance: +controls.minDistance.toFixed(1),
                         zoom: controls.enableZoom, anim: !!anim, userMoved };
        if (!F) return Object.assign({ following: false, last: lastFollow }, common);
        const rec = R.get(F.id);
        return Object.assign({ following: true }, followInfo(), common, { dist: F.dist, left: F.left, departT: F.departT, firstLoad: F.firstLoad,
          robot: rec ? { x: +(rec.dx ?? rec.x).toFixed(2), z: +(rec.dz ?? rec.z).toFixed(2), head: +rec.head.toFixed(3), sc: rec.sc } : null,
          target: controls.target.toArray().map(v => +v.toFixed(2)), tagVisible: followTag.visible });
      },
      // 门的设计模型：哪些门载入了、车位放在哪、门牌多高、商业楼体块切掉了哪一段、藏了几棵树
      // 跟车时藏树：on = false 关掉（只给自动化检查对照用）；返回现在藏着几棵
      followTrees: on => { if (on !== undefined) cutTreesOn = !!on; return allTreeSets.reduce((n, ts) => n + ts.cut.reduce((a, b) => a + b, 0), 0); },
      gates: () => ({
        loaded: gateModels.map(gm => {
          const st = gm.st, W = st.cols * STATION.cellU, D = st.rows * STATION.cellV, c = st.pad ? toWorld(st, st.pu0 + W / 2, st.vc) : null;
          return { gid: gm.gid, tris: gm.tris, top: gm.top, labelH: +gm.labelH.toFixed(2), trees: gm.trees, kiosk: !!st.kiosk,
                   postsVisible: st.gi.meshes.some(m => m && m.visible), padCenter: c && c.map(v => +v.toFixed(2)), padSize: [+W.toFixed(1), +D.toFixed(1)],
                   padScore: st.padScore, station: st.model.station, padToStation: c && +Math.hypot(c[0] - st.model.station[0], c[1] - st.model.station[1]).toFixed(1) };
        }),
        decorCuts: decorCutLog.slice(), proxies: gateProxies.length, obstacles: gateObs.length,
        hiddenTrees: treeSets.reduce((n, ts) => n + ts.list.filter(t => treeBlocked(t.x, t.z)).length, 0),
      }),
      padDebug: () => stations.map(st => {
        const box = new THREE.Box3().setFromObject(st.pad);
        const parked = [...R.values()].filter(r => r.gate === st.idx && (r.state === "LOADING" || r.state === "IDLE" || r.state === "SPARE"));
        return { cols: st.cols, rows: st.rows, pad: [box.min.x, box.max.x, box.min.z, box.max.z].map(v => +v.toFixed(1)),
                 robots: parked.map(r => [+r.x.toFixed(1), +r.z.toFixed(1), box.containsPoint(new THREE.Vector3(r.x, (box.min.y + box.max.y) / 2, r.z))]) };
      }),
      screenOf: (kind, id) => {
        if (kind === "robot") { const r = R.get(id); return r ? project(r.dx ?? r.x, r.y + 1.8 * (r.sc ?? 1), r.dz ?? r.z) : null; }
        if (kind === "gate") { const g = gateLabels[id].gi.g; return project(g.pos[0], 2.5, g.pos[1]); }
        const info = bldInfo.get(id), b = info.b, mx = (b.axis[0][0] + b.axis[1][0]) / 2, mz = (b.axis[0][1] + b.axis[1][1]) / 2;
        return project(mx, heightAt(info, mx, mz) * 0.6, mz);
      } },
  };
}
