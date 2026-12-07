"""AI client: Gemini first, then free open-source models on Groq as backups.

Order (each step only runs if the one before is busy, out of quota or broken):
  1. Gemini (GEMINI_MODEL, default gemini-3.6-flash)       - structured JSON output
  2. Groq   (GROQ_MODELS, default openai/gpt-oss-120b,       - OpenAI-compatible API,
             then llama-3.3-70b-versatile)                     JSON mode + schema in prompt
A mock mode (MOCK_LLM=true) is used by the tests.
"""
from __future__ import annotations

import json
import os
import time

import httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# When a provider says its quota is used up (HTTP 429), skip it for a while instead of
# making every visitor wait for the same refusal.
_cooldown_until: dict[str, float] = {}
QUOTA_COOLDOWN_S = int(os.getenv("QUOTA_COOLDOWN_S", "900"))


class LLMError(Exception):
    pass


def _log(msg: str) -> None:
    print(f"[llm] {msg}", flush=True)


async def generate_json(system: str, user: str, schema: dict, kind: str) -> dict:
    if os.getenv("MOCK_LLM", "false").lower() == "true":
        return _mock(kind)

    steps = []
    gkey = os.getenv("GEMINI_API_KEY", "")
    if gkey:
        steps.append(("gemini", os.getenv("GEMINI_MODEL", "gemini-3.6-flash"), gkey))
    qkey = os.getenv("GROQ_API_KEY", "")
    if qkey:
        for m in os.getenv("GROQ_MODELS", "openai/gpt-oss-120b,llama-3.3-70b-versatile").split(","):
            if m.strip():
                steps.append(("groq", m.strip(), qkey))
    if not steps:
        raise LLMError("No AI key is set on the server (GEMINI_API_KEY or GROQ_API_KEY)")

    timeout = float(os.getenv("LLM_TIMEOUT", "45"))
    last: LLMError | None = None
    for provider, model, key in steps:
        name = f"{provider}:{model}"
        if _cooldown_until.get(name, 0) > time.time():
            continue
        try:
            if provider == "gemini":
                out = await _gemini(model, key, system, user, schema, kind, timeout)
            else:
                out = await _groq(model, key, system, user, schema, kind, timeout)
            _check(out, schema)
            return out
        except LLMError as e:
            _log(f"{name} failed: {e}")
            last = e
    # Everything failed. "busy" gets the friendly try-again message.
    raise LLMError("busy") if last is None or str(last) in ("busy", "quota") or "Unreadable" in str(last) else last


def _fail_status(name: str, r: httpx.Response) -> None:
    if r.status_code == 429:
        _log(f"{name}: HTTP 429 (quota/rate limit) {r.text[:200]!r}")
        _cooldown_until[name] = time.time() + QUOTA_COOLDOWN_S
        raise LLMError("quota")
    if r.status_code in (500, 502, 503, 504):
        _log(f"{name}: HTTP {r.status_code} {r.text[:200]!r}")
        raise LLMError("busy")
    if r.status_code >= 400:
        raise LLMError(f"{name} error {r.status_code}: {r.text[:300]}")


async def _post(name: str, url: str, body: dict, headers: dict, timeout: float) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as client:
            return await client.post(url, json=body, headers=headers)
    except httpx.HTTPError as e:
        _log(f"{name}: {type(e).__name__} after {timeout:.0f}s")
        raise LLMError("busy")


async def _gemini(model: str, key: str, system: str, user: str, schema: dict, kind: str, timeout: float) -> dict:
    name = f"gemini:{model}"
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "temperature": 0.9 if kind == "roast" else 0.3,
        },
    }
    # Gemini 3.x "thinks" before answering (default: medium); low is plenty here.
    thinking = os.getenv("GEMINI_THINKING", "low").strip()
    if thinking:
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": thinking}
    r = await _post(name, GEMINI_URL.format(model=model), body, {"x-goog-api-key": key}, timeout)
    _fail_status(name, r)
    data = r.json()
    try:
        cand = data["candidates"][0]
        text = "".join(p.get("text", "") for p in cand["content"]["parts"])
        return json.loads(text)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        reason = (data.get("promptFeedback") or {}).get("blockReason") or (data.get("candidates") or [{}])[0].get("finishReason")
        raise LLMError(f"Unreadable model response ({reason or e})")


async def _groq(model: str, key: str, system: str, user: str, schema: dict, kind: str, timeout: float) -> dict:
    name = f"groq:{model}"
    # JSON mode only guarantees valid JSON, so spell out the exact shape in the prompt.
    sys_prompt = (system + "\n\nReply with ONE JSON object only, no other text. It must match this JSON Schema "
                  "exactly (all required keys, same key names, respect min/max items and number ranges):\n"
                  + json.dumps(schema, ensure_ascii=False))
    body = {
        "model": model,
        "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "temperature": 0.9 if kind == "roast" else 0.3,
        "max_completion_tokens": 4096,
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    r = await _post(name, GROQ_URL, body, {"Authorization": f"Bearer {key}"}, timeout)
    _fail_status(name, r)
    try:
        return json.loads(r.json()["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as e:
        raise LLMError(f"Unreadable model response ({e})")


def _check(out: dict, schema: dict) -> None:
    """Light check that a backup model followed the schema; otherwise try the next one."""
    if not isinstance(out, dict):
        raise LLMError("Unreadable model response (not an object)")
    missing = [k for k in schema.get("required", []) if k not in out]
    if missing:
        raise LLMError(f"Unreadable model response (missing {missing})")
    for k, sub in (schema.get("properties") or {}).items():
        if k in out and sub.get("type") == "array" and not isinstance(out[k], list):
            raise LLMError(f"Unreadable model response ({k} is not a list)")
        if k in out and sub.get("type") == "array" and sub.get("minItems") and len(out[k]) < sub["minItems"]:
            raise LLMError(f"Unreadable model response ({k} too short)")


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
