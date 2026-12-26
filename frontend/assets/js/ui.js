/* Shared UI helpers, icons, formatting, charts, modals and toasts. */
const ICONS = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  map: '<path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3Z"/><path d="M9 3v15M15 6v15"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  route: '<circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="5" r="2.5"/><path d="M8.5 19H15a4 4 0 0 0 0-8H9a4 4 0 0 1 0-8h6.5"/>',
  traffic: '<path d="M12 3 4 20h16L12 3Z"/><path d="M12 9v4M12 16.5v.5"/>',
  camera: '<path d="M4 7h3l2-3h6l2 3h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Z"/><circle cx="12" cy="13" r="3.5"/>',
  signal: '<rect x="7" y="2" width="10" height="20" rx="3"/><circle cx="12" cy="7" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="17" r="2"/>',
  emergency: '<path d="M12 2 3 21h18L12 2Z"/><path d="M12 8v5M12 17v.5"/>',
  prediction: '<path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9Z"/><path d="M19 15.5 20 18l2.5 1-2.5 1-1 2.5-1-2.5L15 19l2.5-1Z"/>',
  incident: '<path d="M10.3 3.7 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.7a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17v.5"/>',
  bulb: '<path d="M9 18h6M10 22h4"/><path d="M8 14a6 6 0 1 1 8 0c-.8.7-1.2 1.5-1.3 2.5H9.3C9.2 15.5 8.8 14.7 8 14Z"/>',
  analytics: '<path d="M3 3v18h18"/><path d="M7 15v3M12 9v9M17 5v13"/>',
  logs: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h5"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.83 2.83-.06-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1 1.55V21h-4v-.08a1.7 1.7 0 0 0-1.06-1.55 1.7 1.7 0 0 0-1.88.34l-.06.06-2.83-2.83.06-.06A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.55-1H3v-4h.08a1.7 1.7 0 0 0 1.55-1.06 1.7 1.7 0 0 0-.34-1.88l-.06-.06 2.83-2.83.06.06A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.55V3h4v.08a1.7 1.7 0 0 0 1.06 1.55 1.7 1.7 0 0 0 1.88-.34l.06-.06 2.83 2.83-.06.06A1.7 1.7 0 0 0 19.4 9c.14.37.5.64.92.7H21v4h-.08a1.7 1.7 0 0 0-1.52 1.3Z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14-5L3 9M3 4v5h5M4 13a8 8 0 0 0 14 5l3-3M21 20v-5h-5"/>',
  play: '<path d="m7 4 13 8-13 8Z"/>',
  pause: '<path d="M8 4v16M16 4v16"/>',
  stop: '<rect x="5" y="5" width="14" height="14" rx="1"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 15H6L5 6M10 11v6M14 11v6"/>',
  save: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z"/><path d="M17 21v-8H7v8M7 3v5h8"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  check: '<path d="m20 6-11 11-5-5"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m11 12 9-9M16 3l5 5M18 6l2-2"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/>',
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  arrowLeft: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  compare: '<path d="M8 3 3 8l5 5M3 8h12M16 21l5-5-5-5M21 16H9"/>',
  layers: '<path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 17l9 5 9-5"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
  alert: '<path d="M10.3 3.7 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.7a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17v.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8v.5"/>',
  success: '<circle cx="12" cy="12" r="9"/><path d="m8.5 12 2.4 2.4 4.8-5"/>',
  error: '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6M15 9l-6 6"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  external: '<path d="M15 3h6v6M10 14 21 3M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  filter: '<path d="M3 5h18l-7 8v5l-4 2v-7Z"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  car: '<path d="m5 17-1 3M19 17l1 3M3 13l2-5h14l2 5v4H3Z"/><circle cx="7" cy="15" r="1"/><circle cx="17" cy="15" r="1"/>',
  network: '<rect x="9" y="2" width="6" height="6" rx="1"/><rect x="2" y="16" width="6" height="6" rx="1"/><rect x="16" y="16" width="6" height="6" rx="1"/><path d="M12 8v4M5 16v-2h14v2"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5"/>',
  filterList: '<path d="M4 6h16M7 12h10M10 18h4"/>',
  bolt: '<path d="M13 2 4 14h6l-1 8 9-12h-6Z"/>',
  location: '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
  chat: '<path d="M21 15a4 4 0 0 1-4 4H8l-5 3V6a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4Z"/>',
};

