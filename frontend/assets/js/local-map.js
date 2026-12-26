/* Offline SVG graph renderer and real backend-event animation playback. */
import { esc, icon, sleep, formatDistance } from "./ui.js";

const SVG_NS = "http://www.w3.org/2000/svg";

function el(name, attrs = {}) {
  const node = document.createElementNS(SVG_NS, name);
  Object.entries(attrs).forEach(([key, value]) => {
    if (value !== undefined && value !== null) node.setAttribute(key, String(value));
  });
  return node;
}

function roadClasses(edge) {
  const classes = ["map-road"];
  if (edge.status && edge.status !== "open") classes.push(edge.status);
  if (edge.congestion_level && edge.congestion_level !== "low") classes.push(`congestion-${edge.congestion_level}`);
  return classes.join(" ");
}

function midpoint(a, b) {
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

export class GraphView {
  constructor(shell, detail, options = {}) {
    this.shell = shell;
    this.detail = detail;
    this.options = options;
    this.edges = detail.edges || [];
    this.nodes = detail.nodes || [];
    this.nodeMap = new Map(this.nodes.map((node) => [node.key, node]));
    this.edgeMap = new Map(this.edges.map((edge) => [edge.key, edge]));
    this.nodeEls = new Map();
    this.edgeEls = new Map();
    this.state = { start: options.start || null, goal: options.goal || null };
    this.render();
    this.bindTooltip();
    this.enablePanZoom();
  }

  render() {
    this.shell.innerHTML = "";
    const width = Number(this.detail.canvas_width) || 1200;
    const height = Number(this.detail.canvas_height) || 760;
    const svg = el("svg", {
      viewBox: `0 0 ${width} ${height}`,
      preserveAspectRatio: "xMidYMid meet",
      role: "img",
      "aria-label": `${this.detail.name} local graph map`,
    });
    const defs = el("defs");
    const pattern = el("pattern", { id: "map-grid", width: 48, height: 48, patternUnits: "userSpaceOnUse" });
    pattern.append(el("path", { d: "M 48 0 L 0 0 0 48", fill: "none", stroke: "rgba(148,163,184,.055)", "stroke-width": 1 }));
    defs.append(pattern);
    const glow = el("filter", { id: "route-glow", x: "-30%", y: "-30%", width: "160%", height: "160%" });
    glow.append(el("feGaussianBlur", { stdDeviation: 2.5, result: "blur" }));
    const merge = el("feMerge");
    merge.append(el("feMergeNode", { in: "blur" }), el("feMergeNode", { in: "SourceGraphic" }));
    glow.append(merge);
    defs.append(glow);
    svg.append(defs);
    svg.append(el("rect", { x: 0, y: 0, width, height, fill: "url(#map-grid)", class: "map-grid-bg" }));

    const roads = el("g", { class: "roads" });
    const roadLabels = el("g", { class: "road-labels" });
    (this.options.edgeOrder || this.edges).forEach((edge) => {
      const source = this.nodeMap.get(edge.source_key);
      const target = this.nodeMap.get(edge.target_key);
      if (!source || !target) return;
      const line = el("line", {
        x1: source.x, y1: source.y, x2: target.x, y2: target.y,
        class: roadClasses(edge),
        "data-edge": edge.key,
        "data-name": edge.name || edge.key,
      });
      if (edge.status === "blocked") line.style.opacity = "0.9";
      line.addEventListener("click", (event) => {
        event.stopPropagation();
        this.options.onRoadClick?.(edge, event);
      });
      roads.append(line);
      const mid = midpoint(source, target);
      const label = el("text", {
        x: mid.x, y: mid.y - 3, class: "map-road-label", "text-anchor": "middle",
      });
      label.textContent = edge.name || edge.key;
      roadLabels.append(label);
      this.edgeEls.set(edge.key, line);
    });
    svg.append(roads, roadLabels);

    const nodes = el("g", { class: "nodes" });
    this.nodes.forEach((node) => {
      const group = el("g", {
        class: "map-node",
        transform: `translate(${node.x} ${node.y})`,
        "data-node": node.key,
        tabindex: "0",
        role: "button",
        "aria-label": `${node.name}, ${node.node_type}`,
      });
      const halo = el("circle", { r: 15, class: "node-halo" });
      const core = el("circle", { r: 5.5, class: "node-core" });
      const label = el("text", { y: -14, class: "node-label", "text-anchor": "middle" });
      label.textContent = node.name;
      group.append(halo, core, label);
      group.addEventListener("click", (event) => {
        event.stopPropagation();
        this.options.onNodeClick?.(node, event);
      });
      group.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          this.options.onNodeClick?.(node, event);
        }
      });
      nodes.append(group);
      this.nodeEls.set(node.key, group);
    });
    svg.append(nodes);
    svg.addEventListener("click", () => this.options.onBackgroundClick?.());
    this.shell.append(svg);
    this.svg = svg;
    this.svgWidth = width;
    this.svgHeight = height;
    this.markStartGoal();
  }

  bindTooltip() {
    let tooltip = this.shell.querySelector(".map-tooltip");
    if (!tooltip) {
      tooltip = document.createElement("div");
      tooltip.className = "map-tooltip";
      this.shell.appendChild(tooltip);
    }
    this.tooltip = tooltip;
    const show = (event, html) => {
      const rect = this.shell.getBoundingClientRect();
      tooltip.innerHTML = html;
      tooltip.style.left = `${Math.min(rect.width - 275, Math.max(8, event.clientX - rect.left + 14))}px`;
      tooltip.style.top = `${Math.min(rect.height - 80, Math.max(8, event.clientY - rect.top + 14))}px`;
      tooltip.classList.add("show");
    };
    const hide = () => this.tooltip.classList.remove("show");
    this.nodeEls.forEach((group, key) => {
      const node = this.nodeMap.get(key);
      group.addEventListener("mouseenter", (event) => {
        const edgeCount = this.edges.filter((edge) => edge.source_key === key || edge.target_key === key).length;
        show(event, `<strong>${esc(node.name)}</strong><div class="muted">${esc(node.key)} · ${esc(node.node_type)}</div><div class="muted">${edgeCount} connected roads</div>`);
      });
      group.addEventListener("mousemove", (event) => {
        const rect = this.shell.getBoundingClientRect();
        tooltip.style.left = `${Math.min(rect.width - 275, Math.max(8, event.clientX - rect.left + 14))}px`;
        tooltip.style.top = `${Math.min(rect.height - 80, Math.max(8, event.clientY - rect.top + 14))}px`;
      });
      group.addEventListener("mouseleave", hide);
    });
    this.edgeEls.forEach((line, key) => {
      const edge = this.edgeMap.get(key);
      line.addEventListener("mouseenter", (event) => {
        show(event, `<strong>${esc(edge.name || edge.key)}</strong><div class="muted">${esc(edge.key)} · ${formatDistance(edge.distance_km)} · ${esc(edge.road_type)}</div><div class="muted">${esc(edge.congestion_level)} congestion · ${esc(edge.status)}</div>`);
      });
      line.addEventListener("mousemove", (event) => {
        const rect = this.shell.getBoundingClientRect();
        tooltip.style.left = `${Math.min(rect.width - 275, Math.max(8, event.clientX - rect.left + 14))}px`;
        tooltip.style.top = `${Math.min(rect.height - 80, Math.max(8, event.clientY - rect.top + 14))}px`;
      });
      line.addEventListener("mouseleave", hide);
    });
  }

  enablePanZoom() {
    if (this.options.disablePanZoom || !this.svg) return;
    const state = { dragging: false, x: 0, y: 0, viewBox: null };
    const svg = this.svg;
    const reset = () => {
      state.viewBox = null;
      svg.setAttribute("viewBox", `0 0 ${this.svgWidth} ${this.svgHeight}`);
    };
    svg.addEventListener("wheel", (event) => {
      event.preventDefault();
      const base = state.viewBox || { x: 0, y: 0, w: this.svgWidth, h: this.svgHeight };
      const point = this.svgPoint(event) || { x: base.x + base.w / 2, y: base.y + base.h / 2 };
      const factor = event.deltaY > 0 ? 1.13 : 0.885;
      const w = Math.max(this.svgWidth * 0.25, Math.min(this.svgWidth * 2.2, base.w * factor));
      const h = Math.max(this.svgHeight * 0.25, Math.min(this.svgHeight * 2.2, base.h * factor));
      const x = point.x - (point.x - base.x) * (w / base.w);
      const y = point.y - (point.y - base.y) * (h / base.h);
      state.viewBox = { x, y, w, h };
      svg.setAttribute("viewBox", `${x} ${y} ${w} ${h}`);
    }, { passive: false });
    svg.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || this.options.disablePanZoom) return;
      if (event.target.closest(".map-node") || event.target.closest(".map-road")) return;
      state.down = true;
      state.dragging = false;
      state.moved = false;
      state.x = event.clientX;
      state.y = event.clientY;
      const base = state.viewBox || { x: 0, y: 0, w: this.svgWidth, h: this.svgHeight };
      state.base = base;
      svg.setPointerCapture?.(event.pointerId);
    });
    svg.addEventListener("pointermove", (event) => {
      if (!state.down) return;
      const dxPx = event.clientX - state.x;
      const dyPx = event.clientY - state.y;
      if (!state.moved && Math.hypot(dxPx, dyPx) < 4) return;
      state.moved = true;
      state.dragging = true;
      svg.classList.add("dragging");
      const dx = dxPx * (state.base.w / Math.max(1, svg.clientWidth));
      const dy = dyPx * (state.base.h / Math.max(1, svg.clientHeight));
      state.viewBox = { ...state.base, x: state.base.x - dx, y: state.base.y - dy };
      svg.setAttribute("viewBox", `${state.viewBox.x} ${state.viewBox.y} ${state.viewBox.w} ${state.viewBox.h}`);
    });
    const stop = () => {
      const wasDrag = state.moved;
      state.down = false;
      state.dragging = false;
      svg.classList.remove("dragging");
      if (wasDrag) svg._suppressClickUntil = Date.now() + 300;
      state.moved = false;
    };
    svg.addEventListener("pointerup", stop);
    svg.addEventListener("pointercancel", stop);
    svg.addEventListener("dblclick", reset);
    this.resetView = reset;
  }

  svgPoint(event) {
    if (!this.svg) return null;
    try {
      const point = this.svg.createSVGPoint();
      point.x = event.clientX;
      point.y = event.clientY;
      const matrix = this.svg.getScreenCTM();
      if (!matrix) return null;
      return point.matrixTransform(matrix.inverse());
    } catch { return null; }
  }

  markStartGoal() {
    this.nodeEls.forEach((el, key) => {
      el.classList.remove("start", "goal");
      if (key === this.state.start) el.classList.add("start");
      if (key === this.state.goal) el.classList.add("goal");
    });
  }

  setStartGoal(start, goal) {
    this.state.start = start;
    this.state.goal = goal;
    this.markStartGoal();
  }

  clearState(keepSelection = true) {
    this.nodeEls.forEach((el) => {
      el.classList.remove("visited", "current", "frontier", "on-path", "dimmed", "selected", "explored-node");
      if (!keepSelection) el.classList.remove("start", "goal");
    });
    this.edgeEls.forEach((el) => {
      el.classList.remove("edge-active", "edge-relaxed", "in-frontier", "route", "alt-route", "explored-edge");
      el.style.stroke = "";
      el.style.strokeWidth = "";
      el.style.opacity = "";
    });
    if (keepSelection) this.markStartGoal();
  }

  reset() {
    this.clearState(true);
    this.options.onStateChange?.({});
  }

  markSelected(kind, key) {
    this.nodeEls.forEach((el, nodeKey) => el.classList.toggle("selected", kind === "node" && nodeKey === key));
    this.edgeEls.forEach((el, edgeKey) => el.classList.toggle("selected", kind === "edge" && edgeKey === key));
  }

  applyEvent(event) {
    this.nodeEls.forEach((el) => el.classList.remove("current"));
    if (event.current && this.nodeEls.has(event.current)) this.nodeEls.get(event.current).classList.add("current");
    (event.visited || []).forEach((key) => this.nodeEls.get(key)?.classList.add("visited"));
    (event.frontier || []).forEach((item) => this.nodeEls.get(item.key)?.classList.add("frontier"));
    if (event.neighbor && this.nodeEls.has(event.neighbor)) this.nodeEls.get(event.neighbor).classList.add("frontier");
    this.edgeEls.forEach((el) => el.classList.remove("edge-active", "edge-relaxed"));
    if (event.edge && this.edgeEls.has(event.edge)) {
      const line = this.edgeEls.get(event.edge);
      line.classList.add(event.step === "relax" ? "edge-relaxed" : "edge-active");
    }
    this.options.onStateChange?.(event);
  }

  highlightPath(path, legs = []) {
    if (!path || path.length < 2) return;
    const pathSet = new Set(path);
    const legEdges = new Set(legs.map((leg) => leg.edge_key));
    this.nodeEls.forEach((el, key) => {
      el.classList.add("on-path");
      if (key === this.state.start) el.classList.add("start");
      if (key === this.state.goal) el.classList.add("goal");
      el.classList.remove("current");
    });
    this.edgeEls.forEach((line, key) => {
      line.classList.remove("edge-active", "edge-relaxed", "in-frontier", "alt-route");
      line.style.stroke = "";
      line.style.strokeWidth = "";
      line.style.opacity = "";
      if (legEdges.has(key)) line.classList.add("route");
    });
    if (!legEdges.size) {
      // Fallback when a caller only has the path keys.
      for (let index = 0; index < path.length - 1; index += 1) {
        const a = path[index];
        const b = path[index + 1];
        this.edgeEls.forEach((line, key) => {
          const edge = this.edgeMap.get(key);
          if (edge && ((edge.source_key === a && edge.target_key === b) || (edge.source_key === b && edge.target_key === a))) {
            line.classList.add("route");
          }
        });
      }
    }
  }

  /* Draw alternative routes in distinct colours, then the primary route in
     green on top so it stays visually prominent even on shared segments. */
  highlightAlternatives(alternatives = [], primaryPath = [], primaryLegs = []) {
    this.clearState(true);
    const colors = ["#3B82F6", "#F59E0B", "#A78BFA", "#22D3EE", "#F472B6"];
    alternatives.forEach((alt, index) => {
      const color = colors[index % colors.length];
      const path = alt.path || [];
      for (let step = 0; step < path.length - 1; step += 1) {
        const a = path[step];
        const b = path[step + 1];
        this.edgeEls.forEach((line, key) => {
          const edge = this.edgeMap.get(key);
          if (edge && ((edge.source_key === a && edge.target_key === b) || (edge.source_key === b && edge.target_key === a))) {
            line.classList.add("alt-route");
            line.style.stroke = color;
            line.style.strokeWidth = "4";
            line.style.opacity = "0.8";
          }
        });
      }
    });
    // Primary route on top (green, prominent).
    this.highlightPath(primaryPath, primaryLegs);
    const legEdges = new Set((primaryLegs || []).map((leg) => leg.edge_key));
    legEdges.forEach((key) => {
      const line = this.edgeEls.get(key);
      if (line) {
        line.style.stroke = "";
        line.style.strokeWidth = "";
        line.style.opacity = "";
        line.classList.add("route");
      }
    });
  }

  /* Full result paint: explored edges (soft blue) -> alternative routes ->
     green optimal path on top.  Explored edges are derived from the recorded
     search events (every discover/relax event carries an edge key) minus the
     final path edges, so they reflect what the algorithm actually touched. */
  paintResult(result) {
    this.clearState(true);
    const legs = result.legs || [];
    const pathEdges = new Set(legs.map((leg) => leg.edge_key));

    // 1) Explored edges (visited/relaxed but not on the final path) — soft blue.
    const exploredEdges = new Set();
    (result.events || []).forEach((event) => {
      if (event.edge && !pathEdges.has(event.edge)) exploredEdges.add(event.edge);
    });
    exploredEdges.forEach((key) => {
      const line = this.edgeEls.get(key);
      if (line) {
        line.classList.add("explored-edge");
        line.style.stroke = "#60A5FA";
        line.style.strokeWidth = "5";
        line.style.opacity = "0.55";
      }
    });
    const pathSet = new Set(result.path || []);
    this.nodeEls.forEach((el, key) => {
      if (pathSet.has(key)) el.classList.add("on-path");
      if (key === this.state.start) el.classList.add("start");
      if (key === this.state.goal) el.classList.add("goal");
      el.classList.remove("current");
    });

    // 2) Alternative routes — distinct colours.
    const colors = ["#3B82F6", "#F59E0B", "#A78BFA", "#22D3EE", "#F472B6"];
    (result.alternatives || []).forEach((alt, index) => {
      const color = colors[index % colors.length];
      const path = alt.path || [];
      for (let step = 0; step < path.length - 1; step += 1) {
        const a = path[step];
        const b = path[step + 1];
        this.edgeEls.forEach((line, key) => {
          const edge = this.edgeMap.get(key);
          if (edge && ((edge.source_key === a && edge.target_key === b) || (edge.source_key === b && edge.target_key === a))) {
            line.classList.remove("explored-edge");
            line.classList.add("alt-route");
            line.style.stroke = color;
            line.style.strokeWidth = "4";
            line.style.opacity = "0.8";
          }
        });
      }
    });

    // 3) Final path on top — green, thickest, overrides inline styles.
    pathEdges.forEach((key) => {
      const line = this.edgeEls.get(key);
      if (line) {
        line.classList.remove("explored-edge", "alt-route");
        line.style.stroke = "";
        line.style.strokeWidth = "";
        line.style.opacity = "";
        line.classList.add("route");
      }
    });
  }

  dimOutsidePath(path = []) {
    const allowed = new Set(path);
    this.nodeEls.forEach((el, key) => el.classList.toggle("dimmed", !allowed.has(key)));
    this.edgeEls.forEach((line, key) => {
      const edge = this.edgeMap.get(key);
      const onPath = edge && allowed.has(edge.source_key) && allowed.has(edge.target_key);
      line.classList.toggle("dimmed", !onPath);
    });
  }

  edgeForKeys(a, b) {
    return this.edges.find((edge) => (edge.source_key === a && edge.target_key === b) || (edge.bidirectional && edge.source_key === b && edge.target_key === a));
  }
}

