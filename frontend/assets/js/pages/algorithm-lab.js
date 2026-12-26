import { api } from "../api.js";
import * as ui from "../ui.js";
import { appState, loadMaps, setCurrentMap } from "../store.js";

const ROUTE_TYPES = [
  ["shortest_distance", "Shortest distance"],
  ["fastest_time", "Fastest estimated time"],
  ["traffic_aware", "Traffic-aware"],
];

const SHORT_LABELS = { bfs: "BFS", dfs: "DFS", ucs: "UCS", dijkstra: "Dijkstra", greedy: "Greedy", astar: "A*" };

function shortLabel(row) {
  return SHORT_LABELS[row.algorithm] || row.label;
}

function nodeOptions(nodes, selected) {
  return nodes.map((n) => `<option value="${ui.attr(n.key)}" ${n.key === selected ? "selected" : ""}>${ui.esc(n.name)} (${ui.esc(n.key)})</option>`).join("");
}

function metricRow(row) {
  return `<tr>
    <td><strong>${ui.esc(row.label)}</strong></td>
    <td>${ui.badge(row.status)}</td>
    <td>${row.status === "success" ? `${ui.formatDistance(row.total_distance_km)}<div class="key">${ui.fixed(row.total_time_min, 1)} min</div>` : "—"}</td>
    <td>${row.status === "success" ? ui.fixed(row.total_cost, 2) : "—"}</td>
    <td>${row.status === "success" ? ui.num(row.hops) : "—"}</td>
    <td>${ui.num(row.explored_count)}</td>
    <td>${ui.fixed(row.execution_ms, 2)} ms</td>
    <td>${row.is_optimal ? '<span class="badge badge-low">Yes</span>' : '<span class="badge badge-neutral">No</span>'}</td>
  </tr>`;
}

const NOTE_COPY = {
  "All algorithms ran on the same graph, start, destination and route type.": "All six methods used the same map, start, destination and goal.",
  "Explored count is the number of nodes expanded; discovered count is the number of distinct nodes added to the frontier.": "“Places checked” counts map locations each method opened. A higher number means more work.",
  "Execution time is measured in Python with time.perf_counter and includes event recording.": "“Time” is how long each method took to find its route.",
  "BFS and DFS optimise traversal structure rather than weighted cost.": "BFS and DFS ignore road cost, so they may not find the lowest-cost route.",
  "UCS and Dijkstra are cost-equivalent here; both expand the cheapest frontier entry first.": "UCS and Dijkstra behave the same here: both always take the cheapest next step.",
  "A* uses an admissible straight-line heuristic and should expand no more nodes than Dijkstra when the heuristic is consistent.": "A* uses straight-line distance as a guide, so it usually checks fewer places than Dijkstra.",
  "matched_best_cost lists every algorithm that happened to reach the best cost on this graph; optimal_algorithms only lists algorithms with a proven optimality guarantee that also reached it.": "“Always best? Yes” means the method always finds the lowest-cost route. BFS, DFS and Greedy cannot promise this.",
};

function plainNote(note) {
  return NOTE_COPY[note] || note;
}

const METHOD_COPY = {
  bfs: {
    description: "Checks places one step at a time, nearest first.",
    work: "Checks most places and roads on the map.",
    best: "Finds the route with the fewest roads, not the lowest cost.",
  },
  dfs: {
    description: "Follows one road as far as it can, then backs up.",
    work: "Checks most places and roads on the map.",
    best: "No guarantee of the best route.",
  },
  ucs: {
    description: "Always takes the cheapest route found so far.",
    work: "More work as the map grows.",
    best: "Finds the lowest-cost route when road costs are not negative.",
  },
  dijkstra: {
    description: "Takes the closest place, then updates its neighbours.",
    work: "More work as the map grows.",
    best: "Finds the lowest-cost route when road costs are not negative.",
  },
  greedy: {
    description: "Moves toward the destination using distance only.",
    work: "Usually less work than Dijkstra.",
    best: "Fast, but may miss the lowest-cost route.",
  },
  astar: {
    description: "Combines distance travelled with distance to the destination.",
    work: "Usually less work than Dijkstra.",
    best: "Finds the lowest-cost route when the distance guide never overestimates.",
  },
};

