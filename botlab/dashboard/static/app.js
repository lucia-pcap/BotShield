/* BotShield Botlab - command center client logic.
 * Talks to the FastAPI backend, parses Server-Sent Events by hand (the attack
 * endpoints are POST, so EventSource is not an option) and renders results. */

"use strict";

const $ = (id) => document.getElementById(id);

// Fallback for backends that do not send the per-level `browser` flag.
const BROWSER_LEVELS = new Set(["L1", "L2", "L3a", "L3b"]);
const TOKEN_LEVEL = "L0a";
const TELEMETRY_LEVEL = "L0b";

// What happened to an attempt, from the shield's point of view.
const OUTCOMES = {
  success: { cls: "ok", label: "Passed", stat: "success" },
  failed: { cls: "failed", label: "Login failed", stat: "failed" },
  blocked: { cls: "blocked", label: "Blocked", stat: "blocked" },
  error: { cls: "error", label: "Error", stat: "errors" },
};

// Tooltip of the decision column: what each API decision means for the login.
const DECISION_HINTS = {
  allow: "Low risk: the API lets the login through",
  verify: "Uncertain risk or inconsistent browser signals: a CAPTCHA is required",
  block: "High risk: the API blocks the login",
  abstain: "Too few keystrokes or model unavailable: insufficient data to decide, so a CAPTCHA is required",
};
const NO_DECISION_HINT = "No decision: the attempt never reached the API (e.g. L0a, which the website rejects first)";

// The login page words every refusal that comes from BotShield this way.
const SHIELD_DENIAL = /^\s*access (denied|blocked|held)/i;
// ...and this way when it could not reach BotShield at all: no verdict was given.
const SERVICE_ERROR = /^\s*service error/i;

// "Blocked" means BotShield kept the bot out: the API decided anything other
// than "allow" (block, verify, abstain...) or the login page refused access on
// BotShield's behalf. "Login failed" is what is left: BotShield let the
// attempt through and the login failed on its own (wrong credentials).
function classify(a) {
  if (a.success || a.outcome === "success") return OUTCOMES.success;
  if (a.outcome === "error" || SERVICE_ERROR.test(a.message || "")) return OUTCOMES.error;
  const denied = (a.decision && a.decision !== "allow") || SHIELD_DENIAL.test(a.message || "");
  return denied ? OUTCOMES.blocked : OUTCOMES.failed;
}

const newTally = () => ({ success: 0, failed: 0, blocked: 0, errors: 0 });

const state = {
  level: null,
  levels: [],
  running: false,
  controller: null,
  // Every attempt logged since the page loaded or the log was last cleared.
  scores: newTally(),
};

/* ---------------- scores ---------------- */
function pct(n, d) {
  return `${Math.round((100 * n) / d)} %`;
}

// Errors never reached a verdict from BotShield, so they are left out. An
// attempt counts as an evasion whenever BotShield let it through, even if the
// login then failed on its own (wrong credentials): the bot beat the model.
function renderScores() {
  const s = state.scores;
  const evaded = s.success + s.failed;
  const decided = evaded + s.blocked;
  const share = (n) => (decided ? `${n} of ${decided} attempt${decided === 1 ? "" : "s"}` : "No attempts");
  $("scoreEvade").textContent = decided ? pct(evaded, decided) : "—";
  $("scoreBlock").textContent = decided ? pct(s.blocked, decided) : "—";
  $("scoreEvadeNote").textContent = share(evaded);
  $("scoreBlockNote").textContent = share(s.blocked);
}

function resetScores() {
  state.scores = newTally();
  renderScores();
}

/* ---------------- formatting ---------------- */
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function clock() {
  return new Date().toTimeString().slice(0, 8);
}

