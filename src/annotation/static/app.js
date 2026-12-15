// Annotator UI, phase 1 (annotator design §4). Plain JS, no build step.
// Evidence comes from selecting text in a review, so every quote is a real substring;
// start/end are offsets in the review's title or text (`part`), checked again by the server.
"use strict";

const COLORS = ["#fde68a", "#fbcfe8", "#bfdbfe", "#bbf7d0"];  // highlighter pens: the only colour on screen
const CONFIDENCE = ["high", "medium", "low"];
const QUALITY = ["durability", "comfort", "performance", "appearance", "value"];
const S = { meta: null, index: null, item: null, fields: {}, status: "in_progress",
            skip: null, seconds: 0, savedSeconds: 0, active: 0, timer: null, expanded: new Set(), lastInput: Date.now() };
const LONG = 600;  // review text longer than this starts collapsed
const IDLE_MS = 2 * 60 * 1000;  // the timer stops after 2 minutes without input
const $ = (id) => document.getElementById(id);
const label = (f) => f[0].toUpperCase() + f.slice(1).replace(/_/g, " ");  // preferred_features -> Preferred features
function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
function note(text, isError) {
  $("msg").textContent = text;
  $("msg").className = isError ? "error" : "";
}
async function api(path, body, keepalive) {
  const opt = body === undefined ? {} : { method: "PUT", keepalive: !!keepalive,
    headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || String(r.status));
  return data;
}
function emptyField() { return { value: "", confidence: null, evidence: [] }; }
// Same rules as store.field_problem: null (no evidence) or value + evidence + confidence.
function fieldProblem(e) {
  if (e.value === null) return null;
  if (!e.value.trim()) return "ยังไม่มี value";
  if (!e.evidence.length) return "ยังไม่มีหลักฐาน";
  if (!CONFIDENCE.includes(e.confidence)) return "ยังไม่เลือก confidence";
  return null;
}
function missing() {
  return S.meta.fields.map((f, k) => [label(f), fieldProblem(S.fields[f])])
    .filter((x) => x[1]).map(([k, p]) => `${k}: ${p}`);
}

