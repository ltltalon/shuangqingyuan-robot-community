// Build the editable deck from deck.json (written by extract.py).
//
//   NODE_PATH=<dir with pptxgenjs> node build_pptx.js deck.json ../ out.pptx
//
// Every vector figure becomes native shapes, survey charts become native charts, and the
// Q4 heat map a native table, so the deck stays editable in WPS / PowerPoint.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));

const [, , deckPath, assetRoot, outPath, skillDir] = process.argv;
const deck = JSON.parse(fs.readFileSync(deckPath, "utf8"));
const LATIN = "Times New Roman";
const EA = "Microsoft YaHei";
const PX = 96; // 1280 px slide = 13.333 in
const inch = (v) => +(v / PX).toFixed(4);
const pt = (v) => +(v * 0.75).toFixed(2);
const tr = (a) => Math.max(0, Math.min(100, Math.round((1 - (a ?? 1)) * 100)));
const asset = (p) => path.resolve(assetRoot, p);
const genFile = (key) => {
  for (const ext of ["png", "jpg", "webp"]) {
    const f = asset(`img/gen/${key}.${ext}`);
    if (fs.existsSync(f)) return f;
  }
  return null;
};

const THEME = {
  name: "Shuangqingyuan",
  headFontFace: LATIN, bodyFontFace: LATIN,
  colors: { dk1: "222222", lt1: "FFFFFF", dk2: "27182B", lt2: "F7F7F7", accent1: "660774", accent2: "9B6FA3", accent3: "D8BCDC",
    accent4: "E7D7EA", accent5: "1D1D24", accent6: "717171", hlink: "660774", folHlink: "9B6FA3" },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: LATIN, bodyFontFace: LATIN };
pres.title = "四座门站与一车三用的配送机器人";
pres.subject = "双清苑社区配送机器人服务系统";

// slide frame taken from the first content slide of the draft
const sample = deck.slides.find((s) => s.items.some((i) => i.kind === "title"));
const tBox = sample.items.find((i) => i.kind === "title").box;
const sBox = sample.items.find((i) => i.kind === "sub").box;
const footY = inch(sample.footer.y) - 0.02;
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: inch(tBox.x), y: inch(tBox.y) - 0.04, w: 12.33, h: inch(tBox.h) + 0.08,
      fontFace: LATIN, fontSize: 28, bold: true, color: "660774", align: "left", valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "sub", type: "body", x: inch(sBox.x), y: inch(sBox.y) - 0.02, w: 12.33, h: inch(sBox.h) + 0.06,
      fontFace: LATIN, fontSize: 14, color: "717171", align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 12.43, y: footY, w: 0.4, h: 0.2, fontFace: LATIN, fontSize: 9, color: "A3A3A3", align: "right" },
});
pres.defineSlideMaster({ title: "COVER", background: { color: "FFFFFF" }, objects: [] });

// ---------------------------------------------------------------- primitives
function lineOpts(st) {
  if (!st) return { type: "none" };
  const o = { color: st.hex, width: Math.max(0.25, pt(st.w)), transparency: tr(st.a) };
  if (st.dash) o.dashType = Math.max(...st.dash) <= 4 ? "sysDot" : "dash";
  return o;
}
function fillOpts(f) { return f ? { color: f.hex, transparency: tr(f.a) } : { type: "none" }; }