export function icon(name, className = "") {
  const body = ICONS[name] || ICONS.info;
  return `<svg class="${className}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

export function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function attr(value) { return esc(value); }

export function num(value, digits = 0) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return number.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

export const fmtNum = num;

export function countUp(el, target, duration = 600) {
  if (!el) return;
  const end = Number(target) || 0;
  if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.textContent = end.toLocaleString();
    return;
  }
  const start = performance.now();
  function tick(now) {
    const p = Math.min(1, (now - start) / duration);
    el.textContent = Math.round(end * p).toLocaleString();
    if (p < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

export function fixed(value, digits = 1) {
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits) : "—";
}

export function pct(value, digits = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? `${number.toFixed(digits)}%` : "—";
}

export function parseDate(value) {
  if (!value) return null;
  if (value instanceof Date) return value;
  let text = String(value);
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(text)) text += "Z";
  const date = new Date(text);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function fmtDate(value, withTime = true) {
  const date = parseDate(value);
  if (!date) return "—";
  return date.toLocaleString("en-GB", {
    day: "numeric", month: "short", year: "numeric",
    ...(withTime ? { hour: "numeric", minute: "2-digit", hour12: true } : {}),
  });
}

export function fmtTime(value) {
  const date = parseDate(value);
  if (!date) return "—";
  return date.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function timeAgo(value) {
  const date = parseDate(value);
  if (!date) return "—";
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 0) return "just now";
  if (seconds < 45) return `${seconds}s ago`;
  if (seconds < 90) return "1 min ago";
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
  if (seconds < 7200) return "1 hr ago";
  if (seconds < 86400) return `${Math.round(seconds / 3600)} hr ago`;
  if (seconds < 172800) return "yesterday";
  if (seconds < 2592000) return `${Math.round(seconds / 86400)} days ago`;
  return fmtDate(value, false);
}

export function titleCase(value) {
  return String(value ?? "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function toneFor(value) {
  const text = String(value ?? "").toLowerCase().replaceAll(" ", "_");
  if (["low", "success", "completed", "online", "ok", "resolved", "closed", "done", "actioned", "open"].includes(text)) return "low";
  if (["moderate", "warning", "medium", "in_progress", "planned", "active", "acknowledged", "under_construction", "restricted"].includes(text)) return "moderate";
  if (["high", "critical", "danger", "blocked", "failed", "error", "cancelled"].includes(text)) return "high";
  if (["info", "dismissed", "simulated", "none"].includes(text)) return "info";
  return "neutral";
}

export function badge(value, extra = "") {
  if (value === null || value === undefined || value === "") return '<span class="badge badge-neutral">—</span>';
  const text = String(value);
  return `<span class="badge badge-${toneFor(text)} ${extra}">${esc(titleCase(text))}</span>`;
}

export function densityBadge(value) { return badge(value || "unknown"); }
export function statusBadge(value) { return badge(value || "unknown"); }
export function severityBadge(value) { return badge(value || "medium"); }

export function sourceBadge(isSimulated) {
  return isSimulated
    ? '<span class="badge badge-info"><span class="dot"></span>Simulated</span>'
    : '<span class="badge badge-low"><span class="dot"></span>Measured</span>';
}

export function empty(title, text = "", iconName = "info") {
  return `<div class="empty"><div class="empty-icon">${icon(iconName)}</div><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ""}</div>`;
}

export function loading(text = "Loading data…") {
  return `<div class="loading-panel"><span class="spinner dark"></span><span>${esc(text)}</span></div>`;
}

export function alertBox(text, kind = "info", iconName = null) {
  const chosen = iconName || ({ info: "info", warn: "alert", danger: "error", success: "success" }[kind] || "info");
  return `<div class="alert alert-${kind}">${icon(chosen)}<div>${esc(text)}</div></div>`;
}

export function toast(message, type = "info", timeout = 4400) {
  const stack = document.getElementById("toasts");
  if (!stack) return;
  const node = document.createElement("div");
  node.className = `toast ${type}`;
  const iconName = type === "success" ? "success" : type === "error" ? "error" : type === "warning" ? "alert" : "info";
  node.innerHTML = `${icon(iconName)}<div class="toast-msg">${esc(message)}</div><button class="toast-close" aria-label="Dismiss">${icon("x")}</button>`;
  node.querySelector(".toast-close").addEventListener("click", () => node.remove());
  stack.appendChild(node);
  setTimeout(() => {
    node.style.opacity = "0";
    node.style.transition = "opacity .2s ease";
    setTimeout(() => node.remove(), 220);
  }, timeout);
}

export function notifyError(error) {
  toast(error?.message || "Something went wrong.", "error", 7000);
  console.error(error);
}

let modalState = null;

export function openModal({ title, subtitle = "", body = "", footer = "", wide = false, closable = true, onMount = null }) {
  closeModal();
  const root = document.getElementById("modal-root");
  if (!root) return null;
  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";
  backdrop.innerHTML = `
    <div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head">
        <div><h2>${esc(title)}</h2>${subtitle ? `<p>${esc(subtitle)}</p>` : ""}</div>
        ${closable ? `<button class="icon-btn" data-close aria-label="Close">${icon("x")}</button>` : ""}
      </div>
      <div class="modal-body">${body}</div>
      ${footer ? `<div class="modal-foot">${footer}</div>` : ""}
    </div>`;
  root.appendChild(backdrop);
  const close = () => closeModal();
  const onKey = (event) => {
    if (event.key === "Escape" && closable) close();
  };
  document.addEventListener("keydown", onKey);
  backdrop.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", close));
  backdrop.addEventListener("mousedown", (event) => {
    if (event.target === backdrop && closable) close();
  });
  modalState = { backdrop, onKey };
  if (onMount) onMount(backdrop.querySelector(".modal"), close);
  return { root: backdrop, close };
}

export function closeModal() {
  if (!modalState) return;
  modalState.backdrop.remove();
  document.removeEventListener("keydown", modalState.onKey);
  modalState = null;
}

export function confirmDialog(message, { title = "Confirm action", confirmLabel = "Confirm", danger = false } = {}) {
  return new Promise((resolve) => {
    const modal = openModal({
      title,
      body: `<p class="muted" style="font-size:.82rem">${esc(message)}</p>`,
      footer: `<button class="btn" data-cancel>Cancel</button><button class="btn ${danger ? "btn-danger" : "btn-primary"}" data-confirm>${esc(confirmLabel)}</button>`,
      onMount(root, close) {
        root.querySelector("[data-cancel]").addEventListener("click", () => { close(); resolve(false); });
        root.querySelector("[data-confirm]").addEventListener("click", () => { close(); resolve(true); });
      },
    });
    if (!modal) resolve(false);
  });
}

export function formModal({ title, subtitle = "", fields = [], submitLabel = "Save", wide = false, onSubmit }) {
  const body = `<form id="modal-form" class="form-grid">${fields.map((field) => field.html || `
    <div class="field ${field.span === 2 ? "span-2" : ""}">
      <label for="mf-${attr(field.name)}">${esc(field.label || field.name)}</label>
      ${field.type === "textarea"
        ? `<textarea class="textarea" id="mf-${attr(field.name)}" name="${attr(field.name)}" ${field.required ? "required" : ""} placeholder="${attr(field.placeholder || "")}">${esc(field.value || "")}</textarea>`
        : field.type === "select"
          ? `<select class="select" id="mf-${attr(field.name)}" name="${attr(field.name)}">${(field.options || []).map((option) => `<option value="${attr(option.value)}" ${String(option.value) === String(field.value) ? "selected" : ""}>${esc(option.label)}</option>`).join("")}</select>`
          : field.type === "checkbox"
            ? `<label class="check"><input type="checkbox" id="mf-${attr(field.name)}" name="${attr(field.name)}" ${field.value ? "checked" : ""}> ${esc(field.checkLabel || field.label || "")}</label>`
            : `<input class="input" id="mf-${attr(field.name)}" name="${attr(field.name)}" type="${field.type || "text"}" value="${attr(field.value ?? "")}" ${field.required ? "required" : ""} ${field.minLength !== undefined ? `minlength="${attr(field.minLength)}"` : ""} ${field.min !== undefined ? `min="${attr(field.min)}"` : ""} ${field.max !== undefined ? `max="${attr(field.max)}"` : ""} ${field.step !== undefined ? `step="${attr(field.step)}"` : ""} placeholder="${attr(field.placeholder || "")}">`
      }</div>`).join("")}</form>`;
  const modal = openModal({
    title, subtitle, body, wide,
    footer: `<button class="btn" data-cancel>Cancel</button><button class="btn btn-primary" data-submit>${esc(submitLabel)}</button>`,
    onMount(root, close) {
      const form = root.querySelector("#modal-form");
      root.querySelector("[data-cancel]").addEventListener("click", close);
      const button = root.querySelector("[data-submit]");
      const submit = async () => {
        if (!form.reportValidity()) return;
        const values = {};
        fields.forEach((field) => {
          const input = form.elements[field.name];
          if (!input) return;
          if (field.type === "checkbox") values[field.name] = input.checked;
          else if (field.type === "number") values[field.name] = input.value === "" ? null : Number(input.value);
          else values[field.name] = input.value;
        });
        setBusy(button, true);
        try {
          await onSubmit(values, close, root);
        } catch (error) {
          notifyError(error);
          setBusy(button, false);
        }
      };
      button.addEventListener("click", submit);
      form.addEventListener("submit", (event) => { event.preventDefault(); submit(); });
      setTimeout(() => form.querySelector("input, select, textarea")?.focus(), 60);
    },
  });
  return modal;
}

export function setBusy(button, busy, busyLabel = "") {
  if (!button) return;
  if (busy) {
    if (!button.dataset.originalHtml) button.dataset.originalHtml = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span>${busyLabel ? `<span>${esc(busyLabel)}</span>` : ""}`;
  } else {
    button.disabled = false;
    if (button.dataset.originalHtml) {
      button.innerHTML = button.dataset.originalHtml;
      delete button.dataset.originalHtml;
    }
  }
}