function fmtMs(ms) {
  if (!ms) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} s`;
}

function shortUrl(u) {
  try {
    const p = new URL(u);
    return p.host + (p.pathname === "/" ? "" : p.pathname);
  } catch {
    return u;
  }
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

/* ---------------- log ---------------- */
function appendRow(row) {
  const c = $("console");
  // Only follow the tail if the reader has not scrolled up to inspect a row.
  const pinned = c.scrollHeight - c.scrollTop - c.clientHeight < 48;
  c.appendChild(row);
  if (pinned) c.scrollTop = c.scrollHeight;
}

function verdictNode(o) {
  const v = el("span", "verdict");
  v.appendChild(el("i", `mark ${o.cls}`));
  v.appendChild(document.createTextNode(o.label));
  return v;
}

/* A free-text line. `html` may contain <b>; interpolated values must be escaped. */
function note(html, opts = {}) {
  const row = el("div", "row note" + (opts.error ? " is-error" : ""));
  row.appendChild(el("span", "time", clock()));
  if (opts.outcome) {
    row.classList.add("has-verdict");
    row.appendChild(verdictNode(opts.outcome));
  }
  const text = el("span", "text");
  text.innerHTML = html;
  row.appendChild(text);
  appendRow(row);
}

function logAttempt(a) {
  const row = el("div", "row");
  row.appendChild(el("span", "time", clock()));
  row.appendChild(verdictNode(classify(a)));
  row.appendChild(el("span", "", a.level || "—"));
  const user = el("span", "", a.username || "—");
  user.title = a.username || "";
  row.appendChild(user);
  const decision = el("span", "soft decision", a.decision || "—");
  decision.title = a.decision ? DECISION_HINTS[a.decision] || a.decision : NO_DECISION_HINT;
  row.appendChild(decision);
  row.appendChild(el("span", "num", fmtMs(a.elapsed_ms)));
  const sid = el("span", "soft", a.session_id ? a.session_id.slice(0, 8) : "—");
  if (a.session_id) sid.title = a.session_id;
  row.appendChild(sid);
  // The verdict and the decision column already say what happened; only an error needs its text.
  if (a.message && classify(a) === OUTCOMES.error) {
    row.appendChild(el("span", "detail", a.message));
  }
  appendRow(row);
}

function clearLog() {
  const c = $("console");
  c.querySelectorAll(".row").forEach((r) => r.remove());
}

/* ---------------- level picker ---------------- */
async function loadLevels() {
  try {
    const res = await fetch("/api/levels");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.levels = data.levels.map((l) => ({
      ...l,
      ready: l.status === "implemented",
      browser: l.browser !== undefined ? l.browser : BROWSER_LEVELS.has(l.level),
    }));
    $("metaWeb").textContent = shortUrl(data.defaults.web_url);
    $("metaWeb").title = data.defaults.web_url;
    $("metaApi").textContent = shortUrl(data.defaults.api_url);
    $("metaApi").title = data.defaults.api_url;

    renderLevels();
    const ready = state.levels.filter((l) => l.ready);
    $("levelCount").textContent = `${ready.length} of ${state.levels.length} available`;
    // Preselect the first runnable level for an immediate demo.
    if (ready.length) selectLevel(ready[0].level);
    setStatus("live", "Connected");
    note("Ready. Pick a level and launch an attempt.");
  } catch (e) {
    setStatus("down", "Offline");
    note(
      `Could not load the levels (${escapeHtml(e.message)}). ` +
        "Check that the Botlab server is running and reload the page.",
      { error: true, outcome: OUTCOMES.error }
    );
  }
}

function renderLevels() {
  const wrap = $("levels");
  wrap.innerHTML = "";
  state.levels.forEach((l) => {
    const btn = el("button", "level");
    btn.type = "button";
    btn.setAttribute("role", "radio");
    btn.setAttribute("aria-checked", "false");
    btn.tabIndex = -1;
    btn.dataset.level = l.level;
    if (l.description) btn.title = l.description;
    if (!l.ready) btn.setAttribute("aria-disabled", "true");
    btn.appendChild(el("span", "level-id", l.level));
    const name = el("span", "level-name", l.name);
    const tag = !l.ready ? "Pending" : l.browser ? "Browser" : "";
    if (tag) {
      name.appendChild(document.createTextNode(" "));
      name.appendChild(el("span", "level-tag", tag));
    }
    btn.appendChild(name);
    btn.addEventListener("click", () => {
      if (l.ready) selectLevel(l.level);
    });
    wrap.appendChild(btn);
  });
  const first = wrap.querySelector('.level:not([aria-disabled="true"])');
  if (first) first.tabIndex = 0;
}

function selectLevel(level) {
  const info = state.levels.find((l) => l.level === level);
  if (!info) return;
  state.level = level;
  document.querySelectorAll(".level").forEach((b) => {
    const on = b.dataset.level === level;
    b.setAttribute("aria-checked", String(on));
    if (!b.hasAttribute("aria-disabled")) b.tabIndex = on ? 0 : -1;
  });
  $("launchTarget").textContent = info.level;

  $("headedToggle").classList.toggle("disabled", !info.browser);
  $("headed").disabled = !info.browser;
  if (!info.browser) $("headed").checked = false;

  // Each of these options belongs to a single level; elsewhere it is switched off.
  const usesToken = level === TOKEN_LEVEL;
  $("tokenMode").disabled = !usesToken;
  $("tokenField").classList.toggle("is-off", !usesToken);
  const usesTelemetry = level === TELEMETRY_LEVEL;
  $("telemetryMode").disabled = !usesTelemetry;
  $("telemetryField").classList.toggle("is-off", !usesTelemetry);
  syncRailFade();
}

// Arrow keys move through the radio group, skipping levels that cannot run.
$("levels").addEventListener("keydown", (e) => {
  const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
  if (!step) return;
  const items = [...document.querySelectorAll('.level:not([aria-disabled="true"])')];
  const i = items.indexOf(document.activeElement);
  if (i < 0) return;
  e.preventDefault();
  const next = items[(i + step + items.length) % items.length];
  selectLevel(next.dataset.level);
  next.focus();
});

/* ---------------- status indicator ---------------- */
function setStatus(mode, text) {
  $("statusDot").className = "status-dot" + (mode ? " " + mode : "");
  $("statusText").textContent = text;
}

/* ---------------- request payloads ---------------- */
function basePayload() {
  const seedRaw = $("seed").value.trim();
  return {
    level: state.level,
    // The server rejects a token mode for any level other than L0a.
    token_mode: state.level === TOKEN_LEVEL ? $("tokenMode").value : null,
    telemetry_mode: $("telemetryMode").value,
    speed_factor: parseFloat($("speedFactor").value) || 1.0,
    seed: seedRaw === "" ? null : parseInt(seedRaw, 10),
    headed: $("headed").checked,
    // One "user:pass" pair is a single attempt, several are a campaign; the
    // server tells them apart.
    credentials: $("credentials").value.trim(),
    delay_min: 0,
    delay_max: 0,
  };
}

function setRunning(on, label) {
  state.running = on;
  $("btnRun").classList.toggle("hidden", on);
  $("btnStop").classList.toggle("hidden", !on);
  setStatus(on ? "busy" : "live", on ? label || "Running…" : "Connected");
  $("consoleTag").textContent = on ? "Receiving results…" : "";
}

function postJson(url, payload) {
  const controller = new AbortController();
  state.controller = controller;
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: controller.signal,
  });
}

/* ---------------- SSE stream reader ---------------- */
async function streamSSE(url, payload, onEvent) {
  const res = await postJson(url, payload);
  if (!res.ok || !res.body) throw new Error(`the server returned HTTP ${res.status}`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop();
    for (const frame of frames) {
      let event = "message";
      let data = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) onEvent(event, JSON.parse(data));
    }
  }
}

function streamFailed(e) {
  if (e.name === "AbortError") return;
  note(`The connection to the server was lost: ${escapeHtml(e.message)}`, {
    error: true,
    outcome: OUTCOMES.error,
  });
}

/* ---------------- run ---------------- */
async function runAttempt() {
  if (!guard()) return;
  const p = basePayload();
  setRunning(true, "Launching…");
  // Tallied here rather than taken from the server, whose "failed" total mixes
  // BotShield blocks with logins that failed for other reasons.
  const tally = newTally();
  try {
    await streamSSE("/api/run", p, (event, d) => {
      if (event === "start") {
        const campaign = d.mode === "campaign";
        setStatus("busy", campaign ? "Campaign in progress…" : "Launching attempt…");
        note(
          campaign
            ? `Campaign <b>${escapeHtml(d.level)}</b> started with <b>${d.total}</b> credentials.`
            : `Launching one <b>${escapeHtml(d.level)}</b> attempt.`
        );
      } else if (event === "attempt") {
        const stat = classify(d).stat;
        tally[stat] += 1;
        state.scores[stat] += 1;
        renderScores();
        logAttempt(d);
      } else if (event === "done" && d.mode === "campaign") {
        note(
          `Campaign finished in ${fmtMs(d.duration_ms)}: <b>${tally.success}</b> passed, ` +
            `<b>${tally.failed}</b> with a failed login, <b>${tally.blocked}</b> blocked, ` +
            `<b>${tally.errors}</b> errors.`
        );
      } else if (event === "error") {
        note(escapeHtml(d.message), { error: true, outcome: OUTCOMES.error });
      }
    });
  } catch (e) {
    streamFailed(e);
  } finally {
    setRunning(false);
  }
}

/* ---------------- controls ---------------- */
function guard() {
  if (state.running) return false;
  if (!state.level) {
    note("Pick an attack level before launching.", { error: true, outcome: OUTCOMES.error });
    return false;
  }
  if (!$("credentials").value.trim()) {
    note("Enter at least one user:password pair in Credentials.", { error: true, outcome: OUTCOMES.error });
    $("credentials").focus();
    return false;
  }
  return true;
}

function stopRun() {
  if (state.controller) state.controller.abort();
  setRunning(false);
  note("Stopped. An attempt that was already running may still finish on the server.");
}

/* ---------------- theme ---------------- */
function currentTheme() {
  const set = document.documentElement.dataset.theme;
  if (set) return set;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function syncThemeButton() {
  $("btnTheme").setAttribute(
    "aria-label",
    currentTheme() === "dark" ? "Switch to light theme" : "Switch to dark theme"
  );
  $("btnTheme").title = $("btnTheme").getAttribute("aria-label");
}

$("btnTheme").addEventListener("click", () => {
  const next = currentTheme() === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem("botlab-theme", next);
  } catch (e) {
    /* storage unavailable: the choice just lasts for this page view */
  }
  syncThemeButton();
});

/* ---------------- intro ---------------- */
const INTRO_SOURCES = [
  ["/static/intro.webm", "video/webm"],
  ["/static/intro.mp4", "video/mp4"],
];

// Plays the logo animation over the whole page, then fades back to the dashboard.
// Any click or key skips it, and so does a browser that cannot play the video.
function playIntro() {
  const root = document.documentElement;
  const box = $("intro");
  if (box.querySelector("video")) return;

  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  INTRO_SOURCES.forEach(([src, type]) => {
    const source = document.createElement("source");
    source.src = src;
    source.type = type;
    video.appendChild(source);
  });

  let done = false;
  const finish = () => {
    if (done) return;
    done = true;
    clearTimeout(stalled);
    document.removeEventListener("keydown", onKey);
    box.removeEventListener("click", finish);
    box.classList.add("leaving");
    setTimeout(() => {
      video.remove();
      root.classList.remove("intro-on");
      box.classList.remove("leaving");
      box.setAttribute("aria-hidden", "true");
    }, 600);
  };
  const onKey = (e) => {
    if (["Escape", "Enter", " "].includes(e.key)) {
      e.preventDefault();
      finish();
    }
  };
  // Never leave a black screen in front of the dashboard if playback does not start.
  const stalled = setTimeout(() => {
    if (video.currentTime === 0) finish();
  }, 4000);

  video.addEventListener("ended", finish);
  video.lastElementChild.addEventListener("error", finish);
  box.addEventListener("click", finish);
  document.addEventListener("keydown", onKey);

  box.classList.remove("leaving");
  box.setAttribute("aria-hidden", "false");
  root.classList.add("intro-on");
  box.prepend(video);
  $("introSkip").focus({ preventScroll: true });
  video.play().catch(finish);
}

// Only on request: clicking the logo in the top bar.
$("btnIntro").addEventListener("click", playIntro);

/* ---------------- wiring ---------------- */
$("btnRun").addEventListener("click", runAttempt);
$("btnStop").addEventListener("click", stopRun);
$("btnClear").addEventListener("click", () => {
  clearLog();
  resetScores();
  note("Log cleared. Rates have been reset.");
});

/* ---------------- rail scrollbar ---------------- */
// Positions the custom scrollbar thumb and the bottom fade of the rail.
function syncRailFade() {
  const sc = document.querySelector(".rail-scroll");
  const bar = $("railBar");
  const thumb = $("railThumb");
  const overflow = sc.scrollHeight - sc.clientHeight;
  bar.classList.toggle("hidden", overflow < 2);
  document.querySelector(".rail").classList.toggle("at-end", overflow - sc.scrollTop < 8);
  if (overflow < 2) return;
  const track = bar.clientHeight;
  const size = Math.max(32, (track * sc.clientHeight) / sc.scrollHeight);
  thumb.style.height = `${size}px`;
  thumb.style.top = `${((track - size) * sc.scrollTop) / overflow}px`;
}

(function wireRailBar() {
  const sc = document.querySelector(".rail-scroll");
  const bar = $("railBar");
  const thumb = $("railThumb");
  let drag = null;

  sc.addEventListener("scroll", syncRailFade, { passive: true });
  window.addEventListener("resize", syncRailFade);
  new ResizeObserver(syncRailFade).observe(sc);

  thumb.addEventListener("pointerdown", (e) => {
    drag = { y: e.clientY, top: sc.scrollTop };
    thumb.setPointerCapture(e.pointerId);
    thumb.classList.add("dragging");
    e.preventDefault();
  });
  thumb.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const travel = bar.clientHeight - thumb.offsetHeight;
    if (travel > 0) sc.scrollTop = drag.top + ((e.clientY - drag.y) * (sc.scrollHeight - sc.clientHeight)) / travel;
  });
  const end = () => {
    drag = null;
    thumb.classList.remove("dragging");
  };
  thumb.addEventListener("pointerup", end);
  thumb.addEventListener("pointercancel", end);

  // Clicking the track scrolls one page toward the click.
  bar.addEventListener("pointerdown", (e) => {
    if (e.target !== bar) return;
    const above = e.clientY < thumb.getBoundingClientRect().top;
    sc.scrollBy({ top: (above ? -1 : 1) * sc.clientHeight * 0.9, behavior: "smooth" });
  });
})();

syncThemeButton();
syncRailFade();
loadLevels();
