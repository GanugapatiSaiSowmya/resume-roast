import { CONFIG } from "./config.js";

const $ = (id) => document.getElementById(id);
const API = CONFIG.apiBase.replace(/\/$/, "");
const TONE_LABEL = { mild: "Mild roast", medium: "Medium roast", spicy: "Spicy roast" };
const LOADING = ["Uncapping the red pen…", "Reading between your bullet points…", "Circling the buzzwords…", "Looking for numbers… still looking…", "Writing in the margins (kindly)…", "Adding up your score…"];
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};

let file = null;
let pasted = ""; // resume text pasted instead of a file
let current = null; // last roast response
let rewrite = null;

$("year").textContent = new Date().getFullYear();
$("price").textContent = CONFIG.price;
document.querySelectorAll(".js-price").forEach((el) => (el.textContent = CONFIG.price));

// ---------- theme (day / night, remembered) ----------
const themeBtn = $("themeBtn");
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  themeBtn.setAttribute("aria-label", t === "night" ? "Switch to day mode" : "Switch to night mode");
}
applyTheme(document.documentElement.dataset.theme || "day");
themeBtn.addEventListener("click", () => {
  const t = document.documentElement.dataset.theme === "night" ? "day" : "night";
  applyTheme(t);
  store.set("theme", t);
});

// ---------- decorative pages: hero ring (E) + pile fan (G) ----------
const RING_NOTES = ["vague?", "", "numbers!", "", "buzzword", "", "23 skills?", "", "nice", "", "prove it", "", "typo", ""];
$("pageRing").innerHTML = RING_NOTES.map((n, i) =>
  `<div class="rp" style="transform:rotateY(${(360 / RING_NOTES.length) * i}deg) translateZ(330px)">${n ? `<i>${n}</i>` : ""}</div>`).join("");
$("fan").innerHTML = Array.from({ length: 18 }, (_, i) => {
  const side = i < 9 ? -1 : 1, k = i % 9;
  return `<div class="fp" style="transform:rotateY(${side * (14 + k * 8.5)}deg) translateZ(${-60 - k * 6}px) translateX(${side * (40 + k * 30)}px)"></div>`;
}).join("");

// Red-pen marks draw themselves when their section scrolls into view.
const io = "IntersectionObserver" in window ? new IntersectionObserver((es) => es.forEach((e) => {
  if (e.isIntersecting) { e.target.classList.add("in-view"); io.unobserve(e.target); }
}), { threshold: 0.25 }) : null;
document.querySelectorAll(".sample, .pile").forEach((el) => (io ? io.observe(el) : el.classList.add("in-view")));

// Scale the sample desk to fit narrow screens.
const desk = document.querySelector(".desk");
if (desk && "ResizeObserver" in window) new ResizeObserver(() => {
  desk.style.setProperty("--deskScale", Math.min(1, desk.parentElement.clientWidth / 600));
}).observe(desk.parentElement);
if (CONFIG.contactEmail) $("mail").href = `mailto:${CONFIG.contactEmail}`;

// Wake the free server early (Render sleeps after 15 idle minutes).
if (API) fetch(`${API}/health`).catch(() => {});

// ---------- upload ----------
const drop = $("drop");
function setFile(f) {
  if (!f) return;
  if (f.size > 5 * 1024 * 1024) return msg("formMsg", "That file is over 5 MB.");
  if (f.size === 0) return msg("formMsg", "That file is empty.");
  file = f;
  setPasted("");
  drop.classList.add("has-file");
  $("dropText").innerHTML = `<strong>${escapeHtml(f.name)}</strong> ✓ ready to roast`;
  $("roastBtn").disabled = false;
  msg("formMsg", "");
}
function setPasted(t) {
  pasted = t;
  $("pasteBtn").classList.toggle("has-text", !!t);
  $("pasteBtn").querySelector("span").textContent = t ? "Text ✓" : "Paste text";
  if (t) {
    file = null;
    $("file").value = "";
    drop.classList.remove("has-file");
    $("dropText").textContent = "Drop your resume";
    $("roastBtn").disabled = false;
    msg("formMsg", "");
  } else if (!file) $("roastBtn").disabled = true;
}