let charts = [];

function chartTextColor() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "#CBD5E1" : "#475569";
}

function chartBorderColor() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "rgba(148,163,184,.11)" : "rgba(15,23,42,.10)";
}

function applyChartDefaults() {
  if (!window.Chart) return;
  Chart.defaults.color = chartTextColor();
  Chart.defaults.borderColor = chartBorderColor();
  Chart.defaults.font.family = '"Segoe UI", "Inter", system-ui, sans-serif';
  Chart.defaults.font.size = 10;
  Chart.defaults.plugins.legend.labels.usePointStyle = true;
  Chart.defaults.plugins.legend.labels.boxWidth = 7;
  Chart.defaults.plugins.legend.labels.boxHeight = 7;
  Chart.defaults.plugins.legend.labels.padding = 12;
  Chart.defaults.plugins.tooltip.backgroundColor = "rgba(11,17,32,.96)";
  Chart.defaults.plugins.tooltip.borderColor = "rgba(148,163,184,.28)";
  Chart.defaults.plugins.tooltip.borderWidth = 1;
  Chart.defaults.plugins.tooltip.titleColor = "#e5e7eb";
  Chart.defaults.plugins.tooltip.bodyColor = "#cbd5e1";
  Chart.defaults.plugins.tooltip.padding = 9;
  Chart.defaults.plugins.tooltip.cornerRadius = 7;
  Chart.defaults.elements.point.radius = 2.5;
  Chart.defaults.elements.point.hoverRadius = 4;
  Chart.defaults.elements.line.tension = 0.32;
  Chart.defaults.maintainAspectRatio = false;
}

