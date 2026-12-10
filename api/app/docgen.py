"""Editable Word (.docx) version of the rewritten resume: single column, real text, ATS-friendly.
Opens in Word, Google Docs, LibreOffice and Pages."""
from __future__ import annotations

import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

DARK = RGBColor(0x1F, 0x29, 0x37)
GREY = RGBColor(0x4B, 0x55, 0x63)


def _txt(s) -> str:
    return str(s or "").strip()


def render_docx(r: dict) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Mm(16))
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.1
    doc.core_properties.title = f"{_txt(r.get('name')) or 'Resume'} - Resume"
    doc.core_properties.author = _txt(r.get("name"))

    def para(text="", bold=False, size=None, color=None, center=False, italic=False, space_after=0):
        p = doc.add_paragraph()
        if text:
            run = p.add_run(text)
            run.bold, run.italic = bold, italic
            if size:
                run.font.size = Pt(size)
            if color:
                run.font.color.rgb = color
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(space_after)
        return p

    def heading(title):
        p = para(title.upper(), bold=True, size=12, color=DARK)
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        # thin rule under the heading (paragraph bottom border)
        pbdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "1F2937")):
            bottom.set(qn(k), v)
        pbdr.append(bottom)
        p._p.get_or_add_pPr().append(pbdr)

    def item(left, right="", extra=""):
        p = para()
        p.add_run(left).bold = True
        if extra:
            run = p.add_run(f" ({extra})")
            run.italic = True
        if right:
            run = p.add_run(f"  |  {right}")
            run.font.color.rgb = GREY
        p.paragraph_format.space_before = Pt(3)

    def bullets(items):
        for b in items or []:
            if _txt(b):
                p = doc.add_paragraph(_txt(b), style="List Bullet")
                p.paragraph_format.space_after = Pt(0)

    para(_txt(r.get("name")) or "Your Name", bold=True, size=20, center=True)
    if r.get("headline"):
        para(_txt(r["headline"]), color=GREY, center=True)
    contact = [_txt(c) for c in r.get("contact", []) if _txt(c)]
    if contact:
        para("  •  ".join(contact), size=10, color=GREY, center=True)

    if r.get("summary"):
        heading("Summary")
        para(_txt(r["summary"]))
    if r.get("education"):
        heading("Education")
        for ed in r["education"]:
            item(f"{_txt(ed.get('degree'))}, {_txt(ed.get('institution'))}", _txt(ed.get("dates")))
            if ed.get("details"):
                para(_txt(ed["details"]))
    if r.get("experience"):
        heading("Experience")
        for x in r["experience"]:
            head = f"{_txt(x.get('title'))} — {_txt(x.get('org'))}" + (f", {_txt(x['location'])}" if x.get("location") else "")
            item(head, _txt(x.get("dates")))
            bullets(x.get("bullets"))
    if r.get("projects"):
        heading("Projects")
        for pr in r["projects"]:
            item(_txt(pr.get("name")), _txt(pr.get("dates")), _txt(pr.get("tech")))
            bullets(pr.get("bullets"))
    if r.get("skills"):
        heading("Skills")
        for s in r["skills"]:
            p = para()
            p.add_run(f"{_txt(s.get('category'))}: ").bold = True
            p.add_run(_txt(s.get("items")))
    if r.get("achievements"):
        heading("Achievements")
        bullets(r["achievements"])

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