// ---------- paste instead of upload ----------
const dlg = $("pasteDlg");
$("pasteBtn").addEventListener("click", () => {
  $("pasteText").value = pasted;
  msg("pasteMsg", "");
  if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  $("pasteText").focus();
});
$("pasteText").addEventListener("input", () => msg("pasteMsg", ""));
$("pasteUse").addEventListener("click", () => {
  const t = $("pasteText").value.trim();
  if (t.length < 150) return msg("pasteMsg", "That looks too short. Paste your whole resume.");
  setPasted(t);
  dlg.close ? dlg.close() : dlg.removeAttribute("open");
});
$("file").addEventListener("change", (e) => setFile(e.target.files[0]));
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("file").click(); } });
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => setFile(e.dataTransfer.files[0]));

// ---------- roast ----------
$("roastForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!file && !pasted) return msg("formMsg", "Drop your resume file or paste its text first.");
  if (!API) return msg("formMsg", "The roaster isn't connected yet (apiBase is empty in config.js).");
  const tone = document.querySelector("input[name=tone]:checked").value;
  const fd = new FormData();
  if (pasted) fd.append("text", pasted); else fd.append("resume", file);
  fd.append("tone", tone);
  fd.append("role", $("role").value.trim());
  show("loading");
  const stop = cycleLoading();
  try {
    const r = await fetch(`${API}/api/roast`, { method: "POST", body: fd });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || `Something went wrong (HTTP ${r.status})`);
    current = j;
    store.set(`roast:${j.ref}`, JSON.stringify(j));
    renderRoast(j);
    show("results");
  } catch (err) {
    show("start");
    msg("formMsg", err.message === "Failed to fetch" ? "Couldn't reach the roaster. It may be waking up, so try again in 30 seconds." : err.message);
  } finally {
    stop();
  }
});

function renderRoast({ roast, tone, paywall }) {
  $("toneTag").textContent = TONE_LABEL[tone] || "";
  $("headline").textContent = roast.headline;
  animateScore(roast.ats_score);
  const b = roast.score_breakdown || {};
  $("breakdown").innerHTML = ["formatting", "impact", "keywords", "clarity"].map((k) =>
    `<div class="bar"><span>${k[0].toUpperCase() + k.slice(1)}</span><div class="bar-track"><div class="bar-fill" style="width:${(b[k] || 0) * 4}%"></div></div><span>${b[k] ?? 0}/25</span></div>`).join("");
  $("roasts").innerHTML = roast.roasts.map((r) => `<li><p class="roast">${escapeHtml(r.roast)}</p><p class="fix">${escapeHtml(r.fix)}</p></li>`).join("");
  $("strengths").innerHTML = (roast.strengths || []).map((s) => `<li>${escapeHtml(s)}</li>`).join("") || "<li>You made a resume. That's step one!</li>";
  $("before").textContent = roast.sample_rewrite?.before || "";
  $("after").textContent = roast.sample_rewrite?.after || "";
  $("verdict").textContent = roast.verdict;
  const free = !paywall || !CONFIG.payLink;
  $("unlockBtn").textContent = free ? "Get my rewrite (free during launch)" : `Get my rewrite for ${CONFIG.price}`;
  $("price").textContent = free ? "free for now" : CONFIG.price;
  msg("unlockMsg", "");
}

function animateScore(score) {
  const circle = $("scoreCircle");
  circle.classList.remove("go"); void circle.getBoundingClientRect(); circle.classList.add("go");
  let n = 0;
  const t = setInterval(() => { n = Math.min(score, n + 2); $("score").textContent = n; if (n >= score) clearInterval(t); }, 20);
}

// ---------- share card ----------
$("shareBtn").addEventListener("click", async () => {
  if (!current) return;
  const blob = await drawCard(current);
  const f = new File([blob], "my-resume-roast.png", { type: "image/png" });
  const text = `My resume got (notes). ATS score: ${current.roast.ats_score}/100. Get yours at ${location.origin}${location.pathname}`;
  if (navigator.canShare?.({ files: [f] })) {
    try { await navigator.share({ files: [f], text }); return; } catch { /* cancelled */ }
  }
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: f.name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
});