const STEP_DELAY = { init: 380, explore: 360, discover: 300, relax: 260, path: 380, done: 400 };

export function createAnimator({ graphView, result, speed = 1, onStep, onProgress, onDone, shouldStop }) {
  const events = result.events || [];
  let index = 0;
  let timer = null;
  let paused = false;
  let stopped = false;
  let state = "idle";

  const report = () => {
    const progress = events.length ? Math.round((index / events.length) * 100) : 0;
    onProgress?.({ index, total: events.length, progress, state });
  };

  const finish = () => {
    if (stopped) return;
    state = "done";
    if (graphView.paintResult) {
      graphView.paintResult(result);
    } else if (graphView.highlightAlternatives && result.alternatives && result.alternatives.length) {
      graphView.highlightAlternatives(result.alternatives, result.path, result.legs || []);
    } else {
      graphView.highlightPath(result.path, result.legs || []);
    }
    onProgress?.({ index: events.length, total: events.length, progress: 100, state });
    onDone?.(result);
  };

  const tick = () => {
    if (stopped) return;
    if (paused) return;
    if (index >= events.length) { finish(); return; }
    const event = events[index];
    index += 1;
    graphView.applyEvent(event);
    onStep?.(event, index, events.length);
    report();
    if (shouldStop?.()) { stop(); return; }
    const delay = Math.max(50, (STEP_DELAY[event.step] || 300) / Math.max(0.15, speed));
    timer = setTimeout(tick, delay);
  };

  const start = () => {
    if (state === "running" || state === "done") return;
    graphView.clearState(true);
    state = "running";
    report();
    timer = setTimeout(tick, 120);
  };

  const pause = () => {
    if (state !== "running") return;
    paused = true;
    if (timer) clearTimeout(timer);
    state = "paused";
    report();
  };

  const resume = () => {
    if (state !== "paused") return;
    paused = false;
    state = "running";
    report();
    timer = setTimeout(tick, 50);
  };

  const stop = () => {
    stopped = true;
    if (timer) clearTimeout(timer);
    state = "stopped";
    report();
  };

  return {
    start, pause, resume, stop,
    get state() { return state; },
    get index() { return index; },
    get total() { return events.length; },
    setSpeed(value) { speed = value; },
  };
}

