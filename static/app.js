"use strict";
/* FYP NutriTracker front end: plain JavaScript, no frameworks. */

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const r1 = (n) => Math.round(n * 10) / 10;

const S = { me: null, options: null, foods: [], foodMap: {}, scan: null, scanToken: 0 };

/* ---------- icons ---------- */
const ICONS = {
  home: '<path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-7 8-7s8 3 8 7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.8"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="M21 16l-5-5-8 9"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  flip: '<path d="M4 8h12l-3-3M20 16H8l3 3"/>',
  history: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  drop: '<path d="M12 3s6 6.2 6 10.5a6 6 0 0 1-12 0C6 9.2 12 3 12 3z"/>',
  minus: '<path d="M5 12h14"/>',
  scale: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M8 11a4 4 0 0 1 8 0z"/><path d="M12 11l2-2"/>',
  chart: '<path d="M4 20V11M10 20V4M16 20v-6M22 20H2"/>',
  chev: '<path d="M9 5l7 7-7 7"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  down: '<path d="M12 4v11M7 11l5 5 5-5M4 20h16"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19"/>',
};
const ic = (n, size = 22) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[n]}</svg>`;

/* ---------- helpers ---------- */
let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2200);
}

async function api(path, opts = {}) {
  const r = await fetch("/api" + path, { credentials: "same-origin", ...opts });
  let data = null;
  try { data = await r.json(); } catch (e) { /* no body */ }
  if (!r.ok) {
    let msg = "Something went wrong";
    if (data && typeof data.detail === "string") msg = data.detail;
    else if (data && Array.isArray(data.detail)) msg = "Please check the values you entered";
    const err = new Error(msg);
    err.status = r.status;
    throw err;
  }
  return data;
}
const post = (p, body) => api(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function getTheme() { try { return localStorage.getItem("theme") || "light"; } catch (e) { return "light"; } }
function setTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  try { localStorage.setItem("theme", t); } catch (e) { /* ignore */ }
  const m = document.querySelector('meta[name="theme-color"]');
  if (m) m.setAttribute("content", t === "dark" ? "#09100C" : "#F5F8F6");
}

function app(html) { $("#app").innerHTML = html; window.scrollTo(0, 0); }
function closePicker() { const p = $("#overlay2"); p.classList.remove("show"); p.innerHTML = ""; p.onclick = null; }
function closeOverlay() {
  stopCamera(); closePicker();
  const o = $("#overlay"); o.classList.remove("show"); o.innerHTML = ""; o.onclick = null;
}
function cancelScan() {
  S.scanToken++;
  if (S.scan && S.scan.url) URL.revokeObjectURL(S.scan.url);
  S.scan = null;
  closeOverlay();
}
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if ($("#overlay2").classList.contains("show")) closePicker();
  else if ($("#overlay").classList.contains("show")) cancelScan();
});

function tabs(active) {
  return `<nav class="tabs">
    <button class="t ${active === "home" ? "on" : ""}" data-go="home">${ic("home")}<span>Home</span></button>
    <button class="t ${active === "progress" ? "on" : ""}" data-go="progress">${ic("chart")}<span>Progress</span></button>
    <button class="t ${active === "profile" ? "on" : ""}" data-go="profile">${ic("user")}<span>Profile</span></button>
    <button class="fab" data-act="add" aria-label="Add food">${ic("plus", 28)}</button>
  </nav>`;
}

const CAT_COLOR = {
  "Severely underweight": "#4F8FD6", "Underweight": "#4F8FD6", "Normal weight": "#2E9E5B",
  "Overweight": "#E0A52E", "Obese": "#E0663A", "Severely obese": "#C0392B",
};

function ringSvg(eaten, target) {
  const r = 54, circ = 2 * Math.PI * r;
  const pct = target ? Math.min(eaten / target, 1) : 0;
  const color = eaten <= target ? "var(--ring-fill)" : "var(--ring-over)";
  return `<svg class="ring" viewBox="0 0 140 140">
    <circle cx="70" cy="70" r="${r}" fill="none" stroke="var(--ring-track)" stroke-width="13"/>
    <circle class="arc" cx="70" cy="70" r="${r}" fill="none" stroke="${color}" stroke-width="13" stroke-linecap="round"
      stroke-dasharray="${(pct * circ).toFixed(1)} ${circ.toFixed(1)}" transform="rotate(-90 70 70)"/>
    <text x="70" y="68" text-anchor="middle" font-size="27" font-weight="750">${Math.round(eaten)}</text>
    <text x="70" y="85" text-anchor="middle" font-size="9.5" opacity=".65">of ${target} kcal</text>
  </svg>`;
}

function macroBlock(p, c, f) {
  const kp = p * 4, kc = c * 4, kf = f * 9, tot = kp + kc + kf;
  if (tot <= 0) return "";
  const parts = [["Protein", p, kp, "#2E9E5B"], ["Carbs", c, kc, "#F2B84B"], ["Fat", f, kf, "#E0663A"]];
  return `<div class="mbar">${parts.map(([, , k, col]) => `<div style="width:${(k / tot) * 100}%;background:${col}"></div>`).join("")}</div>
    <div class="mlegend">${parts.map(([n, g, k, col]) =>
      `<span><span class="dot" style="background:${col}"></span>${n} ${Math.round(g)} g · ${Math.round((k / tot) * 100)}%</span>`).join("")}</div>`;
}

/* ---------- boot / routing ---------- */
async function boot() {
  setTheme(getTheme());
  wireInputs();
  try {
    S.options = await api("/options");
    S.foods = await api("/foods");
    S.foodMap = Object.fromEntries(S.foods.map((f) => [f.food, f]));
  } catch (e) { toast("Could not reach the server"); }
  await refreshMe();
  route();
}
async function refreshMe() {
  try { S.me = await api("/me"); } catch (e) { S.me = null; }
}
function route(view, arg) {
  S.view = view; S.arg = arg;
  closeOverlay();
  if (!S.me) return renderAuth("signin");
  if (!S.me.profile) return renderProfile(true);
  if (view === "profile") return renderProfile(false);
  if (view === "progress" || view === "history") return renderProgress();
  if (view === "weight") return renderWeight();
  if (view === "day") return renderDay(arg);
  return renderHome();
}

/* ---------- auth ---------- */
function renderAuth(mode) {
  const signup = mode === "signup";
  app(`<div class="screen noTabs auth">
    <img class="logo" src="/icon.svg" alt="">
    <h1>FYP NutriTracker</h1>
    <p class="sub">Snap your food. Know your nutrition.</p>
    <div class="seg">
      <button data-mode="signin" class="${signup ? "" : "on"}">Sign in</button>
      <button data-mode="signup" class="${signup ? "on" : ""}">Sign up</button>
    </div>
    <form id="authForm" autocomplete="on">
      <label class="f"><span>Username</span><input type="text" id="u" autocomplete="username" autocapitalize="none" required></label>
      <label class="f"><span>Password</span><input type="password" id="p" autocomplete="${signup ? "new-password" : "current-password"}" required></label>
      ${signup ? `<label class="f"><span>Confirm password</span><input type="password" id="p2" autocomplete="new-password" required></label>` : ""}
      <div class="err" id="err"></div>
      <button class="btn" type="submit">${signup ? "Create account" : "Sign in"}</button>
    </form>
  </div>`);
  $("#app").querySelectorAll("[data-mode]").forEach((b) => (b.onclick = () => renderAuth(b.dataset.mode)));
  $("#authForm").onsubmit = async (e) => {
    e.preventDefault();
    const err = $("#err"); err.textContent = "";
    const u = $("#u").value, p = $("#p").value;
    if (signup && p !== $("#p2").value) { err.textContent = "Passwords do not match."; return; }
    const btn = e.target.querySelector("button[type=submit]"); btn.disabled = true;
    try {
      await post(signup ? "/signup" : "/login", { username: u, password: p });
      await refreshMe();
      route();
    } catch (ex) { err.textContent = ex.message; btn.disabled = false; }
  };
}

/* ---------- profile ---------- */
function renderProfile(first) {
  const p = (S.me && S.me.profile) || {};
  const opt = (list, cur) => list.map((x) => `<option ${x === cur ? "selected" : ""}>${esc(x)}</option>`).join("");
  const dark = getTheme() === "dark";
  app(`<div class="screen ${first ? "noTabs" : ""}">
    <div class="hdr"><div><h1>${first ? "Set up your profile" : "Profile"}</h1>
      <p class="sub">${first ? "We use this to work out your BMI and daily calorie target." : esc(S.me.username)}</p></div></div>
    <form id="pf" class="card">
      <label class="f"><span>Sex (needed for the BMR formula)</span>
        <select id="sex">${opt(["Male", "Female"], p.sex)}</select></label>
      <div class="grid2">
        <label class="f"><span>Age</span><input type="number" id="age" inputmode="numeric" min="10" max="100" value="${p.age || ""}" required></label>
        <label class="f"><span>Height (cm)</span><input type="number" id="h" inputmode="decimal" step="0.5" value="${p.height_cm || ""}" required></label>
      </div>
      <label class="f"><span>Weight (kg)</span><input type="number" id="w" inputmode="decimal" step="0.1" value="${p.weight_kg || ""}" required></label>
      <label class="f"><span>Activity level</span><select id="act">${opt(S.options.activity, p.activity)}</select></label>
      <label class="f"><span>Goal</span><select id="goal">${opt(S.options.goals, p.goal || S.options.goals[1])}</select></label>
      <div class="err" id="err"></div>
      <button class="btn" type="submit">${first ? "Continue" : "Save changes"}</button>
    </form>
    ${first ? "" : `
    <div class="card"><h3>Daily calorie target</h3><div class="row">
      <div class="sp"><div class="stat-big">${S.me.stats.target}<small style="font-size:.9rem;font-weight:600;color:var(--muted)"> kcal</small></div>
        <div class="sub">${S.me.stats.custom ? `Custom · calculated is ${S.me.stats.calculated}` : "Calculated from your profile and goal"}</div></div>
      <button class="btn sm" type="button" id="tEdit" style="width:auto">Edit</button></div></div>
    <div class="card"><h3>Appearance</h3>
      <div class="seg" style="margin:0">
        <button data-theme="light" class="${dark ? "" : "on"}">${ic("sun", 18)} Light</button>
        <button data-theme="dark" class="${dark ? "on" : ""}">${ic("moon", 18)} Dark</button>
      </div></div>
    <div class="card setcard"><h3>Account</h3>
      <button class="setrow" id="sUser"><span class="ico">${ic("user", 20)}</span><span class="sp">Change username<small>${esc(S.me.username)}</small></span>${ic("chev", 18)}</button>
      <button class="setrow" id="sPass"><span class="ico">${ic("lock", 20)}</span><span class="sp">Change password<small>Signs you out on other devices</small></span>${ic("chev", 18)}</button>
      <a class="setrow" href="/api/export?what=meals" download><span class="ico">${ic("down", 20)}</span><span class="sp">Download my meals<small>CSV file</small></span>${ic("chev", 18)}</a>
      <a class="setrow" href="/api/export?what=weights" download><span class="ico">${ic("down", 20)}</span><span class="sp">Download my weight log<small>CSV file</small></span>${ic("chev", 18)}</a>
    </div>
    <button class="btn ghost signout" id="out">Sign out</button>
    <button class="link dangerlink" id="sDel">Delete my account</button>`}
    ${first ? `<button class="link" id="out" style="width:100%">Sign out</button>` : ""}
  </div>${first ? "" : tabs("profile")}`);

  $("#pf").onsubmit = async (e) => {
    e.preventDefault();
    const err = $("#err"); err.textContent = "";
    try {
      await post("/profile", {
        sex: $("#sex").value, age: parseInt($("#age").value, 10), height_cm: parseFloat($("#h").value),
        weight_kg: parseFloat($("#w").value), activity: $("#act").value, goal: $("#goal").value,
      });
      await refreshMe();
      route();
    } catch (ex) { err.textContent = ex.message; }
  };
  $("#out").onclick = async () => { try { await api("/logout", { method: "POST" }); } catch (e) { /* ignore */ } S.me = null; route(); };
  $("#app").querySelectorAll("[data-theme]").forEach((b) => (b.onclick = () => { setTheme(b.dataset.theme); renderProfile(false); }));
  if (!first) {
    $("#tEdit").onclick = openTargetSheet;
    $("#sUser").onclick = openUsernameSheet;
    $("#sPass").onclick = openPasswordSheet;
    $("#sDel").onclick = openDeleteSheet;
  }
  wireTabs();
}

/* ---------- account sheets ---------- */
function fieldHtml(id, label, type = "text", extra = "") {
  return `<label class="f"><span>${label}</span><input type="${type}" id="${id}" ${extra}></label>`;
}
function sheetForm(title, fields, buttonLabel, onSubmit, danger = false, intro = "") {
  openSheet(title, `${intro ? `<p class="sub" style="margin-bottom:14px">${intro}</p>` : ""}
    <form id="sf" autocomplete="off">${fields}<div class="err" id="serr"></div>
    <button class="btn ${danger ? "dangerfill" : ""}" type="submit">${buttonLabel}</button></form>`);
  $("#sf").onsubmit = async (e) => {
    e.preventDefault();
    $("#serr").textContent = "";
    try { await onSubmit(); } catch (ex) { $("#serr").textContent = ex.message; }
  };
  setTimeout(() => { const f = $("#sf input"); if (f) f.focus(); }, 60);
}
function openUsernameSheet() {
  sheetForm("Change username",
    fieldHtml("nu", "New username", "text", 'autocapitalize="none" autocomplete="off"') + fieldHtml("pw", "Your password", "password", 'autocomplete="current-password"'),
    "Save username", async () => {
      await post("/account/username", { new: $("#nu").value, password: $("#pw").value });
      await refreshMe(); route("profile"); toast("Username changed ✓");
    }, false, "Letters, numbers, dot, dash or underscore. Your meals and history stay with you.");
}
function openPasswordSheet() {
  sheetForm("Change password",
    fieldHtml("cp", "Current password", "password", 'autocomplete="current-password"') +
    fieldHtml("np", "New password (6+ characters)", "password", 'autocomplete="new-password"') +
    fieldHtml("np2", "Repeat new password", "password", 'autocomplete="new-password"'),
    "Save password", async () => {
      if ($("#np").value !== $("#np2").value) throw new Error("The new passwords do not match");
      await post("/account/password", { current: $("#cp").value, new: $("#np").value });
      closeOverlay(); toast("Password changed ✓");
    });
}
function openDeleteSheet() {
  sheetForm("Delete account",
    fieldHtml("dp", "Your password", "password", 'autocomplete="current-password"'),
    "Delete everything", async () => {
      if (!confirm("This permanently deletes your account, meals, weight and water history. Continue?")) return;
      await post("/account/delete", { password: $("#dp").value });
      S.me = null; closeOverlay(); route(); toast("Account deleted");
    }, true, "This permanently deletes your profile, meals, photos, weight and water history. It cannot be undone.");
}

/* ---------- home ---------- */
function renderHome() {
  const m = S.me, st = m.stats, t = m.today;
  const left = st.target - t.eaten;
  const dayNames = ["S", "M", "T", "W", "T", "F", "S"];
  const maxK = Math.max(st.target * 1.15, ...m.week.map((d) => d.kcal), 1);
  const cols = m.week.map((d) => {
    const h = d.kcal ? Math.max((d.kcal / maxK) * 100, 4) : 4;
    const cls = d.kcal === 0 ? "zero" : d.kcal > st.target ? "over" : "";
    return `<div class="col"><div class="bar ${cls}" style="height:${h}%" title="${d.kcal} kcal"></div></div>`;
  }).join("");
  const labels = m.week.map((d, i) => {
    const dt = new Date(d.day + "T00:00:00");
    return `<div class="d ${i === m.week.length - 1 ? "today" : ""}">${dayNames[dt.getDay()]}</div>`;
  }).join("");
  const tline = (st.target / maxK) * 100;

  const meals = t.meals.length
    ? mealGroups(t.meals)
    : `<div class="empty"><div class="big">🥗</div>No meals logged today yet.<br>Tap the green + to add your first one.</div>`;

  app(`<div class="screen">
    <div class="hdr"><div><h1>Hi, ${esc(m.username)} 👋</h1>
      <p class="sub">${new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}</p></div></div>

    <div class="card hero"><div class="ring-wrap">${ringSvg(t.eaten, st.target)}
      <div style="margin-top:6px;font-weight:650;${left < 0 ? "color:var(--ring-over)" : ""}">
        ${left >= 0 ? `${Math.round(left)} kcal left today` : `${Math.round(-left)} kcal over your target`}</div>
      <div class="sub">Weekly target ${st.weekly.toLocaleString()} kcal${st.custom ? " · custom" : ""}</div>
      <button class="herolink" id="tEdit">Edit daily target</button></div></div>

    <div class="card"><div class="row">
      <div class="sp"><div class="stat-big">${st.bmi}</div><div class="stat-lbl">BMI</div></div>
      <div style="text-align:right"><span class="chip" style="background:${CAT_COLOR[st.category]}22;color:${CAT_COLOR[st.category]}">${st.category}</span>
        <div class="stat-lbl" style="margin-top:8px">${esc(m.profile.goal)}</div></div></div></div>

    <div class="card" id="waterCard">${waterCard(m.water, true)}</div>

    <div class="card" id="weightCard">${weightCard(m.weight, m.profile.weight_kg)}</div>

    ${t.meals.length ? `<div class="card"><h3>Macros today</h3>${macroBlock(t.protein, t.carbs, t.fat)}</div>` : ""}

    <div class="card"><h3>Last 7 days</h3>
      <div class="week">${cols}<div class="tline" style="bottom:${tline}%"></div></div>
      <div class="weeklbl">${labels}</div>
      <div class="sub" style="margin-top:8px">Dashed line = daily target</div></div>

    <div class="card"><h3>Today's meals</h3>${meals}</div>
  </div>${tabs("home")}`);

  wireMealDelete(async () => { await refreshMe(); renderHome(); });
  wireWater();
  const wl = $("#wLog"); if (wl) wl.onclick = openWeightSheet;
  $("#tEdit").onclick = openTargetSheet;
  wireTabs();
}

function openTargetSheet() {
  const st = S.me.stats;
  let v = st.target;
  openSheet("Daily calorie target", `
    <div class="stepper"><button id="tMinus" type="button">−</button>
      <div class="stepval"><input type="number" id="tv" inputmode="numeric" min="1000" max="5000" step="50" style="text-align:center;font-weight:750;font-size:1.5rem"><small>kcal per day</small></div>
      <button id="tPlus" type="button">+</button></div>
    <p class="sub" style="text-align:center;margin:10px 0 6px">Calculated for you: <b>${st.calculated} kcal</b> (from your profile, activity and goal).</p>
    <p class="warn" id="tWarn"></p>
    <button class="btn" id="tSave">Save target</button>
    ${st.custom ? `<button class="btn ghost" id="tReset" style="margin-top:10px">Use calculated (${st.calculated})</button>` : ""}`);
  const inp = $("#tv"), warn = $("#tWarn");
  const paint = () => {
    const n = parseInt(inp.value, 10);
    warn.textContent = n && n < st.floor ? `Below ${st.floor} kcal a day is not recommended without advice from a doctor or dietitian.` : "";
  };
  inp.value = v; paint();
  inp.oninput = paint;
  $("#tMinus").onclick = () => { inp.value = Math.max(1000, (parseInt(inp.value, 10) || v) - 50); paint(); };
  $("#tPlus").onclick = () => { inp.value = Math.min(5000, (parseInt(inp.value, 10) || v) + 50); paint(); };
  const save = async (val) => {
    try { await post("/target", { kcal: val }); await refreshMe(); route(S.view, S.arg); toast("Calorie target saved ✓"); }
    catch (e) { toast(e.message); }
  };
  $("#tSave").onclick = () => {
    const n = parseInt(inp.value, 10);
    if (!(n >= 1000 && n <= 5000)) return toast("Enter a target between 1000 and 5000 kcal");
    save(n);
  };
  const r = $("#tReset"); if (r) r.onclick = () => save(null);
}

/* ---------- meals grouped by type, water card ---------- */
function mealRow(x, deletable) {
  S.mealIndex = S.mealIndex || {}; S.mealIndex[x.id] = x;
  return `<div class="meal ${deletable ? "editable" : ""}">
    ${x.has_photo ? `<img class="thumb" src="/api/meal/${x.id}/photo" alt="">` : `<div class="thumb">🍽️</div>`}
    <div class="sp" ${deletable ? `data-edit="${x.id}"` : ""}><div class="name">${esc(x.label)}</div><div class="sub">${esc(x.ts)} · ${Math.round(x.grams)} g</div></div>
    <div class="kcal">${Math.round(x.kcal)} kcal</div>
    ${deletable ? `<button class="pen-btn" data-edit="${x.id}" aria-label="Edit meal">${ic("edit", 16)}</button>` : ""}
    ${deletable ? `<button class="x-btn" data-del="${x.id}" aria-label="Remove">${ic("x", 16)}</button>` : ""}
  </div>`;
}
function mealGroups(meals, deletable = true) {
  const order = S.options.meal_types;
  return order.map((type) => {
    const list = meals.filter((m) => m.meal_type === type);
    if (!list.length) return "";
    const k = Math.round(list.reduce((a, m) => a + m.kcal, 0));
    return `<div class="mgroup"><div class="mg-h"><span>${type}</span><span>${k} kcal</span></div>${list.map((m) => mealRow(m, deletable)).join("")}</div>`;
  }).join("");
}
function localISODate(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function localHHMM(d = new Date()) { return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; }
function mealTypeForHour(h) { return h < 11 ? "Breakfast" : h < 15 ? "Lunch" : h < 18 ? "Snack" : "Dinner"; }

function openMealEdit(m, after) {
  const e = { food: m.food, grams: Math.round(m.grams), mtype: m.meal_type, day: m.day || localISODate(), time: m.ts };
  const draw = () => {
    const f = S.foodMap[e.food];
    const kcal = Math.round((f.kcal * e.grams) / 100);
    openSheet("Edit meal", `
      <div class="card"><div class="efood"><div><div class="sub">Food</div><b>${esc(f.label)}</b></div>
        <button class="btn ghost" id="eFood" type="button" style="width:auto;padding:0 16px">Change food</button></div></div>
      <div class="card"><h3>Meal</h3><div class="chips" style="margin-top:0">${S.options.meal_types.map((t) => `<button class="chipbtn ${e.mtype === t ? "on" : ""}" data-emt="${t}" type="button">${t}</button>`).join("")}</div></div>
      <div class="card"><h3>Portion</h3>
        <div class="stepper"><button id="eMinus" type="button">−</button><input type="number" id="eGrams" inputmode="numeric" min="1" max="5000" value="${e.grams}"><button id="ePlus" type="button">+</button></div>
        <p class="esum" id="eSum">${e.grams} g · about ${kcal} kcal</p></div>
      <div class="card"><h3>When you ate it</h3>
        <div class="when"><label>Date<input type="date" id="eDay" value="${e.day}" max="${localISODate()}"></label>
        <label>Time<input type="time" id="eTime" value="${e.time}"></label></div></div>
      <div class="err" id="serr"></div>
      <button class="btn" id="eSave" type="button">Save changes</button>
      <button class="link dangerlink" id="eDel" type="button">Delete this meal</button>`);
    const sum = () => {
      const k = Math.round((S.foodMap[e.food].kcal * e.grams) / 100);
      $("#eSum").textContent = `${e.grams} g · about ${k} kcal`;
      $("#eSave").disabled = !(e.grams >= 1 && e.grams <= 5000);
    };
    $("#eFood").onclick = () => openFoodPicker((food) => { e.food = food; draw(); });
    $("#overlay").querySelectorAll("[data-emt]").forEach((b) => (b.onclick = () => { e.mtype = b.dataset.emt; draw(); }));
    const gi = $("#eGrams");
    gi.oninput = () => { e.grams = Math.max(0, parseFloat(gi.value) || 0); sum(); };
    $("#eMinus").onclick = () => { e.grams = Math.max(10, Math.round(e.grams / 10) * 10 - 10); gi.value = e.grams; sum(); };
    $("#ePlus").onclick = () => { e.grams = Math.min(5000, Math.round(e.grams / 10) * 10 + 10); gi.value = e.grams; sum(); };
    $("#eDay").onchange = () => { if ($("#eDay").value) e.day = $("#eDay").value; };
    $("#eTime").onchange = () => { if ($("#eTime").value) e.time = $("#eTime").value; };
    $("#eSave").onclick = async () => {
      $("#serr").textContent = "";
      try {
        await api("/meal/" + m.id, { method: "PATCH", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ food: e.food, grams: e.grams, meal_type: e.mtype, day: e.day, time: e.time }) });
        closeOverlay(); await after(); toast("Meal updated ✓");
      } catch (ex) { $("#serr").textContent = ex.message; }
    };
    $("#eDel").onclick = async () => {
      if (!confirm("Remove this meal?")) return;
      try { await api("/meal/" + m.id, { method: "DELETE" }); closeOverlay(); await after(); } catch (ex) { toast(ex.message); }
    };
  };
  draw();
}
function wireMealDelete(after) {
  $("#app").querySelectorAll("[data-edit]").forEach((b) => (b.onclick = () => {
    const m = (S.mealIndex || {})[b.dataset.edit];
    if (m) openMealEdit(m, after);
  }));
  $("#app").querySelectorAll("[data-del]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Remove this meal?")) return;
    try { await api("/meal/" + b.dataset.del, { method: "DELETE" }); await after(); } catch (e) { toast(e.message); }
  }));
}

function waterCard(w, editable) {
  const shown = Math.max(w.goal, w.glasses);
  const drops = Array.from({ length: shown }, (_, i) =>
    `<span class="drop ${i < w.glasses ? "on" : ""}">${ic("drop", 20)}</span>`).join("");
  const ml = w.glasses * w.glass_ml;
  return `<h3>Water</h3>
    <div class="row">
      <div class="sp"><div class="stat-big" style="font-size:1.5rem">${w.glasses} <span class="sub" style="font-size:.95rem">of ${w.goal} glasses</span></div>
        <div class="sub">${(ml / 1000).toFixed(2).replace(/0$/, "")} L of ${((w.goal * w.glass_ml) / 1000).toFixed(1)} L${w.glasses >= w.goal ? " · goal reached 🎉" : ""}</div></div>
      ${editable ? `<button class="icon-btn" id="wMinus" aria-label="Remove a glass" ${w.glasses ? "" : "disabled"}>${ic("minus", 20)}</button>
      <button class="icon-btn wplus" id="wPlus" aria-label="Add a glass">${ic("plus", 20)}</button>` : ""}
    </div>
    <div class="drops">${drops}</div>
    ${editable ? `<button class="link" id="wGoal">Edit goal${w.custom ? " · custom" : ""}</button>` : ""}`;
}
/* health score helpers */
const hsClass = (s) => (s >= 75 ? "great" : s >= 55 ? "good" : s >= 35 ? "mod" : "low");
const hsLabel = (s) => (s >= 75 ? "Great choice" : s >= 55 ? "Good" : s >= 35 ? "Fine in moderation" : "Occasional treat");
const hsBadge = (s) => (s == null ? "" : `<span class="hs ${hsClass(s)}" title="Health score ${s}/100">${s}</span>`);

function weightCard(w, profileKg) {
  const kg = w ? w.kg : profileKg;
  let note = "Log again later to see your trend";
  if (w && w.change_30d !== null) {
    note = w.change_30d === 0 ? "No change in the last 30 days"
      : `${w.change_30d > 0 ? "+" : "−"}${Math.abs(w.change_30d)} kg in the last 30 days`;
  }
  return `<h3>Weight</h3>
    <div class="row"><div class="sp"><div class="stat-big">${kg} <span class="sub" style="font-size:.95rem">kg</span></div>
      <div class="sub">${note}</div></div>
      <button class="btn sm" id="wLog" style="width:auto">${ic("scale", 18)} Log</button></div>
    <button class="link" data-go="weight">View chart and history</button>`;
}

/* small bottom sheets (goal, weight) */
function openSheet(title, bodyHtml) {
  const o = $("#overlay");
  o.innerHTML = `<div class="sheet"><div class="grab"></div>
    <div class="mhead"><h2>${title}</h2><button class="icon-btn" id="shX" aria-label="Close">${ic("x")}</button></div>
    ${bodyHtml}</div>`;
  o.classList.add("show");
  o.onclick = (e) => { if (e.target === o) closeOverlay(); };
  $("#shX").onclick = closeOverlay;
}

function openGoalSheet() {
  const w = S.me.water, ml = w.glass_ml;
  let g = w.goal;
  openSheet("Daily water goal", `
    <div class="stepper"><button id="gMinus" type="button">−</button>
      <div class="stepval"><b id="gVal"></b><small id="gSub"></small></div>
      <button id="gPlus" type="button">+</button></div>
    <p class="sub" style="text-align:center;margin:10px 0 16px">Recommended for you: ${w.recommended} glasses (about 35 ml per kg of body weight). One glass = ${ml} ml.</p>
    <button class="btn" id="gSave">Save goal</button>
    ${w.custom ? `<button class="btn ghost" id="gReset" style="margin-top:10px">Use recommended (${w.recommended})</button>` : ""}`);
  const paint = () => {
    $("#gVal").textContent = `${g} glasses`;
    $("#gSub").textContent = `${((g * ml) / 1000).toFixed(2).replace(/0$/, "")} L per day`;
    $("#gMinus").disabled = g <= 4; $("#gPlus").disabled = g >= 20;
  };
  paint();
  $("#gMinus").onclick = () => { g = Math.max(4, g - 1); paint(); };
  $("#gPlus").onclick = () => { g = Math.min(20, g + 1); paint(); };
  const save = async (val) => {
    try { await post("/water-goal", { glasses: val }); await refreshMe(); route(S.view, S.arg); toast("Water goal saved ✓"); }
    catch (e) { toast(e.message); }
  };
  $("#gSave").onclick = () => save(g);
  const r = $("#gReset"); if (r) r.onclick = () => save(null);
}

function openWeightSheet() {
  const cur = S.me.weight ? S.me.weight.kg : S.me.profile.weight_kg;
  openSheet("Log today's weight", `
    <div class="stepper"><button id="kMinus" type="button">−</button>
      <input type="number" id="kg" inputmode="decimal" step="0.1" min="25" max="300" value="${cur}">
      <button id="kPlus" type="button">+</button></div>
    <p class="sub" style="text-align:center;margin:10px 0 16px">kilograms. Logging again today replaces today's entry. Your BMI and daily calorie target update from your latest weight.</p>
    <button class="btn" id="kSave">Save weight</button>`);
  const inp = $("#kg");
  const step = (d) => { inp.value = (Math.round(((parseFloat(inp.value) || cur) + d) * 10) / 10).toFixed(1); };
  $("#kMinus").onclick = () => step(-0.1);
  $("#kPlus").onclick = () => step(0.1);
  $("#kSave").onclick = async () => {
    const kg = parseFloat(inp.value);
    if (!(kg >= 25 && kg <= 300)) return toast("Enter a weight between 25 and 300 kg");
    try { await post("/weight", { kg }); await refreshMe(); route(S.view, S.arg); toast("Weight saved ✓"); }
    catch (e) { toast(e.message); }
  };
  setTimeout(() => inp.select(), 50);
}

/* ---------- weight screen ---------- */
function weightChart(entries) {
  const pts = entries.slice(-60);
  const W = 340, H = 180, L = 38, R = 14, T = 14, B = 26;
  const t0 = new Date(pts[0].day + "T00:00:00").getTime();
  const t1 = new Date(pts[pts.length - 1].day + "T00:00:00").getTime();
  let lo = Math.min(...pts.map((p) => p.kg)), hi = Math.max(...pts.map((p) => p.kg));
  if (hi - lo < 2) { const mid = (hi + lo) / 2; lo = mid - 1; hi = mid + 1; }
  lo -= 0.3; hi += 0.3;
  const x = (d) => (t1 === t0 ? L + (W - L - R) / 2 : L + ((new Date(d + "T00:00:00").getTime() - t0) / (t1 - t0)) * (W - L - R));
  const y = (kg) => T + (1 - (kg - lo) / (hi - lo)) * (H - T - B);
  const grid = [0, 0.5, 1].map((f) => {
    const v = lo + f * (hi - lo), yy = y(v);
    return `<line x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}" stroke="var(--line)"/><text x="${L - 6}" y="${yy + 4}" text-anchor="end" font-size="10" fill="var(--muted)">${v.toFixed(1)}</text>`;
  }).join("");
  const fmt = (d) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });
  const line = pts.length > 1 ? `<polyline fill="none" stroke="var(--green)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" points="${pts.map((p) => `${x(p.day).toFixed(1)},${y(p.kg).toFixed(1)}`).join(" ")}"/>` : "";
  const dots = pts.map((p, i) => `<circle cx="${x(p.day).toFixed(1)}" cy="${y(p.kg).toFixed(1)}" r="${i === pts.length - 1 ? 5 : 3.2}" fill="var(--green)" stroke="var(--bg)" stroke-width="1.5"><title>${fmt(p.day)}: ${p.kg} kg</title></circle>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="wchart" role="img" aria-label="Weight over time">${grid}${line}${dots}
    <text x="${L}" y="${H - 6}" font-size="10" fill="var(--muted)">${fmt(pts[0].day)}</text>
    ${pts.length > 1 ? `<text x="${W - R}" y="${H - 6}" text-anchor="end" font-size="10" fill="var(--muted)">${fmt(pts[pts.length - 1].day)}</text>` : ""}</svg>`;
}