async function drawCard({ roast, tone }) {
  try { await document.fonts?.ready; } catch { /* ignore */ }
  const c = $("card"), x = c.getContext("2d"), W = c.width, H = c.height;
  const night = document.documentElement.dataset.theme === "night";
  const bg = night ? "#0C0C0E" : "#F3F3F5", ink = night ? "#F2F2F4" : "#111113", pen = night ? "#FF4A3D" : "#E3322B";
  x.fillStyle = bg; x.fillRect(0, 0, W, H);
  // the "paper"
  x.save(); x.translate(W / 2, H / 2); x.rotate(-0.025);
  x.shadowColor = "rgba(0,0,0,.18)"; x.shadowBlur = 50; x.shadowOffsetY = 24;
  x.fillStyle = night ? "#EEEAE1" : "#FFFFFF"; x.fillRect(-420, -560, 840, 1080); x.restore();
  x.textAlign = "left"; x.fillStyle = "#222226";
  x.font = "600 64px 'Inter Tight', system-ui, sans-serif"; x.fillText("My resume", 170, 240);
  x.fillText("got (notes).", 170, 310);
  x.font = "500 30px 'Inter Tight', system-ui, sans-serif"; x.fillStyle = "#6b6a64"; x.fillText(TONE_LABEL[tone] || "", 172, 360);
  // circled score
  x.strokeStyle = pen; x.lineWidth = 7; x.lineCap = "round";
  x.beginPath(); x.ellipse(780, 280, 130, 118, -0.2, 0.15, Math.PI * 2.05); x.stroke();
  x.fillStyle = pen; x.textAlign = "center"; x.font = "700 150px Caveat, cursive"; x.fillText(String(roast.ats_score), 780, 310);
  x.font = "700 44px Caveat, cursive"; x.fillText("/100 ATS", 780, 360);
  x.textAlign = "left"; x.fillStyle = "#222226"; x.font = "600 44px 'IBM Plex Serif', Georgia, serif";
  let y = wrap(x, `“${roast.headline}”`, 170, 500, 740, 58, 5, "left");
  y += 20;
  for (const r of (roast.roasts || []).slice(0, 2)) {
    if (y > 960) break;
    x.strokeStyle = "rgba(0,0,0,.12)"; x.lineWidth = 2; x.beginPath(); x.moveTo(170, y + 10); x.lineTo(910, y + 10); x.stroke();
    x.fillStyle = "#3a3a3e"; x.font = "400 32px 'IBM Plex Serif', Georgia, serif";
    y = wrap(x, r.roast, 170, y + 62, 740, 42, 2, "left");
    x.fillStyle = pen; x.font = "700 42px Caveat, cursive";
    y = wrap(x, `fix → ${r.fix}`, 170, y + 8, 740, 44, 2, "left") + 10;
  }
  const bd = Object.entries(roast.score_breakdown || {}).slice(0, 4);
  bd.forEach(([k, v], i) => {
    const by = 1030 + i * 40;
    x.fillStyle = "#6b6a64"; x.font = "500 24px 'Inter Tight', system-ui, sans-serif"; x.textAlign = "left";
    x.fillText(k[0].toUpperCase() + k.slice(1), 170, by + 8);
    x.fillStyle = "rgba(0,0,0,.1)"; roundRect(x, 340, by - 6, 460, 10, 5); x.fill();
    x.fillStyle = "#222226"; roundRect(x, 340, by - 6, Math.max(10, 460 * Math.min(1, v / 25)), 10, 5); x.fill();
    x.fillStyle = "#6b6a64"; x.fillText(`${v}/25`, 820, by + 8);
  });
  x.fillStyle = ink; x.textAlign = "center"; x.font = "600 36px 'Inter Tight', system-ui, sans-serif";
  x.fillText(`Get yours: ${location.host}${location.pathname.replace(/\/$/, "")}`, W / 2, H - 70);
  return new Promise((res) => c.toBlob(res, "image/png"));
}
function wrap(x, text, cx, y, maxW, lh, maxLines, align) {
  const words = text.split(/\s+/); let line = "", lines = [];
  for (const w of words) { const t = line ? `${line} ${w}` : w; if (x.measureText(t).width > maxW && line) { lines.push(line); line = w; } else line = t; }
  if (line) lines.push(line);
  if (lines.length > maxLines) { lines = lines.slice(0, maxLines); lines[maxLines - 1] += "…"; }
  lines.forEach((l, i) => x.fillText(l, cx, y + i * lh));
  return y + lines.length * lh;
}
function roundRect(x, X, Y, w, h, r) { x.beginPath(); x.moveTo(X + r, Y); x.arcTo(X + w, Y, X + w, Y + h, r); x.arcTo(X + w, Y + h, X, Y + h, r); x.arcTo(X, Y + h, X, Y, r); x.arcTo(X, Y, X + w, Y, r); x.closePath(); }

