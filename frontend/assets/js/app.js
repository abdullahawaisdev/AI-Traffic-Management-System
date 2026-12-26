import { api, auth } from "./api.js";
import * as ui from "./ui.js";
import { appState, loadMaps, loadSummary, currentQuery } from "./store.js";

const ROUTES = {
  dashboard: { title: "Dashboard", crumb: "Overview", icon: "dashboard", loader: () => import("./pages/dashboard.js") },
  "local-map": { title: "Local Graph Map", crumb: "Maps & routing", icon: "map", loader: () => import("./pages/local-map-page.js?v=20261202") },
  "real-world": { title: "Real-World Map", crumb: "Maps & routing", icon: "globe", loader: () => import("./pages/real-world.js?v=20261202") },
  "map-builder": { title: "Map Builder", crumb: "Maps & routing", icon: "edit", loader: () => import("./pages/map-builder.js?v=20261208d") },
  "algorithm-lab": { title: "Algorithm Lab", crumb: "Maps & routing", icon: "compare", loader: () => import("./pages/algorithm-lab.js") },
  detection: { title: "Vehicle Detection", crumb: "Live operations", icon: "camera", loader: () => import("./pages/detection.js?v=20261214a") },
  settings: { title: "Settings & Diagnostics", crumb: "System", icon: "settings", loader: () => import("./pages/settings.js") },
  profile: { title: "Profile & Users", crumb: "System", icon: "user", loader: () => import("./pages/profile.js") },
};

const NAV_GROUPS = [
  { label: "Overview", items: ["dashboard"] },
  { label: "Maps & routing", items: ["local-map", "real-world", "map-builder", "algorithm-lab"] },
  { label: "Live operations", items: ["detection"] },
  { label: "System", items: ["settings", "profile"] },
];

let currentCleanup = null;
let renderToken = 0;
let currentRoute = "dashboard";

function initials(name = "") {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export function navigate(target) {
  const clean = String(target || "dashboard").replace(/^#?\/?/, "").split("?")[0];
  if (!ROUTES[clean]) {
    location.hash = "#/dashboard";
    return;
  }
  location.hash = `#/${clean}`;
  document.getElementById("sidebar")?.classList.remove("open");
  document.getElementById("overlay")?.classList.remove("show");
}

function renderNav() {
  const nav = document.getElementById("nav");
  if (!nav) return;
  nav.innerHTML = NAV_GROUPS.map((group) => `
    <div class="nav-section">
      <div class="nav-title">${group.label}</div>
      ${group.items.map((key) => {
        const route = ROUTES[key];
        return `<a class="nav-link ${key === currentRoute ? "active" : ""}" href="#/${key}" data-nav="${key}" title="${ui.esc(route.title)}" aria-label="${ui.esc(route.title)}" ${key === currentRoute ? 'aria-current="page"' : ""}>
          ${ui.icon(route.icon)}
          <span>${route.title}</span>
        </a>`;
      }).join("")}
    </div>`).join("");
  nav.querySelectorAll("[data-nav]").forEach((link) => {
    link.addEventListener("click", () => {
      document.getElementById("sidebar")?.classList.remove("open");
      document.getElementById("overlay")?.classList.remove("show");
    });
  });
}

function updateIdentity() {
  const user = appState.user;
  if (!user) return;
  const name = user.full_name || user.username;
  document.getElementById("side-name").textContent = name;
  const roleLabel = { admin: "Administrator", operator: "Operator", viewer: "Viewer" }[user.role] || "User";
  document.getElementById("side-role").textContent = `${roleLabel} account`;
  document.getElementById("side-avatar").textContent = initials(name);
  const avatar = document.querySelector(".sidebar-user .avatar");
  if (avatar) avatar.title = `${name} (${user.email})`;
}

function updateTopbar() {
  const density = appState.summary?.current_density || "unknown";
  const chip = document.getElementById("density-chip");
  const text = document.getElementById("density-text");
  if (chip && text) {
    chip.classList.remove("warn", "bad", "live");
    if (["high", "critical"].includes(density)) chip.classList.add("bad");
    else if (density === "moderate") chip.classList.add("warn");
    else chip.classList.add("live");
    text.textContent = `Density ${density === "unknown" ? "—" : density}`;
  }
  const engine = document.getElementById("engine-status");
  if (engine) engine.textContent = "Local engine ready";
}

async function refreshTopbar() {
  try {
    await loadSummary();
    updateTopbar();
    renderNav();
  } catch { /* keep last known state; pages show their own errors */ }
}

function setPageMeta(key) {
  const route = ROUTES[key];
  const title = document.getElementById("page-title");
  if (title) title.textContent = route.title;
  document.title = `${route.title} · AITMS`;
  document.querySelector(".crumb-root").textContent = `AITMS / ${route.crumb}`;
}

function clearCurrent() {
  if (typeof currentCleanup === "function") {
    try { currentCleanup(); } catch (error) { console.warn("Page cleanup failed", error); }
  } else if (currentCleanup && typeof currentCleanup.destroy === "function") {
    try { currentCleanup.destroy(); } catch (error) { console.warn("Page cleanup failed", error); }
  }
  currentCleanup = null;
  ui.destroyCharts();
  ui.closeModal();
}

function routeKeyFromHash() {
  const hash = (location.hash || "").replace(/^#\/?/, "");
  const key = hash.split("?")[0] || "dashboard";
  return ROUTES[key] ? key : "dashboard";
}

async function renderCurrent(force = false) {
  let key = routeKeyFromHash();
  // Removed features redirect to the Dashboard (no blank/broken page).
  if (!ROUTES[key]) {
    location.hash = "#/dashboard";
    key = "dashboard";
  }
  currentRoute = key;
  const token = ++renderToken;
  setPageMeta(key);
  renderNav();

  if (!force && key === "dashboard" && appState.summary) updateTopbar();
  clearCurrent();
  const view = document.getElementById("view");
  if (!view) return;
  view.innerHTML = ui.loading("Loading workspace…");
  view.scrollTop = 0;
  window.scrollTo({ top: 0, behavior: "instant" });

  const ctx = {
    api,
    auth,
    state: appState,
    ui,
    navigate,
    refresh: () => renderCurrent(true),
    currentQuery,
    can: (role) => {
      const current = appState.user?.role;
      if (!current) return false;
      if (role === "admin") return current === "admin";
      if (role === "operator") return current === "admin" || current === "operator";
      return true;
    },
    toast: ui.toast,
    refreshTopbar,
  };

  try {
    const module = await ROUTES[key].loader();
    if (token !== renderToken) return;
    if (typeof module.render !== "function") throw new Error(`The ${ROUTES[key].title} page did not provide a render function.`);
    const cleanup = await module.render(view, ctx);
    if (token !== renderToken) {
      if (typeof cleanup === "function") cleanup();
      return;
    }
    currentCleanup = cleanup || null;
  } catch (error) {
    if (token !== renderToken) return;
    console.error(error);
    view.innerHTML = `<div class="card"><div class="card-body">
      ${ui.alertBox(error.message || "The page could not be loaded.", "danger")}
      <div class="mt-16"><button class="btn btn-primary" id="page-retry">${ui.icon("refresh")} Try again</button></div>
    </div></div>`;
    view.querySelector("#page-retry")?.addEventListener("click", () => renderCurrent(true));
  }
}

function bindShell() {
  const sidebar = document.getElementById("sidebar");
  const overlay = document.getElementById("overlay");
  document.getElementById("menu-btn")?.addEventListener("click", () => {
    sidebar.classList.add("open");
    overlay.classList.add("show");
  });
  overlay?.addEventListener("click", () => {
    sidebar.classList.remove("open");
    overlay.classList.remove("show");
  });
  document.getElementById("side-logout")?.addEventListener("click", () => api.logout());
  document.getElementById("top-profile")?.addEventListener("click", () => navigate("profile"));
  document.getElementById("refresh-btn")?.addEventListener("click", () => renderCurrent(true));

  // Collapsible sidebar (desktop) with Ctrl/Cmd+B and persistence.
  const applyCollapsed = (collapsed) => {
    document.body.classList.toggle("collapsed", collapsed);
    try { localStorage.setItem("aitms.sidebarCollapsed", collapsed ? "1" : "0"); } catch { /* ignore */ }
    setTimeout(() => window.dispatchEvent(new Event("resize")), 320);
  };
  applyCollapsed(localStorage.getItem("aitms.sidebarCollapsed") === "1");
  document.getElementById("sidebar-toggle")?.addEventListener("click", () => applyCollapsed(!document.body.classList.contains("collapsed")));
  document.getElementById("theme-toggle")?.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    ui.refreshChartTheme();
    try { localStorage.setItem("aitms.theme", next); } catch { /* ignore */ }
  });
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && (event.key === "b" || event.key === "B")) {
      const target = event.target;
      const tag = target && target.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (target && target.isContentEditable)) return;
      event.preventDefault();
      applyCollapsed(!document.body.classList.contains("collapsed"));
    }
  });
  window.addEventListener("hashchange", () => renderCurrent(false));
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      sidebar.classList.remove("open");
      overlay.classList.remove("show");
    }
  });
}

