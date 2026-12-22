const API = "/api";
let token = sessionStorage.getItem("vt_token") || "";
let currentView = "dashboard";
let assets = [];
let team = [];
let incidentsById = {};

const TITLES = {
  dashboard: "Dashboard", incidents: "Incident Management", assets: "Asset Inventory",
  team: "Security Team", activity: "Activity Log", reports: "Reports",
};
const SEV_COLORS = { Low: "#22c55e", Medium: "#eab308", High: "#f97316", Critical: "#ef4444" };
const PAGE_SIZE = { incidents: 10, assets: 10, team: 10, activity: 15 };
const pages = { incidents: 1, assets: 1, team: 1, activity: 1 };

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const options = (list, selected) => list.map((o) => `<option ${o === selected ? "selected" : ""}>${o}</option>`).join("");
const icon = (name) => `<svg class="ic"><use href="#i-${name}"/></svg>`;

// ------------------------------------------------------------------ API
async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    ...opts,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + token, ...(opts.headers || {}) },
  });
  if (res.status === 401 && path !== "/login") { logout(); throw new Error("Session expired"); }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || "Request failed");
  return body;
}
const send = (method, path, data) => api(path, { method, body: JSON.stringify(data) });

// ------------------------------------------------------------ UI helpers
function toast(message, type = "success") {
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.setAttribute("role", "status");
  el.innerHTML = icon(type === "error" ? "x" : "check") + `<span>${esc(message)}</span>`;
  $("toast-wrap").appendChild(el);
  setTimeout(() => el.classList.add("hide"), 2800);
  setTimeout(() => el.remove(), 3400);
}

function confirmDialog(message, yesLabel = "Yes, delete") {
  return new Promise((resolve) => {
    $("confirm-text").textContent = message;
    $("confirm-yes").textContent = yesLabel;
    $("confirm-modal").hidden = false;
    $("confirm-no").focus();
    const done = (value) => {
      $("confirm-modal").hidden = true;
      $("confirm-yes").onclick = $("confirm-no").onclick = null;
      resolve(value);
    };
    $("confirm-yes").onclick = () => done(true);
    $("confirm-no").onclick = () => done(false);
  });
}

function showError(id, err) { const el = $(id); el.textContent = err.message; el.hidden = false; }
const hideError = (id) => { $(id).hidden = true; };

async function guarded(fn) {            // run an action, show a toast if it fails
  try { await fn(); } catch (err) { if (err.message !== "Session expired") toast(err.message, "error"); }
}

// -------------------------------------------------------------- pagination
function paginate(key, rows) {
  const size = PAGE_SIZE[key];
  const totalPages = Math.max(1, Math.ceil(rows.length / size));
  if (pages[key] > totalPages) pages[key] = totalPages;
  const pager = $("pager-" + key);
  if (rows.length <= size) {
    pager.innerHTML = rows.length ? `<span class="muted small">${rows.length} record${rows.length === 1 ? "" : "s"}</span>` : "";
  } else {
    pager.innerHTML = `<span class="muted small">${rows.length} records</span>
      <div>
        <button class="ghost pg-btn" data-key="${key}" data-dir="-1" ${pages[key] === 1 ? "disabled" : ""}>Prev</button>
        <span class="pg-info">Page ${pages[key]} of ${totalPages}</span>
        <button class="ghost pg-btn" data-key="${key}" data-dir="1" ${pages[key] === totalPages ? "disabled" : ""}>Next</button>
      </div>`;
  }
  const start = (pages[key] - 1) * size;
  return rows.slice(start, start + size);
}

document.addEventListener("click", (e) => {
  const btn = e.target.closest(".pg-btn");
  if (btn && !btn.disabled) { pages[btn.dataset.key] += Number(btn.dataset.dir); reload(); }
});

// ------------------------------------------------------------ session
function showApp(on) { $("login-view").hidden = on; $("app-view").hidden = !on; }
function logout() { token = ""; sessionStorage.removeItem("vt_token"); showApp(false); }

async function checkHealth() {
  const badge = $("api-status");
  try {
    const res = await fetch(API + "/health");
    badge.textContent = res.ok ? "API + DB connected" : "API degraded";
    badge.className = "badge " + (res.ok ? "ok" : "bad");
  } catch {
    badge.textContent = "API unreachable";
    badge.className = "badge bad";
  }
}

// ----------------------------------------------------------- navigation
function showView(name) {
  currentView = name;
  document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== "view-" + name; });
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  $("page-title").textContent = TITLES[name];
  return loaders[name]().catch(console.error);
}
const reload = () => showView(currentView);
document.querySelectorAll(".nav-btn").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));

