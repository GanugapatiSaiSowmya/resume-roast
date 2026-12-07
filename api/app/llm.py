"""Gemini client (REST, structured JSON output) with a mock mode for tests."""
from __future__ import annotations

import json
import os

import httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(Exception):
    pass


async def generate_json(system: str, user: str, schema: dict, kind: str) -> dict:
    if os.getenv("MOCK_LLM", "false").lower() == "true":
        return _mock(kind)
    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        raise LLMError("GEMINI_API_KEY is not set on the server")
    primary = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
    # Free-tier Gemini sometimes hangs or returns 503 when busy. If the main model
    # doesn't answer in time, retry once on a lighter model instead of failing.
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite").strip()
    timeout = float(os.getenv("GEMINI_TIMEOUT", "45"))
    models = [primary] + ([fallback] if fallback and fallback != primary else [])
    last: LLMError | None = None
    for model in models:
        try:
            return await _call(model, key, system, user, schema, kind, timeout)
        except LLMError as e:
            last = e
            if str(e) != "busy":
                raise
    raise last or LLMError("busy")


async def _call(model: str, key: str, system: str, user: str, schema: dict, kind: str, timeout: float) -> dict:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "temperature": 0.9 if kind == "roast" else 0.3,
        },
    }
    # Gemini 3.x "thinks" before answering (default: medium). Low is plenty for
    # short feedback and cuts the wait a lot. Set GEMINI_THINKING="" to disable.
    thinking = os.getenv("GEMINI_THINKING", "low").strip()
    if thinking:
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": thinking}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as client:
            r = await client.post(GEMINI_URL.format(model=model), json=body, headers={"x-goog-api-key": key})
    except httpx.HTTPError as e:
        # Timeouts / dropped connections: Gemini is overloaded.
        print(f"[gemini] {model}: {type(e).__name__} after {timeout:.0f}s", flush=True)
        raise LLMError("busy")
    if r.status_code in (429, 500, 503, 504):
        print(f"[gemini] {model}: HTTP {r.status_code} {r.text[:300]}", flush=True)
        raise LLMError("busy")
    if r.status_code >= 400:
        raise LLMError(f"Gemini error {r.status_code}: {r.text[:300]}")
    data = r.json()
    try:
        cand = data["candidates"][0]
        text = "".join(p.get("text", "") for p in cand["content"]["parts"])
        return json.loads(text)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        reason = (data.get("promptFeedback") or {}).get("blockReason") or (data.get("candidates") or [{}])[0].get("finishReason")
        raise LLMError(f"Unreadable model response ({reason or e})")


def _mock(kind: str) -> dict:
    if kind == "roast":
        return {
            "headline": "This resume has more buzzwords than a startup pitch deck, and fewer numbers than a blank calculator.",
            "ats_score": 58,
            "score_breakdown": {"formatting": 17, "impact": 11, "keywords": 15, "clarity": 15},
            "roasts": [
                {"roast": "'Worked on various projects' - various is doing a LOT of heavy lifting here.", "fix": "Name the project and what you built: 'Built a FastAPI service that…'."},
                {"roast": "Your bullets describe duties like a job ad, not wins like a highlight reel.", "fix": "Start each bullet with an action verb and end with a result or metric."},
                {"roast": "'Team player, hard worker, quick learner' - the holy trinity of every resume ever.", "fix": "Cut soft-skill lists; prove them inside project bullets instead."},
                {"roast": "The skills section lists 23 technologies. Even the recruiter's laptop is tired.", "fix": "Keep 8-12 skills you can defend in an interview, grouped by category."},
            ],
            "strengths": ["Relevant internship experience", "Clear education section"],
            "sample_rewrite": {"before": "Worked on backend APIs.", "after": "Built 6 REST APIs in FastAPI serving [N] daily users, cutting response time by [X]%."},
            "verdict": "Solid foundation. Add numbers to every bullet and this goes from 'maybe' to 'shortlist'.",
        }
    return {
        "name": "[NAME]",
        "headline": "B.Tech Computer Science | Backend & ML",
        "contact": ["[EMAIL]", "[PHONE]", "[LINK]"],
        "summary": "Computer science student building production-style backend services and ML prototypes; seeking SDE internships.",
        "experience": [
            {"title": "Software Engineering Intern", "org": "Example Labs", "location": "Bengaluru", "dates": "May 2025 - Jul 2025",
             "bullets": ["Built 6 REST APIs in FastAPI serving [N] daily users, cutting response time by [X]%.",
                         "Containerised services with Docker and set up CI, reducing deploy time from [X] to [Y] minutes.",
                         "Wrote unit tests raising coverage to [X]% across the payments module."]},
        ],
        "projects": [
            {"name": "Image Authenticity Checker", "tech": "Python, ONNX, JavaScript", "dates": "2026",
             "bullets": ["Shipped an in-browser ViT detector that flags AI-generated images with on-device inference.",
                         "Deployed a FastAPI inference API on Render with SSRF-safe URL fetching and rate limits."]},
            {"name": "Campus Event Planner", "tech": "React, Node.js, MongoDB", "dates": "2025",
             "bullets": ["Built a full-stack event app used by [N] students across [N] clubs.",
                         "Designed MongoDB schemas and REST endpoints for RSVPs and reminders."]},
        ],
        "education": [{"degree": "B.Tech, Computer Science and Engineering", "institution": "Example University", "dates": "2023 - 2027", "details": "CGPA: 8.5/10"}],
        "skills": [{"category": "Languages", "items": "Python, JavaScript, SQL, C++"},
                   {"category": "Frameworks", "items": "FastAPI, React, Node.js, PyTorch"},
                   {"category": "Tools", "items": "Git, Docker, Linux, MongoDB"}],
        "achievements": ["Finalist, [Hackathon name] 2025"],
        "notes": ["Fill in the [N] and [X] placeholders with real numbers before sending."],
    }