function methodCopy(a) {
  const copy = METHOD_COPY[a.key];
  return {
    description: copy?.description || a.description,
    work: copy?.work || a.complexity,
    best: copy?.best || a.optimality_note,
  };
}

export async function render(view, ctx) {
  view.innerHTML = `
    <div class="section-head"><div><div class="eyebrow">Compare routes</div><h1>Algorithm lab</h1><p>Run six route-finding methods on the same start and destination, then compare the results.</p></div></div>
    <div class="grid grid-4 mb-16">
      <div class="card"><div class="card-body"><div class="stat-label">Methods</div><div class="stat-value">6</div><div class="stat-sub">BFS · DFS · UCS · Dijkstra · Greedy · A*</div></div></div>
      <div class="card"><div class="card-body"><div class="stat-label">Goals</div><div class="stat-value">3</div><div class="stat-sub">Shortest distance, fastest time, traffic-aware</div></div></div>
      <div class="card"><div class="card-body"><div class="stat-label">Results</div><div class="stat-value">Side by side</div><div class="stat-sub">One table and two charts</div></div></div>
      <div class="card"><div class="card-body"><div class="stat-label">Blocked roads</div><div class="stat-value">Skipped</div><div class="stat-sub">Closed roads are left out of every search</div></div></div>
    </div>
    <div class="card mb-16">
      <div class="card-head"><div><h2>Comparison setup</h2><p>All six methods use the same map and goal.</p></div></div>
      <div class="card-body">
        <div class="form-grid">
          <div class="field"><label for="lab-map">Map</label><select class="select" id="lab-map"></select></div>
          <div class="field"><label for="lab-start">Start</label><select class="select" id="lab-start"></select></div>
          <div class="field"><label for="lab-goal">Destination</label><select class="select" id="lab-goal"></select></div>
          <div class="field"><label for="lab-type">Goal</label><select class="select" id="lab-type">${ROUTE_TYPES.map(([v,l]) => `<option value="${v}">${l}</option>`).join("")}</select></div>
        </div>
        <div class="flex gap-8 mt-12 flex-wrap">
          <button class="btn btn-primary" id="run-compare">${ui.icon("compare")} Compare all six methods</button>
          <button class="btn" id="load-algorithms">${ui.icon("info")} How each method works</button>
        </div>
      </div>
    </div>
    <div id="compare-results">${ui.empty("No comparison yet", "Choose a start and destination, then compare the six methods.", "compare")}</div>
    <div class="card mt-16" id="algorithm-facts-card" hidden>
      <div class="card-head"><div><h2>How each method works</h2><p>What each method does and when it finds the best route.</p></div></div>
      <div class="card-body tight" id="algorithm-facts"></div>
    </div>`;

  const mapSelect = view.querySelector("#lab-map");
  const startSelect = view.querySelector("#lab-start");
  const goalSelect = view.querySelector("#lab-goal");
  const typeSelect = view.querySelector("#lab-type");
  let detail = null;
  let graphOverview = null;

  async function loadSelectedMap(mapId = appState.currentMapId) {
    setCurrentMap(mapId);
    [detail, graphOverview] = await Promise.all([
      api.get(`/api/maps/${mapId}`),
      api.get(`/api/routes/graph/${mapId}`),
    ]);
    startSelect.innerHTML = nodeOptions(detail.nodes, detail.nodes[0]?.key);
    goalSelect.innerHTML = nodeOptions(detail.nodes, detail.nodes[Math.min(1, detail.nodes.length - 1)]?.key);
  }

  function resultsHtml(result) {
    const rows = result.rows || [];
    const successful = rows.filter((r) => r.status === "success");
    const fastest = [...successful].sort((a,b) => a.execution_ms - b.execution_ms)[0];
    const shortest = [...successful].sort((a,b) => a.total_distance_km - b.total_distance_km)[0];
    const leastExplored = [...successful].sort((a,b) => a.explored_count - b.explored_count)[0];
    return `
      <div class="grid grid-4 mb-16">
        <div class="card"><div class="card-body"><div class="stat-label">Lowest cost</div><div class="stat-value">${result.best_cost === null || result.best_cost === undefined ? "—" : ui.fixed(result.best_cost, 2)}</div><div class="stat-sub">${ui.esc(result.route_type_label)}</div></div></div>
        <div class="card"><div class="card-body"><div class="stat-label">Fastest</div><div class="stat-value">${fastest ? `${ui.fixed(fastest.execution_ms, 2)} ms` : "—"}</div><div class="stat-sub">${fastest ? ui.esc(fastest.label) : "No route found"}</div></div></div>
        <div class="card"><div class="card-body"><div class="stat-label">Least work</div><div class="stat-value">${leastExplored ? ui.num(leastExplored.explored_count) : "—"}</div><div class="stat-sub">${leastExplored ? ui.esc(leastExplored.label) : "No route found"}</div></div></div>
        <div class="card"><div class="card-body"><div class="stat-label">Shortest distance</div><div class="stat-value">${shortest ? ui.formatDistance(shortest.total_distance_km) : "—"}</div><div class="stat-sub">${shortest ? ui.esc(shortest.label) : "No route found"}</div></div></div>
      </div>
      <div class="card mb-16"><div class="card-head"><div><h2>Comparison</h2><p>${ui.esc(result.start)} → ${ui.esc(result.goal)} · ${rows.length} methods compared</p></div>${ui.badge(result.route_type_label)}</div>
      <div class="card-body tight"><div class="data-table-wrap"><table class="data-table"><thead><tr><th>Method</th><th>Status</th><th>Distance</th><th>Cost</th><th>Roads</th><th>Places checked</th><th>Time</th><th>Always best?</th></tr></thead><tbody>${rows.map(metricRow).join("")}</tbody></table></div></div></div>
      <div class="grid grid-2"><div class="card"><div class="card-head"><div><h2>Cost by method</h2><p>A lower cost is better for the selected goal.</p></div></div><div class="card-body"><div class="chart-wrap"><canvas id="lab-cost-chart"></canvas></div></div></div>
      <div class="card"><div class="card-head"><div><h2>Work vs time</h2><p>How much work each method did.</p></div></div><div class="card-body"><div class="chart-wrap"><canvas id="lab-work-chart"></canvas></div></div></div></div>
      <div class="card mt-16"><div class="card-head"><div><h2>Notes</h2><p>What the results mean.</p></div></div><div class="card-body"><ul class="small muted" style="padding-left:18px;line-height:1.8">${(result.notes||[]).map((n) => `<li>${ui.esc(plainNote(n))}</li>`).join("") || "<li>No additional notes.</li>"}</ul>
      <div class="mt-12">${ui.alertBox("Only Dijkstra, UCS and A* always find the lowest-cost route. BFS, DFS and Greedy are shown for comparison and may not.", "info")}</div></div></div>`;
  }

  async function runCompare() {
    const target = view.querySelector("#compare-results");
    const button = view.querySelector("#run-compare");
    if (startSelect.value === goalSelect.value) { ui.toast("Start and destination must differ.", "warning"); return; }
    target.innerHTML = ui.loading("Running all six methods…");
    ui.setBusy(button, true, "Running…");
    try {
      const result = await api.post("/api/routes/compare", {
        map_id: Number(mapSelect.value),
        start: startSelect.value,
        destination: goalSelect.value,
        route_type: typeSelect.value,
        event_limit: 0,
      });
      target.innerHTML = resultsHtml(result);
      const success = (result.rows || []).filter((r) => r.status === "success");
      const costCanvas = target.querySelector("#lab-cost-chart");
      if (costCanvas && success.length) {
        ui.makeChart(costCanvas, { type: "bar", data: { labels: success.map(shortLabel), datasets: [{ label: `${result.route_type_label} cost`, data: success.map((r) => r.total_cost), backgroundColor: success.map((r) => r.is_optimal ? "#22C55Ecc" : "#3B82F6aa"), borderRadius: 5 }] }, options: { responsive: true, maintainAspectRatio: false, scales: { x: { grid: { display: false } }, y: { beginAtZero: true, grid: { color: "rgba(148,163,184,.07)" } } }, plugins: { legend: { display: false } } } });
      }
      const workCanvas = target.querySelector("#lab-work-chart");
      if (workCanvas && success.length) {
        ui.makeChart(workCanvas, { type: "bar", data: { labels: success.map(shortLabel), datasets: [{ label: "Places checked", data: success.map((r) => r.explored_count), backgroundColor: "#A78BFAcc", borderRadius: 5, yAxisID: "y" }, { label: "Time (ms)", data: success.map((r) => r.execution_ms), backgroundColor: "#FACC15cc", borderRadius: 5, yAxisID: "y1" }] }, options: { responsive: true, maintainAspectRatio: false, scales: { x: { grid: { display: false } }, y: { beginAtZero: true, position: "left", grid: { color: "rgba(148,163,184,.07)" } }, y1: { beginAtZero: true, position: "right", grid: { drawOnChartArea: false } } }, plugins: { legend: { position: "bottom" } } } });
      }
      ui.toast("Comparison complete.", "success");
    } catch (e) {
      target.innerHTML = ui.alertBox(e.message, "danger");
      ui.notifyError(e);
    } finally { ui.setBusy(button, false); }
  }

  async function showFacts() {
    const card = view.querySelector("#algorithm-facts-card");
    const target = view.querySelector("#algorithm-facts");
    card.hidden = false;
    target.innerHTML = ui.loading("Loading…");
    try {
      const data = await api.get("/api/routes/algorithms");
      target.innerHTML = `<div class="grid grid-2">${data.algorithms.map((a) => { const copy = methodCopy(a); return `<div class="card" style="background:rgba(148,163,184,.03)"><div class="card-body"><div class="flex between mb-8"><strong>${ui.esc(a.label)}</strong>${a.optimal ? '<span class="badge badge-low">Always best</span>' : '<span class="badge badge-neutral">Not guaranteed</span>'}</div><p class="small muted">${ui.esc(copy.description)}</p><div class="kv mt-8"><span>Work</span><strong>${ui.esc(copy.work)}</strong></div><div class="kv"><span>Best route</span><strong>${ui.esc(copy.best)}</strong></div></div></div>`; }).join("")}</div>`;
    } catch (e) { target.innerHTML = ui.alertBox(e.message, "danger"); }
  }

  try {
    const maps = await loadMaps();
    mapSelect.innerHTML = maps.map((m) => `<option value="${m.id}" ${m.id === appState.currentMapId ? "selected" : ""}>${ui.esc(ui.mapLabel(m))}</option>`).join("");
    await loadSelectedMap(appState.currentMapId);
  } catch (e) {
    view.querySelector("#compare-results").innerHTML = ui.alertBox(e.message, "danger");
    return null;
  }

  mapSelect.addEventListener("change", async () => {
    try { await loadSelectedMap(Number(mapSelect.value)); } catch (e) { ui.notifyError(e); }
  });
  view.querySelector("#run-compare").addEventListener("click", runCompare);
  view.querySelector("#load-algorithms").addEventListener("click", showFacts);
  return () => ui.destroyCharts();
}