// ---------------------------------------------------------------- lookups
async function loadLookups() {
  [assets, team] = await Promise.all([api("/assets"), api("/team")]);
  const selAsset = $("asset").value, selAssignee = $("assignee").value;
  $("asset").innerHTML = '<option value="">- Affected asset -</option>' + assets.map((a) => `<option value="${esc(a.name)}">${esc(a.name)}</option>`).join("");
  $("assignee").innerHTML = '<option value="">- Assign to -</option>' + team.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("");
  $("asset").value = selAsset; $("assignee").value = selAssignee;
}

// -------------------------------------------------------------- dashboard
function bars(map, cls) {
  const max = Math.max(1, ...Object.values(map));
  return Object.entries(map).map(([k, n]) => `<div class="bar-row"><span>${k}</span>
    <div class="bar-track"><div class="bar-fill ${cls}-${k.replace(" ", "-")}" style="width:${(n / max) * 100}%"></div></div><b>${n}</b></div>`).join("");
}

function donut(map, total) {
  const r = 54, c = 2 * Math.PI * r;
  let offset = 0;
  const ring = total === 0
    ? `<circle cx="70" cy="70" r="${r}" fill="none" stroke="#334155" stroke-width="18"/>`
    : Object.entries(map).filter(([, n]) => n > 0).map(([k, n]) => {
      const len = (n / total) * c;
      const seg = `<circle cx="70" cy="70" r="${r}" fill="none" stroke="${SEV_COLORS[k]}" stroke-width="18"
        stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-offset}" transform="rotate(-90 70 70)"><title>${k}: ${n}</title></circle>`;
      offset += len;
      return seg;
    }).join("");
  const legend = Object.entries(map).map(([k, n]) => `<li><i style="background:${SEV_COLORS[k]}"></i>${k}<b>${n}</b></li>`).join("");
  return `<div class="donut-wrap">
    <svg class="donut" viewBox="0 0 140 140" role="img" aria-label="Incidents by severity">${ring}
      <text x="70" y="70" text-anchor="middle" class="donut-n">${total}</text>
      <text x="70" y="88" text-anchor="middle" class="donut-l">incidents</text>
    </svg><ul class="legend">${legend}</ul></div>`;
}

function feedItem(a) {
  return `<li><span class="time">${a.created_at}</span><span class="tag ${esc(a.action)}">${esc(a.action)}</span>
    <span><b>${esc(a.entity)}</b> - ${esc(a.detail)}</span></li>`;
}

async function loadDashboard() {
  const [s, feed] = await Promise.all([api("/stats"), api("/activity?limit=8")]);
  $("stat-total").textContent = s.total;
  $("stat-critical").textContent = s.open_critical;
  $("stat-high").textContent = s.by_severity.High;
  $("stat-open").textContent = s.by_status.Open;
  $("stat-resolved").textContent = s.by_status.Resolved;
  $("stat-assets").textContent = s.assets;
  $("stat-team").textContent = s.team;
  $("severity-bars").innerHTML = donut(s.by_severity, s.total);
  $("status-bars").innerHTML = bars(s.by_status, "st");
  $("recent-activity").innerHTML = feed.map(feedItem).join("");
}

// -------------------------------------------------------------- incidents
async function loadIncidents() {
  await loadLookups();
  const p = new URLSearchParams();
  if ($("filter-severity").value) p.set("severity", $("filter-severity").value);
  if ($("filter-status").value) p.set("status", $("filter-status").value);
  if ($("search-input").value.trim()) p.set("q", $("search-input").value.trim());
  const rows = await api("/incidents?" + p.toString());
  incidentsById = Object.fromEntries(rows.map((r) => [r.id, r]));
  $("empty-msg").hidden = rows.length > 0;
  $("incident-body").innerHTML = paginate("incidents", rows).map((r) => `
    <tr data-id="${r.id}">
      <td>${r.id}</td>
      <td><b>${esc(r.title)}</b><br><span class="muted small">${esc(r.description)}</span></td>
      <td>${esc(r.asset)}</td>
      <td><span class="pill sev-${r.severity}">${r.severity}</span></td>
      <td><select class="status-select" data-id="${r.id}">${options(["Open", "In Progress", "Resolved"], r.status)}</select></td>
      <td><select class="assignee-select" data-id="${r.id}">
        <option value="">Unassigned</option>
        ${team.map((t) => `<option value="${t.id}" ${t.id === r.assignee_id ? "selected" : ""}>${esc(t.name)}</option>`).join("")}
      </select></td>
      <td>${r.created_at}</td>
      <td><div class="actions">
        <button class="icon-btn edit-btn" data-id="${r.id}" title="Edit incident" aria-label="Edit incident ${r.id}">${icon("edit")}</button>
        <button class="danger delete-btn" data-id="${r.id}" aria-label="Delete incident ${r.id}">${icon("trash")}Delete</button>
      </div></td>
    </tr>`).join("");
}

