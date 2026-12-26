import { api } from "../api.js";
import * as ui from "../ui.js";
import { appState, loadMaps, setCurrentMap } from "../store.js";
import { GraphView } from "../local-map.js";

const NODE_TYPES = [
  ["junction", "Intersection"], ["university", "University"], ["hospital", "Hospital"],
  ["market", "Market"], ["government", "Government"], ["airport", "Airport"],
  ["police", "Police"], ["railway", "Railway"], ["bus_terminal", "Bus terminal"],
  ["mall", "Mall"], ["center", "Center"], ["fire_station", "Fire station"],
  ["residential", "Residential"], ["industrial", "Industrial"], ["other", "Other"],
];
const ROAD_TYPES = [["arterial", "Arterial"], ["collector", "Collector"], ["local", "Local"], ["highway", "Highway"], ["service", "Service"]];
const CONDITIONS = [["free", "Free"], ["light", "Light"], ["moderate", "Moderate"], ["heavy", "Heavy"], ["jammed", "Jammed"]];
const CONGESTION = [["low", "Low"], ["moderate", "Moderate"], ["high", "High"], ["critical", "Critical"]];
const STATUSES = [["open", "Open"], ["blocked", "Blocked"], ["under_construction", "Under construction"], ["restricted", "Restricted"]];

function options(items, selected, placeholder = null) {
  const rows = placeholder ? [`<option value="">${ui.esc(placeholder)}</option>`] : [];
  items.forEach(([value, label]) => rows.push(`<option value="${ui.attr(value)}" ${String(value) === String(selected) ? "selected" : ""}>${ui.esc(label)}</option>`));
  return rows.join("");
}

function pad(value) { return String(value).padStart(3, "0"); }

function nextNodeKey() {
  let index = 1;
  while (nodes.some((node) => node.key === `N-${pad(index)}`)) index += 1;
  return `N-${pad(index)}`;
}

function nextEdgeKey() {
  let index = 1;
  while (edges.some((edge) => edge.key === `RD-${pad(index)}`)) index += 1;
  return `RD-${pad(index)}`;
}

function estimateDistance(source, target) {
  if (!source || !target) return 1;
  if (source.lat != null && source.lon != null && target.lat != null && target.lon != null) {
    const radius = 6371.0088;
    const toRad = (value) => value * Math.PI / 180;
    const dLat = toRad(target.lat - source.lat);
    const dLon = toRad(target.lon - source.lon);
    const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(source.lat)) * Math.cos(toRad(target.lat)) * Math.sin(dLon / 2) ** 2;
    const km = 2 * radius * Math.asin(Math.min(1, Math.sqrt(a)));
    if (km >= 0.05) return Math.round(km * 100) / 100;
  }
  return Math.max(0.2, Math.round(Math.hypot(target.x - source.x, target.y - source.y) / 90 * 100) / 100);
}

function cleanNode(node) {
  return {
    key: node.key, name: node.name, x: Number(node.x), y: Number(node.y),
    lat: node.lat === "" || node.lat === null || node.lat === undefined ? null : Number(node.lat),
    lon: node.lon === "" || node.lon === null || node.lon === undefined ? null : Number(node.lon),
    node_type: node.node_type || "junction",
  };
}

function cleanEdge(edge) {
  return {
    key: edge.key, name: edge.name || null,
    source_key: edge.source_key, target_key: edge.target_key,
    distance_km: Number(edge.distance_km), speed_limit_kmh: Number(edge.speed_limit_kmh),
    road_type: edge.road_type || "arterial",
    traffic_condition: edge.traffic_condition || "free",
    congestion_level: edge.congestion_level || "low",
    status: edge.status || "open",
    is_bidirectional: Boolean(edge.is_bidirectional),
    lanes: Number(edge.lanes || 2),
  };
}

let nodes = [];
let edges = [];
let detail = null;
let selected = { type: null, key: null };
let previousNodeKey = null;
let mode = "select";

