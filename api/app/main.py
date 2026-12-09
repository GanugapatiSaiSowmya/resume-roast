"""Resume Roast API.

Environment variables:
  GEMINI_API_KEY      Google AI Studio key (required unless MOCK_LLM=true)
  GEMINI_MODEL        default gemini-3.6-flash
  TOKEN_SECRET        32+ random characters (encrypts the unlock token)
  DODO_API_KEY        Dodo Payments live API key  } both set = paywall on
  DODO_PRODUCT_ID     the "Resume Rewrite" product } unset = rewrite is free
  ALLOWED_ORIGINS     your website origin, e.g. https://you.github.io
  ROASTS_PER_DAY      per-IP daily limit (default 8) protects your free AI quota
"""
from __future__ import annotations

import base64
import io
import os
import time
from collections import defaultdict

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pypdf import PdfReader

from . import llm, prompts
from .payments import PaymentError, paywall_enabled, verify_payment
from .pdfgen import render_pdf
from .redact import redact, restore
from .tokens import make_token, read_token, ref_for

MAX_PDF = 5 * 1024 * 1024
MAX_CHARS = 12000
ROASTS_PER_DAY = int(os.getenv("ROASTS_PER_DAY", "8"))
UNLOCKS_PER_DAY = int(os.getenv("UNLOCKS_PER_DAY", "10"))
ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]

app = FastAPI(title="Resume Roast API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"], allow_headers=["*"])

_usage: dict[tuple, int] = defaultdict(int)


def _limit(request: Request, kind: str, per_day: int) -> None:
    fwd = request.headers.get("x-forwarded-for")
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")
    if len(_usage) > 50_000:
        _usage.clear()
    key = (kind, time.strftime("%Y-%m-%d", time.gmtime()), ip)
    if _usage[key] >= per_day:
        raise HTTPException(429, "You've hit today's limit. Come back tomorrow!")
    _usage[key] += 1


def _extract_text(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception:
        raise HTTPException(415, "That doesn't look like a readable PDF.")
    if reader.is_encrypted:
        raise HTTPException(415, "This PDF is password-protected. Please upload an unlocked copy.")
    if len(reader.pages) > 4:
        raise HTTPException(413, "Please upload a resume of 4 pages or fewer.")
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if len(text) < 200:
        raise HTTPException(422, "We couldn't read text from this PDF (it may be a scanned image). Export your resume as a text PDF and try again.")
    return text[:MAX_CHARS]


@app.get("/health")
def health():
    return {"ok": True, "paywall": paywall_enabled()}


_last_selftest = 0.0


@app.get("/api/selftest")
async def selftest():
    """Check that each AI provider key works. Limited to once a minute so it can't burn quota."""
    global _last_selftest
    if time.time() - _last_selftest < 60:
        raise HTTPException(429, "Self-test runs at most once a minute.")
    _last_selftest = time.time()
    return await llm.selftest()


@app.post("/api/roast")
async def roast(request: Request,
                resume: UploadFile = File(...),
                tone: str = Form("medium"),
                role: str = Form("")):
    if tone not in prompts.TONES:
        raise HTTPException(400, "Spice level must be mild, medium or spicy.")
    role = role.strip()[:80]
    data = await resume.read(MAX_PDF + 1)
    if len(data) > MAX_PDF:
        raise HTTPException(413, "Please upload a PDF under 5 MB.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "Please upload your resume as a PDF.")
    _limit(request, "roast", ROASTS_PER_DAY)

    text = _extract_text(data)
    safe_text, pii = redact(text)
    system, user = prompts.roast_prompt(safe_text, tone, role)
    try:
        result = await llm.generate_json(system, user, prompts.ROAST_SCHEMA, "roast")
    except llm.LLMError as e:
        if str(e) == "busy":
            raise HTTPException(503, "So many roasts right now that the oven is full. Try again in a minute!")
        raise HTTPException(502, "The roaster had a hiccup. Please try again.")

    # Never show contact details in the public roast (it gets shared as an image).
    result = restore(result, {k: "[hidden]" for k in pii})
    b = result.get("score_breakdown", {})
    result["ats_score"] = max(0, min(100, sum(int(b.get(k, 0)) for k in ("formatting", "impact", "keywords", "clarity")) or int(result.get("ats_score", 0))))

    token = make_token({"t": safe_text, "p": pii, "r": role})
    return {"roast": result, "tone": tone, "unlock_token": token, "ref": ref_for(token), "paywall": paywall_enabled()}


class UnlockIn(BaseModel):
    token: str = Field(..., max_length=60000)
    payment_id: str = Field("", max_length=64)


@app.post("/api/unlock")
async def unlock(request: Request, body: UnlockIn):
    _limit(request, "unlock", UNLOCKS_PER_DAY)
    try:
        saved = read_token(body.token)
    except ValueError as e:
        raise HTTPException(410, str(e))
    if paywall_enabled():
        if not body.payment_id:
            raise HTTPException(402, "Payment required.")
        try:
            await verify_payment(body.payment_id, ref_for(body.token))
        except PaymentError as e:
            raise HTTPException(402, str(e))

    system, user = prompts.rewrite_prompt(saved["t"], saved.get("r", ""))
    try:
        resume = await llm.generate_json(system, user, prompts.REWRITE_SCHEMA, "rewrite")
    except llm.LLMError:
        raise HTTPException(502, "The rewrite failed. Please try again (your payment is safe).")
    resume = restore(resume, saved.get("p", {}))
    pdf, info = render_pdf(resume)
    return {"resume": resume, "pdf_base64": base64.b64encode(pdf).decode(), "pdf_info": info}