export function makeChart(canvas, config) {
  if (!canvas || !window.Chart) return null;
  applyChartDefaults();
  if (canvas._aitmsChart) canvas._aitmsChart.destroy();
  const chart = new Chart(canvas.getContext("2d"), config);
  canvas._aitmsChart = chart;
  charts.push(chart);
  return chart;
}

export function refreshChartTheme() {
  if (!window.Chart) return;
  applyChartDefaults();
  charts.forEach((chart) => {
    try {
      chart.options.color = Chart.defaults.color;
      chart.options.borderColor = Chart.defaults.borderColor;
      chart.update("none");
    } catch { /* chart already removed */ }
  });
}

export function destroyCharts() {
  charts.forEach((chart) => { try { chart.destroy(); } catch { /* already gone */ } });
  charts = [];
}

export function lineGradient(ctx, hex, height = 220) {
  const gradient = ctx.createLinearGradient(0, 0, 0, height);
  gradient.addColorStop(0, `${hex}55`);
  gradient.addColorStop(1, `${hex}00`);
  return gradient;
}

export function debounce(fn, wait = 250) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

export function sleep(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

export function copyText(text) {
  if (navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text).then(() => toast("Copied to clipboard", "success"));
  }
  const area = document.createElement("textarea");
  area.value = text;
  document.body.appendChild(area);
  area.select();
  try { document.execCommand("copy"); toast("Copied to clipboard", "success"); }
  finally { area.remove(); }
  return Promise.resolve();
}