// ---------- rendering ----------
function marked(text, rid, part) {
  const ranges = [];
  S.meta.fields.forEach((f, k) => S.fields[f].evidence.forEach((e) => {
    if (e.review_id === rid && (e.part || "text") === part) ranges.push([e.start, e.end, k]);
  }));
  const cuts = [...new Set([0, text.length, ...ranges.flatMap((r) => [r[0], r[1]])])].sort((a, b) => a - b);
  let html = "";
  for (let i = 0; i + 1 < cuts.length; i++) {
    const a = cuts[i], b = cuts[i + 1];
    const hit = ranges.find((r) => r[0] <= a && b <= r[1]);
    const piece = esc(text.slice(a, b));
    html += hit ? `<mark style="background:${COLORS[hit[2]]}">${piece}</mark>` : piece;
  }
  return html;
}
function renderReviews() {
  $("reviews").innerHTML = S.item.reviews.map((r, n) => {
    const id = esc(r.review_id), stars = Math.round(r.rating);
    // Long text is clipped with CSS, not cut, so selection offsets stay the same.
    const folded = r.text.length > LONG && !S.expanded.has(r.review_id);
    return `<article class="review"><div class="meta"><span class="num">#${n + 1}</span>` +
      `<span class="stars"><b>${"★".repeat(stars)}</b>${"☆".repeat(5 - stars)}</span>` +
      `<span>${esc(r.category.replace(/_/g, " "))}</span><span class="product" title="${esc(r.product)}">${esc(r.product)}</span></div>` +
      `<h3 data-review="${id}" data-part="title">${marked(r.title, r.review_id, "title")}</h3>` +
      `<div class="text" data-review="${id}" data-part="text"${folded ? ' style="max-height:120px;overflow:hidden"' : ""}>` +
      `${marked(r.text, r.review_id, "text")}</div>` +
      (folded ? `<button data-expand="${id}" style="margin-top:8px">แสดงทั้งหมด · ${r.text.length} ตัวอักษร</button>` : "") +
      "</article>";
  }).join("");
}
function renderCards() {
  const num = (rid) => S.item.reviews.findIndex((r) => r.review_id === rid) + 1;
  $("cards").innerHTML = S.meta.fields.map((f, k) => {
    const e = S.fields[f], isNull = e.value === null, off = isNull ? " disabled" : "";
    const conf = CONFIDENCE.map((c) => `<button data-conf="${c}" class="${e.confidence === c ? "on" : ""}"${off}>` +
      `<kbd>${c[0].toUpperCase()}</kbd>${label(c)}</button>`).join("");
    const evs = e.evidence.map((v, j) => `<li><span class="num">#${num(v.review_id)}</span><q>${esc(v.quote)}</q>` +
      `<button data-del="${j}" aria-label="ลบหลักฐาน">×</button></li>`).join("");
    return `<section class="card${k === S.active ? " active" : ""}" data-k="${k}">` +
      `<div class="head"><span class="swatch" style="background:${COLORS[k]}"></span><kbd>${k + 1}</kbd>` +
      `<span class="name">${label(f)}</span><span class="key">${f}</span></div>` +
      `<div class="def">${esc(S.meta.definitions[f])}</div>` +
      `<div class="controls"><span class="seg">${conf}</span>` +
      `<button data-null="1" class="${isNull ? "on" : ""}"><kbd>N</kbd>ไม่มีหลักฐาน</button></div>` +
      `<input class="value" value="${isNull ? "" : esc(e.value)}"${off} placeholder="${isNull ? "null" :
        f === "quality_priority" ? "เลือก 1 ค่า" : "คีย์เวิร์ดภาษาอังกฤษ คั่นด้วย ;"}"${f === "quality_priority" ? ' list="qp"' : ""}>` +
      `<div class="hint">ลากเลือกข้อความในรีวิวเพื่อเพิ่มหลักฐาน</div><ul>${evs}</ul></section>`;
  }).join("") + `<datalist id="qp">${QUALITY.map((v) => `<option value="${v}">`).join("")}</datalist>`;
}
function renderProgress(textOnly) {
  const rows = S.meta.items, done = rows.filter((r) => r.complete).length;
  const pos = rows.findIndex((r) => r.index === S.index);
  const t = Math.round(S.seconds), clock = `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
  $("progress").textContent = `${pos >= 0 ? pos + 1 : "–"} / ${rows.length} · เสร็จ ${done}` + (S.index === null ? "" : ` · ${clock}`);
  if (!textOnly) $("dots").innerHTML = rows.map((r) => `<span data-i="${r.index}" class="${r.status === "skipped" ? "skipped" :
    r.complete ? "done" : ""}${r.index === S.index ? " current" : ""}" title="${r.index}"></span>`).join("");
}
function showMissing() {
  const m = S.index === null ? [] : missing();
  $("missing").textContent = S.index !== null && S.status === "skipped" ? "ข้ามแล้ว — " + S.skip : m.length ? "ยังไม่ครบ — " + m.join(" · ") : "";
  $("next").classList.toggle("blocked", m.length > 0);
}
function render() { renderReviews(); renderCards(); renderProgress(); showMissing(); }
function markActive() {
  document.querySelectorAll(".card").forEach((c) => c.classList.toggle("active", +c.dataset.k === S.active));
}

// ---------- saving ----------
function body() {
  return { status: S.status, skip_reason: S.skip, seconds_spent: Math.round(S.seconds), fields: S.fields };
}
async function save() {
  clearTimeout(S.timer); S.timer = null;
  try {
    const res = await api(`/api/item/${S.index}`, body());
    S.savedSeconds = S.seconds;
    $("saved").textContent = "บันทึกแล้ว " + new Date().toLocaleTimeString();
    note("");
    return res;
  } catch (err) {
    note("บันทึกไม่สำเร็จ: " + err.message, true);
    throw err;
  }
}
function changed(rerender) {
  if (S.status === "done" && missing().length) S.status = "in_progress";
  if (rerender) render(); else showMissing();
  clearTimeout(S.timer);
  S.timer = setTimeout(save, 500);  // autosave 0.5 s after the last change
}
// Save pending edits, and the time spent even when nothing else changed.
async function flush() { if (S.timer || (S.index !== null && S.seconds !== S.savedSeconds)) await save(); }