export async function render(view, ctx) {
  view.innerHTML = `
    <div class="section-head">
      <div><div class="eyebrow">Edit map</div><h1>Map builder</h1><p>Add places and roads to the local map. Check your changes, then save the whole map.</p></div>
      <div class="flex gap-6 flex-wrap">
        ${ctx.can("operator") ? `<button class="btn btn-primary" id="builder-new-map">${ui.icon("plus")} New map</button>` : ""}
      </div>
    </div>
    <div class="builder-layout builder-layout-rows">
      <div class="card builder-row-card">
        <div class="card-body builder-toolbar-row">
          <div class="builder-toolbar-main">
            <button class="btn btn-sm" data-builder-mode="select">${ui.icon("target")} Select</button>
            <button class="btn btn-sm" data-builder-mode="add-node" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("plus")} Add location</button>
            <button class="btn btn-sm" id="builder-add-road" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("route")} Add road</button>
            <span class="builder-sep"></span>
            <label class="tiny muted" for="builder-map-select">Map</label>
            <select class="select builder-map-select" id="builder-map-select"></select>
            <button class="btn btn-sm btn-ghost" id="builder-refresh-maps" title="Refresh maps">${ui.icon("refresh")}</button>
            <button class="btn btn-sm" id="builder-map-properties" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("settings")} Properties</button>
            <button class="btn btn-sm" id="builder-duplicate" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("copy")} Duplicate</button>
            ${ctx.can("admin") ? `<button class="btn btn-sm btn-danger" id="builder-delete-map">${ui.icon("trash")}</button>` : ""}
          </div>
          <div class="builder-toolbar-actions">
            <button class="btn btn-sm" id="builder-validate" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("check")} Check</button>
            <button class="btn btn-sm btn-primary" id="builder-save" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("save")} Save map</button>
          </div>
        </div>
        <div id="builder-map-facts" class="builder-map-facts">${ui.loading("Loading map…")}</div>
      </div>

      <div class="card map-stage builder-map-row">
        <div class="map-stage-head"><span class="title" id="builder-map-title">Loading map</span><span class="badge badge-info" id="builder-map-badge">Draft</span><span class="spacer"></span><button class="btn btn-sm" id="builder-reset-view">${ui.icon("target")} Reset view</button></div>
        <div class="svg-shell" id="builder-map-shell">${ui.loading("Loading map…")}</div>
        <div class="builder-hint" id="builder-hint">Click a place or road to see its details. Choose “Add location”, then click empty space on the map.</div>
        <div class="map-legend"><span><i class="legend-swatch green"></i> Route</span><span><i class="legend-swatch yellow"></i> Selected</span><span><i class="legend-swatch dashed"></i> Blocked road</span><span class="muted">Wheel zooms · drag pans</span></div>
      </div>

      <div class="builder-bottom-grid">
        <div class="card builder-panel">
          <div class="card-head"><div><h2>Map contents</h2><p>Click an item to see its details.</p></div></div>
          <div class="card-body">
            <div class="field" style="margin-bottom:8px"><label for="builder-search">Filter</label><input class="input" id="builder-search" placeholder="Search locations and roads"></div>
            <div class="tiny muted mb-6">Locations <span class="right" id="node-count"></span></div>
            <div class="list-select" id="builder-node-list"></div>
            <div class="tiny muted mb-6 mt-12">Roads <span class="right" id="edge-count"></span></div>
            <div class="list-select" id="builder-edge-list"></div>
          </div>
        </div>
        <div class="card builder-panel">
          <div class="card-head"><div><h2>Details</h2><p>Selected place or road.</p></div></div>
          <div class="card-body" id="builder-inspector"></div>
        </div>
        <div class="card builder-panel">
          <div class="card-head"><div><h2>Checks</h2><p>Checks before saving.</p></div></div>
          <div class="card-body" id="builder-validation">${ui.alertBox("Run a check or save to review your changes.", "info")}</div>
        </div>
      </div>
    </div>`;

  // Defensive cleanup: remove legacy Import/Export JSON buttons from stale cached markup.
  const removeLegacyJsonButtons = () => {
    view.querySelectorAll('button, .btn, a[role="button"]').forEach((btn) => {
      const label = (btn.textContent || '').replace(/\s+/g, ' ').trim().toLowerCase();
      if (label === 'import json' || label === 'export json') btn.remove();
    });
  };
  removeLegacyJsonButtons();
  // Also catch late/stale injections for a short period (no-op if none appear).
  const legacyObserver = new MutationObserver(() => removeLegacyJsonButtons());
  legacyObserver.observe(view, { childList: true, subtree: true });
  setTimeout(() => legacyObserver.disconnect(), 4000);

  let maps = [];
  let graphView = null;
  let search = "";
  const mapSelect = view.querySelector("#builder-map-select");

  function currentMapId() { return Number(mapSelect.value || appState.currentMapId); }

  function setHint(text) { view.querySelector("#builder-hint").textContent = text; }

  function setMode(value) {
    mode = value;
    view.querySelectorAll("[data-builder-mode]").forEach((button) => button.classList.toggle("active", button.dataset.builderMode === value));
    view.querySelector(".builder-layout-rows")?.classList.toggle("builder-add-node-mode", value === "add-node");
    if (value === "add-node") setHint("Add location mode: click an empty spot on the map to place a new location. Click Select to go back.");
    else setHint("Select mode: click a location or road to see its details. Drag empty space to pan, wheel to zoom.");
  }

  async function loadMapList(selectId = null) {
    maps = await loadMaps(true);
    if (!maps.length) throw new Error("No maps are available.");
    const target = selectId || appState.currentMapId;
    mapSelect.innerHTML = maps.map((map) => `<option value="${map.id}" ${map.id === target ? "selected" : ""}>${ui.esc(ui.mapLabel(map))}</option>`).join("");
    if (!maps.some((map) => map.id === target)) mapSelect.value = String(maps[0].id);
    setCurrentMap(Number(mapSelect.value));
  }

  async function loadMap(mapId) {
    detail = await api.get(`/api/maps/${mapId}`);
    nodes = (detail.nodes || []).map((node) => ({ ...node }));
    edges = (detail.edges || []).map((edge) => ({ ...edge }));
    selected = { type: null, key: null };
    previousNodeKey = null;
    view.querySelector("#builder-map-title").textContent = detail.name;
    view.querySelector("#builder-map-badge").textContent = detail.is_default ? "Default map · local" : "Local map";
    view.querySelector("#builder-map-facts").innerHTML = `<div class="kv"><span>Locations</span><strong>${ui.num(detail.stats?.node_count ?? nodes.length)}</strong></div><div class="kv"><span>Roads</span><strong>${ui.num(detail.stats?.edge_count ?? edges.length)}</strong></div><div class="kv"><span>Map size</span><strong>${ui.num(detail.canvas_width)} × ${ui.num(detail.canvas_height)}</strong></div><div class="kv"><span>Connected</span><strong>${detail.stats?.connected ? "Yes" : "No"}</strong></div>`;
    renderGraph();
    renderLists();
    renderInspector();
    view.querySelector("#builder-validation").innerHTML = ui.alertBox("Draft loaded. Run a check or save to review it.", "info");
  }

  function renderGraph() {
    const shell = view.querySelector("#builder-map-shell");
    shell.innerHTML = "";
    const draft = { ...detail, nodes, edges };
    graphView = new GraphView(shell, draft, {
      onNodeClick(node) {
        if (selected.type === "node" && selected.key && selected.key !== node.key) previousNodeKey = selected.key;
        selected = { type: "node", key: node.key };
        renderLists(); renderInspector(); graphView.markSelected("node", node.key);
      },
      onRoadClick(edge) {
        selected = { type: "edge", key: edge.key };
        renderLists(); renderInspector(); graphView.markSelected("edge", edge.key);
      },
      onBackgroundClick() {
        if (graphView?.svg?._suppressClickUntil && Date.now() < graphView.svg._suppressClickUntil) return;
        if (mode === "select") {
          selected = { type: null, key: null };
          renderLists(); renderInspector(); graphView.markSelected(null, null);
        }
      },
    });
    graphView.svg?.addEventListener("click", (event) => {
      if (graphView?.svg?._suppressClickUntil && Date.now() < graphView.svg._suppressClickUntil) return;
      if (mode !== "add-node") return;
      if (event.target.closest(".map-node") || event.target.closest(".map-road")) return;
      const point = graphView.svgPoint(event);
      if (!point) return;
      // Prevent duplicate creation from a single click: ignore if a modal is already open.
      if (document.querySelector(".modal-backdrop")) return;
      openNode(null, { x: Math.round(point.x), y: Math.round(point.y) });
    });
    if (selected.type && selected.key) graphView.markSelected(selected.type, selected.key);
  }

  function renderLists() {
    const query = search.toLowerCase();
    const visibleNodes = nodes.filter((node) => !query || `${node.key} ${node.name} ${node.node_type}`.toLowerCase().includes(query));
    const visibleEdges = edges.filter((edge) => !query || `${edge.key} ${edge.name || ""} ${edge.source_key} ${edge.target_key}`.toLowerCase().includes(query));
    view.querySelector("#node-count").textContent = nodes.length;
    view.querySelector("#edge-count").textContent = edges.length;
    view.querySelector("#builder-node-list").innerHTML = visibleNodes.length ? visibleNodes.map((node) => `<button data-builder-node="${ui.attr(node.key)}" class="${selected.type === "node" && selected.key === node.key ? "active" : ""}"><span class="flex between"><strong>${ui.esc(node.name)}</strong><span class="tiny muted">${ui.esc(node.key)}</span></span><small>${ui.esc(ui.titleCase(node.node_type))} · x ${ui.num(node.x)} · y ${ui.num(node.y)}</small></button>`).join("") : ui.empty("No locations", "Add a location or change the filter.", "location");
    view.querySelector("#builder-edge-list").innerHTML = visibleEdges.length ? visibleEdges.map((edge) => `<button data-builder-edge="${ui.attr(edge.key)}" class="${selected.type === "edge" && selected.key === edge.key ? "active" : ""}"><span class="flex between"><strong>${ui.esc(edge.name || edge.key)}</strong>${ui.statusBadge(edge.status)}</span><small>${ui.esc(edge.source_key)} → ${ui.esc(edge.target_key)} · ${ui.formatDistance(edge.distance_km)} · ${ui.num(edge.speed_limit_kmh)} km/h</small></button>`).join("") : ui.empty("No roads", "Add a road to connect locations.", "route");
    view.querySelectorAll("[data-builder-node]").forEach((button) => button.addEventListener("click", () => {
      const nextKey = button.dataset.builderNode;
      if (selected.type === "node" && selected.key && selected.key !== nextKey) previousNodeKey = selected.key;
      selected = { type: "node", key: nextKey };
      renderLists(); renderInspector(); graphView?.markSelected("node", selected.key);
    }));
    view.querySelectorAll("[data-builder-edge]").forEach((button) => button.addEventListener("click", () => {
      selected = { type: "edge", key: button.dataset.builderEdge };
      renderLists(); renderInspector(); graphView?.markSelected("edge", selected.key);
    }));
  }

  function renderInspector() {
    const target = view.querySelector("#builder-inspector");
    if (selected.type === "node") {
      const node = nodes.find((item) => item.key === selected.key);
      if (!node) { selected = { type: null, key: null }; target.innerHTML = ui.empty("Nothing selected", "Choose a location or road.", "target"); return; }
      const connected = edges.filter((edge) => edge.source_key === node.key || edge.target_key === node.key);
      target.innerHTML = `<div class="flex between mb-8"><div><strong>${ui.esc(node.name)}</strong><div class="key mono">${ui.esc(node.key)}</div></div>${ui.badge(node.node_type)}</div>
        <div class="kv"><span>Position</span><strong>${ui.num(node.x)}, ${ui.num(node.y)}</strong></div>
        <div class="kv"><span>Coordinates</span><strong>${node.lat != null && node.lon != null ? `${ui.fixed(node.lat, 5)}, ${ui.fixed(node.lon, 5)}` : "Not set"}</strong></div>
        <div class="kv"><span>Connected roads</span><strong>${connected.length}</strong></div>
        <div class="flex gap-6 mt-8 flex-wrap">${ctx.can("operator") ? `<button class="btn btn-sm btn-primary" id="inspect-edit-node">${ui.icon("edit")} Edit</button><button class="btn btn-sm btn-danger" id="inspect-delete-node">${ui.icon("trash")} Delete</button>` : ""}</div>`;
      target.querySelector("#inspect-edit-node")?.addEventListener("click", () => openNode(node));
      target.querySelector("#inspect-delete-node")?.addEventListener("click", () => deleteNode(node));
    } else if (selected.type === "edge") {
      const edge = edges.find((item) => item.key === selected.key);
      if (!edge) { selected = { type: null, key: null }; target.innerHTML = ui.empty("Nothing selected", "Choose a location or road.", "target"); return; }
      const sourceName = nodes.find((n) => n.key === edge.source_key)?.name || edge.source_key;
      const targetName = nodes.find((n) => n.key === edge.target_key)?.name || edge.target_key;
      target.innerHTML = `<div class="flex between mb-8"><div><strong>${ui.esc(edge.name || edge.key)}</strong><div class="key mono">${ui.esc(edge.key)}</div></div>${ui.statusBadge(edge.status)}</div>
        <div class="kv"><span>From</span><strong>${ui.esc(sourceName)} <span class="muted mono">(${ui.esc(edge.source_key)})</span></strong></div>
        <div class="kv"><span>To</span><strong>${ui.esc(targetName)} <span class="muted mono">(${ui.esc(edge.target_key)})</span></strong></div>
        <div class="kv"><span>Distance</span><strong>${ui.formatDistance(edge.distance_km)}</strong></div>
        <div class="kv"><span>Speed limit</span><strong>${ui.num(edge.speed_limit_kmh)} km/h</strong></div>
        <div class="kv"><span>Road type</span><strong>${ui.esc(ui.titleCase(edge.road_type))}</strong></div>
        <div class="kv"><span>Traffic condition</span><strong>${ui.esc(ui.titleCase(edge.traffic_condition))}</strong></div>
        <div class="kv"><span>Congestion</span><strong>${ui.densityBadge(edge.congestion_level)}</strong></div>
        <div class="kv"><span>Lanes</span><strong>${ui.num(edge.lanes)}</strong></div>
        <div class="kv"><span>Direction</span><strong>${edge.is_bidirectional ? "Two-way" : "One-way"}</strong></div>
        <div class="flex gap-6 mt-8 flex-wrap">${ctx.can("operator") ? `<button class="btn btn-sm btn-primary" id="inspect-edit-edge">${ui.icon("edit")} Edit</button><button class="btn btn-sm btn-danger" id="inspect-delete-edge">${ui.icon("trash")} Delete</button>` : ""}</div>`;
      target.querySelector("#inspect-edit-edge")?.addEventListener("click", () => openEdge(edge));
      target.querySelector("#inspect-delete-edge")?.addEventListener("click", () => deleteEdge(edge));
    } else {
      target.innerHTML = `${ui.empty("Nothing selected", "Choose a location or road, or add a new one.", "target")}
        <div class="grid grid-2"><button class="btn btn-sm" id="inspect-add-node" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("plus")} Location</button><button class="btn btn-sm" id="inspect-add-edge" ${ctx.can("operator") ? "" : "disabled"}>${ui.icon("route")} Road</button></div>`;
      target.querySelector("#inspect-add-node")?.addEventListener("click", () => setMode("add-node"));
      target.querySelector("#inspect-add-edge")?.addEventListener("click", () => openEdge(null));
    }
  }

  function openNode(node = null, point = null) {
    const existing = node ? nodes.find((item) => item.key === node.key) : null;
    ui.formModal({
      title: existing ? "Edit location" : "Add location",
      subtitle: "Latitude and longitude are optional. Map X/Y set where the place sits.",
      wide: true,
      fields: [
        { name: "key", label: "Key", value: existing?.key || nextNodeKey(), required: true },
        { name: "name", label: "Name", value: existing?.name || "", required: true },
        { name: "x", label: "Map X", type: "number", min: 0, max: 20000, value: existing?.x ?? point?.x ?? Math.round(Number(detail.canvas_width) / 2), required: true },
        { name: "y", label: "Map Y", type: "number", min: 0, max: 20000, value: existing?.y ?? point?.y ?? Math.round(Number(detail.canvas_height) / 2), required: true },
        { name: "lat", label: "Latitude (optional)", type: "number", step: "any", min: -90, max: 90, value: existing?.lat ?? "" },
        { name: "lon", label: "Longitude (optional)", type: "number", step: "any", min: -180, max: 180, value: existing?.lon ?? "" },
        { name: "node_type", label: "Location type", type: "select", value: existing?.node_type || "junction", options: NODE_TYPES.map(([value, label]) => ({ value, label })) },
      ],
      submitLabel: existing ? "Apply location" : "Add location",
      async onSubmit(values, close) {
        const key = String(values.key || "").trim();
        if (!key) throw new Error("A key is required.");
        if (nodes.some((item) => item.key === key && item.key !== existing?.key)) throw new Error("That location key already exists.");
        const created = cleanNode({ ...values, key });
        if (existing) {
          const previousKey = existing.key;
          const target = nodes.find((item) => item.key === previousKey);
          Object.assign(target, created);
          if (previousKey !== key) edges.forEach((edge) => {
            if (edge.source_key === previousKey) edge.source_key = key;
            if (edge.target_key === previousKey) edge.target_key = key;
          });
          selected = { type: "node", key };
          ui.toast("Location updated on the map. Save map to keep this change.", "success");
        } else {
          nodes.push(created);
          selected = { type: "node", key };
          ui.toast("Location added to the map. Save map to keep this change.", "success");
        }
        close();
        renderGraph(); renderLists(); renderInspector();
      },
    });
  }

  function openEdge(edge = null) {
    if (nodes.length < 2) { ui.toast("Add at least two locations before creating a road.", "warning"); return; }
    const existing = edge ? edges.find((item) => item.key === edge.key) : null;
    const selectedNodeKey = !existing && selected.type === "node" ? selected.key : null;
    const prevNodeKey = !existing && previousNodeKey && nodes.some((n) => n.key === previousNodeKey) ? previousNodeKey : null;
    // If user selected two different locations in sequence, use them as endpoints.
    let sourceKey = existing?.source_key || (selectedNodeKey && prevNodeKey && prevNodeKey !== selectedNodeKey ? prevNodeKey : (selectedNodeKey || nodes[0].key));
    let targetKey = existing?.target_key || (selectedNodeKey && prevNodeKey && prevNodeKey !== selectedNodeKey ? selectedNodeKey : (nodes.find((n) => n.key !== sourceKey)?.key || nodes[1].key));
    if (!existing && sourceKey === targetKey) {
      targetKey = nodes.find((n) => n.key !== sourceKey)?.key || targetKey;
    }
    const source = nodes.find((item) => item.key === sourceKey);
    const target = nodes.find((item) => item.key === targetKey);
    const fieldOptions = (items) => items.map(([value, label]) => ({ value, label }));
    ui.formModal({
      title: existing ? "Edit road" : "Add road",
      subtitle: "Link two places. Choose one-way or two-way.",
      wide: true,
      fields: [
        { name: "key", label: "Road key", value: existing?.key || "", placeholder: `Auto (${nextEdgeKey()})` },
        { name: "name", label: "Road name", value: existing?.name || "", placeholder: "e.g. Main Boulevard" },
        { name: "source_key", label: "From location", type: "select", value: sourceKey, options: fieldOptions(nodes.map((node) => [node.key, `${node.name} (${node.key})`])) },
        { name: "target_key", label: "To location", type: "select", value: targetKey, options: fieldOptions(nodes.map((node) => [node.key, `${node.name} (${node.key})`])) },
        { name: "distance_km", label: "Distance (km)", type: "number", min: 0.01, max: 1000, step: "0.01", value: existing?.distance_km ?? estimateDistance(source, target) },
        { name: "speed_limit_kmh", label: "Speed limit (km/h)", type: "number", min: 1, max: 250, value: existing?.speed_limit_kmh ?? 50 },
        { name: "road_type", label: "Road type", type: "select", value: existing?.road_type || "arterial", options: fieldOptions(ROAD_TYPES) },
        { name: "traffic_condition", label: "Traffic condition", type: "select", value: existing?.traffic_condition || "free", options: fieldOptions(CONDITIONS) },
        { name: "congestion_level", label: "Congestion level", type: "select", value: existing?.congestion_level || "low", options: fieldOptions(CONGESTION) },
        { name: "status", label: "Status", type: "select", value: existing?.status || "open", options: fieldOptions(STATUSES) },
        { name: "lanes", label: "Lanes", type: "number", min: 1, max: 12, value: existing?.lanes ?? 2 },
        { name: "is_bidirectional", label: "Two-way road", type: "checkbox", value: existing?.is_bidirectional ?? true },
      ],
      submitLabel: existing ? "Apply road" : "Add road",
      async onSubmit(values, close) {
        if (values.source_key === values.target_key) throw new Error("A road must connect two different locations.");
        const key = String(values.key || existing?.key || nextEdgeKey()).trim();
        if (edges.some((item) => item.key === key && item.key !== existing?.key)) throw new Error("That road key already exists.");
        const created = cleanEdge({ ...values, key, name: values.name || null });
        if (existing) Object.assign(existing, created);
        else edges.push(created);
        selected = { type: "edge", key };
        close();
        ui.toast(existing ? "Road updated on the map. Save map to keep this change." : "Road added to the map. Save map to keep this change.", "success");
        renderGraph(); renderLists(); renderInspector();
      },
    });
  }

  async function deleteNode(node) {
    if (!await ui.confirmDialog(`Delete ${node.name} and every road connected to it?`, { danger: true, confirmLabel: "Delete location" })) return;
    nodes = nodes.filter((item) => item.key !== node.key);
    edges = edges.filter((edge) => edge.source_key !== node.key && edge.target_key !== node.key);
    selected = { type: null, key: null };
    renderGraph(); renderLists(); renderInspector();
    ui.toast("Location removed. Save map to keep this change.", "success");
  }

  async function deleteEdge(edge) {
    if (!await ui.confirmDialog(`Delete road ${edge.name || edge.key}?`, { danger: true, confirmLabel: "Delete road" })) return;
    edges = edges.filter((item) => item.key !== edge.key);
    selected = { type: null, key: null };
    renderGraph(); renderLists(); renderInspector();
    ui.toast("Road removed. Save map to keep this change.", "success");
  }

  function graphPayload() {
    return { nodes: nodes.map(cleanNode), edges: edges.map(cleanEdge) };
  }

  async function validate() {
    const target = view.querySelector("#builder-validation");
    const button = view.querySelector("#builder-validate");
    target.innerHTML = ui.loading("Checking…");
    ui.setBusy(button, true);
    try {
      const result = await api.post("/api/maps/validate", graphPayload());
      target.innerHTML = `<div class="flex between mb-8">${result.valid ? ui.badge("success") : ui.badge("critical")}<span class="tiny muted">${result.node_count ?? nodes.length} locations · ${result.edge_count ?? edges.length} roads</span></div>
        ${result.errors?.length ? `<div class="tiny muted mb-6">Errors</div>${result.errors.map((item) => ui.alertBox(item, "danger")).join("")}` : ""}
        ${result.warnings?.length ? `<div class="tiny muted mb-6">Warnings</div>${result.warnings.map((item) => ui.alertBox(item, "warn")).join("")}` : ""}
        ${result.valid ? ui.alertBox("No problems found. Save to keep your changes.", "success") : ""}`;
    } catch (error) { target.innerHTML = ui.alertBox(error.message, "danger"); ui.notifyError(error); }
    finally { ui.setBusy(button, false); }
  }

  async function saveGraph() {
    const button = view.querySelector("#builder-save");
    ui.setBusy(button, true, "Saving…");
    const selectedBeforeSave = { ...selected };
    try {
      const payload = graphPayload();
      const result = await api.put(`/api/maps/${currentMapId()}/graph`, payload);
      detail = result;
      nodes = (detail.nodes || []).map((node) => ({ ...node }));
      edges = (detail.edges || []).map((edge) => ({ ...edge }));
      // Preserve selection when the saved item still exists; avoids confusing "disappeared" perception.
      if (selectedBeforeSave.type === "node" && nodes.some((n) => n.key === selectedBeforeSave.key)) {
        selected = selectedBeforeSave;
      } else if (selectedBeforeSave.type === "edge" && edges.some((e) => e.key === selectedBeforeSave.key)) {
        selected = selectedBeforeSave;
      } else {
        selected = { type: null, key: null };
      }
      view.querySelector("#builder-validation").innerHTML = ui.alertBox("Changes saved.", "success");
      view.querySelector("#builder-map-facts").innerHTML = `<div class="kv"><span>Locations</span><strong>${ui.num(detail.stats?.node_count ?? nodes.length)}</strong></div><div class="kv"><span>Roads</span><strong>${ui.num(detail.stats?.edge_count ?? edges.length)}</strong></div><div class="kv"><span>Map size</span><strong>${ui.num(detail.canvas_width)} × ${ui.num(detail.canvas_height)}</strong></div><div class="kv"><span>Connected</span><strong>${detail.stats?.connected ? "Yes" : "No"}</strong></div>`;
      renderGraph(); renderLists(); renderInspector();
      maps = await loadMaps(true);
      ui.toast("Changes saved.", "success");
      ctx.refreshTopbar();
    } catch (error) { view.querySelector("#builder-validation").innerHTML = ui.alertBox(error.message, "danger"); ui.notifyError(error); }
    finally { ui.setBusy(button, false); }
  }

  async function newMap() {
    ui.formModal({
      title: "Create a local map",
      subtitle: "A new empty map is created; add locations and roads next.",
      fields: [
        { name: "name", label: "Map name", required: true, placeholder: "e.g. University campus" },
        { name: "description", label: "Description", type: "textarea", placeholder: "Optional description" },
        { name: "canvas_width", label: "Map width", type: "number", min: 400, max: 4000, value: 1200 },
        { name: "canvas_height", label: "Map height", type: "number", min: 300, max: 3000, value: 760 },
      ],
      submitLabel: "Create map",
      async onSubmit(values, close) {
        const created = await api.post("/api/maps", { name: values.name, description: values.description || null, canvas_width: Number(values.canvas_width), canvas_height: Number(values.canvas_height) });
        close();
        await loadMapList(created.id);
        await loadMap(created.id);
        ui.toast("Map created.", "success");
      },
    });
  }

  async function editMapProperties() {
    ui.formModal({
      title: "Map properties",
      fields: [
        { name: "name", label: "Map name", value: detail.name, required: true },
        { name: "description", label: "Description", type: "textarea", value: detail.description || "" },
        { name: "canvas_width", label: "Map width", type: "number", min: 400, max: 4000, value: detail.canvas_width },
        { name: "canvas_height", label: "Map height", type: "number", min: 300, max: 3000, value: detail.canvas_height },
      ],
      submitLabel: "Save properties",
      async onSubmit(values, close) {
        detail = await api.put(`/api/maps/${currentMapId()}`, { name: values.name, description: values.description || null, canvas_width: Number(values.canvas_width), canvas_height: Number(values.canvas_height) });
        close();
        view.querySelector("#builder-map-title").textContent = detail.name;
        maps = await loadMaps(true);
        await loadMapList(currentMapId());
        renderGraph(); renderLists(); renderInspector();
        ui.toast("Map properties saved.", "success");
      },
    });
  }

  async function duplicateMap() {
    if (!await ui.confirmDialog(`Duplicate ${detail.name}?`, { confirmLabel: "Duplicate" })) return;
    try {
      const created = await api.post(`/api/maps/${currentMapId()}/duplicate`, {});
      await loadMapList(created.id);
      await loadMap(created.id);
      ui.toast("Map duplicated.", "success");
    } catch (error) { ui.notifyError(error); }
  }

  async function deleteMap() {
    if (!await ui.confirmDialog(`Delete map ${detail.name}? This cannot be undone.`, { danger: true, confirmLabel: "Delete map" })) return;
    try {
      await api.del(`/api/maps/${currentMapId()}`);
      maps = await loadMaps(true);
      await loadMapList(maps[0]?.id);
      await loadMap(currentMapId());
      ui.toast("Map deleted.", "success");
    } catch (error) { ui.notifyError(error); }
  }

  async function resetMap() {
    if (!await ui.confirmDialog("Reset the default demo map to its original version? Existing edits will be replaced.", { danger: true, confirmLabel: "Reset map" })) return;
    try {
      await api.post(`/api/maps/${currentMapId()}/reset`, {});
      await loadMap(currentMapId());
      ui.toast("Map reset.", "success");
    } catch (error) { ui.notifyError(error); }
  }

  mapSelect.addEventListener("change", async () => {
    try { setCurrentMap(currentMapId()); await loadMap(currentMapId()); }
    catch (error) { ui.notifyError(error); }
  });
  view.querySelector("#builder-refresh-maps").addEventListener("click", async () => {
    try { await loadMapList(currentMapId()); await loadMap(currentMapId()); } catch (error) { ui.notifyError(error); }
  });
  view.querySelector("#builder-add-road").addEventListener("click", () => openEdge(null));
  view.querySelector("#builder-validate").addEventListener("click", validate);
  view.querySelector("#builder-save").addEventListener("click", saveGraph);
  view.querySelector("#builder-map-properties").addEventListener("click", editMapProperties);
  view.querySelector("#builder-duplicate").addEventListener("click", duplicateMap);
  view.querySelector("#builder-delete-map")?.addEventListener("click", deleteMap);
  view.querySelector("#builder-new-map")?.addEventListener("click", newMap);

  view.querySelector("#builder-reset-view").addEventListener("click", () => graphView?.resetView?.());
  view.querySelectorAll("[data-builder-mode]").forEach((button) => button.addEventListener("click", () => setMode(button.dataset.builderMode)));
  view.querySelector("#builder-search").addEventListener("input", (event) => { search = event.target.value.trim(); renderLists(); });
  view.querySelector("#builder-map-badge").addEventListener("dblclick", () => { if (detail?.is_default && ctx.can("admin")) resetMap(); });

  const redrawGraph = () => { if (detail) renderGraph(); };
  let resizeTimer = null;
  const onResize = () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(redrawGraph, 120); };
  window.addEventListener("resize", onResize);
  const sidebarToggle = document.getElementById("sidebar-toggle");
  const onSidebarToggle = () => { setTimeout(redrawGraph, 220); };
  sidebarToggle?.addEventListener("click", onSidebarToggle);

  try {
    await loadMapList();
    await loadMap(currentMapId());
  } catch (error) {
    view.querySelector("#builder-map-shell").innerHTML = ui.alertBox(error.message, "danger");
    window.removeEventListener("resize", onResize);
    sidebarToggle?.removeEventListener("click", onSidebarToggle);
    return null;
  }
  setMode("select");
  return () => {
    window.removeEventListener("resize", onResize);
    sidebarToggle?.removeEventListener("click", onSidebarToggle);
    clearTimeout(resizeTimer);
    graphView = null;
  };
}
