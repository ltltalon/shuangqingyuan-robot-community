"""Approximate renderer for QA: draws each slide of a .pptx (shapes, text, pictures, charts, tables)
as HTML and screenshots it with Chrome. Not a full OOXML renderer; it covers what build_pptx.js writes.

usage: python qa_render.py deck.pptx outdir [slide numbers...]
"""
import asyncio
import base64
import html
import io
import sys
from pathlib import Path

from lxml import etree
from playwright.async_api import async_playwright
from pptx import Presentation
from pptx.util import Emu

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main", "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "c": "http://schemas.openxmlformats.org/drawingml/2006/chart", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
PX = 9525  # EMU per px at 96 dpi
FONT = '"Times New Roman", "Microsoft YaHei", "PingFang SC", sans-serif'


def px(v):
    return (v or 0) / PX


def color_of(el):
    if el is None:
        return None
    c = el.find("a:srgbClr", NS)
    if c is None:
        return None
    a = c.find("a:alpha", NS)
    alpha = int(a.get("val")) / 100000 if a is not None else 1
    return f"#{c.get('val')}", alpha


def fill_of(sppr):
    if sppr is None or sppr.find("a:noFill", NS) is not None:
        return None
    return color_of(sppr.find("a:solidFill", NS))


def line_of(sppr):
    ln = None if sppr is None else sppr.find("a:ln", NS)
    if ln is None or ln.find("a:noFill", NS) is not None:
        return None
    col = color_of(ln.find("a:solidFill", NS))
    if not col:
        return None
    dash = ln.find("a:prstDash", NS)
    return {"color": col, "w": max(px(int(ln.get("w", 12700))), 0.6), "dash": dash.get("val") if dash is not None else "solid",
            "head": ln.find("a:headEnd", NS) is not None, "tail": ln.find("a:tailEnd", NS) is not None}


def svg_style(fill, line):
    s = f'fill="{fill[0]}" fill-opacity="{fill[1]}"' if fill else 'fill="none"'
    if line:
        dash = {"dash": "6 4", "sysDash": "4 3", "sysDot": "2 3", "lgDash": "9 4"}.get(line["dash"], "")
        s += f' stroke="{line["color"][0]}" stroke-opacity="{line["color"][1]}" stroke-width="{line["w"]:.2f}"'
        if dash:
            s += f' stroke-dasharray="{dash}"'
        if line["tail"]:
            s += ' marker-end="url(#arr)"'
        if line["head"]:
            s += ' marker-start="url(#arr)"'
    return s


def text_html(txbody, defaults):
    if txbody is None:
        return ""
    body = txbody.find("a:bodyPr", NS)
    ins = [px(int(body.get(k, d))) for k, d in (("lIns", 91440), ("tIns", 45720), ("rIns", 91440), ("bIns", 45720))]
    anchor = {"ctr": "center", "b": "flex-end"}.get(body.get("anchor", "t"), "flex-start")
    nowrap = body.get("wrap") == "none"
    paras = []
    for p in txbody.findall("a:p", NS):
        ppr = p.find("a:pPr", NS)
        algn = {"ctr": "center", "r": "right"}.get(ppr.get("algn") if ppr is not None else None, defaults.get("align", "left"))
        lsp = p.find("a:pPr/a:lnSpc/a:spcPct", NS)
        lh = int(lsp.get("val")) / 100000 * 1.2 if lsp is not None else 1.2
        runs = []
        for r in p.findall("a:r", NS):
            rpr = r.find("a:rPr", NS)
            sz = int(rpr.get("sz")) / 100 if rpr is not None and rpr.get("sz") else defaults.get("sz", 18)
            b = (rpr is not None and rpr.get("b") == "1") or (rpr is None or rpr.get("b") is None) and defaults.get("b", False)
            col = color_of(rpr.find("a:solidFill", NS)) if rpr is not None else None
            col = col[0] if col else defaults.get("color", "#000")
            runs.append(f'<span style="font-size:{sz * 96 / 72:.2f}px;font-weight:{700 if b else 400};color:{col}">{html.escape(r.findtext("a:t", "", NS))}</span>')
        paras.append(f'<div style="text-align:{algn};line-height:{lh:.2f}">{"".join(runs) or "&nbsp;"}</div>')
    return (f'<div style="position:absolute;inset:0;display:flex;flex-direction:column;justify-content:{anchor};padding:{ins[1]}px {ins[2]}px {ins[3]}px {ins[0]}px;'
            f'white-space:{"nowrap" if nowrap else "normal"};font-family:{FONT};overflow:visible">{"".join(paras)}</div>')


def shape_svg(sp, w, h):
    sppr = sp.find("p:spPr", NS)
    fill, line = fill_of(sppr), line_of(sppr)
    geom = sppr.find("a:prstGeom", NS) if sppr is not None else None
    cust = sppr.find("a:custGeom", NS) if sppr is not None else None
    st = svg_style(fill, line)
    inner = ""
    if cust is not None:
        for path in cust.findall("a:pathLst/a:path", NS):
            pw, ph = int(path.get("w") or 1), int(path.get("h") or 1)
            d = []
            for cmd in path:
                tag = etree.QName(cmd).localname
                if tag in ("moveTo", "lnTo"):
                    pt = cmd.find("a:pt", NS)
                    d.append(f'{"M" if tag == "moveTo" else "L"}{int(pt.get("x")) / pw * w:.2f},{int(pt.get("y")) / ph * h:.2f}')
                elif tag == "close":
                    d.append("Z")
            inner += f'<path d="{" ".join(d)}" {st}/>'
    elif geom is not None:
        prst = geom.get("prst")
        if prst == "ellipse":
            inner = f'<ellipse cx="{w / 2}" cy="{h / 2}" rx="{w / 2}" ry="{h / 2}" {st}/>'
        elif prst == "line":
            inner = f'<line x1="0" y1="0" x2="{w}" y2="{h}" {st}/>'
        else:
            rx = 0
            if prst == "roundRect":
                gd = geom.find("a:avLst/a:gd", NS)
                adj = int(gd.get("fmla").split()[1]) if gd is not None else 16667
                rx = min(w, h) * adj / 100000
            inner = f'<rect x="0" y="0" width="{w}" height="{h}" rx="{rx:.2f}" {st}/>'
    return inner


