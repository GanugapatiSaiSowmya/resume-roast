# 🔥 Resume Roast

Upload a resume PDF → get a funny-but-kind roast (mild / medium / spicy), an ATS score with a breakdown, and a concrete fix for every joke. Pay ₹49 (Dodo Payments) to unlock a full ATS-optimised rewrite plus a one-page PDF.

| Part | What | Hosting |
|---|---|---|
| `web/` | Static site: upload, spice slider, results, shareable score card, pay/unlock flow, legal pages | GitHub Pages (free) |
| `api/` | FastAPI: PDF text extraction, contact-detail redaction, Gemini roast + rewrite, Dodo payment check, one-page PDF | Render free plan |

**Privacy by design:** name, email, phone numbers and links are replaced with placeholders before any text reaches Gemini, and restored only in the user's own PDF. Resumes aren't stored: the redacted text travels back to the browser as an encrypted, 48-hour token, and payments are bound to that token through Dodo metadata.

**Kindness rules** (in `api/app/prompts.py`): roast only the document; never looks, name, identity, background, college prestige, grades or gaps; every joke must come with a fix.

Run tests: `cd api && pip install -r requirements.txt pytest && pytest -q` (uses a mock AI, no key needed).
See **DEPLOY.md** to launch.
