import { api } from "../api.js";
import * as ui from "../ui.js";
import { appState, loadMaps, setCurrentMap } from "../store.js";
import {
  GraphView,
  createAnimator,
  eventLogRow,
  routePathChain,
  routeResultSummary,
} from "../local-map.js?v=20261202";

const ALGORITHMS = [
  ["dijkstra", "Dijkstra"],
  ["astar", "A* Search"],
  ["bfs", "Breadth-First"],
  ["dfs", "Depth-First"],
  ["ucs", "Uniform Cost"],
  ["greedy", "Greedy Best-First"],
];

const ROUTE_TYPES = [
  ["shortest_distance", "Shortest distance"],
  ["fastest_time", "Fastest estimated time"],
  ["traffic_aware", "Traffic-aware"],
];

function options(items, selected, placeholder = null) {
  const rows = placeholder ? [`<option value="">${ui.esc(placeholder)}</option>`] : [];
  items.forEach(([value, label]) => {
    rows.push(`<option value="${ui.attr(value)}" ${String(value) === String(selected) ? "selected" : ""}>${ui.esc(label)}</option>`);
  });
  return rows.join("");
}

function nodeOptions(nodes, selected) {
  return nodes.map((node) => `<option value="${ui.attr(node.key)}" ${node.key === selected ? "selected" : ""}>${ui.esc(node.name)} (${ui.esc(node.key)})</option>`).join("");
}

function algorithmLabel(key) {
  return ALGORITHMS.find(([value]) => value === key)?.[1] || key;
}