def render_slide(prs, slide, idx):
    out = []
    for shp in slide.shapes:
        el = shp._element
        x, y, w, h = px(shp.left), px(shp.top), px(shp.width), px(shp.height)
        tag = etree.QName(el).localname
        box = f"position:absolute;left:{x:.2f}px;top:{y:.2f}px;width:{w:.2f}px;height:{h:.2f}px"
        if tag == "pic":
            blob = shp.image.blob
            mime = "image/png" if blob[:4] == b"\x89PNG" else "image/jpeg"
            src = f"data:{mime};base64,{base64.b64encode(blob).decode()}"
            l, t, r, b = shp.crop_left, shp.crop_top, shp.crop_right, shp.crop_bottom
            iw, ih = w / max(1e-6, 1 - l - r), h / max(1e-6, 1 - t - b)
            alpha = el.find(".//a:alphaModFix", NS)
            op = int(alpha.get("amt")) / 100000 if alpha is not None else 1
            out.append(f'<div style="{box};overflow:hidden;opacity:{op}"><img src="{src}" style="position:absolute;left:{-l * iw:.2f}px;top:{-t * ih:.2f}px;width:{iw:.2f}px;height:{ih:.2f}px"></div>')
        elif tag == "sp" or tag == "cxnSp":
            svg = shape_svg(el, w, h)
            defaults = {}
            if shp.is_placeholder:
                kind = str(shp.placeholder_format.type)
                defaults = {"sz": 28, "b": True, "color": "#660774"} if "TITLE" in kind else {"sz": 14, "color": "#717171"}
            txt = text_html(el.find("p:txBody", NS), defaults)
            out.append(f'<div style="{box}"><svg width="{max(w, 1):.2f}" height="{max(h, 1):.2f}" style="position:absolute;overflow:visible">'
                       f'<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker></defs>{svg}</svg>{txt}</div>')
        elif tag == "graphicFrame" and shp.has_chart:
            ch = shp.chart
            plot = ch.plots[0]
            cats = list(plot.categories)
            vals = list(plot.series[0].values)
            if "DOUGHNUT" in str(ch.chart_type):
                a = vals[0] / sum(vals) * 360
                out.append(f'<div style="{box};border-radius:50%;background:conic-gradient(#660774 0 {a}deg,#E7D7EA {a}deg 360deg)"><div style="position:absolute;inset:21%;border-radius:50%;background:#fff"></div></div>')
            else:
                n = len(cats)
                rows = "".join(f'<div style="display:flex;align-items:center;height:{h / n:.2f}px;font:{10.5 * 96 / 72:.1f}px {FONT};color:#444">'
                               f'<span style="width:34%;text-align:right;padding-right:6px">{html.escape(str(c))}</span>'
                               f'<span style="width:{v / 118 * 58:.1f}%;height:55%;background:#9B6FA3"></span><span style="padding-left:4px">{v:.1f}%</span></div>'
                               for c, v in zip(cats, vals))
                out.append(f'<div style="{box}">{rows}</div>')
        elif tag == "graphicFrame" and shp.has_table:
            tbl = shp.table
            trs = ""
            for r in tbl.rows:
                tds = ""
                for c in r.cells:
                    tcpr = c._tc.find("a:tcPr", NS)
                    f = color_of(tcpr.find("a:solidFill", NS)) if tcpr is not None else None
                    tds += f'<td style="background:{f[0] if f else "transparent"};border:2px solid #fff;text-align:center;font:{11.5 * 96 / 72:.1f}px {FONT}">{html.escape(c.text)}</td>'
                trs += f'<tr style="height:{px(r.height):.1f}px">{tds}</tr>'
            out.append(f'<table style="{box};border-collapse:collapse;table-layout:fixed">{trs}</table>')
    num = f'<div style="position:absolute;right:58px;bottom:16px;font:12px {FONT};color:#bbb">QA {idx}</div>'
    return f'<div class="s" style="position:relative;width:1280px;height:720px;background:#fff;overflow:hidden">{"".join(out)}{num}</div>'


async def main(deck, outdir, only):
    prs = Presentation(deck)
    Path(outdir).mkdir(parents=True, exist_ok=True)
    pages = [(i, render_slide(prs, s, i)) for i, s in enumerate(prs.slides, 1) if not only or i in only]
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome")
        pg = await b.new_page(viewport={"width": 1280, "height": 720})
        for i, body in pages:
            await pg.set_content(f'<html><body style="margin:0">{body}</body></html>')
            await pg.wait_for_timeout(150)
            await pg.screenshot(path=f"{outdir}/qa-{i:02d}.png")
        await b.close()
    print("rendered", [i for i, _ in pages])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], [int(a) for a in sys.argv[3:]]))