$("againBtn").addEventListener("click", () => { show("start"); window.scrollTo({ top: 0, behavior: "smooth" }); });

// ---------- unlock / payment ----------
$("unlockBtn").addEventListener("click", () => {
  if (!current) return;
  if (!current.paywall || !CONFIG.payLink) return doUnlock(current, "");
  const back = `${location.origin}${location.pathname}?ref=${current.ref}`;
  const url = new URL(CONFIG.payLink);
  url.searchParams.set("redirect_url", back);
  url.searchParams.set("metadata_ref", current.ref);
  location.href = url.toString();
});

async function doUnlock(roastResp, paymentId) {
  msg("unlockMsg", "Rewriting every bullet… this takes about 20 seconds.");
  $("unlockBtn").disabled = true;
  try {
    const r = await fetch(`${API}/api/unlock`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ token: roastResp.unlock_token, payment_id: paymentId }),
    });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || `HTTP ${r.status}`);
    rewrite = j;
    if (paymentId) store.set(`paid:${roastResp.ref}`, paymentId);
    renderRewrite(j);
    show("rewrite");
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (err) {
    msg("unlockMsg", `${err.message}${paymentId ? ` If you were charged, email ${CONFIG.contactEmail} with payment ID ${paymentId}.` : ""}`);
  } finally {
    $("unlockBtn").disabled = false;
  }
}

// Returning from Dodo checkout: ?ref=...&payment_id=...&status=...
(function handleReturn() {
  const q = new URLSearchParams(location.search);
  const ref = q.get("ref"), pid = q.get("payment_id"), status = q.get("status");
  if (!ref) return;
  const saved = store.get(`roast:${ref}`);
  if (!saved) return msg("formMsg", `We couldn't find your roast in this browser. If you paid, email ${CONFIG.contactEmail} with payment ID ${pid || "(from your receipt)"}.`);
  current = JSON.parse(saved);
  renderRoast(current);
  show("results");
  history.replaceState(null, "", location.pathname);
  if (status === "succeeded" && pid) doUnlock(current, pid);
  else if (status) msg("unlockMsg", `Payment ${status}. No money was taken if it didn't go through. You can try again.`);
})();

function renderRewrite({ resume, pdf_info }) {
  const v = $("resumeView"), e = escapeHtml;
  const list = (a) => `<ul>${(a || []).map((b) => `<li>${e(b)}</li>`).join("")}</ul>`;
  let h = `<p class="rv-name">${e(resume.name)}</p>`;
  if (resume.headline) h += `<p class="rv-center">${e(resume.headline)}</p>`;
  if (resume.contact?.length) h += `<p class="rv-center">${resume.contact.map(e).join(" · ")}</p>`;
  if (resume.summary) h += `<h4>Summary</h4><p>${e(resume.summary)}</p>`;
  if (resume.education?.length) h += `<h4>Education</h4>` + resume.education.map((d) => `<p><strong>${e(d.degree)}, ${e(d.institution)}</strong> · ${e(d.dates || "")}<br>${e(d.details || "")}</p>`).join("");
  if (resume.experience?.length) h += `<h4>Experience</h4>` + resume.experience.map((x) => `<p><strong>${e(x.title)} — ${e(x.org)}</strong> · ${e(x.dates || "")}</p>${list(x.bullets)}`).join("");
  if (resume.projects?.length) h += `<h4>Projects</h4>` + resume.projects.map((p) => `<p><strong>${e(p.name)}</strong>${p.tech ? ` <em>(${e(p.tech)})</em>` : ""}</p>${list(p.bullets)}`).join("");
  if (resume.skills?.length) h += `<h4>Skills</h4>` + resume.skills.map((s) => `<p><strong>${e(s.category)}:</strong> ${e(s.items)}</p>`).join("");
  if (resume.achievements?.length) h += `<h4>Achievements</h4>${list(resume.achievements)}`;
  v.innerHTML = h;
  $("notes").innerHTML = (resume.notes || []).map((n) => `<li>${e(n)}</li>`).join("");
  $("pdfNote").textContent = pdf_info?.trimmed_bullets
    ? `To keep the PDF to one page we left out ${pdf_info.trimmed_bullets} lower-priority bullet(s). The Word, text and Markdown downloads have everything.`
    : `One page, ${pdf_info?.font_size || 11}pt, ATS-friendly single column.`;
}

