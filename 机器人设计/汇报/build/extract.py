"""Read the HTML draft in export mode and dump every slide as layout data (px on a 1280 x 720 slide).

usage: python extract.py ../汇报框架稿.html deck.json   (needs playwright + Chrome)
"""
import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

JS = r"""
() => {
  const rgb = (c) => {
    if (!c || c === "none" || c === "transparent") return null;
    if (c.startsWith("url(")) return { hex: "D9D9D9", a: 1 };
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const [r, g, b, a = 1] = m[1].split(/[\s,\/]+/).filter(Boolean).map(Number);
    if (a === 0) return null;
    return { hex: [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("").toUpperCase(), a };
  };
  const opacityChain = (el, stop) => {
    let o = 1;
    for (let n = el; n && n !== stop; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity || 1);
    return o;
  };
  const textStyle = (el) => {
    const cs = getComputedStyle(el);
    return { size: parseFloat(cs.fontSize), color: rgb(cs.color), bold: parseInt(cs.fontWeight) >= 600 };
  };
  const runsOf = (el) => {
    const out = [];
    const walk = (node) => {
      for (const n of node.childNodes) {
        if (n.nodeType === 3) {
          const t = n.textContent.replace(/[\t\n\r ]+/g, " ");
          if (t.trim()) out.push({ text: t, ...textStyle(n.parentElement) });
        } else if (n.nodeName === "BR") out.push({ br: true });
        else if (n.nodeType === 1) {
          const block = getComputedStyle(n).display === "block";
          if (block && out.length && !out[out.length - 1].br) out.push({ br: true });
          walk(n);
          if (block) out.push({ br: true });
        }
      }
    };
    walk(el);
    while (out.length && out[out.length - 1].br) out.pop();
    return out;
  };
  const boxOf = (el, S) => { const r = el.getBoundingClientRect(); return { x: r.left - S.left, y: r.top - S.top, w: r.width, h: r.height }; };

  // ---- SVG → primitives in slide px ----
  function svgPrims(svg, S) {
    const prims = [];
    const ctmPt = (m, x, y) => ({ x: m.a * x + m.c * y + m.e - S.left, y: m.b * x + m.d * y + m.f - S.top });
    const scaleOf = (m) => Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
    const style = (el) => {
      const cs = getComputedStyle(el), m = el.getScreenCTM(), k = scaleOf(m);
      const op = opacityChain(el, svg);
      const fill = rgb(cs.fill), stroke = rgb(cs.stroke);
      const fo = parseFloat(cs.fillOpacity || 1), so = parseFloat(cs.strokeOpacity || 1);
      const dash = cs.strokeDasharray && cs.strokeDasharray !== "none" ? cs.strokeDasharray.split(/[\s,]+/).map((v) => parseFloat(v) * k) : null;
      return {
        fill: fill && { hex: fill.hex, a: fill.a * fo * op },
        stroke: stroke && parseFloat(cs.strokeWidth) > 0 ? { hex: stroke.hex, a: stroke.a * so * op, w: parseFloat(cs.strokeWidth) * k, dash } : null,
        start: el.getAttribute("marker-start") ? true : false,
        end: el.getAttribute("marker-end") ? true : false,
      };
    };
    const walk = (node) => {
      for (const el of node.children) {
        const tag = el.tagName.toLowerCase();
        if (tag === "defs" || tag === "marker" || tag === "pattern") continue;
        if (tag === "g") { walk(el); continue; }
        const m = el.getScreenCTM();
        if (!m) continue;
        const st = style(el);
        if (tag === "rect") {
          const x = +el.getAttribute("x") || 0, y = +el.getAttribute("y") || 0, w = +el.getAttribute("width"), h = +el.getAttribute("height");
          const p0 = ctmPt(m, x, y), p1 = ctmPt(m, x + w, y + h), rx = (+el.getAttribute("rx") || 0) * scaleOf(m);
          prims.push({ t: "rect", x: Math.min(p0.x, p1.x), y: Math.min(p0.y, p1.y), w: Math.abs(p1.x - p0.x), h: Math.abs(p1.y - p0.y), rx, ...st });
        } else if (tag === "circle" || tag === "ellipse") {
          const cx = +el.getAttribute("cx"), cy = +el.getAttribute("cy");
          const rx = +(el.getAttribute("r") || el.getAttribute("rx")), ry = +(el.getAttribute("r") || el.getAttribute("ry"));
          const c = ctmPt(m, cx, cy), k = scaleOf(m);
          prims.push({ t: "ellipse", x: c.x - rx * k, y: c.y - ry * k, w: 2 * rx * k, h: 2 * ry * k, ...st });
        } else if (tag === "line") {
          const a = ctmPt(m, +el.getAttribute("x1"), +el.getAttribute("y1")), b = ctmPt(m, +el.getAttribute("x2"), +el.getAttribute("y2"));
          prims.push({ t: "path", pts: [a, b], closed: false, ...st, fill: null });
        } else if (tag === "polyline" || tag === "polygon") {
          const pts = el.getAttribute("points").trim().split(/\s+/).map((p) => p.split(",").map(Number)).map(([x, y]) => ctmPt(m, x, y));
          prims.push({ t: "path", pts, closed: tag === "polygon", ...st, fill: tag === "polygon" ? st.fill : null });
        } else if (tag === "path") {
          const d = el.getAttribute("d");
          let pts;
          if (/^[\sMLZmlz0-9.,\-]+$/.test(d) && !/[ml]/.test(d)) {
            pts = (d.match(/-?[\d.]+/g) || []).map(Number).reduce((a, v, i, arr) => (i % 2 ? a : a.concat([[v, arr[i + 1]]])), []).map(([x, y]) => ctmPt(m, x, y));
          } else {
            const L = el.getTotalLength(), n = Math.max(12, Math.min(60, Math.round(L / 4)));
            pts = Array.from({ length: n + 1 }, (_, i) => el.getPointAtLength((L * i) / n)).map((p) => ctmPt(m, p.x, p.y));
          }
          prims.push({ t: "path", pts, closed: /z/i.test(d), ...st });
        } else if (tag === "text") {
          const bb = el.getBBox(), a = ctmPt(m, bb.x, bb.y), b = ctmPt(m, bb.x + bb.width, bb.y + bb.height);
          const cs = getComputedStyle(el);
          prims.push({ t: "text", x: a.x, y: a.y, w: b.x - a.x, h: b.y - a.y, text: el.textContent, size: parseFloat(cs.fontSize) * scaleOf(m),
            color: rgb(cs.fill), bold: parseInt(cs.fontWeight) >= 600, anchor: el.getAttribute("text-anchor") || "start", op: opacityChain(el, svg) });
        } else if (tag === "image") {
          const x = +el.getAttribute("x"), y = +el.getAttribute("y"), w = +el.getAttribute("width"), h = +el.getAttribute("height");
          const p0 = ctmPt(m, x, y), p1 = ctmPt(m, x + w, y + h);
          prims.push({ t: "image", x: p0.x, y: p0.y, w: p1.x - p0.x, h: p1.y - p0.y, src: el.getAttribute("href"), fit: (el.getAttribute("preserveAspectRatio") || "").includes("slice") ? "cover" : "contain" });
        }
      }
    };
    walk(svg);
    return prims;
  }

  const pages = [...document.querySelectorAll(".page")];
  return pages.map((pg) => {
    const slide = pg.querySelector(".slide"), S = slide.getBoundingClientRect();
    const items = [];
    const skip = new Set();
    for (const el of slide.querySelectorAll("[data-ppt]")) {
      if ([...skip].some((s) => s.contains(el))) continue;
      const kind = el.dataset.ppt, box = boxOf(el, S);
      if (kind === "title" || kind === "sub") items.push({ kind, box, text: el.innerText.trim() });
      else if (kind === "text") {
        const cs = getComputedStyle(el);
        items.push({ kind, box, runs: runsOf(el), align: cs.textAlign === "center" ? "center" : cs.textAlign === "right" ? "right" : "left",
          bg: rgb(cs.backgroundColor), pad: ["Left", "Right", "Bottom", "Top"].map((s) => parseFloat(cs["padding" + s])), lh: parseFloat(cs.lineHeight) / parseFloat(cs.fontSize) || 1.3,
          borderTop: parseFloat(cs.borderTopWidth) > 0 ? rgb(cs.borderTopColor) : null });
      } else if (kind === "frame") {
        const cs = getComputedStyle(el);
        items.push({ kind, box, bg: rgb(cs.backgroundColor), border: parseFloat(cs.borderTopWidth) > 0 ? { ...rgb(cs.borderTopColor), w: parseFloat(cs.borderTopWidth), dash: cs.borderTopStyle === "dashed" } : null });
      } else if (kind === "img") {
        const cs = getComputedStyle(el);
        items.push({ kind, box, src: el.getAttribute("src"), fit: el.dataset.fit || cs.objectFit || "contain", gray: !!el.dataset.gray, opacity: parseFloat(cs.opacity), nat: [el.naturalWidth, el.naturalHeight], alt: el.getAttribute("alt") || "" });
      } else if (kind === "svg") items.push({ kind, box, prims: svgPrims(el, S) });
      else if (kind === "chart" || kind === "table") items.push({ kind, box, key: el.dataset.key });
      else if (kind === "gen") {
        const svg = el.querySelector("svg"), img = el.querySelector("img");
        items.push({ kind, box, key: el.dataset.gen, label: el.dataset.label, fallbackImg: el.dataset.fallback || null, prims: svg ? svgPrims(svg, S) : null });
        skip.add(el);
      }
    }
    const sf = slide.querySelector(".sf");
    return { id: pg.id, sec: pg.dataset.sec, src: pg.dataset.src || "", short: pg.dataset.s, w: S.width, h: S.height, items,
      footer: sf ? boxOf(sf, S) : null, notes: (window.NOTES[pg.id] || { say: [] }).say };
  });
}
"""


async def main(html: str, out: str) -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome")
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(Path(html).resolve().as_uri() + "#export", wait_until="load")
        await page.wait_for_timeout(600)
        slides = await page.evaluate(JS)
        deck = await page.evaluate("() => window.DECK")
        await browser.close()
    if errors:
        raise SystemExit(f"page errors: {errors}")
    Path(out).write_text(json.dumps({"slides": slides, "data": deck}, ensure_ascii=False), "utf-8")
    print(f"{len(slides)} slides → {out}; items per slide: {[len(s['items']) for s in slides]}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