// ---------- navigation ----------
async function refreshMeta() { S.meta = await api("/api/manifest"); }
async function open(index) {
  await flush();
  if (index === null || index === undefined) return finished();
  S.item = await api(`/api/item/${index}`);
  S.index = index;
  const a = S.item.answer || {};
  S.fields = {};
  S.meta.fields.forEach((f) => {
    const e = (a.fields || {})[f];
    S.fields[f] = e ? { value: e.value, confidence: e.confidence || null, evidence: e.evidence || [] } : emptyField();
  });
  S.status = a.status || "in_progress";
  S.skip = a.skip_reason || null;
  S.seconds = S.savedSeconds = a.seconds_spent || 0;
  S.active = 0;
  S.expanded = new Set();
  render();
  $("reviews").scrollTop = 0;
}
function finished() {
  S.index = null;
  $("reviews").innerHTML = '<div class="finished">ทำครบทุกคนแล้ว ✓<br>กดช่องด้านบนเพื่อกลับไปแก้</div>';
  $("cards").innerHTML = "";
  renderProgress();
  showMissing();
}
async function next() {
  if (S.index === null) return;
  const m = missing();
  if (m.length) return note("ยังไปต่อไม่ได้ — " + m.join(" · "), true);
  S.status = "done"; S.skip = null;
  const res = await save();
  await refreshMeta();
  await open(res.next);
}
async function skip() {
  if (S.index === null) return;
  const reason = window.prompt("เหตุผลที่ข้ามคนนี้ (เช่น รีวิวไม่ใช่ภาษาอังกฤษ)");
  if (!reason || !reason.trim()) return;
  S.status = "skipped"; S.skip = reason.trim();
  const res = await save();
  await refreshMeta();  // a skipped item brings in a reserve user at the end
  await open(res.next);
}
async function prev() {
  const rows = S.meta.items, pos = rows.findIndex((r) => r.index === S.index);
  const target = pos > 0 ? rows[pos - 1] : (pos < 0 ? rows[rows.length - 1] : null);
  if (target) { await refreshMeta(); await open(target.index); }
}

// ---------- evidence from text selection ----------
function offsetIn(box, node, off) {
  const r = document.createRange();
  r.setStart(box, 0);
  r.setEnd(node, off);
  return r.toString().length;
}
function takeSelection() {
  const sel = window.getSelection();
  if (!sel.rangeCount || sel.isCollapsed || S.index === null) return;
  const range = sel.getRangeAt(0);
  const boxOf = (n) => (n.nodeType === 3 ? n.parentElement : n).closest("[data-part]");
  const box = boxOf(range.startContainer);
  if (!box || box !== boxOf(range.endContainer)) return note("เลือกข้อความภายในหัวข้อหรือเนื้อหาของรีวิวเดียว", true);
  const review = S.item.reviews.find((r) => r.review_id === box.dataset.review);
  const full = review[box.dataset.part];
  let start = offsetIn(box, range.startContainer, range.startOffset);
  let end = offsetIn(box, range.endContainer, range.endOffset);
  while (start < end && /\s/.test(full[start])) start++;
  while (end > start && /\s/.test(full[end - 1])) end--;
  sel.removeAllRanges();
  if (start === end) return;
  const e = S.fields[S.meta.fields[S.active]];
  if (e.value === null) Object.assign(e, emptyField());  // a quote cancels "no evidence"
  const quote = full.slice(start, end), field = S.meta.fields[S.active];
  e.evidence.push({ review_id: review.review_id, part: box.dataset.part, quote, start, end });
  // Codebook v2: the quote is appended to the value as a draft keyword, to be trimmed (#60).
  if (field !== "quality_priority") e.value = e.value.trim() ? `${e.value}; ${quote}` : quote;
  changed(true);
}
function toggleNull(k) {
  const f = S.meta.fields[k];
  S.fields[f] = S.fields[f].value === null ? emptyField() : { value: null, confidence: "low", evidence: [] };
}

