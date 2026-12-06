"""把去重后的原图导出为 PDF（默认）与 PPTX（图片版）。阻塞函数，由服务端放入线程池调用。"""
import io
import re

from PIL import Image
from fpdf import FPDF
from pptx import Presentation
from pptx.util import Emu

DPI = 96.0
PX_TO_MM = 25.4 / DPI
PX_TO_EMU = 914400.0 / DPI


def safe_filename(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", (name or "").strip())
    return name[:80] or "lesson"


def _size(content: bytes):
    with Image.open(io.BytesIO(content)) as im:
        return im.size  # (w, h) px


def make_pdf(images, out_path: str):
    pdf = FPDF(unit="mm")
    pdf.set_auto_page_break(False)
    for content in images:
        w, h = _size(content)
        wmm, hmm = w * PX_TO_MM, h * PX_TO_MM
        pdf.add_page(format=(wmm, hmm))
        try:
            pdf.image(io.BytesIO(content), x=0, y=0, w=wmm, h=hmm)
        except Exception:
            with Image.open(io.BytesIO(content)) as im:
                rgb = im.convert("RGB")
                buf = io.BytesIO()
                rgb.save(buf, format="PNG")
            pdf.image(io.BytesIO(buf.getvalue()), x=0, y=0, w=wmm, h=hmm)
    pdf.output(out_path)
    return out_path


def make_pptx(images, out_path: str):
    prs = Presentation()
    if images:
        w, h = _size(images[0])
        prs.slide_width = Emu(int(w * PX_TO_EMU))
        prs.slide_height = Emu(int(h * PX_TO_EMU))
    sw, sh = prs.slide_width, prs.slide_height
    blank = prs.slide_layouts[6]
    for content in images:
        slide = prs.slides.add_slide(blank)
        w, h = _size(content)
        iw, ih = int(w * PX_TO_EMU), int(h * PX_TO_EMU)
        scale = min(sw / iw, sh / ih)
        nw, nh = int(iw * scale), int(ih * scale)
        left, top = int((sw - nw) / 2), int((sh - nh) / 2)
        slide.shapes.add_picture(io.BytesIO(content), left, top, width=nw, height=nh)
    prs.save(out_path)
    return out_path