export function routeResultSummary(result) {
  return `
    <div class="route-summary">
      <div class="metric"><span>Distance</span><strong>${formatDistance(result.total_distance_km)}</strong></div>
      <div class="metric"><span>Est. time</span><strong>${Number(result.total_time_min).toFixed(1)} min</strong></div>
      <div class="metric"><span>Cost</span><strong>${Number(result.total_cost).toFixed(2)}</strong></div>
      <div class="metric"><span>Hops</span><strong>${result.hops}</strong></div>
      <div class="metric"><span>Explored</span><strong>${result.explored_count}</strong></div>
      <div class="metric"><span>Runtime</span><strong>${Number(result.execution_ms).toFixed(1)} ms</strong></div>
    </div>`;
}

export function routePathChain(labels = []) {
  return `<div class="path-chain">${labels.map((label) => `<span>${esc(label)}</span>`).join('<span class="muted">→</span>')}</div>`;
}

export function eventLogRow(event, index) {
  return `<div class="event-log-row ${esc(event.step)}"><span class="seq">${index}</span><span class="step">${esc(event.step)}</span><span class="msg">${esc(event.note || (event.current_name ? `At ${event.current_name}` : ""))}</span></div>`;
}

export const GRAPH_ICONS = { route: icon("route"), target: icon("target") };