// ---------- downloads (PDF, Word, text, Markdown) ----------
function resumeText(r, md) {
  const L = [], h = (t) => (md ? `\n## ${t}\n` : `\n${t.toUpperCase()}\n${"-".repeat(t.length)}`);
  const bul = (a) => (a || []).filter(Boolean).forEach((b) => L.push(`${md ? "-" : "•"} ${b}`));
  const join = (...p) => p.filter(Boolean).join(" | ");
  const b = (t) => (md ? `**${t}**` : t);
  L.push(md ? `# ${r.name || "Your Name"}` : (r.name || "Your Name"));
  if (r.headline) L.push(r.headline);
  if (r.contact?.length) L.push(r.contact.filter(Boolean).join(" · "));
  if (r.summary) { L.push(h("Summary")); L.push(r.summary); }
  if (r.education?.length) { L.push(h("Education")); r.education.forEach((d) => { L.push(b(join(`${d.degree}, ${d.institution}`, d.dates))); if (d.details) L.push(d.details); }); }
  if (r.experience?.length) { L.push(h("Experience")); r.experience.forEach((x) => { L.push(b(join(`${x.title} — ${x.org}${x.location ? `, ${x.location}` : ""}`, x.dates))); bul(x.bullets); L.push(""); }); }
  if (r.projects?.length) { L.push(h("Projects")); r.projects.forEach((p) => { L.push(b(join(`${p.name}${p.tech ? ` (${p.tech})` : ""}`, p.dates))); bul(p.bullets); L.push(""); }); }
  if (r.skills?.length) { L.push(h("Skills")); r.skills.forEach((s) => L.push(`${b(`${s.category}:`)} ${s.items}`)); }
  if (r.achievements?.length) { L.push(h("Achievements")); bul(r.achievements); }
  return L.join("\n").replace(/\n{3,}/g, "\n\n").trim() + "\n";
}
function b64Blob(b64, type) { return new Blob([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], { type }); }
function save(blob, name) {
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
$("dlBtn").addEventListener("click", () => {
  if (!rewrite) return;
  const base = "resume-roasted-and-fixed", fmt = $("fmt").value, r = rewrite.resume;
  if (fmt === "pdf") save(b64Blob(rewrite.pdf_base64, "application/pdf"), `${base}.pdf`);
  else if (fmt === "docx") {
    if (!rewrite.docx_base64) return alert("The Word version isn't ready on the server yet. Please try PDF or text.");
    save(b64Blob(rewrite.docx_base64, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"), `${base}.docx`);
  } else if (fmt === "md") save(new Blob([resumeText(r, true)], { type: "text/markdown;charset=utf-8" }), `${base}.md`);
  else save(new Blob([resumeText(r, false)], { type: "text/plain;charset=utf-8" }), `${base}.txt`);
  store.set("fmt", fmt);
});
if (store.get("fmt")) $("fmt").value = store.get("fmt");
$("copyBtn").addEventListener("click", async () => {
  const text = rewrite ? resumeText(rewrite.resume, false) : $("resumeView").innerText;
  try { await navigator.clipboard.writeText(text); $("copyBtn").textContent = "Copied!"; } catch { prompt("Copy this:", text); }
  setTimeout(() => ($("copyBtn").textContent = "Copy as text"), 1800);
});

// ---------- helpers ----------
function show(id) { for (const s of ["start", "loading", "results", "rewrite"]) $(s).hidden = s !== id; }
function msg(id, t) { $(id).textContent = t; }
function cycleLoading() { let i = 0; $("loadingText").textContent = LOADING[0]; const t = setInterval(() => { i = (i + 1) % LOADING.length; $("loadingText").textContent = LOADING[i]; }, 2200); return () => clearInterval(t); }
function escapeHtml(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
