"""把 slides_demo.html 的 8 页渲染图打包成 16:9 PPTX（供导入飞书幻灯片）。"""
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

FOLDER = Path(__file__).resolve().parent  # 本脚本所在的 feishu_export/，从哪个目录运行都行
IMAGES = sorted(FOLDER.glob("slide_*.png"))
assert len(IMAGES) == 8, f"应有 8 张页面图，实际 {len(IMAGES)}"

prs = Presentation()
# 13.333 x 7.5 英寸 = 16:9，与飞书幻灯片一致
prs.slide_width = Emu(int(13.333 * 914400))
prs.slide_height = Emu(int(7.5 * 914400))
blank = prs.slide_layouts[6]

for img in IMAGES:
    slide = prs.slides.add_slide(blank)
    # 铺满整页，保持 16:9，无留白
    slide.shapes.add_picture(str(img), 0, 0, width=prs.slide_width, height=prs.slide_height)

out = FOLDER / "slides_8p.pptx"
prs.save(out)
print(f"已生成 {out}：{len(prs.slides)} 页，"
      f"{prs.slide_width / 914400:.3f} x {prs.slide_height / 914400:.3f} 英寸")
