import { api } from "../api.js";
import * as ui from "../ui.js";

const SETTING_META = {
  allow_registration: { label: "Self sign-up", help: "Let people create their own account.", type: "select", options: [["true", "On"], ["false", "Off"]], category: "Accounts" },
  dashboard_refresh_seconds: { label: "Dashboard refresh time", help: "How often the dashboard updates itself.", type: "number", unit: "seconds", category: "General" },
  default_map_provider: { label: "Default street map", help: "Map used when you open the real-world map.", type: "select", options: [["openstreetmap", "OpenStreetMap"], ["google", "Google Maps"]], category: "Maps" },
  realworld_routing_provider: { label: "Street route service", help: "Service used to calculate street routes.", type: "select", options: [["osrm", "OSRM (OpenStreetMap)"], ["google", "Google Maps"]], category: "Maps" },
  density_thresholds: { label: "Traffic level limits", help: "Vehicle counts that define low, medium and high traffic.", type: "density", category: "Traffic levels" },
  traffic_sample_interval_minutes: { label: "Traffic sample interval", help: "Minutes between traffic samples.", type: "number", unit: "minutes", category: "Traffic levels" },
  signal_default_cycle_seconds: { label: "Default cycle length", help: "Fallback total time for one full green cycle.", type: "number", unit: "seconds", category: "Green time" },
  signal_min_green_seconds: { label: "Shortest green", help: "Minimum green time for one road.", type: "number", unit: "seconds", category: "Green time" },
  signal_max_green_seconds: { label: "Longest green", help: "Maximum green time for one road.", type: "number", unit: "seconds", category: "Green time" },
  signal_yellow_seconds: { label: "Yellow gap", help: "Short warning time before red.", type: "number", unit: "seconds", category: "Green time" },
  signal_all_red_seconds: { label: "All-red gap", help: "Short pause when all roads show red.", type: "number", unit: "seconds", category: "Green time" },
  prediction_default_model: { label: "Default traffic model", help: "Model used when automatic mode is selected.", type: "text", category: "Advanced" },
};
const CATEGORY_ORDER = ["General", "Accounts", "Maps", "Traffic levels", "Green time", "Advanced"];
const LIVE_SETTINGS = ["density_thresholds"];