async function renderWeight() {
  let d;
  try { d = await api("/weights"); } catch (e) { toast(e.message); return route("home"); }
  const e = d.entries, s = d.summary, st = S.me.stats;
  const first = e[0], last = e[e.length - 1];
  const total = e.length > 1 ? Math.round((last.kg - first.kg) * 10) / 10 : null;
  const list = e.slice().reverse().map((x) => `<div class="meal">
      <div class="sp"><div class="name">${x.kg} kg</div><div class="sub">${dayLabel(x.day)}</div></div>
      ${e.length > 1 ? `<button class="x-btn" data-wdel="${x.day}" aria-label="Remove">${ic("x", 16)}</button>` : ""}</div>`).join("");
  app(`<div class="screen">
    <div class="topbar"><button class="icon-btn" id="back" aria-label="Back">${ic("back")}</button><h1>Weight</h1></div>
    <div class="card"><div class="row">
      <div class="sp"><div class="stat-big">${last.kg} <span class="sub" style="font-size:.95rem">kg</span></div><div class="stat-lbl">Latest · ${dayLabel(last.day)}</div></div>
      <div style="text-align:right"><div class="stat-big" style="font-size:1.4rem">${st.bmi}</div><div class="stat-lbl">BMI · ${st.category}</div></div></div>
      ${total !== null ? `<div class="sub" style="margin-top:10px">${total === 0 ? "No change" : (total > 0 ? "+" : "−") + Math.abs(total) + " kg"} since ${dayLabel(first.day) === "Today" ? "today" : new Date(first.day + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}${s && s.change_30d !== null ? ` · ${s.change_30d > 0 ? "+" : s.change_30d < 0 ? "−" : ""}${Math.abs(s.change_30d)} kg in 30 days` : ""}</div>` : ""}</div>
    <div class="card"><h3>Trend</h3>${weightChart(e)}${e.length < 2 ? `<p class="sub center" style="margin-top:6px">Log your weight again on another day to see a trend line.</p>` : ""}</div>
    <button class="btn" id="wLog2" style="margin-bottom:14px">${ic("scale", 20)} Log today's weight</button>
    <div class="card"><h3>Entries</h3>${list}</div>
  </div>${tabs("home")}`);
  $("#back").onclick = () => route("home");
  $("#wLog2").onclick = openWeightSheet;
  $("#app").querySelectorAll("[data-wdel]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Remove this weight entry?")) return;
    try { await api("/weight/" + b.dataset.wdel, { method: "DELETE" }); await refreshMe(); renderWeight(); } catch (er) { toast(er.message); }
  }));
  wireTabs();
}