function fatal(message) {
  const boot = document.getElementById("boot");
  if (!boot) return;
  boot.innerHTML = `<div class="boot-card" style="max-width:430px;text-align:center">
    <div class="boot-logo" style="background:rgba(239,68,68,.16);box-shadow:none;color:#fca5a5">${ui.icon("alert")}</div>
    <h1 style="text-transform:none;letter-spacing:-.01em;font-size:1.05rem">AITMS could not start</h1>
    <p style="line-height:1.6">${ui.esc(message)}</p>
    <div class="flex" style="justify-content:center;flex-wrap:wrap">
      <button class="btn btn-primary" id="fatal-retry">${ui.icon("refresh")} Retry</button>
      <a class="btn" href="/login.html">${ui.icon("logout")} Sign in again</a>
    </div>
  </div>`;
  const iconBox = boot.querySelector(".boot-logo");
  if (iconBox) iconBox.innerHTML = ui.icon("alert");
  boot.querySelector("#fatal-retry")?.addEventListener("click", () => location.reload());
}

async function boot() {
  if (!auth.isSignedIn()) {
    location.replace(`/login.html?next=${encodeURIComponent(location.pathname + location.hash)}`);
    return;
  }
  try {
    appState.user = await api.restoreSession();
  } catch (error) {
    if (error.status === 401) return;
    fatal(error.message || "The session could not be verified.");
    return;
  }
  if (!appState.user) {
    location.replace("/login.html");
    return;
  }

  updateIdentity();
  bindShell();
  renderNav();

  const tasks = [loadMaps().catch((error) => console.warn("Map list failed", error)), refreshTopbar()];
  await Promise.allSettled(tasks);

  document.getElementById("app")?.classList.remove("hidden");
  const bootScreen = document.getElementById("boot");
  bootScreen?.classList.add("fade");
  setTimeout(() => bootScreen?.remove(), 350);

  if (!ROUTES[routeKeyFromHash()]) location.hash = "#/dashboard";
  await renderCurrent();

  // Re-render on hash changes (also redirects removed routes to the Dashboard).
  window.addEventListener("hashchange", () => { renderCurrent(); });

  // Keep the small top-bar density indicator fresh without touching page state.
  setInterval(() => refreshTopbar(), 120000);
}

boot();
