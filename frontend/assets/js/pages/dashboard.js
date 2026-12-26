import { api } from "../api.js";
import * as ui from "../ui.js";

export async function render(view, ctx) {
  view.innerHTML = `
    <div class="section-head">
      <div><div class="eyebrow">Overview</div><h1>Dashboard</h1><p>Your traffic activity at a glance.</p></div>
      <div class="flex gap-6 flex-wrap"><button class="btn" data-go="local-map">${ui.icon("map")} Open map</button><button class="btn btn-primary" data-go="detection">${ui.icon("camera")} Count vehicles</button></div>
    </div>
    <div id="dash-stats" class="grid grid-4 mb-16">${ui.loading("Loading summary…")}</div>
    <div class="grid grid-2 mb-16">
      <div class="card"><div class="card-head"><div><h2>Recent activity</h2><p>Last 5 uploads.</p></div></div><div class="card-body tight" id="dash-recent">${ui.loading("Loading…")}</div></div>
      <div class="card"><div class="card-head"><div><h2>Traffic by hour</h2><p>Vehicles recorded in the last 24 hours.</p></div></div><div class="card-body" style="height:260px"><canvas id="dash-hourly"></canvas></div></div>
    </div>`;

  const statsEl = view.querySelector("#dash-stats");
  const recentEl = view.querySelector("#dash-recent");

  function statCard(label, value, sub, icon, tone) {
    return `<div class="card stat"><div class="stat-top"><div><div class="stat-label">${ui.esc(label)}</div><div class="stat-value">${value}</div><div class="stat-sub">${ui.esc(sub)}</div></div><div class="stat-icon">${ui.icon(icon)}</div></div></div>`;
  }

  try {
    const [summary, detections] = await Promise.all([
      api.get("/api/dashboard/summary"),
      api.get("/api/traffic/detections", { limit: 5 }),
    ]);
    const counts = summary.counts || {};
    const density = summary.density || {};
    const series = summary.series || [];
    const byInter = (density.by_intersection || []).slice().sort((a, b) => (b.vehicles || 0) - (a.vehicles || 0));
    const top = byInter[0];
    const recent = detections.items || [];

    statsEl.innerHTML =
      statCard("Vehicles (24h)", ui.num(summary.vehicles_last_24h), "Across uploaded media", "car") +
      statCard("Uploads analysed", ui.num(counts.detections), "Images and videos", "camera") +
      statCard("Busiest road", top ? ui.esc(top.name) : "—", top ? `${ui.num(top.vehicles || 0)} vehicles recorded` : "No data yet", "traffic") +
      statCard("Current level", ui.esc(ui.titleCase(density.current_level || "—")), "From recorded data", "activity");

    statsEl.querySelectorAll(".stat-value").forEach((el) => {
      const raw = (el.textContent || "").replace(/,/g, "").trim();
      if (/^\d+$/.test(raw)) ui.countUp(el, Number(raw));
    });

    recentEl.innerHTML = recent.length
      ? recent.map((r) => `<div class="flex between" style="padding:8px 0;border-bottom:1px solid var(--border)">
          <div class="flex gap-8"><span class="stat-icon">${ui.icon("camera")}</span><div><strong>${ui.esc(r.original_filename || "Media")}</strong><div class="tiny muted">${ui.esc(r.source_type)} · ${ui.num(r.total_vehicles)} vehicles</div></div></div>
          <span class="tiny muted">${ui.timeAgo(r.created_at)}</span></div>`).join("")
      : ui.empty("No uploads yet", "Count vehicles to see activity here.", "camera");

    const labels = series.map((p) => p.timestamp);
    const values = series.map((p) => p.vehicles);
    ui.makeChart(view.querySelector("#dash-hourly"), {
      type: "bar",
      data: { labels, datasets: [{ label: "Vehicles", data: values, backgroundColor: "#0F766E" }] },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, title: { display: true, text: "vehicles" } } },
      },
    });
  } catch (error) {
    statsEl.innerHTML = ui.alertBox(error.message, "danger");
    recentEl.innerHTML = "";
  }
  return null;
}