function wireWater() {
  const change = async (delta) => {
    try {
      const r = await post("/water", { delta });
      S.me.water.glasses = r.glasses; S.me.water.goal = r.goal;
      $("#waterCard").innerHTML = waterCard(S.me.water, true);
      wireWater();
    } catch (e) { toast(e.message); }
  };
  const g = $("#wGoal"); if (g) g.onclick = openGoalSheet;
  const p = $("#wPlus"), m = $("#wMinus");
  if (p) p.onclick = () => change(1);
  if (m) m.onclick = () => change(-1);
}

/* ---------- history ---------- */
function dayLabel(iso) {
  const d = new Date(iso + "T00:00:00"), t = new Date(); t.setHours(0, 0, 0, 0);
  const diff = Math.round((t - d) / 86400000);
  if (diff === 0) return "Today";
  if (diff === 1) return "Yesterday";
  return d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}
const MEAL_COLORS = { Breakfast: "#F2B84B", Lunch: "#178849", Dinner: "#3F86D4", Snack: "#8B6FD6" };

function calChart(series, target) {
  const W = 340, H = 176, L = 30, R = 8, T = 14, B = 24, n = series.length;
  const maxK = Math.max(target * 1.2, ...series.map((s) => s.kcal), 1);
  const y = (k) => T + (1 - k / maxK) * (H - T - B);
  const bw = (W - L - R) / n, barW = Math.max(2, bw * (n <= 7 ? 0.56 : 0.72));
  const fmtD = (iso) => new Date(iso + "T00:00:00");
  const bars = series.map((s, i) => {
    const x = L + i * bw + (bw - barW) / 2, h = Math.max(y(0) - y(s.kcal), s.kcal ? 1.5 : 0);
    const fill = s.kcal === 0 ? "var(--track)" : s.kcal > target * 1.1 ? "var(--red)" : "var(--green)";
    return s.kcal === 0
      ? `<rect x="${x.toFixed(1)}" y="${(y(0) - 2.5).toFixed(1)}" width="${barW.toFixed(1)}" height="2.5" rx="1.2" fill="${fill}"/>`
      : `<rect x="${x.toFixed(1)}" y="${(y(0) - h).toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="${Math.min(4, barW / 2).toFixed(1)}" fill="${fill}"><title>${fmtD(s.day).toLocaleDateString(undefined, { day: "numeric", month: "short" })}: ${s.kcal} kcal</title></rect>`;
  }).join("");
  const step = n <= 7 ? 1 : n <= 30 ? 7 : 15;
  const labels = series.map((s, i) => {
    if ((n - 1 - i) % step !== 0) return "";
    const d = fmtD(s.day);
    const t = n <= 7 ? d.toLocaleDateString(undefined, { weekday: "short" }) : d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
    return `<text x="${(L + i * bw + bw / 2).toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="10" fill="var(--muted)">${t}</text>`;
  }).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="wchart" role="img" aria-label="Calories per day">
    <line x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}" stroke="var(--line)"/>
    <line x1="${L}" x2="${W - R}" y1="${y(target)}" y2="${y(target)}" stroke="var(--muted)" stroke-dasharray="4 4" opacity=".7"/>
    <text x="${W - R}" y="${y(target) - 4}" text-anchor="end" font-size="10" fill="var(--muted)">target ${target}</text>
    <text x="${L - 5}" y="${y(0) + 3}" text-anchor="end" font-size="10" fill="var(--muted)">0</text>
    ${bars}${labels}</svg>`;
}

async function renderProgress(range) {
  range = range || S.range || 7; S.range = range;
  const seg = `<div class="seg" id="rng" style="margin:0 0 14px">${[7, 30, 90].map((r) => `<button data-r="${r}" class="${r === range ? "on" : ""}">${r} days</button>`).join("")}</div>`;
  app(`<div class="screen"><div class="hdr"><h1>Progress</h1></div>${seg}<div class="center" style="padding:40px 0"><div class="spinner"></div></div></div>${tabs("progress")}`);
  const wireRange = () => $("#app").querySelectorAll("[data-r]").forEach((b) => (b.onclick = () => renderProgress(parseInt(b.dataset.r, 10))));
  wireRange(); wireTabs();
  let d;
  try { d = await api("/progress?days=" + range); } catch (e) { toast(e.message); return; }
  const sm = d.summary, any = sm.days_logged > 0;

  const stat = (big, lbl) => `<div class="stat"><div class="stat-big">${big}</div><div class="stat-lbl">${lbl}</div></div>`;
  const stats = `<div class="statgrid">
    ${stat(`${sm.streak}<small> ${sm.streak === 1 ? "day" : "days"}</small>`, "Logging streak")}
    ${stat(`${sm.avg_kcal}<small> kcal</small>`, "Average on days you logged")}
    ${stat(`${sm.days_within}<small> of ${sm.days_logged}</small>`, "Days within target")}
    ${stat(`${sm.avg_glasses}<small> glasses</small>`, "Water per day, average")}</div>`;

  const calCard = `<div class="card"><h3>Calories per day</h3>${calChart(d.series, d.target)}
    <p class="sub" style="margin-top:6px">${any ? `You stayed within your target on ${sm.days_within} of ${sm.days_logged} days you logged. Red bars are more than 10% over.` : "Nothing logged in this period yet."}</p></div>`;

  const wts = d.weights;
  const wCard = `<div class="card"><h3>Weight</h3>${wts.length >= 2 ? weightChart(wts) : `<p class="sub">Log your weight on at least two different days to see a trend.</p>`}
    <button class="link" data-go="weight">${wts.length >= 2 ? `${wts[0].kg} → ${wts[wts.length - 1].kg} kg · ` : ""}Open weight tracker</button></div>`;

  let macroCard = "", typeCard = "", healthCard = "", favCard = "";
  if (any) {
    macroCard = `<div class="card"><h3>Average macros per day</h3>${macroBlock(sm.avg_protein, sm.avg_carbs, sm.avg_fat)}</div>`;
    const order = S.options.meal_types, tot = order.reduce((a, t) => a + (d.by_meal_type[t] || 0), 0) || 1;
    typeCard = `<div class="card"><h3>Where your calories come from</h3>
      <div class="mbar">${order.map((t) => `<div style="width:${((d.by_meal_type[t] || 0) / tot) * 100}%;background:${MEAL_COLORS[t]}"></div>`).join("")}</div>
      <div class="mlegend">${order.map((t) => `<span><span class="dot" style="background:${MEAL_COLORS[t]}"></span>${t} ${Math.round(((d.by_meal_type[t] || 0) / tot) * 100)}%</span>`).join("")}</div></div>`;
    if (d.avg_health != null) {
      healthCard = `<div class="card"><h3>Average health score</h3>
        <div class="row"><div class="hsnum ${hsClass(d.avg_health)}">${d.avg_health}<small>/100</small></div>
          <div class="sp"><b>${hsLabel(d.avg_health)}</b><div class="sub">Weighted by the calories of each food</div></div></div>
        <div class="hsbar"><div class="${hsClass(d.avg_health)}" style="width:${d.avg_health}%"></div></div></div>`;
    }
    favCard = `<div class="card"><h3>Your favourite foods</h3>${d.favourites.map((f) => `<div class="meal">
        <div class="sp"><div class="name">${esc(f.label)} ${hsBadge(f.health)}</div><div class="sub">Logged ${f.count} time${f.count === 1 ? "" : "s"} · usually ${f.avg_grams} g · ${f.avg_kcal} kcal</div></div>
        <button class="icon-btn wplus" data-fav="${f.food}" data-g="${f.avg_grams}" aria-label="Log ${esc(f.label)} again">${ic("plus", 20)}</button></div>`).join("")}
      <p class="sub" style="margin-top:10px">Tap + to log one again with your usual portion.</p></div>`;
  }

  const days = d.series.filter((s) => s.meals > 0 || s.glasses > 0).reverse().slice(0, 30);
  const daysCard = days.length ? `<div class="card" style="padding:6px 16px"><h3 style="padding-top:12px">Past days</h3>${days.map((s) => {
    const pct = Math.min(s.kcal / d.target, 1) * 100, over = s.kcal > d.target * 1.1;
    return `<button class="dayrow" data-day="${s.day}"><div class="sp"><div class="name">${dayLabel(s.day)}</div>
      <div class="sub">${s.meals} meal${s.meals === 1 ? "" : "s"} · ${s.glasses} glass${s.glasses === 1 ? "" : "es"} of water</div>
      <div class="minibar"><div style="width:${pct}%;${over ? "background:var(--red)" : ""}"></div></div></div>
      <div class="kcal">${s.kcal}<small> kcal</small></div></button>`;
  }).join("")}</div>` : "";

  app(`<div class="screen"><div class="hdr"><div><h1>Progress</h1><p class="sub">Your last ${range} days</p></div></div>${seg}
    ${stats}${calCard}${wCard}${macroCard}${typeCard}${healthCard}${favCard}${daysCard}</div>${tabs("progress")}`);
  wireRange(); wireTabs();
  $("#app").querySelectorAll("[data-day]").forEach((b) => (b.onclick = () => route("day", b.dataset.day)));
  $("#app").querySelectorAll("[data-fav]").forEach((b) => (b.onclick = () =>
    startScan({ blob: null, preds: [], food: b.dataset.fav, source: "manual", origin: "search", presetGrams: parseInt(b.dataset.g, 10) })));
}
async function renderDay(day) {
  let d;
  try { d = await api("/day/" + day); } catch (e) { toast(e.message); return route("progress"); }
  const left = d.target ? d.target - d.eaten : 0;
  app(`<div class="screen">
    <div class="topbar"><button class="icon-btn" id="back" aria-label="Back">${ic("back")}</button>
      <div><h1>${dayLabel(day)}</h1><p class="sub">${new Date(day + "T00:00:00").toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</p></div></div>
    ${d.target ? `<div class="card hero"><div class="ring-wrap">${ringSvg(d.eaten, d.target)}
      <div style="margin-top:6px;font-weight:650;${left < 0 ? "color:var(--ring-over)" : ""}">${left >= 0 ? `${Math.round(left)} kcal under target` : `${Math.round(-left)} kcal over target`}</div></div></div>` : ""}
    ${d.meals.length ? `<div class="card"><h3>Macros</h3>${macroBlock(d.protein, d.carbs, d.fat)}</div>` : ""}
    <div class="card">${waterCard({ glasses: d.water.glasses, goal: d.water.goal, glass_ml: S.options.glass_ml }, false)}</div>
    <div class="card"><h3>Meals</h3>${d.meals.length ? mealGroups(d.meals) : `<div class="empty">No meals logged on this day.</div>`}</div>
  </div>${tabs("progress")}`);
  $("#back").onclick = () => route("progress");
  wireMealDelete(() => renderDay(day));
  wireTabs();
}

function wireTabs() {
  $("#app").querySelectorAll("[data-go]").forEach((b) => (b.onclick = () => route(b.dataset.go)));
  const add = $('[data-act="add"]');
  if (add) add.onclick = openAddSheet;
}

/* ---------- add food ---------- */
function wireInputs() {
  [["#fileGallery", "gallery"], ["#fileCamera", "camera"]].forEach(([sel, origin]) => {
    const el = $(sel);
    el.onchange = () => { const f = el.files[0]; el.value = ""; if (f) handleImage(f, origin); };
  });
}

function showModal(html) {
  const o = $("#overlay");
  o.innerHTML = `<div class="modal" role="dialog" aria-modal="true">${html}</div>`;
  o.classList.add("show");
  o.onclick = null;   // only the X (or Escape) cancels, so a stray tap never throws work away
  o.querySelectorAll("[data-x]").forEach((b) => (b.onclick = cancelScan));
}

function openAddSheet() {
  const o = $("#overlay");
  o.innerHTML = `<div class="sheet"><div class="grab"></div>
    <div class="mhead"><h2>Add food</h2><button class="icon-btn" id="addX" aria-label="Close">${ic("x")}</button></div>
    <button class="opt" id="oCam"><span class="ico">${ic("camera")}</span><span>Take a photo<small>Open the camera and snap your meal</small></span></button>
    <button class="opt" id="oGal"><span class="ico">${ic("image")}</span><span>Choose from gallery<small>Pick an existing photo</small></span></button>
    <button class="opt" id="oSearch"><span class="ico">${ic("search")}</span><span>Search food<small>Log without a photo</small></span></button>
  </div>`;
  o.classList.add("show");
  o.onclick = (e) => { if (e.target === o) closeOverlay(); };
  $("#addX").onclick = closeOverlay;
  $("#oCam").onclick = openCamera;
  $("#oGal").onclick = () => $("#fileGallery").click();
  $("#oSearch").onclick = searchFlow;
}

function searchFlow() {
  openFoodPicker((food) => startScan({ blob: null, preds: [], food, source: "manual", origin: "search" }));
}

/* ---------- live camera ---------- */
let camStream = null;
function stopCamera() {
  if (camStream) { camStream.getTracks().forEach((t) => t.stop()); camStream = null; }
}
async function openCamera() {
  // Needs a secure page (https or localhost). Otherwise fall back to the phone's own camera picker.
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.isSecureContext) {
    $("#fileCamera").click();
    return;
  }
  const o = $("#overlay");
  o.innerHTML = `<div class="cam">
    <video id="vid" autoplay playsinline muted></video>
    <div class="camBar">
      <button class="camBtn" id="camClose" aria-label="Close">${ic("x", 24)}</button>
      <button class="shutter" id="shot" aria-label="Take photo"><span></span></button>
      <button class="camBtn" id="camFlip" aria-label="Switch camera">${ic("flip", 24)}</button>
    </div></div>`;
  o.classList.add("show");
  o.onclick = null;
  let facing = "environment";
  const start = async () => {
    stopCamera();
    try {
      camStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facing }, width: { ideal: 1280 }, height: { ideal: 960 } }, audio: false,
      });
      const v = $("#vid");
      if (v) v.srcObject = camStream;
    } catch (e) {
      closeOverlay();
      toast("Camera not available. Allow camera access, or choose from gallery.");
      openAddSheet();
    }
  };
  $("#camClose").onclick = cancelScan;
  $("#camFlip").onclick = () => { facing = facing === "environment" ? "user" : "environment"; start(); };
  $("#shot").onclick = () => {
    const v = $("#vid");
    if (!v || !v.videoWidth) return;
    const k = Math.min(1, 720 / Math.max(v.videoWidth, v.videoHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(v.videoWidth * k); c.height = Math.round(v.videoHeight * k);
    c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
    c.toBlob((blob) => { stopCamera(); if (blob) handleImage(blob, "camera"); else closeOverlay(); }, "image/jpeg", 0.88);
  };
  start();
}

async function shrink(file, max = 720) {
  const bmp = await createImageBitmap(file);
  const k = Math.min(1, max / Math.max(bmp.width, bmp.height));
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
  c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
  return new Promise((res) => c.toBlob(res, "image/jpeg", 0.85));
}

async function handleImage(file, origin) {
  const token = ++S.scanToken;
  showModal(`<div class="mhead"><h2>Recognising…</h2><button class="icon-btn" data-x aria-label="Cancel">${ic("x")}</button></div>
    <div class="mbody center" style="padding:36px 16px 48px"><div class="spinner"></div><p class="sub">Looking at your photo</p></div>`);
  let blob;
  try { blob = await shrink(file); } catch (e) {
    if (token === S.scanToken) { cancelScan(); toast("Could not read that photo. Try another one."); }
    return;
  }
  try {
    const fd = new FormData(); fd.append("image", blob, "food.jpg");
    const res = await api("/predict", { method: "POST", body: fd });
    if (token !== S.scanToken) return;   // the user pressed X meanwhile
    const top = res.preds[0];
    const confident = top.conf >= S.options.threshold;
    startScan({ blob, origin, preds: res.preds, food: confident ? top.food : null, source: "ai", top: top.food });
  } catch (e) {
    if (token !== S.scanToken) return;
    toast(e.message);
    startScan({ blob, origin, preds: [], food: null, source: "corrected", top: null });
  }
}

function openFoodPicker(onPick) {
  const o = $("#overlay2");
  o.innerHTML = `<div class="modal full">
    <div class="mhead"><h2>Search food</h2><button class="icon-btn" id="pClose" aria-label="Close">${ic("x")}</button></div>
    <div class="mbody"><input type="text" id="q" placeholder="e.g. apple, boiled egg, rice…" autocomplete="off">
      <div class="list" id="plist"></div></div></div>`;
  o.classList.add("show");
  o.onclick = null;
  const draw = () => {
    const q = $("#q").value.trim().toLowerCase();
    const items = S.foods.filter((f) => f.label.toLowerCase().includes(q) || f.food.includes(q.replace(/ /g, "_")));
    $("#plist").innerHTML = items.length
      ? items.map((f) => `<button class="li" data-f="${f.food}"><span>${esc(f.label)}</span><span class="li-r">${hsBadge(f.health)}<small>${Math.round(f.kcal)} kcal / 100 g</small></span></button>`).join("")
      : `<div class="empty">No match. Try another word.</div>`;
    $("#plist").querySelectorAll("[data-f]").forEach((b) => (b.onclick = () => { closePicker(); onPick(b.dataset.f); }));
  };
  $("#q").oninput = draw;
  $("#pClose").onclick = closePicker;
  draw();
  setTimeout(() => $("#q") && $("#q").focus(), 50);
}

/* ---------- food popup: photo + nutrition facts + add / retake ---------- */
function startScan(init) {
  if (S.scan && S.scan.url) URL.revokeObjectURL(S.scan.url);
  const sc = Object.assign({ mode: "grams", grams: 0, size: "Medium", url: null, tipsTimer: null, mtype: defaultMealType() }, init);
  if (sc.blob) sc.url = URL.createObjectURL(sc.blob);
  if (sc.food) sc.grams = Math.round(init.presetGrams || S.foodMap[sc.food].serving_g);
  S.scan = sc;
  renderScan();
}

function defaultMealType() {
  const h = new Date().getHours();
  return h < 11 ? "Breakfast" : h < 15 ? "Lunch" : h < 18 ? "Snack" : "Dinner";
}

function chooseFood(food) {
  const sc = S.scan;
  sc.food = food;
  sc.grams = Math.round(S.foodMap[food].serving_g);
  sc.size = "Medium"; sc.mode = "grams";
  if (sc.blob) sc.source = sc.top && food === sc.top ? "ai" : "corrected";
  renderScan();
}

function currentGrams() {
  const sc = S.scan;
  if (sc.mode === "size") return Math.round(S.foodMap[sc.food].serving_g * S.options.portion_factors[sc.size]);
  return sc.grams;
}
function localMeal() {
  const f = S.foodMap[S.scan.food], g = currentGrams();
  return { kcal: Math.round((f.kcal * g) / 100), protein: r1((f.protein * g) / 100), carbs: r1((f.carbs * g) / 100), fat: r1((f.fat * g) / 100) };
}

function retake() {
  const sc = S.scan;
  if (sc.origin === "camera") openCamera();
  else if (sc.origin === "gallery") $("#fileGallery").click();
  else searchFlow();
}

function renderScan() {
  const sc = S.scan;
  const hasFood = !!sc.food;
  const top = sc.preds[0];
  let predHtml = "";
  if (sc.blob && sc.preds.length) {
    if (top.conf >= S.options.threshold) {
      predHtml = `<div class="card"><h3>Prediction</h3><div class="pred"><div class="nm">${esc(S.foodMap[sc.food].label)}</div>
        ${sc.food === top.food ? `<span class="conf">${(top.conf * 100).toFixed(0)}% sure</span>` : `<span class="conf low">you changed it</span>`}</div>
        <button class="link" id="change">Not right? Choose a different food</button></div>`;
    } else {
      const other = sc.food && !sc.preds.some((p) => p.food === sc.food);
      predHtml = `<div class="card"><h3>Not sure — which one is it?</h3>
        <p class="sub">My best guess is only ${(top.conf * 100).toFixed(0)}% sure.</p>
        <div class="chips">${sc.preds.map((p) => `<button class="chipbtn ${sc.food === p.food ? "on" : ""}" data-pick="${p.food}">${esc(p.label)} · ${(p.conf * 100).toFixed(0)}%</button>`).join("")}
        <button class="chipbtn ${other ? "on" : ""}" id="other">${other ? esc(S.foodMap[sc.food].label) : "Something else…"}</button></div></div>`;
    }
  } else if (sc.blob) {
    predHtml = `<div class="card"><h3>What is it?</h3><p class="sub">I couldn't recognise this one.</p>
      <button class="btn ghost" id="other" style="margin-top:12px">${hasFood ? esc(S.foodMap[sc.food].label) : "Search for the food"}</button></div>`;
  } else {
    predHtml = `<div class="card"><div class="pred"><div class="nm">${esc(S.foodMap[sc.food].label)}</div></div>
      <button class="link" id="change">Choose a different food</button></div>`;
  }

  let portion = "";
  if (hasFood) {
    const f = S.foodMap[sc.food];
    const factors = S.options.portion_factors;
    portion = `<div class="card"><h3>Meal</h3>
      <div class="chips" style="margin-top:0">${S.options.meal_types.map((t) => `<button class="chipbtn ${sc.mtype === t ? "on" : ""}" data-mt="${t}">${t}</button>`).join("")}</div></div>
    <div class="card"><h3>When you ate it</h3>
      <div class="when"><label>Date<input type="date" id="wDay" value="${sc.day || localISODate()}" max="${localISODate()}"></label>
      <label>Time<input type="time" id="wTime" value="${sc.time || localHHMM()}"></label></div>
      <p class="sub" style="margin-top:8px">Leave as is for right now, or change it if you are logging an earlier meal.</p></div>
    <div class="card"><h3>Portion</h3>
      <div class="seg"><button data-pm="grams" class="${sc.mode === "grams" ? "on" : ""}">I know the grams</button>
        <button data-pm="size" class="${sc.mode === "size" ? "on" : ""}">Not sure</button></div>
      ${sc.mode === "grams"
        ? `<div class="stepper"><button id="minus" type="button">−</button><input type="number" id="grams" inputmode="numeric" min="1" max="5000" value="${sc.grams}"><button id="plus" type="button">+</button></div>
           <p class="sub" style="margin-top:8px;text-align:center">grams · a typical serving is about ${Math.round(f.serving_g)} g</p>`
        : `<div class="sizes">${Object.keys(factors).map((k) => `<button data-size="${k}" class="${sc.size === k ? "on" : ""}">${k}<small>${Math.round(f.serving_g * factors[k])} g</small></button>`).join("")}</div>`}
    </div>
    <div class="card facts"><h3>Nutrition facts</h3>
      <div class="fsub">Per portion · <b id="fg">–</b></div>
      <div class="frow big"><span>Calories</span><b id="mk">–</b></div>
      <div class="frow"><span>Protein</span><b id="mp">–</b></div>
      <div class="frow"><span>Carbohydrates</span><b id="mc">–</b></div>
      <div class="frow"><span>Fat</span><b id="mf">–</b></div>
    </div>
    <div class="card"><h3>Health score</h3>
      <div class="row"><div class="hsnum ${hsClass(f.health)}">${f.health}<small>/100</small></div>
        <div class="sp"><b>${hsLabel(f.health)}</b><div class="sub">Per 100 g of ${esc(f.label)}</div></div></div>
      <div class="hsbar"><div class="${hsClass(f.health)}" style="width:${f.health}%"></div></div>
      <p class="sub" style="margin-top:8px">A simple score from calories, protein and fat. It does not see sugar, salt or fibre.</p></div>
    <div class="card"><h3>Recommendation</h3><ul class="tips" id="tips"><li class="muted">Working it out…</li></ul>
      <p class="sub" style="margin-top:10px">Calories are estimates from average values per 100 g.</p></div>`;
  }

  const retakeLabel = sc.origin === "camera" ? "Retake photo" : sc.origin === "gallery" ? "Another photo" : "Another food";
  const retakeIcon = sc.origin === "camera" ? "camera" : sc.origin === "gallery" ? "image" : "search";
  showModal(`<div class="mhead"><h2>${sc.blob ? "Your meal" : "Add food"}</h2>
      <button class="icon-btn" data-x aria-label="Cancel">${ic("x")}</button></div>
    <div class="mbody">
      ${sc.url ? `<img class="photo" src="${sc.url}" alt="Your meal">` : ""}
      ${predHtml}${portion}
    </div>
    <div class="foot">
      <button class="btn ghost" id="retake">${ic(retakeIcon, 20)} ${retakeLabel}</button>
      <button class="btn" id="save" ${hasFood ? "" : "disabled"}>Add to today's intake</button>
    </div>`);

  const root = $("#overlay");
  $("#retake").onclick = retake;
  const ch = $("#change"); if (ch) ch.onclick = () => openFoodPicker(chooseFood);
  const ot = $("#other"); if (ot) ot.onclick = () => openFoodPicker(chooseFood);
  root.querySelectorAll("[data-pick]").forEach((b) => (b.onclick = () => chooseFood(b.dataset.pick)));
  if (!hasFood) return;

  root.querySelectorAll("[data-mt]").forEach((b) => (b.onclick = () => { sc.mtype = b.dataset.mt; sc.mtypeTouched = true; renderScan(); }));
  const wd = $("#wDay"), wt = $("#wTime");
  if (wd && wt) {
    const changed = () => {
      sc.whenTouched = true; sc.day = wd.value || localISODate(); sc.time = wt.value || localHHMM();
      if (!sc.mtypeTouched && wt.value) { sc.mtype = mealTypeForHour(parseInt(wt.value.slice(0, 2), 10)); renderScan(); }
    };
    wd.onchange = changed; wt.onchange = changed;
  }
  root.querySelectorAll("[data-pm]").forEach((b) => (b.onclick = () => { sc.mode = b.dataset.pm; renderScan(); }));
  root.querySelectorAll("[data-size]").forEach((b) => (b.onclick = () => { sc.size = b.dataset.size; renderScan(); }));
  const gi = $("#grams");
  if (gi) {
    gi.oninput = () => { sc.grams = Math.max(0, parseFloat(gi.value) || 0); refreshNutrition(); };
    $("#minus").onclick = () => { sc.grams = Math.max(10, Math.round(sc.grams / 10) * 10 - 10); gi.value = sc.grams; refreshNutrition(); };
    $("#plus").onclick = () => { sc.grams = Math.min(5000, Math.round(sc.grams / 10) * 10 + 10); gi.value = sc.grams; refreshNutrition(); };
  }
  $("#save").onclick = saveMeal;
  refreshNutrition();
}

function refreshNutrition() {
  const sc = S.scan, g = currentGrams(), ok = g >= 1 && g <= 5000;
  $("#save").disabled = !ok;
  if (!ok) return;
  const m = localMeal();
  $("#fg").textContent = `${Math.round(g)} g`;
  $("#mk").textContent = `${m.kcal} kcal`; $("#mp").textContent = `${m.protein} g`;
  $("#mc").textContent = `${m.carbs} g`; $("#mf").textContent = `${m.fat} g`;
  clearTimeout(sc.tipsTimer);
  sc.tipsTimer = setTimeout(async () => {
    try {
      const res = await post("/preview", { food: sc.food, grams: g });
      const el = $("#tips");
      if (el && S.scan === sc) el.innerHTML = res.tips.map((t) => `<li>${esc(t)}</li>`).join("");
    } catch (e) { /* tips are optional */ }
  }, 250);
}

async function saveMeal() {
  const sc = S.scan, btn = $("#save");
  btn.disabled = true; btn.textContent = "Adding…";
  const fd = new FormData();
  fd.append("food", sc.food);
  fd.append("grams", String(currentGrams()));
  fd.append("source", sc.blob ? sc.source : "manual");
  fd.append("meal_type", sc.mtype);
  const backdated = sc.whenTouched && (sc.day !== localISODate());
  if (sc.whenTouched) { fd.append("day", sc.day || localISODate()); fd.append("time", sc.time || localHHMM()); }
  if (sc.blob) fd.append("photo", sc.blob, "food.jpg");
  if (sc.blob && sc.preds.length) { fd.append("predicted", sc.preds[0].food); fd.append("conf", String(sc.preds[0].conf)); }
  try {
    await api("/meal", { method: "POST", body: fd });
    await refreshMe();
    cancelScan();
    toast(backdated ? "Meal added to " + new Date(sc.day + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" }) + " ✓" : "Added to today's intake ✓");
    route(S.view, S.arg);
  } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = "Add to today's intake"; }
}

boot();
