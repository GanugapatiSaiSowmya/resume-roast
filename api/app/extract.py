"""Get plain text out of whatever resume file people upload.

Reads: PDF, Word (.docx), OpenDocument (.odt), RTF, HTML, and any plain-text file
(.txt, .md, .tex, .csv, ...). Old binary .doc, Apple Pages and images can't be read
reliably on a free server, so those get a friendly "save as PDF/Word or paste it" message.
"""
from __future__ import annotations

import io
import re
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

from pypdf import PdfReader


class ExtractError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


SAVE_AS = "Save it as PDF or Word (.docx), or just paste the text instead."
MAX_XML = 20 * 1024 * 1024  # guard against zip bombs


def extract_text(data: bytes, filename: str = "") -> str:
    name = (filename or "").lower()
    if data.startswith(b"%PDF") or name.endswith(".pdf"):
        return _pdf(data)
    if data.startswith(b"PK\x03\x04"):
        return _zip_doc(data, name)
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise ExtractError(415, f"Old .doc files can't be read here. {SAVE_AS}")
    if data.lstrip()[:5] == b"{\\rtf":
        return _rtf(_decode(data))
    if _is_image(data):
        raise ExtractError(415, f"That's an image, and we need the text of your resume. {SAVE_AS}")
    text = _decode(data)
    if text is None:
        raise ExtractError(415, f"We couldn't read that file type. {SAVE_AS}")
    if name.endswith((".html", ".htm")) or re.match(r"\s*(<!doctype html|<html)", text, re.I):
        return _html(text)
    return text


def clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ---------- formats ----------

def _pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception:
        raise ExtractError(415, f"That doesn't look like a readable PDF. {SAVE_AS}")
    if reader.is_encrypted:
        raise ExtractError(415, "This PDF is password-protected. Please upload an unlocked copy, or paste the text.")
    if len(reader.pages) > 4:
        raise ExtractError(413, "Please upload a resume of 4 pages or fewer.")
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    if len(clean(text)) < 200:
        raise ExtractError(422, "We couldn't read text from this PDF (it may be a scanned image). Paste the text instead, or upload a Word file.")
    return text


def _zip_doc(data: bytes, name: str) -> str:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = set(z.namelist())
    except zipfile.BadZipFile:
        raise ExtractError(415, f"That file looks damaged. {SAVE_AS}")
    if "word/document.xml" in names:
        return _docx(_read_member(z, "word/document.xml"))
    if "content.xml" in names:
        return _odt(_read_member(z, "content.xml"))
    if any(n.startswith("Index/") for n in names) or name.endswith(".pages"):
        raise ExtractError(415, f"Apple Pages files can't be read here. {SAVE_AS}")
    raise ExtractError(415, f"We couldn't find a resume inside that file. {SAVE_AS}")


def _read_member(z: zipfile.ZipFile, member: str) -> bytes:
    info = z.getinfo(member)
    if info.file_size > MAX_XML:
        raise ExtractError(413, "That document is too large.")
    return z.read(member)


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx(xml: bytes) -> str:
    root = ET.fromstring(xml)
    lines = []
    for p in root.iter(f"{W}p"):
        parts = []
        for el in p.iter():
            if el.tag == f"{W}t" and el.text:
                parts.append(el.text)
            elif el.tag == f"{W}tab":
                parts.append("\t")
            elif el.tag in (f"{W}br", f"{W}cr"):
                parts.append("\n")
        bullet = "• " if p.find(f"{W}pPr/{W}numPr") is not None else ""
        lines.append(bullet + "".join(parts))
    return "\n".join(lines)


T = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def _odt(xml: bytes) -> str:
    root = ET.fromstring(xml)
    lines = []
    for el in root.iter():
        if el.tag in (f"{T}p", f"{T}h"):
            lines.append("".join(_odt_text(el)))
    return "\n".join(lines)


def _odt_text(el):
    if el.text:
        yield el.text
    for child in el:
        if child.tag == f"{T}tab":
            yield "\t"
        elif child.tag == f"{T}line-break":
            yield "\n"
        elif child.tag == f"{T}s":
            yield " " * int(child.get(f"{T}c", "1"))
        elif child.tag not in (f"{T}p", f"{T}h"):  # nested paragraphs are visited by the outer loop
            yield from _odt_text(child)
        if child.tail:
            yield child.tail


_RTF_SKIP = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer",
             "headerl", "headerr", "footerl", "footerr", "listtable", "listoverridetable", "themedata",
             "colorschememapping", "datastore", "latentstyles", "rsidtbl", "generator", "xmlnstbl", "mmathPr"}
_RTF_TOKEN = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|[\r\n]+|([^\\{}\r\n]+)")


def _rtf(text: str | None) -> str:
    if not text:
        raise ExtractError(415, f"We couldn't read that RTF file. {SAVE_AS}")
    out, stack, skip, uc_skip = [], [], False, 0
    for m in _RTF_TOKEN.finditer(text):
        word, arg, hexa, sym, brace, plain = m.groups()
        if brace == "{":
            stack.append(skip)
        elif brace == "}":
            skip = stack.pop() if stack else False
        elif sym == "*":
            skip = True
        elif skip:
            continue
        elif word:
            if word in _RTF_SKIP:
                skip = True
            elif word in ("par", "line", "row", "sect", "page"):
                out.append("\n")
            elif word in ("tab", "cell"):
                out.append("\t")
            elif word == "u" and arg:
                n = int(arg)
                out.append(chr(n + 65536 if n < 0 else n))
                uc_skip = 1
            elif word == "bullet":
                out.append("•")
            elif word in ("emdash", "endash"):
                out.append("—" if word == "emdash" else "–")
        elif hexa:
            if uc_skip:
                uc_skip -= 1
            else:
                out.append(bytes([int(hexa, 16)]).decode("cp1252", errors="replace"))
        elif sym:
            out.append({"~": " ", "-": "", "_": "-"}.get(sym, sym))
        elif plain:
            if uc_skip:
                plain, uc_skip = plain[1:], 0
            out.append(plain)
    return "".join(out)


class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "header", "footer", "ul", "ol"}

    def __init__(self):
        super().__init__()
        self.out, self.hide = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.hide += 1
        elif tag in self.BLOCK:
            self.out.append("\n" + ("• " if tag == "li" else ""))

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.hide = max(0, self.hide - 1)
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.hide:
            self.out.append(data)


def _html(text: str) -> str:
    p = _HTMLText()
    p.feed(text)
    return "".join(p.out)


# ---------- helpers ----------

def _is_image(b: bytes) -> bool:
    return (b.startswith((b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"BM", b"II*\x00", b"MM\x00*"))
            or (b[:4] == b"RIFF" and b[8:12] == b"WEBP") or b[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1"))


def _decode(data: bytes) -> str | None:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(enc)
        except UnicodeDecodeError:
            continue
        sample = text[:5000]
        if not sample:
            return text
        printable = sum(ch.isprintable() or ch in "\n\r\t" for ch in sample) / len(sample)
        if printable > 0.95:
            return text
    return None