export async function render(view, ctx) {
  view.innerHTML = `<div class="section-head">
    <div><div class="section-title"><div><div class="eyebrow">Offline routing</div><h1>Local graph map</h1><p>Explore the saved road network and watch recorded search steps play back.</p></div></div></div>
    <div class="flex gap-6 flex-wrap">
      <button class="btn" id="go-builder">${ui.icon("edit")} Edit this map</button>
      <button class="btn" id="go-lab">${ui.icon("compare")} Compare algorithms</button>
      <button class="btn btn-primary" id="find-route">${ui.icon("play")} Find and animate route</button>
    </div>
  </div>

  <div class="map-layout">
    <div class="card">
      <div class="card-head"><div><h2>Route request</h2><p>The server runs each search.</p></div>${ui.icon("route")}</div>
      <div class="card-body">
        <div class="grid grid-5">
          <div class="field"><label for="map-select">Map</label><select class="select" id="map-select"></select></div>
          <div class="field"><label for="start-select">Start location</label><select class="select" id="start-select"></select></div>
          <div class="field"><label for="goal-select">Destination</label><select class="select" id="goal-select"></select></div>
          <div class="field"><label for="algorithm-select">Algorithm</label><select class="select" id="algorithm-select">${options(ALGORITHMS, "dijkstra")}</select></div>
          <div class="field"><label for="route-type-select">Route objective</label><select class="select" id="route-type-select">${options(ROUTE_TYPES, "shortest_distance")}</select></div>
        </div>
        <div class="flex gap-6 flex-wrap items-center mt-8">
          <label class="check"><input type="checkbox" id="animate-toggle" checked> Animate recorded events</label>
          <label class="check"><input type="checkbox" id="emergency-toggle"> Emergency priority estimate</label>
          <button class="btn btn-primary" id="find-route-2">${ui.icon("search")} Find route</button>
          <button class="btn" id="swap-ends" title="Swap start and destination">${ui.icon("compare")}</button>
        </div>
      </div>
    </div>

    <div class="card map-stage">
      <div class="map-stage-head">
        <span class="title" id="map-title">Local graph</span>
        <span class="badge badge-info" id="map-badge">Offline</span>
        <span class="spacer"></span>
        <label class="check small"><input type="checkbox" id="dim-toggle"> Focus path</label>
        <button class="btn btn-sm" id="reset-view">${ui.icon("target")} Reset</button>
      </div>
      <div class="svg-shell" id="graph-shell">${ui.loading("Rendering graph…")}</div>
      <div class="map-legend">
        <span><i class="legend-swatch green"></i> Final route</span>
        <span><i class="legend-swatch" style="background:#60A5FA"></i> Explored paths</span>
        <span><i class="legend-swatch" style="background:#A78BFA"></i> Alternative route</span>
        <span><i class="legend-swatch dashed"></i> Other / blocked road</span>
      </div>
      <div class="anim-controls">
        <button class="btn btn-sm" id="anim-play" disabled>${ui.icon("play")} Play</button>
        <button class="btn btn-sm" id="anim-pause" disabled>${ui.icon("pause")} Pause</button>
        <button class="btn btn-sm" id="anim-skip" disabled>${ui.icon("check")} Finish</button>
        <div class="progress" id="anim-progress"><span style="width:0%"></span></div>
        <span class="tiny muted mono" id="anim-progress-text">0 / 0</span>
        <label class="tiny muted flex gap-4">Speed
          <select class="select" id="anim-speed" style="width:78px;padding:3px 24px 3px 7px;font-size:.7rem">
            <option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option><option value="4">4×</option><option value="8">8×</option>
          </select>
        </label>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <div class="card-head"><div><h2>Route analysis</h2><p>Distance, time, cost and the path found.</p></div></div>
        <div class="card-body" id="route-result">${ui.empty("No route calculated", "Choose endpoints and run a search.", "route")}</div>
      </div>
      <div class="card">
        <div class="card-head"><div><h2>Graph facts</h2><p>Saved local road network.</p></div></div>
        <div class="card-body" id="graph-facts">${ui.loading("Loading graph…")}</div>
      </div>
      <div class="card">
        <div class="card-head"><div><h2>Recent runs</h2><p>Saved route runs.</p></div><button class="btn btn-sm btn-ghost" id="refresh-history" title="Refresh">${ui.icon("refresh")}</button></div>
        <div class="card-body tight" id="route-history">${ui.loading("Loading history…")}</div>
      </div>
      <div class="card">
        <details><summary class="card-head" style="cursor:pointer"><div><h2>Search events</h2><p>Steps recorded by the selected search.</p></div><span class="tiny muted" id="event-count">0 events</span></summary>
        <div class="card-body tight"><div class="event-console"><div class="event-log" id="event-log"><div class="muted">Run a route to see the steps recorded for the selected algorithm.</div></div></div></div></details>
      </div>
      <div class="card">
        <div class="card-head"><div><h2>Algorithm notes</h2><p>How this algorithm behaves.</p></div></div>
        <div class="card-body tiny muted" id="algorithm-note">Select an algorithm to see its notes.</div>
      </div>
    </div>
  </div>`;

  let detail = null;
  let overview = null;
  let graphView = null;
  let animator = null;
  let lastResult = null;
  let destroyed = false;

  const shell = view.querySelector("#graph-shell");
  const eventLog = view.querySelector("#event-log");
  const eventCount = view.querySelector("#event-count");
  const progressBar = view.querySelector("#anim-progress span");
  const progressText = view.querySelector("#anim-progress-text");
  const mapSelect = view.querySelector("#map-select");
  const startSelect = view.querySelector("#start-select");
  const goalSelect = view.querySelector("#goal-select");

  const elements = {
    play: view.querySelector("#anim-play"),
    pause: view.querySelector("#anim-pause"),
    skip: view.querySelector("#anim-skip"),
    speed: view.querySelector("#anim-speed"),
    dim: view.querySelector("#dim-toggle"),
  };

  function selectedMapId() {
    return Number(mapSelect.value || appState.currentMapId);
  }

  async function populateMaps() {
    const maps = await loadMaps();
    mapSelect.innerHTML = maps.map((map) => `<option value="${map.id}" ${map.id === appState.currentMapId ? "selected" : ""}>${ui.esc(ui.mapLabel(map))}</option>`).join("");
    if (!maps.length) throw new Error("No maps are available. Create one in Map Builder.");
  }

  function setControlsEnabled(enabled) {
    [elements.play, elements.pause, elements.skip].forEach((button) => { button.disabled = !enabled; });
  }

  function setProgress(index, total, progress, state) {
    progressBar.style.width = `${progress}%`;
    progressText.textContent = `${index} / ${total}`;
    if (state === "paused") elements.pause.innerHTML = `${ui.icon("play")} Resume`;
    else elements.pause.innerHTML = `${ui.icon("pause")} Pause`;
    elements.play.disabled = ["running", "done"].includes(state);
    elements.pause.disabled = !["running", "paused"].includes(state);
    elements.skip.disabled = state === "done" || state === "stopped" || !total;
  }

  function appendEvent(event, index) {
    const row = document.createElement("div");
    row.innerHTML = eventLogRow(event, index);
    eventLog.appendChild(row.firstElementChild);
    while (eventLog.children.length > 320) eventLog.removeChild(eventLog.firstChild);
    eventLog.scrollTop = eventLog.scrollHeight;
  }

  function renderFacts() {
    const stats = detail.stats || {};
    const target = view.querySelector("#graph-facts");
    target.innerHTML = `
      <div class="kv"><span>Locations</span><strong>${ui.num(stats.node_count)}</strong></div>
      <div class="kv"><span>Roads</span><strong>${ui.num(stats.edge_count)}</strong></div>
      <div class="kv"><span>Total length</span><strong>${ui.formatDistance(stats.total_length_km)}</strong></div>
      <div class="kv"><span>Blocked roads</span><strong>${ui.num(stats.blocked_count)}</strong></div>
      <div class="kv"><span>Connected</span><strong>${stats.connected ? "Yes" : "No"}</strong></div>
      <div class="kv"><span>Search nodes</span><strong>${ui.num(overview?.node_count ?? stats.node_count)}</strong></div>
      <div class="kv"><span>Directed arcs</span><strong>${ui.num(overview?.edge_count ?? stats.edge_count)}</strong></div>
      <div class="mt-8">${ui.alertBox(stats.connected ? "All locations are reachable when blocked roads are excluded." : "The graph is disconnected. Some destinations may be unreachable.", stats.connected ? "success" : "warn")}</div>`;
    const note = view.querySelector("#algorithm-note");
    const current = view.querySelector("#algorithm-select").value;
    const algorithms = overview?.algorithms || [];
    if (note) {
      note.innerHTML = `
        <p><strong>${ui.esc(algorithmLabel(current))}</strong> runs on the server against this map.</p>
        <p class="mt-8">Cost objective: <span class="mono">${ui.esc((overview?.cost_formula?.[view.querySelector("#route-type-select").value]) || "See route result")}</span></p>
        <p class="mt-8">Playback follows the recorded search steps.</p>
        <p class="mt-8 muted">${ui.esc(algorithms.length ? `${algorithms.length} algorithms available for this map.` : "")}</p>`;
    }
  }

  async function loadMapDetail(mapId) {
    setCurrentMap(mapId);
    const [mapDetail, graphOverview] = await Promise.all([
      api.get(`/api/maps/${mapId}`),
      api.get(`/api/routes/graph/${mapId}`),
    ]);
    if (destroyed) return;
    detail = mapDetail;
    overview = graphOverview;
    if (animator) { animator.stop(); animator = null; }
    lastResult = null;
    setControlsEnabled(false);
    eventLog.innerHTML = `<div class="muted">Run a route to see the steps recorded for the selected algorithm.</div>`;
    eventCount.textContent = "0 events";
    progressBar.style.width = "0%";
    progressText.textContent = "0 / 0";
    view.querySelector("#route-result").innerHTML = ui.empty("No route calculated", "Choose endpoints and run a search to see distance, time, cost and the path.", "route");
    view.querySelector("#map-title").textContent = detail.name;
    view.querySelector("#map-badge").textContent = detail.is_default ? "Default · offline" : "Offline";
    startSelect.innerHTML = nodeOptions(detail.nodes, detail.nodes[0]?.key);
    goalSelect.innerHTML = nodeOptions(detail.nodes, detail.nodes[Math.min(detail.nodes.length - 1, 1)]?.key);
    shell.innerHTML = "";
    graphView = new GraphView(shell, detail, {
      start: startSelect.value,
      goal: goalSelect.value,
      onNodeClick(node) {
        if (node.key === startSelect.value) goalSelect.value = node.key === goalSelect.value ? goalSelect.value : goalSelect.value;
        else if (node.key === goalSelect.value) startSelect.value = node.key === startSelect.value ? startSelect.value : startSelect.value;
      },
      onStateChange() {},
    });
    graphView.setStartGoal(startSelect.value, goalSelect.value);
    graphView.markSelected("node", null);
    renderFacts();
    await loadHistory();
  }

  async function loadHistory() {
    const target = view.querySelector("#route-history");
    try {
      const rows = await api.get("/api/routes/history", { limit: 8 });
      target.innerHTML = rows.length
        ? rows.map((row) => `<button class="run-row w-full" data-history="${row.id}">
            <span class="flex between"><strong>${ui.esc(row.algorithm)}</strong><span class="muted tiny">${ui.timeAgo(row.created_at)}</span></span>
            <span class="muted tiny">${ui.esc(row.start_node_key)} → ${ui.esc(row.end_node_key)} · ${ui.formatDistance(row.total_distance_km)} · ${ui.fixed(row.execution_ms, 1)} ms</span>
          </button>`).join("")
        : ui.empty("No runs yet", "Calculated routes are saved automatically.", "route");
    } catch (error) {
      target.innerHTML = ui.alertBox(error.message, "danger");
    }
  }

  async function refreshGraphAndOptions() {
    const currentStart = startSelect.value;
    const currentGoal = goalSelect.value;
    const mapId = selectedMapId();
    const [mapDetail, graphOverview] = await Promise.all([
      api.get(`/api/maps/${mapId}`),
      api.get(`/api/routes/graph/${mapId}`),
    ]);
    detail = mapDetail;
    overview = graphOverview;
    startSelect.innerHTML = nodeOptions(detail.nodes, detail.nodes.some((n) => n.key === currentStart) ? currentStart : detail.nodes[0]?.key);
    goalSelect.innerHTML = nodeOptions(detail.nodes, detail.nodes.some((n) => n.key === currentGoal) ? currentGoal : detail.nodes[Math.min(1, detail.nodes.length - 1)]?.key);
    shell.innerHTML = "";
    graphView = new GraphView(shell, detail, { start: startSelect.value, goal: goalSelect.value });
    graphView.setStartGoal(startSelect.value, goalSelect.value);
    renderFacts();
  }

  async function runRoute() {
    if (!detail || !graphView) return;
    const start = startSelect.value;
    const destination = goalSelect.value;
    if (!start || !destination) return ui.toast("Choose both a start and a destination.", "warning");
    if (start === destination) return ui.toast("Start and destination must be different locations.", "warning");
    if (animator) { animator.stop(); animator = null; }
    graphView.clearState(true);
    graphView.setStartGoal(start, destination);
    eventLog.innerHTML = "";
    eventCount.textContent = "Loading events…";
    progressBar.style.width = "0%";
    progressText.textContent = "0 / 0";
    setControlsEnabled(false);
    view.querySelector("#route-result").innerHTML = ui.loading("Running the search…");
    const payload = {
      map_id: selectedMapId(),
      start,
      destination,
      algorithm: view.querySelector("#algorithm-select").value,
      route_type: view.querySelector("#route-type-select").value,
      emergency: view.querySelector("#emergency-toggle").checked,
      event_limit: 6000,
    };
    try {
      const result = await api.post("/api/routes/find", payload);
      if (destroyed) return;
      lastResult = result;
      eventCount.textContent = `${result.events.length} events`;
      if (result.status !== "success") {
        view.querySelector("#route-result").innerHTML = `${ui.alertBox(result.message || "No route could be found.", "danger")}
          <div class="mt-12">${ui.alertBox("Blocked roads are excluded from all searches.", "info")}</div>`;
        eventLog.innerHTML = `<div class="muted">No path was found, so there are no steps to play.</div>`;
        ui.toast(result.message || "No route found.", "warning");
        return;
      }
      view.querySelector("#route-result").innerHTML = renderRouteSummary(result);
      const dim = view.querySelector("#dim-toggle");
      dim.onchange = () => {
        dim.checked ? graphView.dimOutsidePath(result.path) : graphView.clearState(true);
      };
      setControlsEnabled(true);
      elements.speed.value = "1";
      const animate = view.querySelector("#animate-toggle").checked;
      if (!animate) {
        paintFinal(graphView, result);
        setProgress(result.events.length, result.events.length, 100, "done");
        eventLog.innerHTML = `<div class="event-log-row done"><span class="seq">✓</span><span class="step">done</span><span class="msg">Playback skipped. The final path is shown.</span></div>`;
        eventCount.textContent = `${result.events.length} events recorded`;
        loadHistory();
        return;
      }
      animator = createAnimator({
        graphView,
        result,
        speed: 1,
        onStep(event, index) { appendEvent(event, index); },
        onProgress(state) { setProgress(state.index, state.total, state.progress, state.state); },
        onDone() {
          if (view.querySelector("#dim-toggle").checked) graphView.dimOutsidePath(result.path);
          loadHistory();
          ui.toast(`${result.algorithm_label} finished in ${ui.fixed(result.execution_ms, 2)} ms.`, "success");
          eventLog.scrollTop = eventLog.scrollHeight;
        },
      });
      globalThis.__aitmsAnimator = animator;
      animator.start();
    } catch (error) {
      view.querySelector("#route-result").innerHTML = ui.alertBox(error.message, "danger");
      eventLog.innerHTML = `<div class="muted">The request failed before search events were produced.</div>`;
      ui.notifyError(error);
    }
  }

  function paintFinal(view2, result) {
    if (!view2) return;
    if (view2.paintResult) {
      view2.paintResult(result);
    } else if (view2.highlightAlternatives && result.alternatives && result.alternatives.length) {
      view2.highlightAlternatives(result.alternatives, result.path, result.legs || []);
    } else {
      view2.highlightPath(result.path, result.legs || []);
    }
  }

  function renderRouteSummary(result) {
    const altColors = ["#3B82F6", "#F59E0B", "#A78BFA", "#22D3EE", "#F472B6"];
    const alternatives = result.alternatives || [];
    return `
      <div class="flex between mb-8"><span class="badge badge-low">${ui.esc(result.algorithm_label)}</span><span class="badge badge-info">${ui.esc(result.route_type_label)}</span></div>
      ${routeResultSummary(result)}
      <div class="mt-12 path-chain">${routePathChain(result.path_labels)}</div>
      <div class="mt-12">
        <div class="kv"><span>Optimality</span><strong>${result.is_optimal ? "Guaranteed optimal" : "Not guaranteed"}</strong></div>
        <div class="kv"><span>Discovered</span><strong>${ui.num(result.discovered_count)} nodes</strong></div>
        <div class="kv"><span>Blocked roads excluded</span><strong>${result.blocked_edges.length}</strong></div>
        <div class="kv"><span>Alternative routes</span><strong>${alternatives.length}</strong></div>
      </div>
      ${alternatives.length ? `<div class="mt-12"><div class="tiny muted mb-6">Alternative routes (also valid, non-optimal or longer)</div>
        ${alternatives.map((alt, index) => `<div class="kv"><span><i class="legend-swatch" style="display:inline-block;background:${altColors[index % altColors.length]};margin-right:6px"></i>Alternative ${index + 1}</span><strong>${ui.formatDistance(alt.total_distance_km)} · ${ui.fixed(alt.total_time_min, 1)} min · ${alt.hops} hops</strong></div>`).join("")}
        <div class="tiny muted mt-8">The optimal route is highlighted in green; alternatives use distinct colours and may share segments with it.</div>
      </div>` : `<div class="mt-8 tiny muted">No alternative route exists for this start/destination pair.</div>`}
      <div class="mt-12">${ui.alertBox(result.is_optimal ? result.optimality_note : result.optimality_note, result.is_optimal ? "success" : "warn")}</div>
      ${result.heuristic_note ? `<div class="mt-8">${ui.alertBox(result.heuristic_note, "info")}</div>` : ""}
      ${result.blocked_edges.length ? `<p class="tiny muted mt-8">Excluded: ${result.blocked_edges.map(ui.esc).join(", ")}</p>` : ""}
      <details class="mt-12"><summary class="small muted" style="cursor:pointer">Leg-by-leg detail</summary>
        <div class="data-table-wrap mt-8" style="border:1px solid var(--border);border-radius:8px">
          <table class="data-table"><thead><tr><th>Road</th><th>Distance</th><th>Time</th><th>Cost</th></tr></thead>
          <tbody>${result.legs.map((leg) => `<tr><td><strong>${ui.esc(leg.road_name || leg.edge_key)}</strong><div class="key">${ui.esc(leg.from_name)} → ${ui.esc(leg.to_name)}</div></td><td>${ui.formatDistance(leg.distance_km)}</td><td>${ui.fixed(leg.time_min, 1)} min</td><td>${ui.fixed(leg.cost, 2)}</td></tr>`).join("")}</tbody></table>
        </div>
      </details>
      <div class="mt-12"><details><summary class="small muted" style="cursor:pointer">Notes (${result.notes.length})</summary><ul class="small muted mt-8" style="padding-left:18px;line-height:1.7">${result.notes.map((note) => `<li>${ui.esc(note)}</li>`).join("")}</ul></details></div>`;
  }

  async function changeMap() {
    try {
      const mapId = selectedMapId();
      if (!mapId) return;
      setCurrentMap(mapId);
      await loadMapDetail(mapId);
      ui.toast(`Loaded map: ${detail.name}`, "success");
    } catch (error) { ui.notifyError(error); }
  }

  mapSelect.addEventListener("change", changeMap);
  [startSelect, goalSelect].forEach((select) => select.addEventListener("change", () => {
    graphView?.clearState(true);
    graphView?.setStartGoal(startSelect.value, goalSelect.value);
  }));
  view.querySelector("#algorithm-select").addEventListener("change", () => { graphView?.clearState(true); renderFacts(); });
  view.querySelector("#route-type-select").addEventListener("change", () => { graphView?.clearState(true); renderFacts(); });
  view.querySelector("#refresh-history").addEventListener("click", loadHistory);
  view.querySelector("#reset-view").addEventListener("click", () => graphView?.resetView?.());
  view.querySelector("#swap-ends").addEventListener("click", () => {
    const start = startSelect.value;
    startSelect.value = goalSelect.value;
    goalSelect.value = start;
    graphView?.setStartGoal(startSelect.value, goalSelect.value);
  });
  [view.querySelector("#find-route"), view.querySelector("#find-route-2")].forEach((button) => button.addEventListener("click", runRoute));
  view.querySelector("#go-builder").addEventListener("click", () => ctx.navigate("map-builder"));
  view.querySelector("#go-lab").addEventListener("click", () => ctx.navigate("algorithm-lab"));
  elements.speed.addEventListener("change", () => animator?.setSpeed(Number(elements.speed.value) || 1));
  elements.play.addEventListener("click", () => {
    if (!animator) { runRoute(); return; }
    if (animator.state === "idle" || animator.state === "stopped") animator.start();
    else animator.resume();
  });
  elements.pause.addEventListener("click", () => {
    if (!animator) return;
    if (animator.state === "paused") animator.resume();
    else animator.pause();
  });
  elements.skip.addEventListener("click", () => {
    if (!animator || !lastResult) return;
    animator.stop();
    paintFinal(graphView, lastResult);
    setProgress(lastResult.events.length, lastResult.events.length, 100, "done");
    eventLog.innerHTML += `<div class="event-log-row done"><span class="seq">✓</span><span class="step">done</span><span class="msg">Skipped to the measured final path.</span></div>`;
    eventLog.scrollTop = eventLog.scrollHeight;
    loadHistory();
  });
  view.querySelector("#anim-speed").addEventListener("change", () => {});

  try {
    await populateMaps();
    await loadMapDetail(appState.currentMapId);
  } catch (error) {
    shell.innerHTML = ui.alertBox(error.message, "danger");
    view.querySelector("#graph-facts").innerHTML = ui.alertBox(error.message, "danger");
    return null;
  }

  return () => {
    destroyed = true;
    animator?.stop();
    if (globalThis.__aitmsAnimator === animator) delete globalThis.__aitmsAnimator;
  };
}