function addPrim(slide, p) {
  if (p.t === "rect") {
    if (p.w < 0.3 && p.h < 0.3) return;
    const o = { x: inch(p.x), y: inch(p.y), w: Math.max(inch(p.w), 0.002), h: Math.max(inch(p.h), 0.002), fill: fillOpts(p.fill), line: lineOpts(p.stroke) };
    if (p.rx > 0.5) slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { ...o, rectRadius: Math.min(inch(p.rx), Math.min(o.w, o.h) / 2) });
    else slide.addShape(pres.shapes.RECTANGLE, o);
  } else if (p.t === "ellipse") {
    slide.addShape(pres.shapes.OVAL, { x: inch(p.x), y: inch(p.y), w: inch(p.w), h: inch(p.h), fill: fillOpts(p.fill), line: lineOpts(p.stroke) });
  } else if (p.t === "path") {
    const xs = p.pts.map((q) => q.x), ys = p.pts.map((q) => q.y);
    const x0 = Math.min(...xs), y0 = Math.min(...ys);
    const w = Math.max(Math.max(...xs) - x0, 0.2), h = Math.max(Math.max(...ys) - y0, 0.2);
    const points = p.pts.map((q, i) => ({ x: inch(q.x - x0), y: inch(q.y - y0), ...(i === 0 ? { moveTo: true } : {}) }));
    if (p.closed) points.push({ close: true });
    const line = lineOpts(p.stroke);
    if (p.stroke && p.end) line.endArrowType = "triangle";
    if (p.stroke && p.start) line.beginArrowType = "triangle";
    slide.addShape(pres.shapes.CUSTOM_GEOMETRY, { x: inch(x0), y: inch(y0), w: inch(w), h: inch(h), points, fill: p.closed ? fillOpts(p.fill) : { type: "none" }, line });
  } else if (p.t === "text") {
    if (!p.text.trim()) return;
    const size = pt(p.size), wIn = inch(p.w) * 1.15 + 0.12, hIn = Math.max(inch(p.h), size / 72 * 1.25);
    const cx = inch(p.x + p.w / 2), cy = inch(p.y + p.h / 2);
    const x = p.anchor === "middle" ? cx - wIn / 2 : p.anchor === "end" ? inch(p.x + p.w) - wIn : inch(p.x);
    slide.addText(p.text, { x, y: cy - hIn / 2, w: wIn, h: hIn, margin: 0, fontFace: LATIN, fontSize: size, bold: p.bold,
      color: p.color ? p.color.hex : "444444", transparency: tr(p.op), align: p.anchor === "middle" ? "center" : p.anchor === "end" ? "right" : "left",
      valign: "middle", wrap: false, isTextBox: true });
  } else if (p.t === "image") {
    // the progress page's last thumbnail shows the station render once it exists
    const src = p.src.endsWith("tl_1107.png") && genFile("cover") ? genFile("cover") : asset(p.src);
    addPicture(slide, src, { x: p.x, y: p.y, w: p.w, h: p.h }, p.fit);
  }
}

function imageSize(file) {
  const b = fs.readFileSync(file);
  if (b[0] === 0x89) return [b.readUInt32BE(16), b.readUInt32BE(20)];
  let i = 2;
  while (i < b.length) {
    const m = b[i + 1], len = b.readUInt16BE(i + 2);
    if (m >= 0xc0 && m <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(m)) return [b.readUInt16BE(i + 7), b.readUInt16BE(i + 5)];
    i += 2 + len;
  }
  throw new Error("cannot read size of " + file);
}
function addPicture(slide, file, box, fit = "contain", transparency = 0, altText = path.basename(file)) {
  const [iw, ih] = imageSize(file);
  if (fit === "cover") {
    slide.addImage({ path: file, x: inch(box.x), y: inch(box.y), w: inch(box.w), h: inch(box.h), sizing: { type: "cover", w: inch(box.w), h: inch(box.h) }, transparency, altText });
    return;
  }
  const k = Math.min(box.w / iw, box.h / ih), w = iw * k, h = ih * k;
  slide.addImage({ path: file, x: inch(box.x + (box.w - w) / 2), y: inch(box.y + (box.h - h) / 2), w: inch(w), h: inch(h), transparency, altText });
}

// ---------------------------------------------------------------- html items
function addTextItem(slide, it) {
  const paras = [[]];
  it.runs.forEach((r) => { if (r.br) paras.push([]); else paras[paras.length - 1].push(r); });
  const runs = [];
  paras.forEach((para, pi) => {
    para.forEach((r, ri) => {
      let text = r.text;
      if (ri === 0) text = text.replace(/^\s+/, "");
      if (ri === para.length - 1) text = text.replace(/\s+$/, "");
      runs.push({ text, options: { fontSize: pt(r.size), bold: r.bold, color: r.color ? r.color.hex : "444444", fontFace: LATIN,
        ...(ri === para.length - 1 && pi < paras.length - 1 ? { breakLine: true } : {}) } });
    });
  });
  const [pl, pr, pb, ptop] = it.pad.map(pt);
  const b = it.box, chars = it.runs.reduce((n, r) => n + (r.text || "").trim().length, 0), single = paras.length === 1 && chars <= 14;
  slide.addText(runs, {
    x: inch(b.x), y: inch(b.y), w: inch(b.w) + (single ? (it.bg ? 0.12 : 0.15) : 0), h: inch(b.h), margin: [pl, pr, pb, ptop], align: it.align, valign: it.bg ? "middle" : "top",
    lineSpacingMultiple: Math.min(1.35, Math.max(0.9, it.lh / 1.25)), fill: it.bg ? { color: it.bg.hex } : undefined, isTextBox: true, wrap: !single,
  });
  if (it.borderTop) slide.addShape(pres.shapes.LINE, { x: inch(b.x), y: inch(b.y), w: inch(b.w), h: 0, line: { color: it.borderTop.hex, width: 0.75 } });
}