export function progressBar(value, tone = "") {
  const width = Math.max(0, Math.min(100, Number(value) || 0));
  return `<div class="progress ${tone}"><span style="width:${width}%"></span></div>`;
}

export function formatDistance(km) {
  const value = Number(km);
  if (!Number.isFinite(value)) return "—";
  return value < 1 ? `${Math.round(value * 1000)} m` : `${value.toFixed(value < 10 ? 2 : 1)} km`;
}

export function formatMinutes(minutes) {
  const value = Number(minutes);
  if (!Number.isFinite(value)) return "—";
  if (value < 60) return `${value.toFixed(1)} min`;
  return `${Math.floor(value / 60)} h ${Math.round(value % 60)} min`;
}

export function formToObject(form) {
  const values = {};
  new FormData(form).forEach((value, key) => {
    if (value === "") return;
    values[key] = value;
  });
  form.querySelectorAll('input[type="checkbox"]').forEach((input) => { values[input.name] = input.checked; });
  form.querySelectorAll('input[type="number"]').forEach((input) => {
    if (values[input.name] !== undefined) values[input.name] = Number(values[input.name]);
  });
  return values;
}

export function optionsHtml(items, selected = null, placeholder = null) {
  const rows = [];
  if (placeholder) rows.push(`<option value="">${esc(placeholder)}</option>`);
  items.forEach((item) => {
    const value = typeof item === "object" ? item.value : item;
    const label = typeof item === "object" ? item.label : item;
    rows.push(`<option value="${attr(value)}" ${String(value) === String(selected) ? "selected" : ""}>${esc(label)}</option>`);
  });
  return rows.join("");
}

export function mapLabel(customMap) {
  return `${customMap.name}${customMap.is_default ? " (default)" : ""}`;
}

export function dataNote(text = "Simulated demo history is labelled; measured values come from uploads and manual observations.") {
  return `<div class="alert alert-info">${icon("info")}<div>${esc(text)}</div></div>`;
}

export function getQuery() {
  const hash = location.hash || "";
  const queryIndex = hash.indexOf("?");
  return new URLSearchParams(queryIndex >= 0 ? hash.slice(queryIndex + 1) : "");
}

export function showSourceMarker(simulated) {
  return simulated ? "Simulated" : "Measured";
}
