import base64
import io
import os
from pathlib import Path

import pytest
from pypdf import PdfReader

os.environ["MOCK_LLM"] = "true"
os.environ["TOKEN_SECRET"] = "x" * 40
os.environ["ROASTS_PER_DAY"] = "50"
os.environ.pop("DODO_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app import main, payments  # noqa: E402
from app.pdfgen import render_pdf  # noqa: E402
from app.llm import _mock  # noqa: E402
from app.redact import redact, restore  # noqa: E402

SAMPLE = Path("/home/claude/testdata/sample_resume.pdf").read_bytes()
client = TestClient(main.app)


def test_redaction_removes_contacts_but_keeps_content():
    text = ("Priya Sharma\npriya.sharma@example.com | +91 98765 43210 | linkedin.com/in/priya-demo\n"
            "B.Tech 2022 - 2026, CGPA 8.4, pincode 560035\nBuilt APIs serving 1200 users")
    safe, m = redact(text)
    for secret in ["Priya Sharma", "priya.sharma@example.com", "98765 43210", "linkedin.com/in/priya-demo"]:
        assert secret not in safe, secret
    for keep in ["2022 - 2026", "8.4", "560035", "1200 users"]:
        assert keep in safe, keep
    assert restore(safe, m) == text


def test_roast_flow_hides_contacts():
    r = client.post("/api/roast", files={"resume": ("cv.pdf", SAMPLE, "application/pdf")}, data={"tone": "spicy", "role": "SDE intern"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["roast"]["ats_score"] == 58  # sum of breakdown
    assert len(j["roast"]["roasts"]) >= 4 and j["unlock_token"] and len(j["ref"]) == 20
    assert "priya" not in r.text.lower()


def test_rejects_bad_inputs():
    assert client.post("/api/roast", files={"resume": ("a.txt", b"hello", "text/plain")}).status_code == 422  # too short
    assert client.post("/api/roast", files={"resume": ("a.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 400, "image/png")}).status_code == 415
    assert client.post("/api/roast", files={"resume": ("a.doc", b"\xd0\xcf\x11\xe0" + b"\x00" * 400, "application/msword")}).status_code == 415
    assert client.post("/api/roast", files={"resume": ("a.bin", bytes(range(256)) * 4, "application/octet-stream")}).status_code == 415
    assert client.post("/api/roast", data={"tone": "mild"}).status_code == 400
    assert client.post("/api/roast", files={"resume": ("a.pdf", SAMPLE, "application/pdf")}, data={"tone": "nuclear"}).status_code == 400


def test_unlock_free_mode_returns_one_page_pdf_with_contacts_restored():
    roast = client.post("/api/roast", files={"resume": ("cv.pdf", SAMPLE, "application/pdf")}).json()
    r = client.post("/api/unlock", json={"token": roast["unlock_token"]})
    assert r.status_code == 200, r.text
    pdf = base64.b64decode(r.json()["pdf_base64"])
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == 1
    text = reader.pages[0].extract_text()
    assert "priya.sharma@example.com" in text and "Priya Sharma" in text  # restored only in the user's own PDF


def test_tampered_token_rejected():
    assert client.post("/api/unlock", json={"token": "nope"}).status_code == 410


def test_paywall_checks_payment(monkeypatch):
    roast = client.post("/api/roast", files={"resume": ("cv.pdf", SAMPLE, "application/pdf")}).json()
    monkeypatch.setenv("DODO_API_KEY", "k")
    monkeypatch.setenv("DODO_PRODUCT_ID", "pdt_x")
    assert client.post("/api/unlock", json={"token": roast["unlock_token"]}).status_code == 402

    calls = {}

    async def fake_verify(pid, ref):
        calls["args"] = (pid, ref)
        if pid != "pay_good":
            raise payments.PaymentError("Payment isn't complete yet")

    monkeypatch.setattr(main, "verify_payment", fake_verify)
    assert client.post("/api/unlock", json={"token": roast["unlock_token"], "payment_id": "pay_bad"}).status_code == 402
    ok = client.post("/api/unlock", json={"token": roast["unlock_token"], "payment_id": "pay_good"})
    assert ok.status_code == 200 and calls["args"][1] == roast["ref"]


def test_verify_payment_rules(monkeypatch):
    import asyncio
    import httpx
    monkeypatch.setenv("DODO_API_KEY", "k")
    monkeypatch.setenv("DODO_PRODUCT_ID", "pdt_x")
    pay = {"status": "succeeded", "product_cart": [{"product_id": "pdt_x", "quantity": 1}], "metadata": {"ref": "abc"}}
    real = httpx.AsyncClient

    def run(payload, ref="abc"):
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
        monkeypatch.setattr(payments.httpx, "AsyncClient", lambda **kw: real(transport=transport, **kw))
        return asyncio.run(payments.verify_payment("pay_1", ref))

    run(pay)
    for bad, ref in [({**pay, "status": "processing"}, "abc"), ({**pay, "product_cart": [{"product_id": "pdt_other"}]}, "abc"), (pay, "zzz")]:
        with pytest.raises(payments.PaymentError):
            run(bad, ref)


def test_long_resume_still_one_page():
    r = _mock("rewrite")
    r["experience"] = r["experience"] * 4
    r["projects"] = r["projects"] * 4
    pdf, info = render_pdf(r)
    assert len(PdfReader(io.BytesIO(pdf)).pages) == 1
    assert info["font_size"] >= 10


def _sample_text():
    from app.extract import extract_text
    return extract_text(SAMPLE, "cv.pdf")


def _make_docx(text):
    from docx import Document
    d = Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO(); d.save(buf); return buf.getvalue()


def _make_odt(text):
    import zipfile
    from xml.sax.saxutils import escape
    body = "".join(f"<text:p>{escape(l)}</text:p>" for l in text.splitlines())
    xml = ('<?xml version="1.0"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
           'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:text>' + body +
           '</office:text></office:body></office:document-content>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text"); z.writestr("content.xml", xml)
    return buf.getvalue()


def _make_rtf(text):
    body = text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\par\n")
    return ("{\\rtf1\\ansi{\\fonttbl{\\f0 Calibri;}}\\f0 " + body + "}").encode("cp1252", "replace")


@pytest.mark.parametrize("kind", ["docx", "odt", "rtf", "txt", "md", "html", "utf16"])
def test_reads_many_file_types(kind):
    from app.extract import extract_text, clean
    text = _sample_text()
    data = {"docx": lambda: _make_docx(text), "odt": lambda: _make_odt(text), "rtf": lambda: _make_rtf(text),
            "txt": lambda: text.encode(), "md": lambda: ("# Resume\n" + text).encode(),
            "html": lambda: ("<html><body>" + "".join(f"<p>{l}</p>" for l in text.splitlines()) + "<script>x()</script></body></html>").encode(),
            "utf16": lambda: text.encode("utf-16")}[kind]()
    out = clean(extract_text(data, f"cv.{kind}"))
    assert "Priya Sharma" in out and "x()" not in out, out[:300]
    r = client.post("/api/roast", files={"resume": (f"cv.{kind}", data, "application/octet-stream")})
    assert r.status_code == 200, r.text
    assert "priya" not in r.text.lower()


def test_pasted_text_works_and_wins():
    r = client.post("/api/roast", data={"text": _sample_text(), "tone": "mild"})
    assert r.status_code == 200, r.text
    assert client.post("/api/roast", data={"text": "too short"}).status_code == 422


def test_unlock_returns_docx_too():
    from docx import Document
    roast = client.post("/api/roast", data={"text": _sample_text()}).json()
    j = client.post("/api/unlock", json={"token": roast["unlock_token"]}).json()
    d = Document(io.BytesIO(base64.b64decode(j["docx_base64"])))
    body = "\n".join(p.text for p in d.paragraphs)
    assert "Priya Sharma" in body and "EXPERIENCE" in body and "Built 6 REST APIs" in body