// ---------- events ----------
$("reviews").addEventListener("mouseup", takeSelection);
$("cards").addEventListener("click", (ev) => {
  const t = ev.target.closest("button, input") || ev.target, card = t.closest(".card");  // a keycap inside a button counts as the button
  if (!card) return;
  S.active = +card.dataset.k;
  const e = S.fields[S.meta.fields[S.active]];
  if (t.dataset.conf) e.confidence = t.dataset.conf;
  else if (t.dataset.null) toggleNull(S.active);
  else if (t.dataset.del !== undefined) e.evidence.splice(+t.dataset.del, 1);
  else return markActive();  // plain click (e.g. into the input): keep focus, no re-render
  changed(true);
});
$("cards").addEventListener("input", (ev) => {
  if (!ev.target.classList.contains("value")) return;
  S.fields[S.meta.fields[+ev.target.closest(".card").dataset.k]].value = ev.target.value;
  changed(false);
});
$("dots").addEventListener("click", async (ev) => {
  if (ev.target.dataset.i !== undefined) { await refreshMeta(); await open(+ev.target.dataset.i); }
});
$("next").addEventListener("click", next);
for (const [id, text, handler] of [["prev", "ก่อนหน้า", prev], ["skip", "ข้าม", skip]]) {
  const b = document.createElement("button");
  b.id = id; b.textContent = text; b.addEventListener("click", handler);
  $("next").before(b);
}
$("reviews").addEventListener("click", (ev) => {
  const id = ev.target.dataset.expand;
  if (id) { S.expanded.add(id); renderReviews(); }
});

// Shortcuts (design §4): 1–4 field, H/M/L confidence, N no evidence, Enter type value,
// Ctrl/Cmd+Enter next (works while typing), Esc leaves the value box.
document.addEventListener("keydown", (ev) => {
  if (S.index === null) return;
  const typing = ev.target.tagName === "INPUT";
  if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); return next(); }
  if (ev.key === "Escape" && typing) return ev.target.blur();
  if (typing || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  const key = ev.key.toLowerCase(), e = S.fields[S.meta.fields[S.active]];
  if ("1234".includes(key) && key.length === 1) {
    S.active = +key - 1;
    markActive();
    document.querySelector(".card.active").scrollIntoView({ block: "nearest" });
  } else if ("hml".includes(key) && key.length === 1) {
    if (e.value === null) return;
    e.confidence = CONFIDENCE["hml".indexOf(key)];
    changed(true);
  } else if (key === "n") {
    toggleNull(S.active);
    changed(true);
  } else if (key === "enter") {
    const input = document.querySelector(".card.active input");
    if (input && !input.disabled) { ev.preventDefault(); input.focus(); }
  }
});

// Timer: counts only while this tab is visible and there was input in the last 2 minutes.
for (const type of ["keydown", "mousemove", "mousedown", "wheel"]) {
  document.addEventListener(type, () => { S.lastInput = Date.now(); }, { passive: true });
}
setInterval(() => {
  if (S.index === null || document.hidden || Date.now() - S.lastInput > IDLE_MS) return;
  S.seconds += 1;
  renderProgress(true);
}, 1000);
window.addEventListener("beforeunload", () => {
  if (S.index !== null && (S.timer || S.seconds !== S.savedSeconds)) {
    api(`/api/item/${S.index}`, body(), true).catch(() => {});
  }
});

refreshMeta().then(() => open(S.meta.next)).catch((err) => note("โหลดไม่สำเร็จ: " + err.message, true));
