import { api } from "../api.js";
import * as ui from "../ui.js";

const ROAD_TYPES = [["arterial", "Main road"], ["collector", "Collector road"], ["local", "Local road"], ["highway", "Highway"], ["service", "Service road"]];
const SOURCE_TYPES = [["", "All uploads"], ["image", "Images"], ["video", "Videos"]];

export async function render(view, ctx) {
  const cleanup = () => { try { view._revokeMedia?.(); } catch {} view._revokeMedia = null; };

  let intersections = [];
  let zones = [];
  let firstFrame = null;
  let lastResult = null;
  let lastChallansByTrack = new Map();
  let challanLoadToken = 0;
  let offset = 0;
  let step = 1;

  view.innerHTML = `
    <div class="section-head">
      <div><div class="eyebrow">Live operations</div><h1>Vehicle detection</h1><p>Upload a photo or video and count the vehicles in it.</p></div>
      <div class="flex gap-6"><button class="btn" id="refresh-detection">${ui.icon("refresh")} Refresh</button></div>
    </div>
    <div id="model-status" class="mb-16">${ui.loading("Checking the detection model...")}</div>
    <div class="card mb-16"><div class="card-body">
      <div class="stepper" id="stepper">
        <div class="step active" data-step="1"><span class="step-num">1</span> Upload</div>
        <div class="step" data-step="2"><span class="step-num">2</span> Set up</div>
        <div class="step" data-step="3"><span class="step-num">3</span> Results</div>
      </div>
    </div></div>
    <div id="step-1" class="step-panel"></div>
    <div id="step-2" class="step-panel hidden"></div>
    <div id="step-3" class="step-panel hidden"></div>`;

  const s1 = view.querySelector("#step-1");
  const s2 = view.querySelector("#step-2");
  const s3 = view.querySelector("#step-3");

  function goStep(n) {
    step = n;
    [1, 2, 3].forEach((i) => {
      view.querySelector(`#step-${i}`).classList.toggle("hidden", i !== n);
      view.querySelector(`.step[data-step="${i}"]`).classList.toggle("active", i === n);
    });
    if (n === 3) renderResults();
  }

  function step1Html() {
    return `<div class="card"><div class="card-head"><div><h2>Upload a photo or video</h2><p>Photos are counted once. Videos are checked frame by frame.</p></div>${ui.icon("upload")}</div>
      <div class="card-body">
        ${ctx.can("operator") ? `<form id="detect-form" class="form-grid">
          <div class="field span-2">
            <div class="dropzone" id="dropzone">
              <input class="input" type="file" id="media-file" name="file" accept=".jpg,.jpeg,.png,.bmp,.webp,.mp4,.avi,.mov,.mkv,.webm" required>
              <svg class="dz-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg>
              <div><strong>Drop a photo or video here, or click to choose a file</strong></div>
              <div class="tiny muted">Photos: JPG, PNG, WEBP. Videos: MP4, MOV, up to 60 seconds.</div>
              <button class="btn btn-sm" type="button" id="choose-file">Choose file</button>
              <div class="tiny muted" id="file-meta"></div>
            </div>
          </div>
          <div class="field"><label for="scene-type">Scene</label><select class="select" id="scene-type"><option value="intersection">Intersection</option><option value="highway">Highway / road</option></select></div>
          <div class="field"><label for="video-source">Source</label><select class="select" id="video-source"><option value="real">Real camera</option><option value="animated">Simulated video</option></select></div>
          <div class="field span-2"><div class="flex gap-8"><button class="btn btn-primary" type="button" id="to-setup">${ui.icon("arrowRight")} Continue</button><span class="tiny muted">Media stays on this computer.</span></div></div>
        </form>` : ui.alertBox("Your account can view results but not run uploads.", "info")}
        <div id="upload-result" class="mt-12"></div>
      </div></div>`;
  }

  function step2Html() {
    return `<div class="card"><div class="card-head"><div><h2>Set up</h2><p>Add details for this photo or video.</p></div></div>
      <div class="card-body">
        <div class="form-grid">
          <div class="field"><label for="detect-intersection">Intersection</label><select class="select" id="detect-intersection"><option value="">Unassigned</option></select></div>
          <div class="field"><label for="detect-road-name">Road name</label><input class="input" id="detect-road-name" placeholder="e.g. Ring Road"></div>
          <div class="field"><label for="detect-road-type">Road type</label><select class="select" id="detect-road-type">${ROAD_TYPES.map(([v,l])=>`<option value="${v}">${l}</option>`).join("")}</select></div>
          <div class="field"><label for="speed-limit">Speed limit (km/h)</label><input class="input" id="speed-limit" type="number" value="80" min="0"></div>
          <div class="field"><label for="detect-confidence">Minimum confidence (optional)</label><input class="input" type="number" id="detect-confidence" min="0.05" max="0.95" step="0.01" placeholder="0.35"><div class="tiny mt-6 hidden" id="detect-confidence-warning" style="color:#f59e0b">High value: real vehicles may be missed. Lower it, or leave blank for the default (0.35).</div></div>
          <div class="field"><label class="check"><input type="checkbox" id="detect-save" checked> Save to traffic records</label><label class="check"><input type="checkbox" id="seatbelt"> Seat-belt check (test)</label></div>
        </div>
        <div class="mt-12"><div class="tiny muted mb-6">Counting lines and areas (optional)</div>
          <canvas id="zone-canvas" width="480" height="220" style="width:100%;height:auto;border:1px solid var(--border);border-radius:8px;background:#0b1120"></canvas>
          <div class="flex gap-6 mt-8 flex-wrap"><button class="btn btn-sm" id="load-frame">${ui.icon("eye")} Load first frame</button><button class="btn btn-sm" id="zone-add-line">${ui.icon("plus")} Add line</button><button class="btn btn-sm" id="zone-add-zone">${ui.icon("plus")} Add area</button><button class="btn btn-sm btn-ghost" id="zone-clear">${ui.icon("x")} Clear</button><button class="btn btn-sm" id="preset-save">${ui.icon("save")} Save preset</button></div>
          <div id="zone-list" class="mt-8"></div>
        </div>
        <details class="mt-12" open><summary class="small muted" style="cursor:pointer">Speed and signal settings</summary>
          <div id="calib-status" class="mt-8"></div>
          <div class="form-grid mt-8">
            <div class="field"><label for="calib-mode">Speed measurement</label><select class="select" id="calib-mode"><option value="">Off (no speed)</option><option value="two_line">Two lines + real distance (measured)</option><option value="pixel">Pixel scale (estimate)</option></select></div>
            <div class="field"><label for="calib-distance">Reference distance (m)</label><input class="input" id="calib-distance" type="number" min="0.1" step="0.1" placeholder="e.g. 10"></div>
            <div class="field"><label for="calib-scale">Pixel scale (m/px)</label><input class="input" id="calib-scale" type="number" step="0.001" min="0.0001" placeholder="e.g. 0.05"></div>
            <div class="field"><label for="lanes-map">Lanes per road</label><input class="input" id="lanes-map" placeholder='{"Road 1": 2}'></div>
            <div class="field"><label for="phase-mode">Signal timing mode</label><select class="select" id="phase-mode"><option value="one_at_a_time">One road at a time</option><option value="opposite">Opposite roads together</option></select></div>
            <div class="field span-2 tiny muted">Measured speed needs two counting lines, the real distance between them, and a tracked vehicle crossing both lines. Pixel scale only gives an estimate (camera angle can affect accuracy).</div>
          </div>
        </details>
        <div class="flex gap-8 mt-12"><button class="btn" id="back-upload">${ui.icon("arrowLeft")} Back</button><button class="btn btn-primary" id="detect-submit">${ui.icon("play")} Run detection</button></div>
        <div id="setup-result" class="mt-12"></div>
      </div></div>`;
  }

  function renderResults() {
    if (!lastResult) { s3.innerHTML = ui.empty("No result yet", "Run a detection to see the results.", "camera"); return; }
    const d = lastResult;
    // New result: clear previous challan mapping so old upload's challans never show.
    lastChallansByTrack = new Map();
    const overall = d.result_json?.overall || {};
    const zones = d.result_json?.zones_report || [];
    const plan = d.result_json?.signal_plan;
    // For videos, result_json.vehicles/tracks contain tracked vehicles. For image snapshots there are no tracks,
    // but result_json.detections contains the per-frame detections; fall back so the UI shows real counts.
    const tracked = (d.result_json?.vehicles && d.result_json.vehicles.length ? d.result_json.vehicles : null)
      || (d.result_json?.tracks && d.result_json.tracks.length ? d.result_json.tracks : null);
    const isImage = d.source_type === "image";
    const vehicles = tracked || (isImage ? (d.result_json?.detections || []).map((det, i) => ({
      track_id: det.track_id ?? (i + 1),
      class: det.label || det.class || "vehicle",
      plate: "No Plate Detected",
      plate_status: "No Plate Detected",
      speed_kmh: null,
      measurement_status: "Not measured (snapshot)",
      movement_direction: "?",
      wrong_way_status: "N/A",
      helmet_status: "N/A",
      seatbelt_status: "N/A",
      violation: false,
    })) : []);
    const calib = d.result_json?.calibration || {};
    const calibModeLabel = calib.mode === "two_line" ? "Two lines + distance" : calib.mode === "pixel" ? "Pixel scale" : calib.mode || "Off";

    // Summary for the results card (same vehicle list as the table below).
    const detTotalVehicles = vehicles.length;
    const detClassMeta = [
      ["car", "Car", "Cars"],
      ["motorcycle", "Motorcycle", "Motorcycles"],
      ["bus", "Bus", "Buses"],
      ["truck", "Truck", "Trucks"],
      ["van", "Van", "Vans"],
    ];
    const detClassCounts = new Map();
    for (const v of vehicles) {
      const k = String(v?.class || "other").trim().toLowerCase() || "other";
      detClassCounts.set(k, (detClassCounts.get(k) || 0) + 1);
    }
    const detKnown = new Set(detClassMeta.map((x) => x[0]));
    const detOtherCount = Array.from(detClassCounts.entries())
      .filter(([k]) => !detKnown.has(k))
      .reduce((sum, [, n]) => sum + n, 0);
    const detSummaryChips = [];
    if (detTotalVehicles === 0) {
      detSummaryChips.push(`<span class="det-summary-empty">No vehicles counted yet</span>`);
    } else {
      for (const [key, singular, plural] of detClassMeta) {
        const n = detClassCounts.get(key) || 0;
        if (n > 0) detSummaryChips.push(`<span class="det-summary-chip"><span class="det-summary-chip-label">${ui.esc(n === 1 ? singular : plural)}</span> <strong class="det-summary-chip-count">${ui.num(n)}</strong></span>`);
      }
      if (detOtherCount > 0) detSummaryChips.push(`<span class="det-summary-chip"><span class="det-summary-chip-label">${ui.esc(detOtherCount === 1 ? "Other" : "Other")}</span> <strong class="det-summary-chip-count">${ui.num(detOtherCount)}</strong></span>`);
    }
    const detSummaryHtml = `
          <div class="det-summary" aria-label="Vehicle count summary">
            <div class="det-summary-total">
              <span class="det-summary-total-label">Total vehicles</span>
              <strong class="det-summary-total-value">${ui.num(detTotalVehicles)}</strong>
            </div>
            <div class="det-summary-chips">${detSummaryChips.join("")}</div>
          </div>`;

    // Never show a silent zero for a video: state WHY, with raw detection/track totals.
    const zeroReasonHtml = (!isImage && detTotalVehicles === 0 && Number(overall.frames_processed || 0) > 0) ? (() => {
      const rawCount = overall.raw_detections;
      const uniqueIds = overall.unique_track_ids;
      const validTracks = overall.valid_tracks;
      const threshold = overall.confidence_threshold != null ? Number(overall.confidence_threshold) : null;
      const stats = [
        `Frames processed: ${ui.num(overall.frames_processed || 0)}`,
        rawCount != null ? `Raw detections: ${ui.num(rawCount)}` : null,
        uniqueIds != null ? `Unique track IDs: ${ui.num(uniqueIds)}` : null,
        validTracks != null ? `Tracks lasting 5+ frames: ${ui.num(validTracks)}` : null,
        threshold != null ? `Detection confidence threshold: ${ui.fixed(threshold, 2)}` : null,
      ].filter(Boolean).join(" · ");
      const reason = threshold != null && threshold > 0.7
        ? "The confidence threshold is very strict, so most real vehicles were filtered out before tracking. Lower it, or leave the field blank for the default (0.35), then run detection again."
        : "No vehicle track lasted the 5 frames needed to be counted. Try a clearer or longer clip, keep vehicles in view longer, or lower the confidence threshold and run detection again.";
      return `<div class="alert alert-warning tiny mb-12" id="zero-count-reason"><strong>0 vehicles counted — here is why.</strong><div class="mt-6">${ui.esc(stats)}</div><div class="mt-6">${ui.esc(reason)}</div></div>`;
    })() : "";

    // Speed & plates tab (same vehicle list; no new API / no invented values).
    const speedLimit = (d.result_json?.speed_limit ?? d.speed_limit_kmh ?? null);
    const speedMeasuredCount = vehicles.filter((v) => v?.speed_kmh != null).length;
    const platesReadCount = vehicles.filter((v) => ["readable", "manual"].includes(String(v?.plate_status || "").toLowerCase())).length;
    const overLimitCount = vehicles.filter((v) => v?.speed_kmh != null && speedLimit != null && Number(v.speed_kmh) > Number(speedLimit)).length;
    const verifiedCount = vehicles.filter((v) => v?.violation === true).length;
    const speedSummaryHtml = `
          <div class="det-speed-summary tiny muted">
            <strong>Vehicles:</strong> ${ui.num(detTotalVehicles)}
            <span class="det-speed-summary-sep">|</span> <strong>Speed measured:</strong> ${ui.num(speedMeasuredCount)}
            <span class="det-speed-summary-sep">|</span> <strong>Plates read:</strong> ${ui.num(platesReadCount)}
            <span class="det-speed-summary-sep">|</span> <strong>Above limit:</strong> ${ui.num(overLimitCount)}
            <span class="det-speed-summary-sep">|</span> <strong>Challan-eligible:</strong> ${ui.num(verifiedCount)}
          </div>`;
    const marginNoteHtml = (overLimitCount > verifiedCount)
      ? `<div class="alert alert-warning tiny mb-12 det-speed-note" id="speed-margin-note"><strong>${ui.num(overLimitCount - verifiedCount)} vehicle(s) above the speed limit are not challan-eligible.</strong> A challan is created only for a verified measured speed that exceeds the limit plus the configured safety margin. The per-vehicle reason is shown under Status.</div>`
      : "";
    const speedHelpHtml = (detTotalVehicles > 0 && speedMeasuredCount < detTotalVehicles)
      ? `<div class="alert alert-info tiny mb-12 det-speed-note"><strong>Speed not measured for some vehicles.</strong> To measure speed: load the first frame, draw two lines (A and B), enter the real distance between them in metres, and run detection again. Speed is shown only when a vehicle crosses the calibrated lines with enough tracking data.</div>`
      : "";
    const plateHelpHtml = (detTotalVehicles > 0 && platesReadCount === 0)
      ? `<div class="tiny muted mb-8">Plates are readable only when the vehicle is close and the plate is sharp.</div>`
      : "";
    const calibLines = (d.result_json?.calibration?.lines && Array.isArray(d.result_json.calibration.lines))
      ? d.result_json.calibration.lines.map((x) => String(x)) : [];
    const speedReasonFor = (v) => {
      if (v?.speed_kmh != null) return "";
      const ms = String(v?.measurement_status || "").trim();
      if (ms === "Unavailable" || !d.result_json?.calibration) return "Calibration missing";
      const crossed = Array.isArray(v?.crossed_lines) ? v.crossed_lines.map((x) => String(x)) : null;
      if (crossed) {
        if (crossed.length === 0) return "Did not cross either line";
        if (crossed.length === 1) return `Crossed only ${crossed[0]}`;
        return "Crossed lines but speed not measured";
      }
      // Old stored results (before crossed_lines was recorded): show honest generic reason.
      if (ms === "Not enough data") return "Did not cross required lines (run detection again for line-by-line detail)";
      return ms || "Not measured";
    };
    const notMeasured = vehicles.filter((v) => v?.speed_kmh == null);
    const noLineCount = notMeasured.filter((v) => speedReasonFor(v) === "Did not cross either line").length;
    const onlyLine1Count = notMeasured.filter((v) => speedReasonFor(v) === "Crossed only Line 1").length;
    const onlyLine2Count = notMeasured.filter((v) => speedReasonFor(v) === "Crossed only Line 2").length;
    const otherOneLineCount = notMeasured.filter((v) => {
      const r = speedReasonFor(v);
      return r.startsWith("Crossed only ") && r !== "Crossed only Line 1" && r !== "Crossed only Line 2";
    }).length;
    const calibMissingCount = notMeasured.filter((v) => speedReasonFor(v) === "Calibration missing").length;
    const otherNotMeasured = notMeasured.length - noLineCount - onlyLine1Count - onlyLine2Count - otherOneLineCount - calibMissingCount;
    const reasonSummaryParts = [];
    if (noLineCount) reasonSummaryParts.push(`${ui.num(noLineCount)} did not cross a line`);
    if (onlyLine1Count) reasonSummaryParts.push(`${ui.num(onlyLine1Count)} crossed only Line 1`);
    if (onlyLine2Count) reasonSummaryParts.push(`${ui.num(onlyLine2Count)} crossed only Line 2`);
    if (otherOneLineCount) reasonSummaryParts.push(`${ui.num(otherOneLineCount)} crossed only one other line`);
    if (calibMissingCount) reasonSummaryParts.push(`${ui.num(calibMissingCount)} calibration missing`);
    if (otherNotMeasured) reasonSummaryParts.push(`${ui.num(otherNotMeasured)} other`);
    const speedReasonSummaryHtml = (detTotalVehicles > 0)
      ? `<div class="tiny muted mb-8" id="speed-reason-summary"><strong>Speed measured:</strong> ${ui.num(speedMeasuredCount)} of ${ui.num(detTotalVehicles)} vehicles.${notMeasured.length ? ` <strong>Not measured:</strong> ${reasonSummaryParts.join(", ")}.` : ""}</div>`
      : "";

    const speedRowsHtml = vehicles.length ? vehicles.map((v) => {
      const rawPlate = String(v?.plate || "").trim();
      const plateStatus = String(v?.plate_status || "").trim();
      const plateStatusLower = plateStatus.toLowerCase();
      const plateReadable = ["readable", "low confidence", "manual"].includes(plateStatusLower) && rawPlate && !["no plate detected", "unreadable", "not detected"].includes(rawPlate.toLowerCase());
      const plateText = plateReadable ? ui.esc(rawPlate) : ui.esc(plateStatus || "Not detected");
      const speed = v?.speed_kmh != null ? Number(v.speed_kmh) : null;
      const limitNum = speedLimit != null ? Number(speedLimit) : null;
      const excess = (speed != null && limitNum != null) ? Math.max(0, speed - limitNum) : null;
      const speedStatus = String(v?.speed_violation_status || "").trim();
      const speedReason = String(v?.speed_violation_reason || "").trim();
      const notMeasuredReason = speedReasonFor(v);
      let status = notMeasuredReason || "Not measured";
      let statusBadge = `<span class="badge badge-neutral">Not measured</span>`;
      if (speed != null) {
        if (speedStatus === "Verified") {
          status = "Over limit — verified (challan eligible)";
          statusBadge = `<span class="badge badge-high">Challan eligible</span>`;
        } else if (speedStatus === "Within Safety Margin") {
          status = "Above limit — within safety margin";
          statusBadge = `<span class="badge badge-moderate">Above limit</span>`;
        } else if (limitNum != null && speed > limitNum) {
          status = "Over limit";
          statusBadge = `<span class="badge badge-high">Over limit</span>`;
        } else {
          status = "Within limit";
          statusBadge = `<span class="badge badge-low">Within limit</span>`;
        }
      }
      const showSpeedReason = speed != null && speedReason && ["Verified", "Within Safety Margin", "Unverified", "Insufficient Evidence", "Not Configured"].includes(speedStatus);
      const crop = v?.crop || v?.plate_image || v?.vehicle_image || "";
      const cropSrc = crop ? (String(crop).startsWith("http") ? String(crop) : String(crop)) : "";
      const thumb = cropSrc
        ? `<img class="det-plate-thumb" data-protected-src="${ui.attr(cropSrc)}" alt="Vehicle image" loading="lazy">`
        : `<span class="muted">—</span>`;
      const challan = (lastChallansByTrack && v?.track_id != null) ? lastChallansByTrack.get(String(v.track_id)) : null;
      const challanStatus = challan?.status ? ui.esc(challan.status) : `<span class="muted">—</span>`;
      return `<tr>
        <td>#${ui.esc(v?.track_id ?? "—")}</td>
        <td>${ui.esc(v?.class || "—")}</td>
        <td>${plateText}<div class="tiny muted">${ui.esc(plateStatus || "Not detected")}</div></td>
        <td>${thumb}</td>
        <td>${speed != null ? ui.fixed(speed, 1) + " km/h" : "Not measured"}</td>
        <td>${limitNum != null ? ui.fixed(limitNum, 0) + " km/h" : "—"}</td>
        <td>${excess != null ? ui.fixed(excess, 1) + " km/h" : "—"}</td>
        <td>${statusBadge}<div class="tiny muted">${ui.esc(status)}</div>${showSpeedReason ? `<div class="tiny muted">${ui.esc(speedReason)}</div>` : ""}</td>
        <td data-challan-track="${ui.attr(v?.track_id ?? "")}">${challanStatus}</td>
      </tr>`;
    }).join("") : `<tr><td colspan="9" class="muted">No vehicles counted yet. Run detection on a photo or video to see results.</td></tr>`;
    const speedTabHtml = `
          ${speedSummaryHtml}
          ${marginNoteHtml}
          ${speedReasonSummaryHtml}
          ${speedHelpHtml}
          ${plateHelpHtml}
          <div class="data-table-wrap"><table class="data-table"><thead><tr><th>ID</th><th>Class</th><th>Plate</th><th>Plate image</th><th>Measured speed</th><th>Speed limit</th><th>Excess speed</th><th>Status</th><th>Challan status</th></tr></thead><tbody>${speedRowsHtml}</tbody></table></div>`;
    s3.innerHTML = `
      ${zeroReasonHtml}
      <div class="grid grid-4 mb-16">
        <div class="card stat"><div class="stat-top"><div><div class="stat-label">Total vehicles</div><div class="stat-value">${ui.num(overall.total_unique ?? d.total_vehicles)}</div><div class="stat-sub">Unique vehicles</div></div><div class="stat-icon">${ui.icon("car")}</div></div></div>
        <div class="card stat"><div class="stat-top"><div><div class="stat-label">Cars / Motos</div><div class="stat-value">${ui.num(d.car_count)} / ${ui.num(d.motorcycle_count)}</div><div class="stat-sub">Uploaded media</div></div><div class="stat-icon">${ui.icon("car")}</div></div></div>
        <div class="card stat"><div class="stat-top"><div><div class="stat-label">Buses / Trucks</div><div class="stat-value">${ui.num(d.bus_count)} / ${ui.num(d.truck_count)}</div><div class="stat-sub">Uploaded media</div></div><div class="stat-icon">${ui.icon("traffic")}</div></div></div>
        <div class="card stat"><div class="stat-top"><div><div class="stat-label">Reliability</div><div class="stat-value">${ui.esc(d.reliability || "Medium")}</div><div class="stat-sub">${ui.num(d.frames_processed)} frames</div></div><div class="stat-icon">${ui.icon("activity")}</div></div></div>
      </div>
      ${zones.length ? `<div class="card mb-16"><div class="card-head"><div><h2>By road / lane</h2><p>Traffic load and green time per lane (estimates), based on counted vehicles and lane settings.</p></div></div><div class="card-body data-table-wrap"><table class="data-table"><thead><tr><th>Road</th><th>Lane / Area</th><th>Vehicles</th><th>Flow</th><th>Load</th><th>Density</th><th>Green time (estimate)</th></tr></thead><tbody>
        ${zones.map((z) => { const ph = (plan?.phases||[]).find(p=>p.road===z.name)||{}; return `<tr><td>${ui.esc(z.road||"—")}</td><td><strong>${ui.esc(z.lane||z.name)}</strong><div class="tiny muted">${ui.esc(z.name)}${z.lanes?` · ${z.lanes} lane(s)`:""}</div></td><td>${ui.num(z.vehicles_passed)}</td><td>${ui.num(z.flow_pcu_h)} PCU/h</td><td>${z.vc!=null?ui.fixed(z.vc,2):"—"}</td><td>${ui.esc(z.density || (z.vc!=null ? (z.vc<0.3?"Low":z.vc<0.6?"Medium":z.vc<0.85?"High":"Very High") : "—"))}</td><td>${ph.green?ph.green+"s":"—"}</td></tr>`; }).join("")}
      </tbody></table></div></div>` : ""}
      <div class="card mb-16"><div class="card-head"><div><h2>Speed calibration</h2><p>Measured speed requires calibration and crossings.</p></div></div><div class="card-body"><div class="kv"><span>Mode</span><strong>${ui.esc(calibModeLabel)}</strong></div><div class="kv"><span>Distance</span><strong>${d.result_json?.calibration?.distance_m ? ui.fixed(d.result_json.calibration.distance_m,2)+" m" : "—"}</strong></div><div class="kv"><span>Pixel scale</span><strong>${d.result_json?.calibration?.pixel_scale ? ui.fixed(d.result_json.calibration.pixel_scale,4)+" m/px" : "—"}</strong></div><div class="kv"><span>Speed limit</span><strong>${ui.num(d.result_json?.speed_limit ?? 0)} km/h</strong></div></div></div>
      <div class="card mb-16"><div class="card-head"><div><h2>Annotated ${d.source_type==="video"?"video":"image"}</h2><p>${ui.esc(d.original_filename||"")}</p></div><button class="btn btn-sm" data-dl="${d.id}">${ui.icon("download")} Download</button></div>
        <div class="card-body" id="media-box">${ui.loading("Loading media...")}</div></div>
      <div class="card mb-16"><div class="card-head"><div><h2>Vehicles, speed and challans</h2><p>Details for each counted vehicle.</p></div><button class="btn btn-sm" id="new-detection">${ui.icon("plus")} New detection</button></div>
        <div class="card-body">
          <div class="alert alert-warning tiny mb-12"><strong>Estimates only.</strong> Numbers and green times come from counted vehicles. Signal state, stop-line crossing, wrong-way, helmet and seat-belt checks may be uncertain.</div>
          ${detSummaryHtml}
          <div class="tabs det-tabs" id="result-tabs">
            <button class="tab det-tab active" data-rtab="vehicles">Vehicles</button>
            <button class="tab det-tab" data-rtab="speed">Speed &amp; plates</button>
            <button class="tab det-tab" data-rtab="violations">Violations</button>
          </div>
          <div id="rtab-vehicles" class="mt-12 data-table-wrap"><table class="data-table"><thead><tr><th>ID</th><th>Class</th><th>Plate</th><th>Plate read</th><th>Speed</th><th>Measurement</th><th>Direction</th><th>Wrong-way</th><th>Helmet</th><th>Seatbelt</th><th>Violation</th></tr></thead><tbody>
            ${vehicles.map((v)=>`<tr><td>#${v.track_id}</td><td>${ui.esc(v.class)}</td><td>${v.plate_status==='Readable'||v.plate_status==='Low Confidence'||v.plate_status==='manual'?ui.esc(v.plate||"—"):'<span class="muted">—</span>'}<div class="tiny muted">${ui.esc(v.plate_status||'')}</div></td><td>${v.plate_conf?ui.fixed(v.plate_conf*100,0)+'%':'—'}</td><td>${v.speed_kmh!=null?ui.fixed(v.speed_kmh,1)+" km/h":"N/A"}</td><td>${ui.esc(v.measurement_status||"Unavailable")}</td><td>${ui.esc(v.movement_direction||'Unknown')}<div class="tiny muted">Allowed: ${ui.esc(v.allowed_direction||'Not configured')}</div></td><td>${ui.esc(v.wrong_way_status||'Not Configured')}<div class="tiny muted">${ui.esc(v.wrong_way_evidence||'')}</div></td><td>${v.class==='motorcycle'?`${ui.esc(v.helmet_status||'Model Unavailable')}${v.helmet_confidence!=null?`<div class="tiny muted">${ui.fixed(v.helmet_confidence*100,0)}% conf</div>`:''}<div class="tiny muted">${ui.esc(v.helmet_rider_association||'')}</div>`:'<span class="muted">N/A</span>'}</td><td>${ui.esc(v.seatbelt_status||v.seatbelt||'Not checked')}${v.seatbelt_confidence?`<div class="tiny muted">${ui.fixed(v.seatbelt_confidence*100,0)}% conf</div>`:''}<div class="tiny muted">${ui.esc(v.seatbelt_evidence||'')}</div></td><td>${v.violation?ui.badge("high"):ui.badge("low")}</td></tr>`).join("") || `<tr><td colspan="11" class="muted">${isImage ? 'No vehicles detected in this image.' : 'No vehicle tracks.'}</td></tr>`}
          </tbody></table></div>
          <div id="rtab-speed" class="mt-12 hidden">${speedTabHtml}</div>
          <div id="rtab-violations" class="mt-12 hidden"><div id="challan-list">${ui.loading("Loading challans...")}</div></div>
        </div></div>
      <div class="card"><div class="card-head"><div><h2>Recent uploads</h2><p>Previous runs.</p></div></div><div class="card-body" id="detect-list">${ui.loading("Loading...")}</div></div>`;
    view.querySelector("#new-detection")?.addEventListener("click", () => goStep(1));
    view.querySelector("[data-dl]")?.addEventListener("click", async (e) => {
      const btn = e.currentTarget; const id = btn?.dataset?.dl; if(!id) return;
      try { await api.download(`/api/traffic/media/${id}/processed`, `detection-${id}`); }
      catch(err){ ui.toast(err.message || 'Download failed', 'danger'); }
    });

    // If Violations tab is already open when results arrive, reload it for this upload.
    const activeTab = view.querySelector("#result-tabs .tab.active");
    if (activeTab?.dataset.rtab === "violations") loadChallans();
    // Load protected thumbnails in Speed & plates tab (auth header, no token in URL).
    view.querySelectorAll('#rtab-speed img[data-protected-src]').forEach(async (img) => {
      const src = img.getAttribute('data-protected-src');
      if (!src) return;
      try {
        const resp = await api.request(src, { raw: true });
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        img.src = url;
        img.addEventListener('load', () => URL.revokeObjectURL(url), { once: true });
      } catch {
        const span = document.createElement('span');
        span.className = 'muted';
        span.textContent = '—';
        img.replaceWith(span);
      }
    });

    // Authenticated media load (no token in URL). Uses Blob URL and revokes on cleanup.
    (async () => {
      const box = view.querySelector("#media-box"); if(!box) return;
      let objectUrl = null;
      try {
        const resp = await api.request(`/api/traffic/media/${d.id}/processed`, { raw: true });
        const blob = await resp.blob();
        objectUrl = URL.createObjectURL(blob);
        if (d.source_type === "video") {
          box.innerHTML = `<video src="${ui.attr(objectUrl)}" controls style="width:100%;border-radius:10px;max-height:380px"></video>`;
        } else {
          box.innerHTML = `<img src="${ui.attr(objectUrl)}" style="width:100%;border-radius:10px;max-height:440px;object-fit:contain">`;
        }
        // revoke when user leaves/rerenders
        const revoke = () => { if (objectUrl) { URL.revokeObjectURL(objectUrl); objectUrl = null; } };
        view._revokeMedia = revoke;
      } catch (err) {
        box.innerHTML = ui.alertBox(err.message || "Media could not be loaded.", "danger");
      }
    })();
    view.querySelectorAll("#result-tabs .tab").forEach((t) => t.addEventListener("click", () => {
      view.querySelectorAll("#result-tabs .tab").forEach((x) => x.classList.toggle("active", x === t));
      ["vehicles", "speed", "violations"].forEach((k) => view.querySelector(`#rtab-${k}`)?.classList.toggle("hidden", k !== t.dataset.rtab));
      if (t.dataset.rtab === "violations") loadChallans();
    }));
    loadDetections();
  }

  s1.innerHTML = step1Html();
  s2.innerHTML = step2Html();

  const dz = view.querySelector("#dropzone");
  const fileInput = view.querySelector("#media-file");
  const fileMeta = view.querySelector("#file-meta");
  view.querySelector("#choose-file")?.addEventListener("click", (e) => { e.preventDefault(); fileInput?.click(); });
  fileInput?.addEventListener("change", () => {
    const f = fileInput.files?.[0];
    if (fileMeta) fileMeta.textContent = f ? `${f.name} · ${(f.size / 1024 / 1024).toFixed(2)} MB` : "";
  });
  dz?.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz?.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz?.addEventListener("drop", (e) => {
    e.preventDefault(); dz.classList.remove("dragover");
    const f = e.dataTransfer?.files?.[0];
    if (f) { const dt = new DataTransfer(); dt.items.add(f); fileInput.files = dt.files; fileInput.dispatchEvent(new Event("change")); }
  });

  view.querySelector("#to-setup")?.addEventListener("click", () => { if (!view.querySelector("#media-file")?.files?.[0]) { ui.toast("Choose a file first.", "warning"); return; } goStep(2); });
  view.querySelector("#back-upload")?.addEventListener("click", () => goStep(1));
  view.querySelector("#detect-form")?.addEventListener("submit", (e) => e.preventDefault());
  view.querySelector("#detect-submit")?.addEventListener("click", submitDetection);
  const confInput = view.querySelector("#detect-confidence");
  const confWarning = view.querySelector("#detect-confidence-warning");
  confInput?.addEventListener("input", () => {
    const v = Number(confInput.value);
    confWarning?.classList.toggle("hidden", !(String(confInput.value).trim() && v > 0.7));
  });
  view.querySelector("#load-frame")?.addEventListener("click", loadFrame);
  window.addEventListener("resize", drawZones);
  const zoneCanvas = () => view.querySelector("#zone-canvas");
  const zPos = (e) => {
    const c = zoneCanvas(); const r = c.getBoundingClientRect();
    return [(e.clientX - r.left) * (c.width / r.width), (e.clientY - r.top) * (c.height / r.height)];
  };
  const hitHandle = (z, x, y) => {
    const k = Math.max(1, (zoneCanvas()?.width||480) / 480);
    const r = 10 * k;
    for (let i=0;i<(z.points||[]).length;i++){ const p=z.points[i]; if (Math.hypot(p[0]-x,p[1]-y) <= r) return {type:'point', index:i}; }
    return null;
  };
  const pointInPoly = (pt, poly) => {
    let inside=false; for(let i=0,j=poly.length-1;i<poly.length;j=i++){ const xi=poly[i][0],yi=poly[i][1],xj=poly[j][0],yj=poly[j][1]; const inter=((yi>pt[1])!==(yj>pt[1])) && (pt[0] < (xj-xi)*(pt[1]-yi)/((yj-yi)||1e-9)+xi); if(inter) inside=!inside; } return inside;
  };
  const distToSeg = (p,a,b) => {
    const l2=(a[0]-b[0])**2+(a[1]-b[1])**2; if(l2===0) return Math.hypot(p[0]-a[0],p[1]-a[1]);
    let t=((p[0]-a[0])*(b[0]-a[0])+(p[1]-a[1])*(b[1]-a[1]))/l2; t=Math.max(0,Math.min(1,t));
    return Math.hypot(p[0]-(a[0]+t*(b[0]-a[0])), p[1]-(a[1]+t*(b[1]-a[1])));
  };
  const hitShape = (x,y) => {
    const k = Math.max(1, (zoneCanvas()?.width||480) / 480);
    const tol = 10 * k;
    for (let i=zones.length-1;i>=0;i--){
      const z=zones[i]; const pts=z.points||[]; if(!pts.length) continue;
      const h = hitHandle(z,x,y); if(h) return {shape:z, handle:h};
      if (z.kind==='line' && pts.length>=2){ if (distToSeg([x,y], pts[0], pts[1]) <= tol) return {shape:z, handle:{type:'body'}}; }
      else if (pts.length>=3){ if (pointInPoly([x,y], pts)) return {shape:z, handle:{type:'body'}}; }
    }
    return null;
  };
  view.addEventListener("pointerdown", (e) => {
    const c = e.target && e.target.closest ? e.target.closest("#zone-canvas") : null;
    if (!c) return;
    const [x,y] = zPos(e);
    if (drawingShape) {
      drawingShape.points.push([x,y]);
      const need = drawingShape.kind === "line" ? 2 : 4;
      if (drawingShape.points.length >= need) { drawingShape.drawing=false; drawingShape=null; selectedShape = zones[zones.length-1] || null; }
      drawZones(); renderZoneList(); e.preventDefault(); return;
    }
    const hit = hitShape(x,y);
    if (hit) {
      selectedShape = hit.shape;
      drag = {shape: hit.shape, handle: hit.handle, start:[x,y], orig: hit.shape.points.map(p=>[p[0],p[1]])};
      c.setPointerCapture?.(e.pointerId);
      drawZones(); e.preventDefault(); return;
    }
    if (selectedShape) { selectedShape = null; drawZones(); }
  });
  view.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const c = zoneCanvas(); if(!c) return;
    const [x,y] = zPos(e);
    const dx = x - drag.start[0], dy = y - drag.start[1];
    if (drag.handle.type === 'point') {
      drag.shape.points[drag.handle.index] = [drag.orig[drag.handle.index][0] + dx, drag.orig[drag.handle.index][1] + dy];
    } else {
      drag.shape.points = drag.orig.map(p=>[p[0]+dx, p[1]+dy]);
    }
    drawZones();
  });
  view.addEventListener("pointerup", (e) => {
    if (!drag) return;
    drag = null; renderZoneList(); drawZones();
  });
  function updateCalibStatus() {
    const el = view.querySelector("#calib-status"); if (!el) return;
    const mode = view.querySelector("#calib-mode")?.value || "";
    const dist = Number(view.querySelector("#calib-distance")?.value);
    const scale = Number(view.querySelector("#calib-scale")?.value);
    const lineCount = zones.filter(z => z.kind === "line").length;
    if (!mode) {
      el.innerHTML = ui.alertBox("Speed measurement is off. Detection will still run, but speed will show N/A.", "warning");
      return;
    }
    if (mode === "two_line") {
      const ok = dist > 0 && lineCount >= 2;
      const msg = ok
        ? `Calibration ready (measured): two lines + ${dist} m. A tracked vehicle must cross both lines.`
        : `Calibration incomplete for measured speed: add at least 2 counting lines and enter a real distance (> 0 m). Current lines: ${lineCount}, distance: ${dist > 0 ? dist + " m" : "missing"}.`;
      el.innerHTML = ui.alertBox(msg, ok ? "success" : "warning");
      return;
    }
    if (mode === "pixel") {
      const ok = scale > 0;
      el.innerHTML = ui.alertBox(ok
        ? `Pixel scale set (${scale} m/px). The result will be marked as an estimate (camera angle can affect accuracy).`
        : "Pixel scale calibration is missing/invalid. Enter a value greater than 0 (m/px), or switch speed measurement off.", ok ? "info" : "warning");
      return;
    }
  }
  ["calib-mode","calib-distance","calib-scale"].forEach(id => {
    view.querySelector("#"+id)?.addEventListener("input", updateCalibStatus);
    view.querySelector("#"+id)?.addEventListener("change", updateCalibStatus);
  });

  view.querySelector("#zone-add-line")?.addEventListener("click", () => addZone("line"));
  view.querySelector("#zone-add-zone")?.addEventListener("click", () => addZone("zone"));
  view.querySelector("#zone-clear")?.addEventListener("click", () => { zones = []; drawingShape=null; selectedShape=null; drawZones(); renderZoneList(); updateCalibStatus(); });
  view.querySelector("#preset-save")?.addEventListener("click", savePreset);
  view.querySelector("#refresh-detection")?.addEventListener("click", () => Promise.all([loadStatus(), loadIntersections(), loadDetections()]));
  updateCalibStatus();

  async function loadStatus() {
    const t = view.querySelector("#model-status");
    try {
      const s = await api.get("/api/traffic/model-status");
      t.innerHTML = `<div class="grid grid-3"><div class="card stat ${s.ready?"green":"red"}"><div class="stat-top"><div><div class="stat-label">Model</div><div class="stat-value">${s.ready?"Ready":"Unavailable"}</div><div class="stat-sub">${ui.esc(s.model_name)}</div></div><div class="stat-icon">${ui.icon(s.ready?"check":"alert")}</div></div></div>
        <div class="card stat"><div class="stat-top"><div><div class="stat-label">Vehicle types</div><div class="stat-value">${ui.num((s.classes||[]).length)}</div><div class="stat-sub">${ui.esc((s.classes||[]).join(" · "))}</div></div><div class="stat-icon">${ui.icon("car")}</div></div></div>
        <div class="card stat"><div class="stat-top"><div><div class="stat-label">Tracking</div><div class="stat-value">One count</div><div class="stat-sub">Each vehicle counted once</div></div><div class="stat-icon">${ui.icon("cpu")}</div></div></div></div>`;
    } catch (e) { t.innerHTML = ui.alertBox(e.message, "danger"); }
  }

  async function loadIntersections() {
    try {
      intersections = await api.get("/api/traffic/intersections");
      const sel = view.querySelector("#detect-intersection");
      if (sel) sel.innerHTML = `<option value="">Unassigned</option>` + intersections.map((i) => `<option value="${i.id}">${ui.esc(i.name)}</option>`).join("");
    } catch { /* non-fatal */ }
  }

  async function loadFrame() {
    const file = view.querySelector("#media-file")?.files?.[0];
    if (!file) { ui.toast("Choose a photo or video first.", "warning"); return; }
    const data = new FormData(); data.append("file", file);
    try {
      const out = await api.upload("/api/traffic/prepass", data);
      firstFrame = out.first_frame;
      const c = view.querySelector("#zone-canvas");
      const img = new Image();
      img.onload = () => { c.width = img.naturalWidth; c.height = img.naturalHeight; frameImg = img; drawZones(); };
      img.src = firstFrame;
      ui.toast("First frame loaded.", "success");
    } catch (e) { ui.toast("Could not read the first frame of this file", "danger"); }
  }

  let currentShape = null; // kept for compat
  let drawingShape = null;
  let selectedShape = null;
  let drag = null;
  function addZone(kind) {
    if (zones.length >= 6) { ui.toast("You can add up to 6 lines or areas.", "warning"); return; }
    const label = (typeof prompt === "function") ? prompt(`Name this ${kind === "line" ? "counting line" : "area"}:`, kind === "line" ? `Line ${zones.length+1}` : `Area ${zones.length+1}`) : `Area ${zones.length+1}`;
    const c = view.querySelector("#zone-canvas");
    const w = c ? c.width : 480; const h = c ? c.height : 220;
    const def = kind === "line" ? [[w*0.1, h*0.5], [w*0.9, h*0.5]] : [[w*0.1,h*0.15],[w*0.9,h*0.15],[w*0.9,h*0.85],[w*0.1,h*0.85]];
    const road = view.querySelector("#detect-road-name")?.value?.trim() || `Road ${zones.length+1}`;
    const z = { name: label || (kind === "line" ? `Line ${zones.length+1}` : `Area ${zones.length+1}`), kind, road, lane: `Lane ${zones.length+1}`, lanes: 1, allowed_direction: '', points: def, drawing: false };
    zones.push(z);
    selectedShape = z;
    drawingShape = null;
    currentShape = null;
    drawZones(); renderZoneList(); updateCalibStatus();
  }
  function renderZoneList() {
    const el = view.querySelector("#zone-list"); if (!el) return;
    el.innerHTML = zones.length ? zones.map((z,i)=>`<div class="card mb-8" style="padding:8px"><div class="flex between gap-8"><div><strong>${ui.esc(z.name)}</strong> <span class="tiny muted">(${z.kind === "line" ? "line" : "area"})</span></div><button class="btn btn-xs btn-ghost" data-zd="${i}">${ui.icon("trash")}</button></div>
      <div class="form-grid mt-8">
        <div class="field"><label class="tiny">Road</label><input class="input" data-zf="road" data-zi="${i}" value="${ui.attr(z.road||"")}" placeholder="Road 1"></div>
        <div class="field"><label class="tiny">Lane</label><input class="input" data-zf="lane" data-zi="${i}" value="${ui.attr(z.lane||"")}" placeholder="Lane 1"></div>
        <div class="field"><label class="tiny">Lanes</label><input class="input" data-zf="lanes" data-zi="${i}" type="number" min="1" step="1" value="${ui.attr(z.lanes||1)}"></div>
        ${z.kind==='zone'?`<div class="field"><label class="tiny">Allowed direction</label><select class="select" data-zf="allowed_direction" data-zi="${i}"><option value="">Not configured</option>${["North","South","East","West"].map(d=>`<option value="${d}" ${z.allowed_direction===d?'selected':''}>${d}</option>`).join("")}</select></div>`:''}
      </div></div>`).join("") : `<div class="tiny muted">No lines or areas yet.</div>`;
    el.querySelectorAll("[data-zd]").forEach((b)=>b.addEventListener("click",()=>{ const idx=Number(b.dataset.zd); if(zones[idx]===selectedShape) selectedShape=null; if(zones[idx]===drawingShape) drawingShape=null; zones.splice(idx,1); drawZones(); renderZoneList(); updateCalibStatus(); }));
    el.querySelectorAll("[data-zf]").forEach((inp)=>{ const ev = inp.tagName==='SELECT'?'change':'input'; inp.addEventListener(ev,()=>{ const z=zones[Number(inp.dataset.zi)]; if(!z) return; const f=inp.dataset.zf; if(f==='lanes'){ const n=Math.max(1, parseInt(inp.value||'1',10)||1); z.lanes=n; inp.value=String(n); } else { z[f]=inp.value; } drawZones(); }); });
  }
  let frameImg = null;
  function drawZones() {
    const c = view.querySelector("#zone-canvas"); if (!c) return;
    const g = c.getContext("2d");
    const k = Math.max(1, c.width / 480);
    g.clearRect(0, 0, c.width, c.height);
    g.fillStyle = "#0b1120"; g.fillRect(0, 0, c.width, c.height);
    if (frameImg && frameImg.complete && frameImg.naturalWidth) g.drawImage(frameImg, 0, 0, c.width, c.height);
    const colours = ["#ef4444", "#22c55e", "#3b82f6", "#f59e0b", "#a855f7", "#06b6d4", "#ec4899", "#84cc16"];
    const shapes = zones.slice();
    if (drawingShape && !shapes.includes(drawingShape)) shapes.push(drawingShape);

    shapes.forEach((z, i) => {
      const pts = z.points || [];
      if (!pts.length) return;
      const col = colours[i % colours.length];
      const isSelected = (z === selectedShape);
      const isDrawing = (z === drawingShape);
      g.lineJoin = "round"; g.lineCap = "round";
      g.beginPath();
      pts.forEach((p, pi) => { if (pi === 0) g.moveTo(p[0], p[1]); else g.lineTo(p[0], p[1]); });
      if (z.kind === "zone" && !isDrawing && pts.length >= 3) { g.closePath(); g.fillStyle = col + "55"; g.fill(); }
      g.strokeStyle = "rgba(0,0,0,0.85)"; g.lineWidth = (isSelected ? 7 : 6) * k; g.stroke();
      g.strokeStyle = col; g.lineWidth = (isSelected ? 4 : 3) * k; g.stroke();
      pts.forEach((p) => {
        const r = (isSelected ? 7 : 5) * k;
        g.beginPath(); g.arc(p[0], p[1], r, 0, Math.PI * 2);
        g.fillStyle = col; g.fill(); g.lineWidth = 2 * k; g.strokeStyle = "#fff"; g.stroke();
      });
      if (isSelected && z.kind === "zone" && pts.length >= 3) {
        const bcx = pts.reduce((a, p) => a + p[0], 0) / pts.length;
        const bcy = pts.reduce((a, p) => a + p[1], 0) / pts.length;
        g.beginPath(); g.arc(bcx, bcy, 6*k, 0, Math.PI*2); g.fillStyle="#fff"; g.fill(); g.strokeStyle=col; g.lineWidth=2*k; g.stroke();
      }
      const cx = pts.reduce((a, p) => a + p[0], 0) / pts.length;
      const cy = pts.reduce((a, p) => a + p[1], 0) / pts.length;
      g.font = `bold ${14 * k}px sans-serif`; g.textAlign = "center"; g.textBaseline = "middle";
      g.lineWidth = 4 * k; g.strokeStyle = "#000"; g.strokeText(z.name || "", cx, cy);
      g.fillStyle = "#fff"; g.fillText(z.name || "", cx, cy);
    });
  }
  async function savePreset() {
    try {
      const cm = view.querySelector("#calib-mode").value;
      const calibration = cm ? (cm === "two_line" ? {mode:"two_line", distance_m:Number(view.querySelector("#calib-distance").value)||0, lines:zones.filter(z=>z.kind==="line").map(z=>z.name)} : {mode:"pixel", pixel_scale:Number(view.querySelector("#calib-scale").value)||0}) : null;
      await api.post("/api/traffic/presets", { name: "Preset "+new Date().toLocaleTimeString(), scene_type: view.querySelector("#scene-type").value, video_source: view.querySelector("#video-source").value, road_name: view.querySelector("#detect-road-name").value, road_type: view.querySelector("#detect-road-type").value, zones, calibration, speed_limit_kmh: Number(view.querySelector("#speed-limit").value)||80 });
      ui.toast("Preset saved.", "success");
    } catch (e) { ui.notifyError(e); }
  }

  function renderProgress(pct, message) {
    const safePct = Math.max(0, Math.min(100, Number(pct) || 0));
    const msg = message || "Running detection...";
    return `<div class="loading-panel" id="detect-progress-panel">
      <span class="spinner dark"></span>
      <div>
        <div>${ui.esc(msg)}</div>
        <div class="tiny muted mt-6" id="detect-progress-pct">Processing: ${safePct}%</div>
      </div>
    </div>`;
  }

  async function submitDetection() {
    const file = view.querySelector("#media-file")?.files?.[0];
    if (!file) { ui.toast("Choose a file first.", "warning"); return; }
    const button = view.querySelector("#detect-submit");
    const box = view.querySelector("#setup-result");
    // Clear previous result/challans immediately so a failed or slow upload never shows old challans.
    challanLoadToken += 1;
    lastResult = null;
    lastChallansByTrack = new Map();
    const challanList = view.querySelector("#challan-list");
    if (challanList) challanList.innerHTML = ui.loading("Loading...");
    const data = new FormData();
    data.append("file", file);
    data.append("scene_type", view.querySelector("#scene-type").value);
    data.append("video_source", view.querySelector("#video-source").value);
    const inter = view.querySelector("#detect-intersection").value; if (inter) data.append("intersection_id", inter);
    const road = view.querySelector("#detect-road-name").value.trim(); if (road) data.append("road_name", road);
    data.append("road_type", view.querySelector("#detect-road-type").value);
    data.append("save_traffic_record", view.querySelector("#detect-save").checked ? "true":"false");
    data.append("seatbelt", view.querySelector("#seatbelt").checked ? "true":"false");
    const conf = view.querySelector("#detect-confidence").value; if (conf) data.append("confidence", conf);
    data.append("speed_limit", view.querySelector("#speed-limit").value || "80");
    if (zones.length) data.append("zones", JSON.stringify(zones));
    const cm = view.querySelector("#calib-mode").value;
    if (cm) {
      const calib={mode:cm};
      if(cm==="two_line"){
        const dist = Number(view.querySelector("#calib-distance").value);
        const lineNames = zones.filter(z=>z.kind==="line").map(z=>z.name);
        if (!(dist > 0)) { ui.toast("Enter the real distance between the two lines (above 0 m).", "warning"); ui.setBusy(button,false); box.innerHTML=""; return; }
        if (lineNames.length < 2) { ui.toast("Add at least 2 counting lines for measured speed.", "warning"); ui.setBusy(button,false); box.innerHTML=""; return; }
        calib.distance_m = dist; calib.lines = lineNames;
      } else {
        const scale = Number(view.querySelector("#calib-scale").value);
        if (!(scale > 0)) { ui.toast("Enter a pixel scale greater than 0 (m/px), or turn speed measurement off.", "warning"); ui.setBusy(button,false); box.innerHTML=""; return; }
        calib.pixel_scale = scale;
      }
      data.append("calibration", JSON.stringify(calib));
    }
    const lanes = view.querySelector("#lanes-map").value.trim(); if (lanes) data.append("lanes", lanes);
    data.append("phase_mode", view.querySelector("#phase-mode").value);
    ui.setBusy(button, true, "Detecting...");
    box.innerHTML = renderProgress(0, "Running detection (this may take a minute)...");
    let stopped = false;
    let pollTimer = null;
    const stopPolling = () => { stopped = true; if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; } };
    try {
      let started = null;
      try {
        started = await api.upload("/api/traffic/upload/start", data);
      } catch (startErr) {
        // Fallback for older running backend that does not have async progress endpoints.
        const detection = await api.upload("/api/traffic/upload", data);
        lastResult = detection;
        box.innerHTML = renderProgress(100, "Detection complete.");
        goStep(3);
        ui.toast("Detection complete.", "success");
        return;
      }
      const progressKey = started?.progress_key;
      const metaKey = started?.meta_key;
      if (!progressKey || !metaKey) throw new Error("Detection job could not be started.");

      while (!stopped) {
        let prog;
        try {
          prog = await api.get("/api/traffic/detection-progress", { key: progressKey });
        } catch (pollErr) {
          // Do not fail the job on transient poll error; keep last shown progress.
          await new Promise((resolve) => { pollTimer = setTimeout(resolve, 1000); });
          continue;
        }
        const status = String(prog?.status || "");
        const pct = Number(prog?.percent);
        const msg = prog?.message || "Running detection...";
        if (status === "failed") {
          const err = prog?.error || prog?.message || "Detection failed.";
          throw new Error(String(err));
        }
        if (status === "completed") {
          box.innerHTML = renderProgress(99, "Processing complete. Saving results...");
          break;
        }
        if (Number.isFinite(pct) && pct >= 0) {
          box.innerHTML = renderProgress(Math.min(99, Math.max(0, Math.floor(pct))), msg);
        } else {
          const pctEl = view.querySelector("#detect-progress-pct");
          if (!pctEl) box.innerHTML = renderProgress(0, msg);
        }
        await new Promise((resolve) => { pollTimer = setTimeout(resolve, 1000); });
      }
      stopPolling();

      const detection = await api.post("/api/traffic/upload/finalize", { meta_key: metaKey });
      lastResult = detection;
      box.innerHTML = renderProgress(100, "Detection complete.");
      goStep(3);
      ui.toast("Detection complete.", "success");
    } catch (e) {
      stopPolling();
      box.innerHTML = ui.alertBox(e.message || "Detection failed.", "danger");
      ui.notifyError(e);
    } finally {
      stopPolling();
      ui.setBusy(button, false);
    }
  }

  async function loadDetections() {
    const el = view.querySelector("#detect-list"); if (!el) return;
    el.innerHTML = ui.loading("Loading...");
    try {
      const data = await api.get("/api/traffic/detections", { limit: 20, offset });
      const rows = data.items || [];
      el.innerHTML = rows.length ? rows.map((r)=>`<div class="flex between" style="padding:8px 0;border-bottom:1px solid var(--border)"><div><strong>${ui.esc(r.original_filename||"Media")}</strong><div class="tiny muted">${ui.num(r.total_vehicles)} vehicles · ${ui.timeAgo(r.created_at)}</div></div>${ui.badge(r.reliability||"Medium")}</div>`).join("") : ui.empty("No uploads yet", "Run a detection to see it here.", "camera");
    } catch (e) { el.innerHTML = ui.alertBox(e.message, "danger"); }
  }

  function challanEmptyHtml() {
    const d = lastResult;
    const vehicles = d?.result_json?.vehicles || [];
    const hasMeasuredSpeed = vehicles.some((v) => v?.speed_kmh != null);
    if (!d) {
      return ui.empty("No upload selected", "Run a detection to see violations for that upload.", "incident");
    }
    if (!hasMeasuredSpeed) {
      const calib = d?.result_json?.calibration;
      const reason = !calib
        ? "Speed measurement was not set up for this upload (no calibration lines/distance)."
        : "Speed could not be measured for vehicles in this upload (vehicles did not cross the calibrated lines with enough tracking data).";
      return `<div class="empty"><div class="empty-icon">${ui.icon("incident")}</div><div class="empty-title">No speed violations for this upload</div><div class="empty-copy">Speed was not measured for this upload, so no speed challans were created. ${ui.esc(reason)} To measure speed: draw two counting lines (A and B), enter the real distance between them in metres, then run detection again.</div></div>`;
    }
    const limit = d?.result_json?.speed_limit;
    const overCount = limit != null
      ? vehicles.filter((v) => v?.speed_kmh != null && Number(v.speed_kmh) > Number(limit)).length
      : 0;
    const verifiedCount = vehicles.filter((v) => v?.violation === true).length;
    if (overCount > 0 && verifiedCount === 0) {
      return `<div class="empty"><div class="empty-icon">${ui.icon("incident")}</div><div class="empty-title">No challan-eligible speed violations</div><div class="empty-copy">${ui.num(overCount)} vehicle(s) were measured above the speed limit, but none exceeded the limit plus the configured safety margin, so no automatic challan was created. The measured speeds and per-vehicle reasons are listed in the Speed &amp; plates tab.</div></div>`;
    }
    return ui.empty("No speed violations for this upload", "No verified speed violations were found for this upload.", "incident");
  }

  async function loadChallans() {
    const el = view.querySelector("#challan-list"); if (!el) return;
    const token = ++challanLoadToken;
    const detectionId = lastResult?.id;
    if (!detectionId) {
      lastChallansByTrack = new Map();
      el.innerHTML = challanEmptyHtml();
      return;
    }
    el.innerHTML = ui.loading("Loading...");
    try {
      const data = await api.get("/api/challans", { detection_id: detectionId, limit: 200 });
      // Ignore late responses from a previous upload/tab state.
      if (token !== challanLoadToken || lastResult?.id !== detectionId) return;
      const rows = data.items || [];
      lastChallansByTrack = new Map();
      rows.forEach((c) => { if (c && c.track_id != null) lastChallansByTrack.set(String(c.track_id), c); });
      // Refresh Speed & plates challan-status cells when challans load.
      view.querySelectorAll('[data-challan-track]').forEach((cell) => {
        const c = lastChallansByTrack.get(String(cell.dataset.challanTrack || ''));
        cell.innerHTML = c?.status ? ui.esc(c.status) : '<span class="muted">?</span>';
      });
      const challanName = (c) => {
        const rawPlate = String(c.plate || "").trim();
        const plate = rawPlate && !["unreadable", "no plate detected"].includes(rawPlate.toLowerCase()) ? rawPlate : "NoPlate";
        const safe = (v, fallback) => (String(v || fallback).replace(/[^a-z0-9]+/gi, "_").replace(/^_+|_+$/g, "").slice(0, 40) || fallback);
        return `Challan_${safe(c.challan_no, "Unknown")}_${safe(plate, "NoPlate")}.pdf`;
      };
      el.innerHTML = rows.length ? `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>No</th><th>Plate</th><th>Speed</th><th>Fine</th><th>Status</th><th>Challan</th></tr></thead><tbody>${rows.map((c)=>`<tr><td>${ui.esc(c.challan_no)}</td><td>${ui.esc(c.plate||"?")}</td><td>${ui.fixed(c.detected_speed,0)} km/h</td><td>Rs. ${ui.num(c.fine_amount)}</td><td>${ui.badge(c.status)}</td><td><button class="btn btn-sm challan-dl-btn" type="button" data-challan-id="${ui.attr(c.id)}" data-challan-name="${ui.attr(challanName(c))}" title="Download challan PDF" aria-label="Download challan PDF">${ui.icon("download")} Download</button></td></tr>`).join("")}</tbody></table></div>` : challanEmptyHtml();
      el.querySelectorAll("[data-challan-id]").forEach((btn) => btn.addEventListener("click", async () => {
        const id = btn.dataset.challanId;
        const name = btn.dataset.challanName || `Challan_${id}.pdf`;
        ui.setBusy(btn, true, "Downloading...");
        try {
          await api.download(`/api/challans/${id}/pdf`, name);
        } catch (err) {
          ui.toast("Could not create the challan PDF", "danger");
        } finally {
          ui.setBusy(btn, false);
        }
      }));
    } catch (e) {
      if (token !== challanLoadToken || lastResult?.id !== detectionId) return;
      el.innerHTML = ui.alertBox(e.message, "danger");
    }
  }

  await Promise.all([loadStatus(), loadIntersections()]);
  return cleanup;
}
