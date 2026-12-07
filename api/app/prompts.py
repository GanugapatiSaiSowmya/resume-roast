"""Prompts and JSON schemas for the roast and the paid rewrite."""
from datetime import datetime, timezone


def _today_note() -> str:
    # The model doesn't know today's date and assumes it's still its training year,
    # so it wrongly calls recent dates "in the future". Tell it the real date.
    today = datetime.now(timezone.utc).strftime("%d %B %Y")
    return (f"\nTODAY'S DATE: {today}. Judge every date on the resume against this date. "
            "Any date on or before today is in the past; never call it a future date or an error. "
            "Dates after today are normal for expected graduation, upcoming internships or offers; "
            "only mention a date if it is genuinely inconsistent (e.g. an end date before its start date).")

TONES = {
    "mild": "Gentle and encouraging, like a friendly senior giving feedback over chai. Light, warm humour.",
    "medium": "Witty and playful, like a stand-up comic who genuinely wants you to get hired. Clear punchlines.",
    "spicy": "Bold comedy-roast energy with sharp, exaggerated punchlines about the RESUME, still kind at heart and never cruel.",
}

ROAST_RULES = """You roast resumes for fun and to help people improve them.

HARD RULES (never break, at any spice level):
- Roast ONLY the document: wording, formatting choices, vague bullets, buzzwords, missing metrics, length, structure, ATS problems.
- NEVER comment on the person's looks, photo, name, gender, age, religion, caste, ethnicity, nationality, accent, disability, health, family, relationship status, or finances.
- NEVER mock the college/school/company's prestige, the person's grades, gaps in employment, or their background. Treat these neutrally.
- No profanity, slurs, sexual content or body jokes. Nothing a reasonable person would find hurtful or humiliating.
- Every joke must point at something fixable, and every roast item must come with a concrete, actionable fix.
- Never invent numbers or facts in fixes or rewrites. Where a metric would help, use a placeholder such as [X]%, [N] users or [N] images.
- Do not joke about or flag dates ("future dates", "time travel", "before you graduate"). Internships during a degree and expected graduation years are normal. Only mention a date if an end date is before its start date.
- Placeholders like [NAME], [EMAIL], [PHONE], [LINK] stand for removed contact details. Do not mention or joke about them, and never guess the real values.
- If the text does not look like a resume, say so kindly in the headline and give a score of 0.
- Write in clear, simple English. Indian context is fine (placements, internships, CGPA) without stereotypes.
"""

ROAST_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "One-line funny summary roast of the resume (max 25 words)."},
        "ats_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "score_breakdown": {
            "type": "object",
            "properties": {
                "formatting": {"type": "integer", "minimum": 0, "maximum": 25},
                "impact": {"type": "integer", "minimum": 0, "maximum": 25},
                "keywords": {"type": "integer", "minimum": 0, "maximum": 25},
                "clarity": {"type": "integer", "minimum": 0, "maximum": 25},
            },
            "required": ["formatting", "impact", "keywords", "clarity"],
        },
        "roasts": {
            "type": "array",
            "minItems": 4,
            "maxItems": 6,
            "items": {
                "type": "object",
                "properties": {
                    "roast": {"type": "string", "description": "The joke about one specific issue (max 35 words)."},
                    "fix": {"type": "string", "description": "Concrete fix for that issue (max 35 words)."},
                },
                "required": ["roast", "fix"],
            },
        },
        "strengths": {"type": "array", "maxItems": 3, "items": {"type": "string"}, "description": "Genuine compliments."},
        "sample_rewrite": {
            "type": "object",
            "properties": {
                "before": {"type": "string", "description": "One weak bullet copied from the resume."},
                "after": {"type": "string", "description": "A stronger ATS-friendly rewrite with an action verb and a metric placeholder if needed."},
            },
            "required": ["before", "after"],
        },
        "verdict": {"type": "string", "description": "Short, kind closing line with the single most important next step."},
    },
    "required": ["headline", "ats_score", "score_breakdown", "roasts", "strengths", "sample_rewrite", "verdict"],
}

REWRITE_RULES = """You are an expert resume writer for students and early-career professionals.
Rewrite the resume to be ATS-optimised and fit on ONE page (about 380-480 words total).

RULES:
- Keep every fact true to the original. Do NOT invent employers, titles, dates, degrees, tools, numbers or achievements.
- Where a metric would help but none is given, write a bracketed placeholder for the user to fill, e.g. "[X]%" or "[N] users". Never make up the number.
- Bullets: start with a strong past-tense action verb, show impact, 1 line each (max ~22 words), 2-4 bullets per role/project.
- Use standard section names (Summary, Experience, Projects, Education, Skills, Achievements). Plain text only: no emojis, tables or icons.
- Keep placeholders like [NAME], [EMAIL], [PHONE], [LINK], [LINK2] exactly as they are; put contact placeholders in "contact".
- Tailor keywords to the target role if one is given, but only using skills present in the original.
- Leave a section as an empty list if the original has nothing for it.
"""

REWRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "headline": {"type": "string", "description": "Short professional title line, e.g. 'B.Tech CSE | ML & Full-Stack'."},
        "contact": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string", "description": "2 lines max."},
        "experience": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"}, "org": {"type": "string"}, "location": {"type": "string"},
                    "dates": {"type": "string"}, "bullets": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "org", "dates", "bullets"],
            },
        },
        "projects": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"}, "tech": {"type": "string"}, "dates": {"type": "string"},
                    "bullets": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["name", "bullets"],
            },
        },
        "education": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "degree": {"type": "string"}, "institution": {"type": "string"},
                    "dates": {"type": "string"}, "details": {"type": "string"},
                },
                "required": ["degree", "institution"],
            },
        },
        "skills": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"category": {"type": "string"}, "items": {"type": "string"}},
                "required": ["category", "items"],
            },
        },
        "achievements": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "array", "items": {"type": "string"}, "description": "Up to 3 short tips, e.g. which placeholders to fill."},
    },
    "required": ["name", "contact", "summary", "experience", "projects", "education", "skills", "achievements", "notes"],
}


def roast_prompt(resume: str, tone: str, role: str) -> tuple[str, str]:
    system = ROAST_RULES + _today_note() + f"\nSPICE LEVEL: {tone.upper()}. {TONES[tone]}"
    today = datetime.now(timezone.utc).strftime("%d %B %Y")
    user = (f"Today's date: {today} (every date on or before this is in the past).\n"
            f"Target role: {role or 'not specified'}\n\n"
            f"Score it like an ATS + recruiter would (0-100, sum of the four 0-25 parts).\n\n"
            f"RESUME TEXT:\n<<<\n{resume}\n>>>")
    return system, user


def rewrite_prompt(resume: str, role: str) -> tuple[str, str]:
    user = f"Target role: {role or 'not specified'}\n\nORIGINAL RESUME TEXT:\n<<<\n{resume}\n>>>"
    return REWRITE_RULES + _today_note(), user