function prettifyKey(key) {
  return String(key).replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function metaFor(key) {
  return SETTING_META[key] || { label: prettifyKey(key), help: "Stored value", type: "text", category: "General" };
}

function humanBytes(value) {
  const bytes = Number(value || 0);
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function decodeSetting(value) {
  if (value === null || value === undefined) return null;
  try { return JSON.parse(value); } catch { return value; }
}

function displaySetting(value) {
  const decoded = decodeSetting(value);
  if (decoded === null || decoded === undefined) return '<span class="muted">Not set</span>';
  if (typeof decoded === "boolean") return `<span class="badge badge-${decoded ? "low" : "neutral"}">${decoded ? "Enabled" : "Disabled"}</span>`;
  if (typeof decoded === "object") return `<pre class="mono" style="white-space:pre-wrap;margin:0;font-size:.66rem">${ui.esc(JSON.stringify(decoded, null, 2))}</pre>`;
  return `<span class="mono">${ui.esc(decoded)}</span>`;
}

function editableSetting(value) {
  const decoded = decodeSetting(value);
  if (decoded === null || decoded === undefined) return "";
  return typeof decoded === "object" ? JSON.stringify(decoded, null, 2) : String(decoded);
}

function packageRows(packages) {
  const entries = Object.entries(packages || {}).sort(([a], [b]) => a.localeCompare(b));
  if (!entries.length) return '<div class="tiny muted">No package information available.</div>';
  return `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Package</th><th>Version</th></tr></thead><tbody>
    ${entries.map(([name, version]) => `<tr><td>${ui.esc(name)}</td><td>${version ? `<span class="mono">${ui.esc(version)}</span>` : '<span class="badge badge-neutral">Not installed</span>'}</td></tr>`).join("")}
  </tbody></table></div>`;
}

export async function render(view, ctx) {
  let info = null;
  let settings = [];
  let backups = [];
  let notes = [];
  let database = null;

  view.innerHTML = `
    <div class="section-head">
      <div><div class="eyebrow">System</div><h1>Settings & diagnostics</h1><p>View system status, change settings, and manage backups. Only administrators can make changes.</p></div>
      <div class="flex gap-6 flex-wrap"><button class="btn" id="refresh-settings">${ui.icon("refresh")} Refresh</button>${ctx.can("admin") ? `<button class="btn btn-primary" id="create-backup">${ui.icon("database")} Create backup</button><button class="btn" id="new-note">${ui.icon("plus")} Add note</button>` : ""}</div>
    </div>
    ${ui.alertBox("Restoring a backup replaces the current database and may sign everyone out. Do this only when no one else is using the app.", "warn")}
    <div class="grid grid-4 mt-16 mb-16" id="system-stats">${ui.loading("Reading system diagnostics…")}</div>
    <div class="grid grid-2 mb-16">
      <div class="card"><div class="card-head"><div><h2>System health</h2><p>Status of the local services.</p></div>${ui.icon("cpu")}</div><div class="card-body" id="runtime-panel">${ui.loading("Loading…")}</div></div>
      <div class="card"><div class="card-head"><div><h2>Database</h2><p>Local database file and table sizes.</p></div>${ui.icon("database")}</div><div class="card-body" id="database-panel">${ui.loading("Loading database statistics…")}</div></div>
    </div>
    <div class="card mb-16"><div class="card-head"><div><h2>Application settings</h2><p>Change how the app behaves.</p></div></div><div class="card-body tight settings-grid" id="settings-list">${ui.loading("Loading settings…")}</div></div>
    <div class="card mb-16"><details><summary class="card-head" style="cursor:pointer"><div><h2>Technical details</h2><p>Package versions and storage folders.</p></div></summary><div class="card-body tight" id="packages-panel">${ui.loading("Loading…")}</div></details></div>
    <div class="grid grid-2">
      <div class="card"><div class="card-head"><div><h2>Backups</h2><p>Saved copies of the local database.</p></div><button class="btn btn-sm btn-ghost" id="refresh-backups" title="Reload backups">${ui.icon("refresh")}</button></div><div class="card-body tight" id="backups-list">${ui.loading("Loading backups…")}</div></div>
      <div class="card"><div class="card-head"><div><h2>Admin notes</h2><p>Notes shared with other admins.</p></div></div><div class="card-body tight" id="notes-list">${ui.loading("Loading notes…")}</div></div>
    </div>`;

  function renderInfo() {
    if (!info) return;
    const platform = String(info.runtime.platform || "");
    const osName = /^Windows/i.test(platform) ? "Windows" : /^Linux/i.test(platform) ? "Linux" : /^Darwin/i.test(platform) ? "macOS" : platform.split(/[-\s]/)[0] || "Unknown";
    const arch = info.runtime.machine === "AMD64" || info.runtime.machine === "x86_64" ? "64-bit" : info.runtime.machine || "";
    const noteCount = Number(info.counts.notes || 0);
    const packages = info.packages || {};
    const engineReady = Boolean(packages.ultralytics && packages.torch && packages["opencv-python-headless"]);
    const noteText = `${ui.num(noteCount)} admin note${noteCount === 1 ? "" : "s"}`;
    const pathLabels = { data_dir: "Data folder", upload_dir: "Uploads folder", backup_dir: "Backups folder", model_dir: "Models folder" };
    view.querySelector("#system-stats").innerHTML = `
      <div class="card stat"><div class="stat-top"><div><div class="stat-label">Application</div><div class="stat-value" style="font-size:1.05rem">${ui.esc(info.app.short_name || info.app.name)}</div><div class="stat-sub">${ui.esc(info.app.name)}</div></div><div class="stat-icon">${ui.icon("dashboard")}</div></div></div>
      <div class="card stat green"><div class="stat-top"><div><div class="stat-label">Runtime</div><div class="stat-value" style="font-size:1.05rem">Python ${ui.esc(info.runtime.python)}</div><div class="stat-sub">${ui.esc(osName)}${arch ? ` · ${ui.esc(arch)}` : ""}</div></div><div class="stat-icon">${ui.icon("cpu")}</div></div></div>
      <div class="card stat purple"><div class="stat-top"><div><div class="stat-label">Database</div><div class="stat-value" style="font-size:1.05rem">${ui.esc(info.database.engine)}</div><div class="stat-sub" style="overflow-wrap:anywhere">${humanBytes(info.database.size_bytes)} · ${ui.esc(info.database.path)}</div></div><div class="stat-icon">${ui.icon("database")}</div></div></div>
      <div class="card stat yellow"><div class="stat-top"><div><div class="stat-label">Users</div><div class="stat-value">${ui.num(info.counts.users)}</div><div class="stat-sub">${ui.esc(noteText)}</div></div><div class="stat-icon">${ui.icon("user")}</div></div></div>`;
    view.querySelector("#runtime-panel").innerHTML = `
      <div class="kv"><span>Detection engine</span><strong><span class="badge badge-${engineReady ? "low" : "high"}">${engineReady ? "Ready" : "Not installed"}</span></strong></div>
      <div class="kv"><span>Database</span><strong>${info.database.engine ? '<span class="badge badge-low">Ready</span>' : '<span class="badge badge-neutral">Not ready</span>'}</strong></div>
      <div class="kv"><span>Map services</span><strong>${info.features.realworld_requires_internet ? "Online (needs internet)" : "Offline capable"}</strong></div>
      <div class="kv"><span>Self sign-up</span><strong><span class="badge badge-${info.features.self_registration ? "low" : "neutral"}">${info.features.self_registration ? "On" : "Off"}</span></strong></div>`;
    view.querySelector("#packages-panel").innerHTML =
      `<div class="mt-12 tiny muted mb-6">Features</div>
       <div class="kv"><span>Local offline map</span><strong>${info.features.local_graph_offline ? "Available" : "Unavailable"}</strong></div>
       <div class="kv"><span>Real-world map</span><strong>${info.features.realworld_requires_internet ? "Requires internet" : "Offline capable"}</strong></div>
       <div class="kv"><span>Google Maps key</span><strong><span class="badge badge-${info.features.google_maps_key_configured ? "low" : "neutral"}">${info.features.google_maps_key_configured ? "Configured" : "Not configured"}</span></strong></div>
       <div class="mt-12 tiny muted mb-6">Storage folders</div>
       ${Object.entries(info.paths || {}).filter(([key]) => key !== "project_root").map(([key, value]) => `<div class="kv"><span>${ui.esc(pathLabels[key] || ui.titleCase(key))}</span><strong class="mono tiny">${ui.esc(value)}</strong></div>`).join("")}
       <div class="mt-12 tiny muted mb-6">Packages</div>
       ${packageRows(info.packages)}`;
  }

  function renderDatabase() {
    const target = view.querySelector("#database-panel");
    if (!ctx.can("admin")) { target.innerHTML = ui.alertBox("Detailed table statistics are available to administrators only.", "info"); return; }
    if (!database) { target.innerHTML = ui.empty("No database statistics", "The database endpoint did not return table data.", "database"); return; }
    const tableLabels = {
      users: "Users", roles: "Roles", app_settings: "Settings", system_logs: "Activity log",
      administrator_notes: "Admin notes", traffic_records: "Traffic records", vehicle_detections: "Vehicle detections",
      intersections: "Intersections", roads: "Roads", map_nodes: "Map points", map_edges: "Map links",
      custom_maps: "Saved maps", camera_presets: "Camera presets", challans: "Challans",
      challan_settings: "Challan settings", algorithm_results: "Algorithm results",
    };
    const rows = (database.tables || []).filter((row) => tableLabels[row.table]);
    target.innerHTML = `<div class="kv"><span>File</span><strong class="mono tiny">${ui.esc(database.path)}</strong></div><div class="kv"><span>Size</span><strong>${humanBytes(database.size_bytes)}</strong></div>
      ${rows.length ? `<div class="data-table-wrap mt-12"><table class="data-table"><thead><tr><th>Data</th><th>Entries</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${ui.esc(tableLabels[row.table])}</td><td>${row.rows === null ? "—" : ui.num(row.rows)}</td></tr>`).join("")}</tbody></table></div>` : ""}`;
  }

  function controlHtml(setting) {
    const meta = metaFor(setting.key);
    const decoded = decodeSetting(setting.value);
    if (meta.type === "density") {
      const d = decoded && typeof decoded === "object" ? decoded : {};
      return `<div class="grid grid-3">
        <div class="field"><label>Low: up to</label><input class="input sc-density" data-k="low_max" type="number" value="${d.low_max ?? 20}"></div>
        <div class="field"><label>Medium: up to</label><input class="input sc-density" data-k="moderate_max" type="number" value="${d.moderate_max ?? 45}"></div>
        <div class="field"><label>High: up to</label><input class="input sc-density" data-k="high_max" type="number" value="${d.high_max ?? 80}"></div>
      </div><div class="tiny muted">Above that: Very high</div>`;
    }
    if (meta.type === "number") return `<input class="input sc-val" type="number" value="${decoded ?? ""}"> <span class="tiny muted">${meta.unit || ""}</span>`;
    if (meta.type === "select") return `<select class="select sc-val">${(meta.options || []).map(([v, l]) => `<option value="${v}" ${String(decoded) === v ? "selected" : ""}>${l}</option>`).join("")}</select>`;
    return `<input class="input sc-val" value="${ui.esc(decoded ?? "")}">`;
  }

  function renderSettings() {
    const target = view.querySelector("#settings-list");
    const available = settings.filter((setting) => LIVE_SETTINGS.includes(setting.key));
    if (!available.length) { target.innerHTML = ui.empty("No settings to change", "The app is using its built-in defaults.", "settings"); return; }
    const groups = {};
    available.forEach((s) => { const cat = metaFor(s.key).category || "General"; (groups[cat] = groups[cat] || []).push(s); });
    const order = (cat) => { const index = CATEGORY_ORDER.indexOf(cat); return index === -1 ? CATEGORY_ORDER.length : index; };
    target.innerHTML = Object.entries(groups).sort(([a], [b]) => order(a) - order(b)).map(([cat, items]) =>
      `<div class="tiny muted settings-group-title">${ui.esc(cat)}</div>` + items.map((setting) => {
        const meta = metaFor(setting.key);
        return `<div class="card setting-card"><div class="card-body">
          <div class="flex between gap-6 flex-wrap"><div><strong>${ui.esc(meta.label)}</strong><div class="tiny muted">${ui.esc(meta.help || "")}</div></div>
          <div class="flex gap-6">${ctx.can("admin") ? `<button class="btn btn-xs" data-save="${ui.attr(setting.key)}">Save</button><button class="btn btn-xs btn-ghost" data-reload="${ui.attr(setting.key)}" title="Discard changes and load the saved values">Revert</button>` : ""}</div></div>
          <div class="mt-8">${controlHtml(setting)}</div>
        </div></div>`;
      }).join("")).join("");
    target.querySelectorAll("[data-save]").forEach((b) => b.addEventListener("click", () => saveSetting(b.dataset.save)));
    target.querySelectorAll("[data-reload]").forEach((b) => b.addEventListener("click", () => loadSettings()));
  }

  async function saveSetting(key) {
    const meta = metaFor(key);
    let value;
    if (meta.type === "density") {
      const row = view.querySelector(`[data-save="${CSS.escape(key)}"]`)?.closest(".card-body");
      const get = (k) => Number(row?.querySelector(`.sc-density[data-k="${k}"]`)?.value || 0);
      const low = get("low_max"), med = get("moderate_max"), high = get("high_max");
      if (!(low < med && med < high)) { ui.toast("Each limit must be higher than the one before.", "warning"); return; }
      value = JSON.stringify({ low_max: low, moderate_max: med, high_max: high });
    } else {
      const row = view.querySelector(`[data-save="${CSS.escape(key)}"]`)?.closest(".card-body");
      const el = row?.querySelector(".sc-val");
      value = el ? String(el.value) : "";
    }
    try {
      await api.put(`/api/system/settings/${encodeURIComponent(key)}`, { value });
      ui.toast("Setting saved.", "success");
      await loadSettings();
    } catch (e) { ui.notifyError(e); }
  }

  function renderBackups() {
    const target = view.querySelector("#backups-list");
    if (!ctx.can("admin")) { target.innerHTML = ui.alertBox("Backup management is available to administrators only.", "info"); return; }
    if (!backups.length) { target.innerHTML = ui.empty("No backups", "Create a snapshot before making structural changes.", "database"); return; }
    target.innerHTML = backups.map((backup) => `<div class="card setting-card"><div class="card-body">
      <div class="flex between gap-6 flex-wrap"><div><strong class="mono tiny">${ui.esc(backup.filename)}</strong><div class="tiny muted">${ui.fmtDate(backup.created_at)} · ${humanBytes(backup.size_bytes)}</div></div>
        <div class="flex gap-6"><button class="btn btn-xs" data-restore="${ui.attr(backup.filename)}" title="Restore this backup">${ui.icon("refresh")} Restore</button><button class="btn btn-xs btn-danger" data-delete-backup="${ui.attr(backup.filename)}" title="Delete this backup" aria-label="Delete backup">${ui.icon("trash")}</button></div>
      </div>
    </div></div>`).join("");
    target.querySelectorAll("[data-restore]").forEach((button) => button.addEventListener("click", () => restoreBackup(button.dataset.restore)));
    target.querySelectorAll("[data-delete-backup]").forEach((button) => button.addEventListener("click", () => deleteBackup(button.dataset.deleteBackup)));
  }

  function renderNotes() {
    const target = view.querySelector("#notes-list");
    if (!notes.length) { target.innerHTML = ui.empty("No notes", "Administrators can record operational context here.", "chat"); return; }
    target.innerHTML = notes.map((note) => `<div class="card setting-card"><div class="card-body">
      <div class="flex between gap-6"><strong>${ui.esc(note.title)}</strong>${ctx.can("admin") ? `<button class="btn btn-xs btn-danger" data-delete-note="${note.id}" title="Delete this note" aria-label="Delete note">${ui.icon("trash")}</button>` : ""}</div>
      <p class="muted" style="font-size:.72rem;line-height:1.55;white-space:pre-wrap;margin-top:6px">${ui.esc(note.body)}</p>
      <div class="tiny muted">${ui.fmtDate(note.created_at)}</div>
    </div></div>`).join("");
    target.querySelectorAll("[data-delete-note]").forEach((button) => button.addEventListener("click", async () => {
      if (!await ui.confirmDialog("Delete this administrator note?", { danger: true, confirmLabel: "Delete" })) return;
      try { await api.del(`/api/system/notes/${button.dataset.deleteNote}`); ui.toast("Note deleted.", "success"); await loadNotes(); }
      catch (error) { ui.notifyError(error); }
    }));
  }

  async function loadInfo() {
    try {
      info = await api.get("/api/system/info");
      renderInfo();
    } catch (error) {
      view.querySelector("#system-stats").innerHTML = ui.alertBox(error.message, "danger");
    }
  }

  async function loadDatabase() {
    if (!ctx.can("admin")) { renderDatabase(); return; }
    try { database = await api.get("/api/system/database"); renderDatabase(); }
    catch (error) { view.querySelector("#database-panel").innerHTML = ui.alertBox(error.message, "danger"); }
  }

  async function loadSettings() {
    try { settings = await api.get("/api/system/settings"); renderSettings(); }
    catch (error) { view.querySelector("#settings-list").innerHTML = ui.alertBox(error.message, "danger"); }
  }

  async function loadBackups() {
    if (!ctx.can("admin")) { renderBackups(); return; }
    try { backups = await api.get("/api/system/backups"); renderBackups(); }
    catch (error) { view.querySelector("#backups-list").innerHTML = ui.alertBox(error.message, "danger"); }
  }

  async function loadNotes() {
    try { notes = await api.get("/api/system/notes"); renderNotes(); }
    catch (error) { view.querySelector("#notes-list").innerHTML = ui.alertBox(error.message, "danger"); }
  }

  function openSetting(setting) {
    if (!setting) return;
    ui.formModal({
      title: `Edit ${setting.key}`,
      subtitle: setting.description || "Stored as JSON in the local database.",
      wide: true,
      fields: [{ name: "value", label: "Value (JSON, number, boolean or text)", type: "textarea", value: editableSetting(setting.value), span: 2, required: true }],
      submitLabel: "Save setting",
      async onSubmit(values, close) {
        await api.put(`/api/system/settings/${encodeURIComponent(setting.key)}`, { value: values.value });
        close();
        ui.toast("Setting saved.", "success");
        await loadSettings();
      },
    });
  }

  function openBackupCreate() {
    ui.formModal({
      title: "Create a database backup",
      subtitle: "A copy of the local database is saved to the backups folder.",
      fields: [{ name: "label", label: "Optional label", value: "", placeholder: "e.g. before changes" }],
      submitLabel: "Create backup",
      async onSubmit(values, close) {
        const created = await api.post("/api/system/backups", undefined, { label: values.label || undefined });
        close();
        ui.toast(`Backup created: ${created.filename}`, "success");
        await loadBackups();
      },
    });
  }

  async function restoreBackup(filename) {
    if (!await ui.confirmDialog(`Replace the current database with “${filename}”? Current data will be overwritten and you may need to sign in again.`, { danger: true, confirmLabel: "Restore backup" })) return;
    try {
      const result = await api.post("/api/system/backups/restore", { filename });
      ui.toast(`Database restored from ${result.filename}. Reload the page to refresh all data.`, "success", 9000);
      await Promise.all([loadInfo(), loadDatabase(), loadSettings(), loadBackups(), loadNotes()]);
    } catch (error) { ui.notifyError(error); }
  }

  async function deleteBackup(filename) {
    if (!await ui.confirmDialog(`Delete backup “${filename}”? This cannot be undone.`, { danger: true, confirmLabel: "Delete backup" })) return;
    try { await api.del(`/api/system/backups/${encodeURIComponent(filename)}`); ui.toast("Backup deleted.", "success"); await loadBackups(); }
    catch (error) { ui.notifyError(error); }
  }

  function openNote() {
    ui.formModal({
      title: "Add an administrator note",
      fields: [
        { name: "title", label: "Title", value: "", required: true },
        { name: "body", label: "Note", type: "textarea", value: "", required: true, span: 2 },
      ],
      submitLabel: "Save note",
      async onSubmit(values, close) {
        await api.post("/api/system/notes", { title: values.title, body: values.body });
        close();
        ui.toast("Note saved.", "success");
        await loadNotes();
      },
    });
  }

  view.querySelector("#refresh-settings").addEventListener("click", () => Promise.all([loadInfo(), loadDatabase(), loadSettings(), loadBackups(), loadNotes()]));
  view.querySelector("#refresh-backups")?.addEventListener("click", loadBackups);
  view.querySelector("#create-backup")?.addEventListener("click", openBackupCreate);
  view.querySelector("#new-note")?.addEventListener("click", openNote);

  await Promise.all([loadInfo(), loadDatabase(), loadSettings(), loadBackups(), loadNotes()]);
  return null;
}
