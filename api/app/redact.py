"""Strip contact details before resume text is sent to the AI model.

Gemini's free tier must not receive personal information, so emails, phone numbers,
links and the name line are swapped for placeholders. The mapping travels (encrypted)
with the user and is put back only into their final PDF.
"""
from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin\.com|github\.com|gitlab\.com|behance\.net|leetcode\.com|kaggle\.com)/\S+", re.I)
PHONE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4,5}(?!\w)")
NAME_LINE = re.compile(r"^[A-Za-z][A-Za-z.'-]*(?:\s+[A-Za-z][A-Za-z.'-]*){0,4}$")
NON_NAME_WORDS = {"resume", "curriculum", "vitae", "cv", "profile", "summary", "education", "experience", "skills", "objective", "contact"}


def _digits(s: str) -> int:
    return sum(c.isdigit() for c in s)


def redact(text: str) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}
    counters: dict[str, int] = {}

    def sub(kind: str, value: str) -> str:
        for k, v in mapping.items():
            if v == value:
                return k
        counters[kind] = counters.get(kind, 0) + 1
        key = f"[{kind}{counters[kind] if counters[kind] > 1 else ''}]"
        mapping[key] = value
        return key

    text = EMAIL.sub(lambda m: sub("EMAIL", m.group(0)), text)
    text = URL.sub(lambda m: sub("LINK", m.group(0).rstrip(".,;)")), text)

    def phone(m: re.Match) -> str:
        v = m.group(0).strip()
        # 10-15 digits = phone; skips years like 2021-2025, CGPA, pincodes, etc.
        return sub("PHONE", v) if 10 <= _digits(v) <= 15 and not re.fullmatch(r"\d{4}\s*[-–]\s*\d{4}", v) else m.group(0)

    text = PHONE.sub(phone, text)

    # Name: usually the first non-empty line, 1-5 words, letters only.
    lines = text.splitlines()
    for i, line in enumerate(lines[:4]):
        s = line.strip()
        if not s:
            continue
        if NAME_LINE.match(s) and not (set(w.lower() for w in s.split()) & NON_NAME_WORDS):
            lines[i] = line.replace(s, sub("NAME", s))
        break
    return "\n".join(lines), mapping


def restore(value, mapping: dict[str, str]):
    """Put placeholders back, recursively, in strings/lists/dicts."""
    if isinstance(value, str):
        for k, v in mapping.items():
            value = value.replace(k, v)
        return value
    if isinstance(value, list):
        return [restore(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: restore(v, mapping) for k, v in value.items()}
    return value
