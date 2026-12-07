# Launching Resume Roast (all free)

## 1 · Get a Gemini API key (2 min)
aistudio.google.com → sign in → **Get API key** → Create API key. Keep it private (don't put it in GitHub).

> Free-tier note: Google may use free-tier prompts to improve its products, and says not to send personal info.
> The app already strips name/email/phone/links first. Once you have real traffic, link a billing account in
> AI Studio (costs well under ₹1 per roast) so requests are covered by Google's paid-tier data terms, and set a
> budget alert. The paid tier is also required to serve users in the EEA, UK and Switzerland.

## 2 · Put the code on GitHub
Create a **public** repo `resume-roast`, then upload everything inside this folder (Chrome/Edge: drag the contents onto the repo's upload page).

## 3 · Website → GitHub Pages
Repo → Settings → Pages → Deploy from a branch → `main` / `(root)` → Save.
Live at `https://<you>.github.io/resume-roast/web/`.

## 4 · API → Render
Render → New → Blueprint → paste `https://github.com/<you>/resume-roast` → it reads `render.yaml`.
When asked, paste your **GEMINI_API_KEY**. Leave DODO_* empty for now (the rewrite is then free as a launch offer).
Copy the service URL (e.g. `https://resume-roast-api-xxxx.onrender.com`) into `web/js/config.js` → `apiBase`, and commit.

## 5 · Payments (after Dodo approves your account)
1. Dodo → Products → Add product: "Resume Rewrite + one-page PDF", one-time, ₹49 tax-inclusive, tax category SaaS. No entitlement needed.
2. Copy its payment link (`https://checkout.dodopayments.com/buy/pdt_...?quantity=1`) into `web/js/config.js` → `payLink`.
3. Dodo → Developer → API keys → create a **live** key. In Render → Environment set `DODO_API_KEY` and `DODO_PRODUCT_ID` (the `pdt_...`). Redeploy.
The site switches from "free during launch" to "₹49" automatically.

## Test it
Upload your own resume on all three spice levels. Check that the roast is funny but kind, the fixes are concrete, and the PDF is one page with your details correct.