$("incident-form").addEventListener("submit", async (e) => {
  e.preventDefault(); hideError("form-error");
  try {
    await send("POST", "/incidents", {
      title: $("title").value, asset: $("asset").value, severity: $("severity").value,
      assignee_id: $("assignee").value || null, description: $("description").value,
    });
    e.target.reset(); $("severity").value = "Medium";
    pages.incidents = 1;
    toast("Incident added successfully");
    reload();
  } catch (err) { showError("form-error", err); }
});

$("incident-body").addEventListener("click", (e) => {
  const del = e.target.closest(".delete-btn");
  const edit = e.target.closest(".edit-btn");
  if (del) guarded(async () => {
    const inc = incidentsById[del.dataset.id];
    if (!(await confirmDialog(`Delete incident #${inc.id} "${inc.title}"? This cannot be undone.`))) return;
    await api("/incidents/" + inc.id, { method: "DELETE" });
    toast(`Incident #${inc.id} deleted`);
    reload();
  });
  if (edit) openEdit(incidentsById[edit.dataset.id]);
});

$("incident-body").addEventListener("change", (e) => {
  const id = e.target.dataset.id;
  if (e.target.classList.contains("status-select")) guarded(async () => {
    await send("PUT", "/incidents/" + id, { status: e.target.value });
    toast(`Incident #${id} marked ${e.target.value}`); reload();
  });
  if (e.target.classList.contains("assignee-select")) guarded(async () => {
    await send("PUT", "/incidents/" + id, { assignee_id: e.target.value });
    toast(`Incident #${id} assignee updated`); reload();
  });
});

["filter-severity", "filter-status"].forEach((id) => $(id).addEventListener("change", () => { pages.incidents = 1; loadIncidents(); }));
let searchTimer;
$("search-input").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { pages.incidents = 1; loadIncidents(); }, 250); });

// ----------------------------------------------------------- edit dialog
let editingId = null;

function openEdit(row) {
  editingId = row.id;
  $("edit-heading").textContent = `Edit incident #${row.id}`;
  $("edit-title").value = row.title;
  $("edit-description").value = row.description || "";
  $("edit-severity").value = row.severity;
  const names = assets.map((a) => a.name);
  if (row.asset && !names.includes(row.asset)) names.push(row.asset);
  $("edit-asset").innerHTML = '<option value="">- none -</option>' + names.map((n) => `<option value="${esc(n)}" ${n === row.asset ? "selected" : ""}>${esc(n)}</option>`).join("");
  $("edit-assignee").innerHTML = '<option value="">Unassigned</option>' + team.map((t) => `<option value="${t.id}" ${t.id === row.assignee_id ? "selected" : ""}>${esc(t.name)}</option>`).join("");
  hideError("edit-error");
  $("edit-modal").hidden = false;
  $("edit-title").focus();
}
const closeEdit = () => { $("edit-modal").hidden = true; editingId = null; };

$("edit-cancel").addEventListener("click", closeEdit);
$("edit-form").addEventListener("submit", async (e) => {
  e.preventDefault(); hideError("edit-error");
  try {
    await send("PUT", "/incidents/" + editingId, {
      title: $("edit-title").value, description: $("edit-description").value, severity: $("edit-severity").value,
      asset: $("edit-asset").value, assignee_id: $("edit-assignee").value,
    });
    toast(`Incident #${editingId} updated`);
    closeEdit();
    reload();
  } catch (err) { showError("edit-error", err); }
});

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("confirm-modal").hidden) $("confirm-no").click();
  else if (!$("edit-modal").hidden) closeEdit();
});
[$("confirm-modal"), $("edit-modal")].forEach((m) => m.addEventListener("mousedown", (e) => {
  if (e.target === m) { m === $("confirm-modal") ? $("confirm-no").click() : closeEdit(); }
}));

// ----------------------------------------------------------------- assets
async function loadAssets() {
  const rows = await api("/assets");
  $("asset-body").innerHTML = paginate("assets", rows).map((a) => `
    <tr>
      <td>${a.id}</td><td><b>${esc(a.name)}</b></td><td>${esc(a.type)}</td>
      <td><span class="pill sev-${a.criticality}">${a.criticality}</span></td>
      <td>${esc(a.owner)}</td><td>${a.open_incidents}</td>
      <td><button class="danger delete-asset-btn" data-id="${a.id}" data-name="${esc(a.name)}">${icon("trash")}Delete</button></td>
    </tr>`).join("");
}