const TIER = ["D9D9D9", "660774", "9B6FA3"];
function addChart(slide, it) {
  const c = deck.data.charts[it.key], b = it.box;
  if (c.type === "bar") {
    slide.addChart(pres.charts.BAR, [{ name: it.key, labels: c.labels, values: c.values.map((v) => v / 100) }], {
      x: inch(b.x), y: inch(b.y), w: inch(b.w), h: inch(b.h), barDir: "bar", catAxisOrientation: "maxMin",
      valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 1.3, valGridLine: { style: "none" }, catGridLine: { style: "none" },
      catAxisLineShow: false, valAxisLineShow: false, chartColors: c.tiers.map((t) => TIER[t]), barGapWidthPct: 45,
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0%", dataLabelColor: "27182B", dataLabelFontSize: 12, dataLabelFontFace: LATIN,
      catAxisLabelColor: "333333", catAxisLabelFontSize: 12, catAxisLabelFontFace: LATIN, showLegend: false, showTitle: false,
    });
  } else if (c.type === "doughnut") {
    const d = Math.min(b.h, b.w * 0.55);
    const box = { x: b.x + 6, y: b.y + (b.h - d) / 2, w: d, h: d };
    slide.addChart(pres.charts.DOUGHNUT, [{ name: it.key, labels: c.labels, values: c.values }], {
      x: inch(box.x), y: inch(box.y), w: inch(box.w), h: inch(box.h), holeSize: 58, chartColors: ["660774", "E7D7EA"],
      showLegend: false, showValue: false, showPercent: false, showLabel: false, showTitle: false, dataBorder: { pt: 1, color: "FFFFFF" },
    });
    slide.addText(`${c.values[0].toFixed(1)}%`, { x: inch(box.x), y: inch(box.y + d / 2) - 0.2, w: inch(d), h: 0.4, align: "center", valign: "middle",
      fontFace: LATIN, fontSize: 20, bold: true, color: "660774", margin: 0, isTextBox: true });
    const lx = box.x + d + 14;
    c.labels.forEach((lab, i) => {
      const y = box.y + d / 2 - 26 + i * 34;
      slide.addShape(pres.shapes.RECTANGLE, { x: inch(lx), y: inch(y + 3), w: 0.12, h: 0.12, fill: { color: i ? "E7D7EA" : "660774" }, line: { type: "none" } });
      slide.addText(i ? `${lab} ${c.values[i].toFixed(1)}%` : lab, { x: inch(lx) + 0.18, y: inch(y) - 0.02, w: inch(b.x + b.w - lx) - 0.18, h: 0.24,
        fontFace: LATIN, fontSize: 11, color: i ? "666666" : "27182B", margin: 0, valign: "middle", isTextBox: true });
    });
  }
}

function blend(alpha) {
  const t = [0x66, 0x07, 0x74];
  return t.map((v) => Math.round(255 - Math.min(1, alpha) * (255 - v)).toString(16).padStart(2, "0")).join("").toUpperCase();
}
function addTable(slide, it) {
  const t = deck.data.tables[it.key], b = it.box;
  const headH = 0.3, rowH = (inch(b.h) - headH - 0.08) / t.rows.length;
  const cellBorder = (c) => [{ type: "solid", pt: 2, color: c }, { type: "solid", pt: 2, color: c }, { type: "solid", pt: 2, color: c }, { type: "solid", pt: 2, color: c }];
  const head = [{ text: "", options: { border: cellBorder("FFFFFF") } }].concat(t.cols.map((s) => ({ text: s, options: { fontSize: 9.5, color: "717171", align: "center", valign: "middle", border: cellBorder("FFFFFF") } })));
  const rows = t.rows.map((r) => [{ text: r.name, options: { bold: true, fontSize: 11.5, color: "27182B", align: "left", valign: "middle", border: cellBorder("FFFFFF") } }]
    .concat(r.values.map((v, i) => ({ text: String(v), options: { fontSize: 11.5, bold: r.pick.includes(i), color: v > 38 ? "FFFFFF" : "27182B", fill: { color: blend(v / 72) },
      align: "center", valign: "middle", border: cellBorder(r.pick.includes(i) ? "27182B" : "FFFFFF") } }))));
  const first = 0.55, rest = (inch(b.w) - first) / t.cols.length;
  slide.addTable([head, ...rows], { x: inch(b.x), y: inch(b.y), w: inch(b.w), colW: [first, ...t.cols.map(() => rest)], rowH: [headH, ...t.rows.map(() => rowH)],
    fontFace: LATIN, margin: 0.02 });
}

