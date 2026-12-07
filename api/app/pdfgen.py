"""One-page, single-column, ATS-friendly resume PDF (standard fonts, real text, no tables)."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Frame, HRFlowable, KeepTogether, Paragraph, Spacer

ACCENT = HexColor("#1f2937")
PAGE_W, PAGE_H = A4


def _e(s) -> str:
    return escape(str(s or "")).strip()


def _styles(size: float):
    lead = size * 1.25
    return {
        "name": ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=size + 9, leading=size + 12, alignment=TA_CENTER),
        "headline": ParagraphStyle("hl", fontName="Helvetica", fontSize=size, leading=lead, alignment=TA_CENTER, textColor=HexColor("#374151")),
        "contact": ParagraphStyle("ct", fontName="Helvetica", fontSize=size - 0.5, leading=lead, alignment=TA_CENTER, textColor=HexColor("#374151")),
        "section": ParagraphStyle("sec", fontName="Helvetica-Bold", fontSize=size + 1, leading=size + 3, textColor=ACCENT, spaceBefore=size * 0.55),
        "item": ParagraphStyle("item", fontName="Helvetica-Bold", fontSize=size, leading=lead),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=size, leading=lead),
        "bullet": ParagraphStyle("bul", fontName="Helvetica", fontSize=size, leading=lead, leftIndent=10, bulletIndent=2),
    }


def _row(left: str, right: str, st) -> Paragraph:
    # Right-aligned dates on the same line, done with a single paragraph (ATS-safe, no tables).
    r = f'<font name="Helvetica" color="#4b5563">{_e(right)}</font>' if right else ""
    return Paragraph(f"{left}{'&nbsp;&nbsp;|&nbsp;&nbsp;' + r if r else ''}", st["item"])


def _story(r: dict, size: float):
    st = _styles(size)
    out = [Paragraph(_e(r.get("name")) or "Your Name", st["name"])]
    if r.get("headline"):
        out.append(Paragraph(_e(r["headline"]), st["headline"]))
    contact = [c for c in r.get("contact", []) if c]
    if contact:
        out.append(Paragraph("&nbsp;&nbsp;•&nbsp;&nbsp;".join(_e(c) for c in contact), st["contact"]))

    def section(title):
        out.append(Paragraph(title.upper(), st["section"]))
        out.append(HRFlowable(width="100%", thickness=0.6, color=ACCENT, spaceBefore=1, spaceAfter=size * 0.3))

    def bullets(items):
        return [Paragraph(_e(b), st["bullet"], bulletText="•") for b in items if b]

    if r.get("summary"):
        section("Summary")
        out.append(Paragraph(_e(r["summary"]), st["body"]))
    if r.get("education"):
        section("Education")
        for ed in r["education"]:
            block = [_row(f"{_e(ed.get('degree'))}, {_e(ed.get('institution'))}", ed.get("dates", ""), st)]
            if ed.get("details"):
                block.append(Paragraph(_e(ed["details"]), st["body"]))
            out.append(KeepTogether(block))
    if r.get("experience"):
        section("Experience")
        for x in r["experience"]:
            head = f"{_e(x.get('title'))} — {_e(x.get('org'))}" + (f", {_e(x['location'])}" if x.get("location") else "")
            out.append(KeepTogether([_row(head, x.get("dates", ""), st), *bullets(x.get("bullets", []))]))
    if r.get("projects"):
        section("Projects")
        for p in r["projects"]:
            head = _e(p.get("name")) + (f' <font name="Helvetica-Oblique">({_e(p["tech"])})</font>' if p.get("tech") else "")
            out.append(KeepTogether([_row(head, p.get("dates", ""), st), *bullets(p.get("bullets", []))]))
    if r.get("skills"):
        section("Skills")
        for s in r["skills"]:
            out.append(Paragraph(f"<b>{_e(s.get('category'))}:</b> {_e(s.get('items'))}", st["body"]))
    if r.get("achievements"):
        section("Achievements")
        out.extend(bullets(r["achievements"]))
    return out


def _build(r: dict, size: float, margin: float) -> tuple[bytes, int]:
    from reportlab.platypus import SimpleDocTemplate
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin,
                            title=f"{r.get('name', 'Resume')} - Resume", author=str(r.get("name", "")))
    doc.build(_story(r, size))
    return buf.getvalue(), doc.page


def render_pdf(resume: dict) -> tuple[bytes, dict]:
    """Returns (pdf_bytes, info). Body text stays >= 10pt; trims trailing bullets only as a last resort."""
    import copy
    r = copy.deepcopy(resume)
    trimmed = 0
    for size, margin in [(11, 16 * mm), (10.5, 14 * mm), (10, 12 * mm)]:
        pdf, pages = _build(r, size, margin)
        if pages == 1:
            return pdf, {"font_size": size, "trimmed_bullets": 0}
    # Last resort at 10pt: drop the last bullet of the longest entries until it fits.
    for _ in range(60):
        entries = [e for key in ("projects", "experience") for e in r.get(key, []) if len(e.get("bullets", [])) > 1]
        if not entries:
            break
        max(entries, key=lambda e: len(e["bullets"]))["bullets"].pop()
        trimmed += 1
        pdf, pages = _build(r, size, margin)
        if pages == 1:
            break
    return pdf, {"font_size": size, "trimmed_bullets": trimmed, "pages": pages}