$("asset-form").addEventListener("submit", async (e) => {
  e.preventDefault(); hideError("asset-error");
  try {
    await send("POST", "/assets", {
      name: $("asset-name").value, type: $("asset-type").value,
      criticality: $("asset-criticality").value, owner: $("asset-owner").value,
    });
    e.target.reset(); $("asset-criticality").value = "Medium";
    pages.assets = 1;
    toast("Asset registered");
    reload();
  } catch (err) { showError("asset-error", err); }
});

$("asset-body").addEventListener("click", (e) => {
  const btn = e.target.closest(".delete-asset-btn");
  if (btn) guarded(async () => {
    if (!(await confirmDialog(`Delete asset "${btn.dataset.name}"?`))) return;
    await api("/assets/" + btn.dataset.id, { method: "DELETE" });
    toast("Asset deleted"); reload();
  });
});

// ------------------------------------------------------------------- team
async function loadTeam() {
  const rows = await api("/team");
  $("team-body").innerHTML = paginate("team", rows).map((t) => `
    <tr>
      <td>${t.id}</td><td><b>${esc(t.name)}</b></td><td>${esc(t.email)}</td><td>${esc(t.role)}</td>
      <td>${t.open_incidents}</td>
      <td><button class="danger delete-member-btn" data-id="${t.id}" data-name="${esc(t.name)}">${icon("trash")}Remove</button></td>
    </tr>`).join("");
}

$("member-form").addEventListener("submit", async (e) => {
  e.preventDefault(); hideError("member-error");
  try {
    await send("POST", "/team", { name: $("member-name").value, email: $("member-email").value, role: $("member-role").value });
    e.target.reset();
    pages.team = Math.max(1, Math.ceil(((await api("/team")).length) / PAGE_SIZE.team));
    toast("Team member added");
    reload();
  } catch (err) { showError("member-error", err); }
});

$("team-body").addEventListener("click", (e) => {
  const btn = e.target.closest(".delete-member-btn");
  if (btn) guarded(async () => {
    if (!(await confirmDialog(`Remove ${btn.dataset.name} from the team? Their incidents become unassigned.`, "Yes, remove"))) return;
    await api("/team/" + btn.dataset.id, { method: "DELETE" });
    toast("Team member removed"); reload();
  });
});

// --------------------------------------------------------------- activity
async function loadActivity() {
  const rows = await api("/activity?limit=50");
  $("activity-body").innerHTML = paginate("activity", rows).map((a) => `
    <tr><td>${a.created_at}</td><td><span class="tag ${esc(a.action)}">${esc(a.action)}</span></td>
    <td>${esc(a.entity)}</td><td>${esc(a.detail)}</td></tr>`).join("");
}

// ---------------------------------------------------------------- reports
async function loadReports() {
  const [s, incidents] = await Promise.all([api("/stats"), api("/incidents")]);
  $("report-rate").textContent = s.resolution_rate + "%";
  $("report-critical").textContent = s.open_critical;
  $("report-total").textContent = s.total;
  const perAsset = {};
  incidents.forEach((i) => {
    const key = i.asset || "(unassigned)";
    perAsset[key] = perAsset[key] || { total: 0, open: 0 };
    perAsset[key].total += 1;
    if (i.status !== "Resolved") perAsset[key].open += 1;
  });
  $("report-body").innerHTML = Object.entries(perAsset).sort((a, b) => b[1].open - a[1].open)
    .map(([name, v]) => `<tr><td><b>${esc(name)}</b></td><td>${v.total}</td><td>${v.open}</td></tr>`).join("");
}

$("download-csv-btn").addEventListener("click", () => guarded(async () => {
  const res = await fetch(API + "/reports/incidents.csv", { headers: { Authorization: "Bearer " + token } });
  if (!res.ok) throw new Error("Could not download report");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = "vulntrack-incidents.csv"; a.click();
  URL.revokeObjectURL(url);
  toast("CSV report downloaded");
}));

const loaders = {
  dashboard: loadDashboard, incidents: loadIncidents, assets: loadAssets,
  team: loadTeam, activity: loadActivity, reports: loadReports,
};

// ------------------------------------------------------------- login/logout
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault(); hideError("login-error");
  try {
    const data = await send("POST", "/login", { username: $("username").value, password: $("password").value });
    token = data.token;
    sessionStorage.setItem("vt_token", token);
    showApp(true);
    checkHealth();
    showView("dashboard");
    toast("Welcome back, " + data.user);
  } catch (err) { showError("login-error", err); }
});
$("logout-btn").addEventListener("click", logout);

// start
if (token) { showApp(true); checkHealth(); showView("dashboard"); } else { showApp(false); }
