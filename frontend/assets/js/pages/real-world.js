import { api } from "../api.js";
import * as ui from "../ui.js";

const ROUTE_TYPES = [
  ["fastest_time", "Fastest estimated time"],
  ["shortest_distance", "Shortest distance"],
  ["traffic_aware", "Traffic-aware (estimated adjustment)"],
];

const ALGORITHMS = [
  ["osrm", "OSRM (default road routing)"],
  ["bfs", "Breadth-First (BFS)"],
  ["dfs", "Depth-First (DFS)"],
  ["ucs", "Uniform Cost (UCS)"],
  ["dijkstra", "Dijkstra"],
  ["greedy", "Greedy Best-First"],
  ["astar", "A* Search"],
];

export async function render(view, ctx) {
  view.innerHTML = `
    <div class="section-head">
      <div><div class="eyebrow">Live road map</div><h1>Real-world map</h1><p>Search places and find road routes. Needs an internet connection.</p></div>
      <div class="flex gap-6 flex-wrap"><button class="btn" id="clear-route">${ui.icon("x")} Clear route</button></div>
    </div>
    <div class="card mb-16">
      <div class="card-body">
        <div class="grid grid-4">
          <div class="field"><label for="place-query">Find a place</label><div class="flex gap-6"><input class="input" id="place-query" placeholder="City, street or landmark" autocomplete="off"><button class="btn btn-primary" id="search-places" title="Search">${ui.icon("search")}</button></div></div>
          <div class="field"><label for="place-target">Click result sets</label><select class="select" id="place-target"><option value="start">Start point</option><option value="end">Destination</option></select></div>
          <div class="field"><label for="real-algorithm">Algorithm</label><select class="select" id="real-algorithm">${ALGORITHMS.map(([value, label]) => `<option value="${value}" ${value === "osrm" ? "selected" : ""}>${label}</option>`).join("")}</select></div>
          <div class="field"><label for="real-route-type">Route objective</label><select class="select" id="real-route-type">${ROUTE_TYPES.map(([value, label]) => `<option value="${value}">${label}</option>`).join("")}</select></div>
        </div>
        <div class="flex gap-6 mt-8 flex-wrap items-center">
          <span class="tiny muted">Start: <strong id="start-label">Not set</strong></span>
          <span class="tiny muted">Destination: <strong id="end-label">Not set</strong></span>
          <button class="btn btn-sm" data-click-mode="start">${ui.icon("target")} Click start</button>
          <button class="btn btn-sm" data-click-mode="end">${ui.icon("location")} Click destination</button>
          <button class="btn btn-sm btn-ghost" id="swap-points">${ui.icon("compare")} Swap</button>
          <label class="check"><input type="checkbox" id="alternatives-toggle" checked> Request alternatives</label>
          <label class="check"><input type="checkbox" id="emergency-toggle"> Priority estimate</label>
          <button class="btn btn-primary" id="calculate-real-route">${ui.icon("route")} Calculate road route</button>
        </div>
        <div class="help" id="alternatives-help">Alternative routes are available in OSRM mode only.</div>
      </div>
    </div>
    <div id="geocode-results" class="list-select mb-16"></div>
    <div class="card map-stage mb-16">
      <div class="map-stage-head">
        <span class="title">OpenStreetMap</span>
        <span class="spacer"></span>
        <span class="tiny muted" id="click-mode-hint">Click the map to set the start point.</span>
        <button class="btn btn-sm" id="fit-map" title="Fit route">${ui.icon("target")} Fit</button>
      </div>
      <div class="real-map-wrap">
        <div id="real-map" class="real-map"></div>
      </div>
      <div class="map-legend">
        <span><i class="legend-swatch green"></i> Main route</span>
        <span><i class="legend-swatch yellow"></i> Alternative</span>
        <span><i class="legend-swatch red"></i> Reported road issue nearby</span>
      </div>
      <div id="tm-legend" class="map-legend"></div>
    </div>
    <div class="card">
      <div class="card-head"><div><h2>Route result</h2><p>Distance, time and alternatives.</p></div></div>
      <div class="card-body" id="real-route-result">${ui.empty("No route calculated", "Set a start and destination, then calculate a road route.", "route")}</div>
    </div>`;

  let config = null;
  let map = null;
  let startPoint = null;
  let endPoint = null;
  let startMarker = null;
  let endMarker = null;
  let routeLayers = [];
  let incidentLayers = [];
  let clickMode = "start";
  let routes = [];
  let lastPayload = null;
  let destroyed = false;

  const mapEl = view.querySelector("#real-map");
  const resultEl = view.querySelector("#real-route-result");
  const modeHint = view.querySelector("#click-mode-hint");

  function setClickMode(mode) {
    clickMode = mode;
    view.querySelectorAll("[data-click-mode]").forEach((button) => button.classList.toggle("active", button.dataset.clickMode === mode));
    modeHint.textContent = `Click the map to set the ${mode === "start" ? "start point" : "destination"}.`;
  }

  function markerIcon(kind) {
    return window.L.divIcon({
      className: "aitms-real-marker",
      html: `<div class="map-marker-pin ${kind}"><span>${kind === "start" ? "A" : "B"}</span></div>`,
      iconSize: [26, 26],
      iconAnchor: [13, 26],
    });
  }

  function updatePointLabels() {
    view.querySelector("#start-label").textContent = startPoint ? startPoint.label : "Not set";
    view.querySelector("#end-label").textContent = endPoint ? endPoint.label : "Not set";
  }

  function setPoint(kind, lat, lon, label = "") {
    const point = { lat: Number(lat), lon: Number(lon), label: label || `${Number(lat).toFixed(5)}, ${Number(lon).toFixed(5)}` };
    if (kind === "start") {
      startPoint = point;
      if (startMarker) map.removeLayer(startMarker);
      startMarker = window.L.marker([point.lat, point.lon], { icon: markerIcon("start"), title: `Start: ${point.label}` }).addTo(map);
    } else {
      endPoint = point;
      if (endMarker) map.removeLayer(endMarker);
      endMarker = window.L.marker([point.lat, point.lon], { icon: markerIcon("end"), title: `Destination: ${point.label}` }).addTo(map);
    }
    updatePointLabels();
    map.panTo([point.lat, point.lon]);
    setClickMode(kind === "start" ? "end" : "start");
  }

  async function reverseLabel(kind, lat, lon) {
    try {
      const result = await api.get("/api/realworld/reverse", { lat, lon });
      const display = result.display_name || `${Number(lat).toFixed(5)}, ${Number(lon).toFixed(5)}`;
      if (kind === "start" && startPoint) {
        startPoint.label = display;
        startMarker?.bindTooltip(display);
      } else if (kind === "end" && endPoint) {
        endPoint.label = display;
        endMarker?.bindTooltip(display);
      }
      updatePointLabels();
    } catch {
      /* Coordinates remain a valid label when reverse geocoding is unavailable. */
    }
  }

  function clearRouteLayers() {
    routeLayers.forEach((layer) => map?.removeLayer(layer));
    incidentLayers.forEach((layer) => map?.removeLayer(layer));
    routeLayers = [];
    incidentLayers = [];
    routes = [];
  }

  function drawRoutes(payload) {
    lastPayload = payload;
    clearRouteLayers();
    routes = payload.routes || [];
    const bounds = [];
    // Explored edges (graph-algorithm modes only) — soft blue, under the route.
    (payload.explored_segments || []).forEach((segment) => {
      if (!segment || segment.length < 2) return;
      const line = window.L.polyline(segment, {
        color: "#60A5FA",
        weight: 5,
        opacity: 0.55,
      }).addTo(map);
      line.bindTooltip("Explored path");
      routeLayers.push(line);
      bounds.push(...segment);
    });
    // Main route green + thick on top; alternatives distinct colours, thinner.
    const altColors = ["#3B82F6", "#F59E0B", "#A78BFA", "#94A3B8"];
    const main = routes.find((r) => r.is_recommended) || routes[0];
    let altIndex = 0;
    routes.forEach((route) => {
      if (!route.geometry?.length) return;
      bounds.push(...route.geometry);
      if (route === main) return;
      const color = altColors[altIndex % altColors.length];
      altIndex += 1;
      const line = window.L.polyline(route.geometry, {
        color, weight: 4, opacity: 0.85,
      }).addTo(map);
      line.bindTooltip(`Alternative · ${ui.formatDistance(route.distance_km)} · ${ui.formatMinutes(route.adjusted_duration_min)}`);
      line.on("click", () => setMainRoute(route.id));
      routeLayers.push(line);
    });
    if (main?.geometry?.length) {
      const line = window.L.polyline(main.geometry, { color: "#22C55E", weight: 7, opacity: 1 }).addTo(map);
      line.bindTooltip(`Main route · ${ui.formatDistance(main.distance_km)} · ${ui.formatMinutes(main.adjusted_duration_min)}`);
      line.on("click", () => showRouteDetail(main));
      routeLayers.push(line);
    }
    // Recorded incidents near any route.
    routes.forEach((route) => {
      (route.incidents || []).forEach((incident) => {
        const geometry = route.geometry[Math.min(route.geometry.length - 1, Math.round(route.geometry.length / 2))];
        if (!geometry) return;
        const marker = window.L.circleMarker(geometry, { radius: 9, color: "#EF4444", fillColor: "#EF4444", fillOpacity: 0.25, weight: 2 })
          .addTo(map)
          .bindPopup(`<strong>${ui.esc(incident.title)}</strong><br>Reported road issue near this route (about ${ui.num(incident.distance_m)} m away).<br>${ui.esc(incident.note || "")}`);
        incidentLayers.push(marker);
      });
    });
    (startPoint ? [[startPoint.lat, startPoint.lon]] : []).concat(endPoint ? [[endPoint.lat, endPoint.lon]] : []).forEach((point) => bounds.push(point));
    if (bounds.length) map.fitBounds(bounds, { padding: [34, 34] });
    resultEl.innerHTML = renderRoutes(payload);
    renderLegend();
    resultEl.querySelectorAll("[data-focus-route]").forEach((button) => button.addEventListener("click", () => {
      const route = routes.find((item) => String(item.id) === button.dataset.focusRoute);
      if (!route?.geometry?.length) return;
      map.fitBounds(route.geometry, { padding: [30, 30] });
      showRouteDetail(route);
    }));
  }

  function setMainRoute(id) {
    routes.forEach((r) => { r.is_recommended = String(r.id) === String(id); });
    if (lastPayload) drawRoutes(lastPayload);
  }

  function renderLegend() {
    const el = view.querySelector("#tm-legend");
    if (!el) return;
    if (!routes.length) { el.innerHTML = ""; return; }
    const altColors = ["#3B82F6", "#F59E0B", "#A78BFA", "#94A3B8"];
    const main = routes.find((r) => r.is_recommended) || routes[0];
    let altIndex = 0;
    const items = routes.map((r) => {
      const isMain = r === main;
      const color = isMain ? "#22C55E" : altColors[altIndex++ % altColors.length];
      return `<span class="tm-legend-item" data-legend-route="${r.id}" style="cursor:pointer"><i class="legend-swatch" style="background:${color}"></i> ${isMain ? "Main" : "Alt"} · ${ui.formatDistance(r.distance_km)} · ${ui.formatMinutes(r.adjusted_duration_min)}</span>`;
    }).join("");
    el.innerHTML = `<span class="tiny muted">Click a route to make it main:</span> ${items}`;
    el.querySelectorAll("[data-legend-route]").forEach((item) => item.addEventListener("click", () => setMainRoute(item.dataset.legendRoute)));
  }

  function showRouteDetail(route) {
    const steps = route.steps || [];
    ui.openModal({
      title: `Route ${Number(route.id) + 1}${route.is_recommended ? " · recommended" : ""}`,
      subtitle: route.summary || "Road-network route",
      wide: true,
      body: `<div class="kv"><span>Distance</span><strong>${ui.formatDistance(route.distance_km)}</strong></div>
        <div class="kv"><span>OSRM duration</span><strong>${ui.formatMinutes(route.duration_min)}</strong></div>
        <div class="kv"><span>Adjusted ETA</span><strong>${ui.formatMinutes(route.adjusted_duration_min)}</strong></div>
        <div class="kv"><span>Ranking metric</span><strong>${ui.esc(route.rank_metric || "")}</strong></div>
        <div class="mt-12">${ui.alertBox(route.traffic_note || "", "info")}</div>
        ${route.priority_note ? `<div class="mt-8">${ui.alertBox(route.priority_note, "warn")}</div>` : ""}
        ${route.incidents?.length ? `<div class="mt-12">${route.incidents.map((incident) => `<div class="alert alert-warn">${ui.icon("incident")}<div><strong>${ui.esc(incident.title)}</strong><br>${ui.esc(incident.note || "")}<br><span class="tiny">About ${ui.num(incident.distance_m)} m from route · ${ui.esc(incident.severity)}</span></div></div>`).join("")}</div>` : ""}
        <div class="mt-12"><div class="tiny muted mb-6">Turn-by-turn steps</div><div class="data-table-wrap"><table class="data-table"><thead><tr><th>#</th><th>Instruction</th><th>Road</th><th>Distance</th><th>Duration</th></tr></thead><tbody>${steps.map((step, index) => `<tr><td>${index + 1}</td><td>${ui.esc(step.instruction)}</td><td>${ui.esc(step.name)}</td><td>${ui.formatDistance((step.distance_m || 0) / 1000)}</td><td>${ui.fixed((step.duration_s || 0) / 60, 1)} min</td></tr>`).join("")}</tbody></table></div></div>`,
    });
  }

  function renderRoutes(payload) {
    if (!routes.length) return ui.alertBox("No route was returned by the provider.", "warn");
    const metrics = payload.algorithm_metrics;
    const algorithmStats = payload.algorithm
      ? `<div class="grid grid-2 tiny mt-8">
          <div class="kv"><span>Distance</span><strong>${ui.formatDistance(routes[0]?.distance_km)}</strong></div>
          <div class="kv"><span>Est. time</span><strong>${ui.formatMinutes(routes[0]?.adjusted_duration_min)}</strong></div>
          <div class="kv"><span>Hops</span><strong>${ui.num(metrics?.hops)}</strong></div>
          <div class="kv"><span>Explored</span><strong>${ui.num(metrics?.explored_count)}</strong></div>
          <div class="kv"><span>Discovered</span><strong>${ui.num(metrics?.discovered_count)}</strong></div>
          <div class="kv"><span>Runtime</span><strong>${ui.fixed(metrics?.execution_ms, 2)} ms</strong></div>
          <div class="kv"><span>Optimality</span><strong>${metrics?.is_optimal ? "Guaranteed optimal" : "Not guaranteed"}</strong></div>
        </div>
        ${metrics?.optimality_note ? `<div class="tiny muted mt-8" style="overflow-wrap:anywhere">${ui.esc(metrics.optimality_note)}</div>` : ""}`
      : "";
    return `
      <div class="flex gap-6 flex-wrap mb-8"><span class="badge badge-info">${ui.esc(ui.titleCase(payload.route_type))}</span>${payload.algorithm ? `<span class="badge badge-low">${ui.esc(payload.algorithm_label)}</span>` : ""}${payload.traffic_data_source === "simulated" ? '<span class="badge badge-info">Traffic: estimated</span>' : '<span class="badge badge-neutral">Traffic: no live feed</span>'}</div>
      ${algorithmStats}
      ${routes.map((route) => `<div class="card" style="background:rgba(148,163,184,.025);margin-bottom:8px"><div class="card-body">
        <div class="flex gap-6 flex-wrap mb-8"><strong>${route.is_recommended ? "Recommended route" : (payload.algorithm && route.rank_metric === "osrm_reference" ? "OSRM reference" : `Alternative ${Number(route.id) + 1}`)}</strong>${route.is_recommended ? ui.badge("low") : ui.badge("info")}</div>
        <div class="key mb-8" style="overflow-wrap:anywhere">${ui.esc(route.summary)}</div>
        <div class="grid grid-2 tiny"><div class="kv"><span>Distance</span><strong>${ui.formatDistance(route.distance_km)}</strong></div><div class="kv"><span>Adjusted ETA</span><strong>${ui.formatMinutes(route.adjusted_duration_min)}</strong></div></div>
        ${route.incidents?.length ? `<div class="tiny mt-8 text-danger">${route.incidents.length} reported road issue${route.incidents.length === 1 ? "" : "s"} near this route</div>` : ""}
        <button class="btn btn-sm mt-8" data-focus-route="${route.id}">${ui.icon("eye")} Focus</button>
      </div></div>`).join("")}
      ${payload.signal_priority?.length ? `<div class="mt-8"><div class="tiny muted mb-6">Priority estimate (not a live system)</div>${payload.signal_priority.map((item) => `<div class="kv"><span>${ui.esc(item.intersection)}</span><strong>${ui.esc(item.signal || "No signal")}</strong></div>`).join("")}</div>` : ""}
      <div class="mt-8 tiny muted" style="overflow-wrap:anywhere">Map source: ${ui.esc(payload.provider.routing)}.</div>`;
  }

  async function calculateRoute() {
    if (!startPoint || !endPoint) { ui.toast("Set both a start point and a destination.", "warning"); return; }
    const button = view.querySelector("#calculate-real-route");
    ui.setBusy(button, true, "Routing…");
    resultEl.innerHTML = ui.loading("Calculating route…");
    try {
      const payload = await api.post("/api/realworld/route", {
        start_lat: startPoint.lat,
        start_lon: startPoint.lon,
        end_lat: endPoint.lat,
        end_lon: endPoint.lon,
        route_type: view.querySelector("#real-route-type").value,
        alternatives: view.querySelector("#alternatives-toggle").checked,
        emergency: view.querySelector("#emergency-toggle").checked,
        algorithm: view.querySelector("#real-algorithm").value || null,
      });
      if (destroyed) return;
      drawRoutes(payload);
      ui.toast("Real-world route calculated.", "success");
    } catch (error) {
      resultEl.innerHTML = `${ui.alertBox(error.message, "danger")}<div class="mt-12">${ui.alertBox("The Local Graph Map remains available offline.", "info")}</div>`;
      ui.notifyError(error);
    } finally {
      ui.setBusy(button, false);
    }
  }

  async function searchPlaces() {
    const input = view.querySelector("#place-query");
    const query = input.value.trim();
    if (query.length < 2) { ui.toast("Enter at least two characters.", "warning"); return; }
    const target = view.querySelector("#geocode-results");
    const button = view.querySelector("#search-places");
    target.innerHTML = ui.loading("Searching OpenStreetMap…");
    ui.setBusy(button, true);
    try {
      const data = await api.get("/api/realworld/geocode", { q: query, limit: 8 });
      const results = data.results || [];
      target.innerHTML = results.length ? results.map((item, index) => `<button type="button" data-place="${index}">
        <strong>${ui.esc(item.display_name?.split(",").slice(0, 2).join(", ") || item.display_name)}</strong>
        <small>${ui.esc(item.display_name || "")} · ${Number(item.lat).toFixed(5)}, ${Number(item.lon).toFixed(5)}</small>
      </button>`).join("") : ui.empty("No places found", "Try a broader search phrase.", "search");
      target.querySelectorAll("[data-place]").forEach((row) => row.addEventListener("click", () => {
        const item = results[Number(row.dataset.place)];
        const kind = view.querySelector("#place-target").value;
        setPoint(kind, item.lat, item.lon, item.display_name);
        map.setView([item.lat, item.lon], 14);
        ui.toast(`Set as ${kind === "start" ? "start point" : "destination"}.`, "success");
      }));
    } catch (error) {
      target.innerHTML = ui.alertBox(error.message, "danger");
      ui.notifyError(error);
    } finally {
      ui.setBusy(button, false);
    }
  }

  function fitMap() {
    if (!map) return;
    const points = [];
    if (startPoint) points.push([startPoint.lat, startPoint.lon]);
    if (endPoint) points.push([endPoint.lat, endPoint.lon]);
    routes.forEach((route) => points.push(...(route.geometry || [])));
    if (points.length) map.fitBounds(points, { padding: [30, 30] });
    else map.setView([33.6844, 73.0479], 12);
  }

  if (!window.L) {
    resultEl.innerHTML = ui.alertBox("Leaflet failed to load. The Real-World Map requires the bundled Leaflet assets.", "danger");
    return null;
  }

  try {
    config = await api.get("/api/realworld/config");
  } catch (error) {
    resultEl.innerHTML = ui.alertBox(error.message, "danger");
    return null;
  }

  map = window.L.map(mapEl, { zoomControl: true, worldCopyJump: true }).setView([33.6844, 73.0479], 12);
  window.L.tileLayer(config.tile_url, { maxZoom: 19, attribution: config.attribution }).addTo(map);
  map.on("click", (event) => {
    const { lat, lng } = event.latlng;
    setPoint(clickMode, lat, lng);
    const kind = clickMode === "start" ? "end" : "start";
    if (kind === "end") reverseLabel("start", lat, lng); else reverseLabel("end", lat, lng);
  });
  setTimeout(() => map?.invalidateSize(), 80);
  setClickMode("start");
  updatePointLabels();

  view.querySelectorAll("[data-click-mode]").forEach((button) => button.addEventListener("click", () => setClickMode(button.dataset.clickMode)));
  view.querySelector("#search-places").addEventListener("click", searchPlaces);
  view.querySelector("#place-query").addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); searchPlaces(); } });
  view.querySelector("#calculate-real-route").addEventListener("click", calculateRoute);
  const algorithmSelect = view.querySelector("#real-algorithm");
  const alternativesToggle = view.querySelector("#alternatives-toggle");
  const alternativesHelp = view.querySelector("#alternatives-help");
  function syncAlternativesAvailability() {
    const isOsrm = algorithmSelect.value === "osrm";
    alternativesToggle.disabled = !isOsrm;
    alternativesHelp.textContent = isOsrm
      ? "Alternative routes are available in OSRM mode only."
      : "Alternatives are not available for graph algorithms; the explored layer is shown instead.";
  }
  algorithmSelect.addEventListener("change", syncAlternativesAvailability);
  syncAlternativesAvailability();
  view.querySelector("#fit-map").addEventListener("click", fitMap);
  view.querySelector("#swap-points").addEventListener("click", () => {
    if (!startPoint && !endPoint) return;
    const oldStart = startPoint;
    const oldStartMarker = startMarker;
    startPoint = endPoint;
    startMarker = endMarker;
    endPoint = oldStart;
    endMarker = oldStartMarker;
    if (startPoint) startMarker?.bindTooltip(startPoint.label);
    if (endPoint) endMarker?.bindTooltip(endPoint.label);
    updatePointLabels();
  });
  view.querySelector("#clear-route").addEventListener("click", () => {
    clearRouteLayers();
    if (startMarker) map.removeLayer(startMarker);
    if (endMarker) map.removeLayer(endMarker);
    startMarker = null; endMarker = null; startPoint = null; endPoint = null;
    updatePointLabels();
    resultEl.innerHTML = ui.empty("No route calculated", "Set a start and destination, then calculate a road route.", "route");
  });
  return () => {
    destroyed = true;
    routeLayers.forEach((layer) => map?.removeLayer(layer));
    incidentLayers.forEach((layer) => map?.removeLayer(layer));
    if (map) { map.remove(); map = null; }
  };
}