function addGen(slide, it) {
  const file = genFile(it.key) || (it.fallbackImg && asset(it.fallbackImg));
  if (file && fs.existsSync(file)) return addPicture(slide, file, it.box, "contain", 0, (it.label || it.key).replace(/（生成）/g, ""));
  if (it.prims && it.prims.length) return it.prims.forEach((p) => addPrim(slide, p));
  const b = it.box;
  slide.addShape(pres.shapes.RECTANGLE, { x: inch(b.x), y: inch(b.y), w: inch(b.w), h: inch(b.h), fill: { color: "F8F2F9" }, line: { color: "9B6FA3", width: 1, dashType: "dash" } });
  slide.addText(it.label || "", { x: inch(b.x), y: inch(b.y), w: inch(b.w), h: inch(b.h), align: "center", valign: "middle", fontFace: LATIN, fontSize: 12, color: "660774", isTextBox: true });
}

// ---------------------------------------------------------------- slides
const SECTIONS = { 封面: "开场", 开场: "开场", "一 · 问卷分析": "一 · 问卷分析", "二 · 节点设计": "二 · 节点设计", "三 · 辐射范围与调度": "三 · 辐射范围与调度", 收尾: "收尾" };
let lastSection = null;
deck.slides.forEach((s, idx) => {
  const section = SECTIONS[s.sec] || s.sec;
  if (section !== lastSection) { pres.addSection({ title: section }); lastSection = section; }
  const cover = idx === 0;
  const slide = pres.addSlide({ masterName: cover ? "COVER" : "CONTENT", sectionTitle: section });
  for (const it of s.items) {
    if (it.kind === "title") slide.addText(it.text, { placeholder: "title", align: "left" });
    else if (it.kind === "sub") slide.addText(it.text, { placeholder: "sub", align: "left" });
    else if (it.kind === "text") addTextItem(slide, it);
    else if (it.kind === "frame") {
      const b = it.box;
      slide.addShape(pres.shapes.RECTANGLE, { x: inch(b.x), y: inch(b.y), w: inch(b.w), h: inch(b.h), fill: fillOpts(it.bg),
        line: it.border ? { color: it.border.hex, width: pt(it.border.w), ...(it.border.dash ? { dashType: "dash" } : {}) } : { type: "none" } });
    } else if (it.kind === "img") addPicture(slide, asset(it.src), it.box, it.fit === "cover" ? "cover" : "contain", tr(it.opacity), it.alt || path.basename(it.src));
    else if (it.kind === "svg") it.prims.forEach((p) => addPrim(slide, p));
    else if (it.kind === "chart") addChart(slide, it);
    else if (it.kind === "table") addTable(slide, it);
    else if (it.kind === "gen") addGen(slide, it);
  }
  if (!cover) {
    if (s.src) slide.addText(s.src, { x: inch(sample.footer.x), y: footY, w: 9.5, h: 0.2, fontFace: LATIN, fontSize: 9, color: "A3A3A3", margin: 0, valign: "middle", isTextBox: true });
    slide.addText(s.sec, { x: 9.9, y: footY, w: 2.45, h: 0.2, fontFace: LATIN, fontSize: 9, color: "A3A3A3", margin: 0, align: "right", valign: "middle", isTextBox: true });
  }
  if (s.notes.length) slide.addNotes(s.notes.join("\n"));
});

// ---------------------------------------------------------------- write + patch fonts
(async () => {
  await pres.writeFile({ fileName: outPath });
  if (skillDir) {
    const { applyTheme } = require(path.join(skillDir, "scripts/apply_theme.js"));
    await applyTheme(outPath, THEME);
  }
  const zip = await JSZip.loadAsync(fs.readFileSync(outPath));
  for (const name of Object.keys(zip.files)) {
    if (!/\.xml$/.test(name) || !/^ppt\/(slides|slideLayouts|slideMasters|charts|theme)\//.test(name)) continue;
    let xml = await zip.file(name).async("string");
    const before = xml;
    xml = xml.replace(/<a:ea typeface="Times New Roman"([^>]*)\/>/g, `<a:ea typeface="${EA}"$1/>`);
    xml = xml.replace(/<a:latin typeface="Times New Roman"\/>(?!<a:ea)/g, `<a:latin typeface="Times New Roman"/><a:ea typeface="${EA}"/>`);
    if (name.startsWith("ppt/theme/")) xml = xml.replace(/<a:ea typeface=""\/>/g, `<a:ea typeface="${EA}"/>`);
    if (xml !== before) zip.file(name, xml);
  }
  // repack without folder entries (they upset some cloud viewers)
  const clean = new JSZip();
  for (const [name, f] of Object.entries(zip.files)) if (!f.dir) clean.file(name, await f.async("nodebuffer"), { createFolders: false });
  fs.writeFileSync(outPath, await clean.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("wrote", outPath);
})();
