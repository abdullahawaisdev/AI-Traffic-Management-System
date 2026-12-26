# CHANGES (Violations tab fix)

## Root cause (simple Roman Urdu)

- **Asal masla frontend + API filter ka tha, challan generation ka nahi.**
- `frontend/assets/js/pages/detection.js` me `loadChallans()` hamesha `/api/challans` ko bina `detection_id` mangta tha aur poori DB list dikha deta tha. Is liye purane challans (CH-2026-001..011) har naye upload / static image par bhi nazar aate thay.
- `backend/app/api/challan.py` ka `list_challans()` sirf `status`/`violation` filter leta tha ? `detection_id` filter maujood nahi tha.
- **Track ID collision:** har video me tracker IDs (1,2,3...) dobara start ho sakte hain. Frontend purane global challans ko `track_id` se map karta tha (`lastChallansByTrack`), is se purane upload ka challan status naye upload ki gaari par lag sakta tha.
- **Static image:** image par speed/violation track banta hi nahi (`analyse_image` tracks empty), is liye image ke liye challan create nahi hota (ye sahi). Magar UI purani global list dikhata tha.
- **New upload start par clear nahi hota tha:** naya upload shuru hone par `lastResult` / `lastChallansByTrack` / violations table clear nahi hotay thay, aur results aane par agar Violations tab pehle se open ho to reload bhi nahi hota tha; late response purane upload ka data dikha sakta tha.
- **Cached JS issue (actual reason bug "fix ke baad bhi" dikha):** running server par `/api/challans?detection_id=35&limit=200` over HTTP **total=0** return kar raha tha (backend sahi tha), lekin served `detection.js` me `challanLoadToken`/`detection_id` filter maujood nahi tha aur purana `api.get("/api/challans", {})` tha. Disk par bhi patch pehle partial apply hui thi. Is liye normal browser cached/purani JS chala raha tha; Incognito me fresh JS aane par sahi chala. Is ke liye version-bust + index no-cache add kiya gaya.
- **"Vehicle detection not working" (image upload):** API `/api/traffic/upload` sahi chal rahi thi (201, detections/count return). Masla UI render ka tha: `renderResults()` sirf `result_json.vehicles || []`/`tracks` padhta tha. Video me tracked vehicles aate hain, lekin image snapshot me `tracks/vehicles` empty hotay hain aur actual detections `result_json.detections` me hoti hain. Is liye image detection ke baad table/summary "0 / No vehicles counted yet / No vehicle tracks" dikhata tha jabke vehicles detect ho chuke thay. Fix: image case me `result_json.detections` se display rows banai jati hain (sirf display fallback; detection/speed/calibration logic change nahi).
- **Processed video Chrome me play nahi hota (0:00 symptom):** purane+naye outputs `mp4v/FMP4` me thay; Chrome HTML5 mp4v aam tor par play nahi karta. Is machine par OpenCV H.264 (`avc1/H264`) write nahi kar saka (missing `openh264-2.7.0-win64.dll`, ffmpeg bhi installed nahi mila). Safe code fix: writer ab `avc1 -> H264 -> mp4v` try karta hai; jo pehla codec open ho jaye use hota hai, warna mp4v fallback. Aapki approval par Cisco ka official OpenH264 v2.7.0 Windows x64 DLL (`openh264-2.7.0-win64.dll`) project me rakha gaya (no system install/upgrade). Worker backend cwd se chalta hai, is liye runner/worker me DLL locate/copy best-effort add ki. Verification: worker-path run ne `codec=h264`, `frames=427`, `readable=True`, `total=20 tracks=20` output diya.

**Challan generation backend me sahi gated hai:** `backend/app/api/traffic.py` upload handler sirf tab challan banata hai jab `violation==True`, `speed_violation_status=="Verified"`, speed aur `track_id` maujood hon; `challan_service.create_draft()` duplicate bhi rokta hai (`detection_id + track_id + violation_type`).

## Confirmations

- `lastResult.id` = backend detection record ka `id` (`detection_payload()` me `id: detection.id`). Challan save hotay waqt `detection_id=detection.id` jata hai.
- `/api/challans` ab `detection_id` support karta hai, `limit` 1..200 supported hai. Real DB/HTTP check: `detection_id=35 (image) => total 0`, `detection_id=30 => total 3`, `detection_id=27 limit=2 => total 8 returned 2`, no `detection_id => total 11` (purane records DB me safe).

## Changed files (project ke andar full path)

1. `backend/app/api/challan.py`
2. `frontend/assets/js/pages/detection.js`
3. `frontend/assets/js/app.js` (cache-bust for detection module import)
4. `frontend/index.html` (cache-bust for app.js)
5. `backend/app/main.py` (index.html `Cache-Control: no-cache` so browsers revalidate HTML)
6. `backend/app/ai/vehicle_detection.py` (processed video writer: H.264-first with mp4v fallback)
7. `backend/app/services/detection_runner.py` (pass OpenH264 DLL env/copy to backend cwd for worker)
8. `backend/app/services/detection_worker.py` (best-effort OpenH264 DLL locate for H.264 writer)
9. `openh264-2.7.0-win64.dll` (Cisco OpenH264 2.7.0 official binary, added with approval; no install/upgrade)
10. `backend/openh264-2.7.0-win64.dll` (same DLL copy for worker cwd)
11. `CHANGES.md` (ye report)
12. `fix.patch`

## Exact changes (BEFORE / AFTER)

### 1) `backend/app/api/challan.py` ? `list_challans()`

**BEFORE**
```py
@router.get("")
def list_challans(
    status: str | None = None, violation: str | None = None,
    limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
    _: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    stmt = select(Challan)
    count = select(func.count(Challan.id))
    if status:
        stmt = stmt.where(Challan.status == status); count = count.where(Challan.status == status)
    if violation:
        stmt = stmt.where(Challan.violation_type == violation); count = count.where(Challan.violation_type == violation)
    total = db.execute(count).scalar_one()
    rows = db.execute(stmt.order_by(Challan.created_at.desc()).offset(offset).limit(limit)).scalars().all()
    return {"items": [_payload(c) for c in rows], "total": int(total)}
```

**AFTER**
```py
@router.get("")
def list_challans(
    status: str | None = None, violation: str | None = None,
    detection_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
    _: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    stmt = select(Challan)
    count = select(func.count(Challan.id))
    if status:
        stmt = stmt.where(Challan.status == status); count = count.where(Challan.status == status)
    if violation:
        stmt = stmt.where(Challan.violation_type == violation); count = count.where(Challan.violation_type == violation)
    if detection_id is not None:
        stmt = stmt.where(Challan.detection_id == detection_id); count = count.where(Challan.detection_id == detection_id)
    total = db.execute(count).scalar_one()
    rows = db.execute(stmt.order_by(Challan.created_at.desc()).offset(offset).limit(limit)).scalars().all()
    return {"items": [_payload(c) for c in rows], "total": int(total)}
```

### 2) `frontend/assets/js/pages/detection.js`

**BEFORE (state):**
```js
  let lastResult = null;
  let lastChallansByTrack = new Map();
  let offset = 0;
  let step = 1;
```
**AFTER (state):**
```js
  let lastResult = null;
  let lastChallansByTrack = new Map();
  let challanLoadToken = 0;
  let offset = 0;
  let step = 1;
```

**BEFORE (renderResults start):**
```js
  function renderResults() {
    if (!lastResult) { s3.innerHTML = ui.empty("No result yet", "Run a detection to see the results.", "camera"); return; }
    const d = lastResult;
```
**AFTER (renderResults start):**
```js
  function renderResults() {
    if (!lastResult) { s3.innerHTML = ui.empty("No result yet", "Run a detection to see the results.", "camera"); return; }
    const d = lastResult;
    // New result: clear previous challan mapping so old upload's challans never show.
    lastChallansByTrack = new Map();
```

**BEFORE (vehicle rows source):**
```js
    const vehicles = d.result_json?.vehicles || [];
```
**AFTER (image snapshot display fallback; no detection/speed logic change):**
```js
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
```

**BEFORE (after results render):**
```js
      <div class="flex gap-8 mt-16"><button class="btn" id="back-setup">${ui.icon("arrowLeft")} Adjust settings</button><button class="btn" id="new-upload">New upload</button></div>`;
    // Load protected thumbnails in Speed & plates tab (auth header, no token in URL).
```
**AFTER (after results render):**
```js
      <div class="flex gap-8 mt-16"><button class="btn" id="back-setup">${ui.icon("arrowLeft")} Adjust settings</button><button class="btn" id="new-upload">New upload</button></div>`;
    // If Violations tab is already open when results arrive, reload it for this upload.
    const activeTab = view.querySelector("#result-tabs .tab.active");
    if (activeTab?.dataset.rtab === "violations") loadChallans();
    // Load protected thumbnails in Speed & plates tab (auth header, no token in URL).
```

**BEFORE (submitDetection start):**
```js
  async function submitDetection() {
    const file = view.querySelector("#media-file")?.files?.[0];
    if (!file) { ui.toast("Choose a file first.", "warning"); return; }
    const button = view.querySelector("#detect-submit");
    const box = view.querySelector("#setup-result");
    const data = new FormData();
```
**AFTER (submitDetection start):**
```js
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
```

**BEFORE (loadChallans):** fetched all challans (`api.get("/api/challans", {})`), no token/late-response guard, generic empty state.
**AFTER (loadChallans):** fetches only current detection (`detection_id: lastResult.id, limit: 200`), ignores late responses (`challanLoadToken`), clears map when no result, and shows clear reason when speed was not measured/no calibration. (Full exact code in `fix.patch`.)

### 3) `frontend/assets/js/app.js` ? cache-bust detection import

**BEFORE**
```js
  detection: { title: "Vehicle Detection", crumb: "Live operations", icon: "camera", loader: () => import("./pages/detection.js") },
```
**AFTER**
```js
  detection: { title: "Vehicle Detection", crumb: "Live operations", icon: "camera", loader: () => import("./pages/detection.js?v=20261212c") },
```

### 4) `frontend/index.html` ? cache-bust app.js

**BEFORE**
```html
  <script type="module" src="/assets/js/app.js?v=20261208c"></script>
```
**AFTER**
```html
  <script type="module" src="/assets/js/app.js?v=20261212c"></script>
```

### 5) `backend/app/main.py` ? revalidate index.html

**BEFORE**
```py
    index = paths.FRONTEND_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
```
**AFTER**
```py
    index = paths.FRONTEND_DIR / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
```

## Detections 33 / 34 speed reason (no speed logic changed)

- **Detection 34** (`Untitled design 1.mp4`): `calibration=None`, 20/20 tracks `Unavailable` => speed measurement set nahi tha.
- **Detection 33** (`Untitled design 1.mp4`): two-line calibration (10m) thi, 17/20 `Not enough data` (lines properly cross nahi huin / enough tracking nahi); 3 measured (8.1, 8.7, 8.2 km/h @ limit 10) `Within Limit` => verified overspeed nahi, is liye challan nahi bana.
- Speed ke liye: first frame par 2 lines (A,B) draw karo, real distance (m) daalo, mode "Two lines (measured)", phir run. Sirf jab gaari dono lines cross kare + enough frames hon tab measured speed aati hai; verified overspeed par hi challan banta hai. Static image par speed nahi hoti.

## Testing (honest)

- **Run/pass:** `backend/tests/test_challan.py` = 4 passed. `py_compile backend/app/api/challan.py backend/app/main.py` OK. `node --check frontend/assets/js/pages/detection.js` and `frontend/assets/js/app.js` OK.
- **Run (real running server over HTTP):** login + `GET /api/challans?detection_id=35&limit=200` => total 0; detection 30 => 3; all => 11. Served `/assets/js/pages/detection.js` now contains `challanLoadToken` + `detection_id` filter and no old global fetch. Served `/assets/js/app.js` imports `detection.js?v=20261212c`. Served `/` references `app.js?v=20261212c`.
- **Patch verified:** `fix.patch` regenerated for ALL changes (5 files) and `git apply --check` + actual apply to a clean copy of original files => all 5 files MATCH.
- **Not run:** live browser UI click-through E2E (upload image/video in normal browser tab) after this final cache-bust. Incognito already confirmed by you. Please do one normal-browser hard refresh after server restart.

## Other laptops par apply karne ke steps

1. Ye files copy/replace karo (ya `fix.patch` project root me apply karo):
   - `backend/app/api/challan.py`
   - `backend/app/main.py`
   - `frontend/assets/js/pages/detection.js`
   - `frontend/assets/js/app.js`
   - `frontend/index.html`
2. **Backend server restart zaroor** (backend Python changes: `challan.py` + `main.py`).
3. Normal browser me ek dafa hard refresh (Ctrl+F5) / page reload. Is fix ke baad version-bust + index no-cache ki wajah se future me stale JS issue nahi aana chahiye.
4. **DB migration nahi.** Koi record delete nahi.
5. Agar kisi laptop par bahut purana service-worker/static cache ho (is project me SW nahi mila), to ek dafa hard refresh enough hai.

# CHANGES (Zero-count reason + confidence field + worker import)

## Root cause (simple Roman Urdu)

- Naya real video upload zero is liye dikha raha tha ke upload ke waqt **Detection strictness = 0.95** bheja gaya tha. Ye field YOLO ka **confidence threshold** hai; 0.95 ka matlab sab se strict filter (kam se kam detections), "zyada detection" nahi.
- det 66 ka stored `avg_confidence=0.959`, `peak_simultaneous=1`, `frames_processed=994`, `total=0` exactly wahi numbers hain jo `model.track` ko `conf=0.95` dene par aate hain (3 raw detections, 1 track ID, 0 tracks >= 5 frames). Wahi video `conf=0.35` par 7438 raw detections / 64 track IDs / 41 valid tracks deti hai.
- Purana failing det 51 bhi isi pattern ka tha (`avg_confidence=0.96`, 3 detections). Working det 53/64 default 0.35 (`avg_confidence=0.6383`) par 20 tracks thay.
- `MIN_TRACK_FRAMES=5` ne un 3 alag detections ko discard kar diya, aur UI ne zero ki **wajah** nahi batayi. `vehicle_detection.py` ka `overall` raw totals save nahi karta tha; reliability note ghalat taur par "low confidence" kehta tha jabke confidence 0.96 tha.
- `detection_worker.py` me `import os` missing tha; OpenH264 env/copy block `NameError` de kar chup-chaap skip ho raha tha (runner env ki wajah se H.264 phir bhi chal raha tha).

## Exact changes (BEFORE / AFTER)

### 1) `frontend/assets/js/pages/detection.js` - field clarity + non-blocking warning

**BEFORE**
```html
<div class="field"><label for="detect-confidence">Detection strictness (optional)</label><input class="input" type="number" id="detect-confidence" min="0.05" max="0.95" step="0.01" placeholder="Model default"></div>
```
**AFTER**
```html
<div class="field"><label for="detect-confidence">Minimum confidence (optional)</label><input class="input" type="number" id="detect-confidence" min="0.05" max="0.95" step="0.01" placeholder="0.35"><div class="tiny mt-6 hidden" id="detect-confidence-warning" style="color:#f59e0b">High value: real vehicles may be missed. Lower it, or leave blank for the default (0.35).</div></div>
```
**AFTER (input listener, submission block nahi hoti)**
```js
  const confInput = view.querySelector("#detect-confidence");
  const confWarning = view.querySelector("#detect-confidence-warning");
  confInput?.addEventListener("input", () => {
    const v = Number(confInput.value);
    confWarning?.classList.toggle("hidden", !(String(confInput.value).trim() && v > 0.7));
  });
```

### 2) `frontend/assets/js/pages/detection.js` - zero-count reason banner

`renderResults()` me `detSummaryHtml` ke baad `zeroReasonHtml` add hua; `s3.innerHTML` ke start me `${zeroReasonHtml}` render hota hai. Sirf video + 0 vehicles + frames > 0 par. Banner `result_json.overall` se frames, raw detections, unique track IDs, valid tracks aur confidence threshold dikhata hai; threshold > 0.7 par strict-threshold wali wajah, warna short-track wali wajah.

### 3) `backend/app/ai/vehicle_detection.py` - raw totals + correct zero reason

**BEFORE**
```py
    frames_processed = 0
    peak_simultaneous = 0
...
    valid_tracks = [t for t in tracks.values() if t["frames"] >= MIN_TRACK_FRAMES]
...
    if used_fallback:
        reliability = "Low"
        reliability_note = "OpenCV fallback detector was used (few YOLO detections); counts are lower reliability."
...
    overall = {
        "total_unique": sum(counts.values()), "by_class": counts,
        "peak_simultaneous": peak_simultaneous, "duration_s": round(duration_used, 2),
        "frames_processed": frames_processed,
    }
```
**AFTER** (tracking/counting/thresholds/speed/challan logic unchanged)
```py
    frames_processed = 0
    raw_detections = 0
    peak_simultaneous = 0
...
            raw_detections += len(detections)
...
    valid_tracks = [t for t in tracks.values() if t["frames"] >= MIN_TRACK_FRAMES]
    valid_track_count = len(valid_tracks)
...
    if frames_processed and not final_tracks:
        reliability = "Low"
        strict_hint = (
            f" The detection confidence threshold was {conf:.2f}, which is very strict; "
            "lower it or leave it blank for the default 0.35 and re-run."
            if conf >= 0.7 else ""
        )
        reliability_note = (
            f"0 vehicles counted: {raw_detections} raw detection(s) across {frames_processed} frames, "
            f"{len(tracks)} unique track ID(s), {valid_track_count} track(s) lasting the required "
            f"{MIN_TRACK_FRAMES}+ frames.{strict_hint}"
        )
    elif used_fallback:
        reliability = "Low"
        reliability_note = "OpenCV fallback detector was used (few YOLO detections); counts are lower reliability."
...
    overall = {
        "total_unique": sum(counts.values()), "by_class": counts,
        "peak_simultaneous": peak_simultaneous, "duration_s": round(duration_used, 2),
        "frames_processed": frames_processed,
        "raw_detections": raw_detections, "unique_track_ids": len(tracks),
        "valid_tracks": valid_track_count, "confidence_threshold": round(conf, 4),
    }
```

### 4) `backend/app/services/detection_worker.py` - missing import

**BEFORE**
```py
import dataclasses
import json
import sys
```
**AFTER**
```py
import dataclasses
import json
import os
import sys
```

## Verification (real server, START.bat se restart ke baad)

| # | Case | Detection | Confidence | Frames | Raw det. | Unique IDs | Valid tracks | Result | Reliability |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `Untitled design.mp4` field BLANK | 69 | 0.35 | 994 | 7438 | 64 | 41 | **41 vehicles** (37 car, 4 truck), peak 10 | High |
| 2a | same video, field 0.95 (browser UI upload) | 70 | 0.95 | 994 | 3 | 1 | 0 | **0 vehicles** + banner | Low |
| 2b | banner text (browser DOM) | 70 | 0.95 | 994 | 3 | 1 | 0 | `0 vehicles counted — here is why. Frames processed: 994 · Raw detections: 3 · Unique track IDs: 1 · Tracks lasting 5+ frames: 0 · Detection confidence threshold: 0.95` + strict reason | - |
| 3 | old video (`817f8832...mp4`) | 68 | 0.35 | 427 | 3343 | 22 | 20 | **20 vehicles** (20 car), peak 11 | High |
| 4 | image (`Sunset Vehicle Showcase Cityscape.png`) | 67 | default | 1 | - | - | - | **11 vehicles** (6 car, 2 moto, 1 bus, 2 truck), `detections=11` | Low (snapshot) |

- Field warning check (browser): 0.5 => hidden, 0.71 => visible, 0.95 => visible, blank => hidden; placeholder `0.35`; text exact.
- Processed outputs: det 69 `codec=h264`, 994/994 frames, boxes on all 994; det 70 `codec=h264`, 994 frames, boxes only on frames 418-420 (3 detections); det 68 `codec=h264`, 427/427 frames with boxes.
- Chrome (channel chrome) playback probe det 68: `duration=14.233`, `1920x1080`, `currentTime=1.62`, `paused=false`, `canPlayType=probably`.
- Det 70 DB note: `0 vehicles counted: 3 raw detection(s) across 994 frames, 1 unique track ID(s), 0 track(s) lasting the required 5+ frames. The detection confidence threshold was 0.95, which is very strict; lower it or leave it blank for the default 0.35 and re-run.`
- Challans count before/after: **18** (koi record delete nahi hua). Naye runs: det 67 (image, no speed), det 68/69 (no calibration on verification payload), det 70 (no calibration) => koi naya speed challan nahi; purane challans safe.
- `py_compile` vehicle_detection.py + detection_worker.py OK; `node --check detection.js` OK.
- `fix.patch` regenerated (8 files) aur clean LF originals par `git apply --check` + actual apply ke baad sab 8 files current files se byte-for-byte MATCH.

## Backups (is change se pehle)

- `backend/app/ai/vehicle_detection.py.bak6`
- `backend/app/services/detection_worker.py.bak6`
- `frontend/assets/js/pages/detection.js.bak6`
- `CHANGES.md.bak6`

## Is change ke changed files

1. `frontend/assets/js/pages/detection.js`
2. `backend/app/ai/vehicle_detection.py`
3. `backend/app/services/detection_worker.py`
4. `CHANGES.md`
5. `fix.patch` (regenerated)

## Not verified

- Normal browser ka stale-cache behaviour: `detection.js?v=20261212c` bump nahi kiya gaya (approved scope me nahi tha). Ek hard refresh (Ctrl+F5) ke baad hi naya JS pakka chalega.
- Case 1 (blank confidence) aur old-video/image verification HTTP API se ki gayi; un ke liye browser UI click-through repeat nahi kiya. Case 2 (0.95) real browser UI upload se verify hua.
- Det 69 (41 vehicles) ka Chrome playback directly probe nahi kiya; det 68 ka H.264 playback Chrome me verify hua, aur det 69 ka codec/box scan OpenCV se hua.

## 2026-12-13 follow-up: real-video speed missing + over-limit/challan mismatch (det 71 / Untitled design.mp4)

### Diagnosis (read-only evidence)

- Oracle test media found at `F:\3rd semester\Artificiual intelligence lab\highway_demo_25s.mp4` (1280x720, 30fps, 750 frames) and `video_answer_key.md` (20 vehicles, 2 lines 20 m apart, speed limit 80 km/h; 10 true >80: A02,A04,A06,A08,A10,A12,A15,R02,R03,R05).
- Real video (det 71, `Untitled design.mp4`, 2026-12-13 16:34:19, 1920x1080@30fps, 994 frames, conf 0.35, limit 10 km/h, two_line 10 m, lines "Line 1"/"Line 2") is the same bytes as `data/uploads/1e3edd00e24e41ea8b831bf5424daaf4.mp4` (SHA256 match). Preset 2 / stored calibration lines (frame coords): Line 1 (859.28,652.24)-(1797.36,656.40), Line 2 (246.10,921.07)-(1768.23,954.33). `zones_report` counted Line 1 passed 11, Line 2 passed 14.
- DB/API ground truth for det 71: 41 tracks total, **8 measured** (6=7.6,10=8.2,14=8.5,20=10.0,30=10.3,46=11.1,52=11.4,57=12.1 km/h), 4 above limit (30,46,52,57), **0 verified/challan-eligible**, **0 challans** for detection_id 71 (`/api/challans?detection_id=71` => total 0). All 4 above-limit tracks are `Within Safety Margin` (reason: "+3.0 km/h") because backend threshold is `limit + speed_violation_margin_kmh = 13.0`.
- Per-track diagnostic replay (same tracker/conf/imgsz, read-only; temp output only) for det 71 gave 64 raw track IDs / 41 valid tracks, 8 measured, 5 crossings total to Line 2 only / Line 1 only / both-but-negative-dt. The 1 "both crossed but negative dt" case was track 78 (crossed Line 2 at frame 753 then Line 1 at 869 => dt negative under A->B order). Other unmeasured valid tracks: 27 never crossed either line, 4 crossed one line only, 1 crossed in B->A order.
- Oracle replay (read-only, lines placed on detected yellow road lines A y~386 x180-820, B y~512 x0-966; 20m/80kmh): 71 raw IDs / 38 valid tracks, only 2 measured by current logic. Most missed vehicles crossed A but did not reach/cross B within the tracked life (centroid ended before B) or were moving in reverse lanes; this is a tracking/coverage limitation, not fixed here.

### Root cause

- **Speed bug (real video, confirmed):** `backend/app/ai/vehicle_detection.py` computed two-line speed as `dt = (crossings[lineB] - crossings[lineA]) / fps` and rejected `dt <= 0`. A vehicle that crossed the lines in the opposite order (B then A, track 78) had a valid travel time but was discarded as "Not enough data". Speed magnitude is independent of crossing order.
- **"4 over limit but 0 challans" (confirmed, not a challan-creation bug):** backend challan creation is intentionally gated to verified measured overspeed only (`traffic.py` requires `violation==True` and `speed_violation_status=="Verified"`; `challan_service.create_draft()` also re-checks). Config `speed_violation_margin_kmh` is 3.0 (`backend/app/core/config.py`), so limit 10 => challan threshold 13.0. Det 71's 4 above-limit speeds (10.3/11.1/11.4/12.1) are all within the safety margin, therefore no challan is correctly created. The frontend showed "Over limit" using raw `speed > limit` and did not explain the safety-margin gate, which made the result look contradictory.
- **Not the cause for det 71:** coordinate scaling mismatch was checked; det 71/preset 2 line coordinates are already in frame pixel space (1920x1080) and match the stored result. No missing plate gate blocks challans (plate falls back to "Unreadable").
- **Outside-scope / not changed:** oracle misses caused by tracks not reaching/crossing B (tracking/lifecycle/line placement) need larger tracking/line-intersection work; no guessing added.

### Policy/threshold decision (no threshold changed)

- `speed_violation_margin_kmh` remains **3.0 km/h** (unchanged). This is a safety/policy threshold; changing it was not assumed.
- Decision needed from user: keep the 3.0 km/h margin and keep the new UI explanation (recommended), OR lower/remove the margin so borderline-above-limit speeds become challan-eligible. No code change applied for this decision.

### Exact changes (before/after)

**1) `backend/app/ai/vehicle_detection.py` (two-line speed dt)**

BEFORE:
```py
                if len(names) >= 2 and names[0] in track["crossings"] and names[1] in track["crossings"]:
                    dt = (track["crossings"][names[1]] - track["crossings"][names[0]]) / fps if fps else 0
                    speed_kmh = speed_kmh_fn(float(calibration["distance_m"]), dt)
```

AFTER:
```py
                if len(names) >= 2 and names[0] in track["crossings"] and names[1] in track["crossings"]:
                    # Speed is a magnitude: the gap between the two line crossings is the same
                    # whether the vehicle crosses line A then B or line B then A.
                    dt = abs(track["crossings"][names[1]] - track["crossings"][names[0]]) / fps if fps else 0
                    speed_kmh = speed_kmh_fn(float(calibration["distance_m"]), dt)
```

**2) `frontend/assets/js/pages/detection.js` (Speed & plates + Violations explanation; no threshold change)**

- Speed summary now shows `Above limit` and `Challan-eligible` separately (uses existing `violation`/verified flag); added margin note when above-limit > challan-eligible.
- Per-vehicle Status uses backend `speed_violation_status/reason`: "Within Safety Margin" shows "Above limit ? within safety margin" + reason; "Verified" shows challan-eligible.
- Violations empty state explains "above limit but within safety margin, no automatic challan" when measured speeds exceed limit but none are verified.
- `frontend/index.html` / `frontend/assets/js/app.js` cache-bust bumped to `?v=20261213a` so browsers load the updated detection JS.

### Verification (this session)

- `py_compile` passed for `backend/app/ai/vehicle_detection.py`. `node --check` passed for `frontend/assets/js/pages/detection.js` and `frontend/assets/js/app.js`.
- Isolated temp re-run of det 71 source (`data/uploads/1e3edd00e24e41ea8b831bf5424daaf4.mp4`, same bytes as det 71 stored upload) with det 71's exact zones/calibration/limit/conf, writing only to temp (`C:\Users\Abdullah Awais\AppData\Local\Temp\opencode\speedfix_verify\`): **41 vehicles** (37 cars, 4 trucks), 994 frames, **9 measured** (was 8), **5 above limit** (was 4), **0 verified/challan-eligible** (unchanged; margin still 3.0). New measured vehicle: track 78 = 9.3 km/h (B->A crossing), Within Limit. Existing measured speeds preserved (6=7.8,10=8.7,14=8.9,20=10.4,30=10.5,46=11.2,52=11.6,57=12.6 km/h; small float deltas from rerun). No DB records/uploads/challans written.
- `fix.patch` regenerated and clean-apply checked (`git apply --check` / apply on reconstructed clean baseline; all patched files byte-identical to current tree).

### Not verified / still limited

- Oracle `highway_demo_25s.mp4` was **not** fixed to full answer-key accuracy. Read-only replay measured only 2/38 valid tracks with the current logic and the detected yellow-line positions; many true over-limit vehicles crossed A but never reached/crossed B within the tracked centroid life (or moved opposite lanes). Fixing this would require deeper tracking/line-segment/interpolation work and careful validation against the answer key; not changed.
- The isolated verification run was not saved as a DB detection record (by design; no DB writes). A real UI upload with the same settings should show 9 measured / 5 above limit / 0 challan-eligible with the new margin explanation.
- Browser UI click-through after cache-bust not re-captured in this session; hard refresh (Ctrl+F5) may be needed once.

### Backups (.bak7)

- `backend/app/ai/vehicle_detection.py.bak7`
- `frontend/assets/js/pages/detection.js.bak7`
- `CHANGES.md.bak7`

### Changed files

1. `backend/app/ai/vehicle_detection.py`
2. `frontend/assets/js/pages/detection.js`
3. `frontend/assets/js/app.js` (cache-bust for updated detection module)
4. `frontend/index.html` (cache-bust)
5. `CHANGES.md`
6. `fix.patch` (regenerated)

## 2026-12-14 follow-up: display-only reasons + visible counting lines (det 71 / Untitled design.mp4)

### Scope / constraints

- Display-only. No counting, tracking, speed-calculation, or threshold logic changed. No DB records/uploads deleted.
- Edited only `backend/app/ai/vehicle_detection.py`, `frontend/assets/js/pages/detection.js`, `frontend/assets/js/app.js`, `frontend/index.html`, `CHANGES.md` (and regenerated `fix.patch`).

### Before/after

**1) `backend/app/ai/vehicle_detection.py` (annotated video: draw counting lines clearly; store crossed line names only)**

BEFORE:
```py
    if zones:
        for zone in zones:
            pts = np.array(zone["points"], dtype=np.int32)
            if zone.get("kind") == "line":
                cv2.polylines(annotated, [pts], False, (250, 204, 21), 2)
            else:
                cv2.polylines(annotated, [pts], True, (59, 130, 246), 2)
            label = zone.get("name", "")
            if counts and label in counts:
                label = f"{label}: {counts[label]}"
            if len(pts):
                cv2.putText(annotated, label, (int(pts[0][0]), max(12, int(pts[0][1]) - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (250, 204, 21), 1, cv2.LINE_AA)
```

AFTER:
```py
    if zones:
        for zone in zones:
            pts = np.array(zone["points"], dtype=np.int32)
            if zone.get("kind") == "line":
                cv2.polylines(annotated, [pts], False, (0, 255, 255), 3)
                for p in pts:
                    cv2.circle(annotated, (int(p[0]), int(p[1])), 5, (0, 255, 255), -1)
            else:
                cv2.polylines(annotated, [pts], True, (59, 130, 246), 2)
            label = zone.get("name", "")
            if counts and label in counts:
                label = f"{label}: {counts[label]}"
            if len(pts):
                lx, ly = int(pts[0][0]), max(18, int(pts[0][1]) - 10)
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
                cv2.rectangle(annotated, (lx - 2, ly - th - 6), (lx + tw + 4, ly + 4), (0, 0, 0), -1)
                cv2.putText(annotated, label, (lx, ly),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2, cv2.LINE_AA)
```

BEFORE (track result dict):
```py
            "crop": track.get("crop"),
            "speed_kmh": speed_kmh,
```

AFTER (stores only crossed line names per track; no other change):
```py
            "crop": track.get("crop"),
            "crossed_lines": list(track.get("crossings", {}).keys()),
            "speed_kmh": speed_kmh,
```

**2) `frontend/assets/js/pages/detection.js` (Speed & plates reason + summary; display only)**

- Added per-vehicle plain reason for no measured speed using backend data: `Did not cross either line`, `Crossed only Line 1`, `Crossed only Line 2`, `Calibration missing`. For old stored results without `crossed_lines`, shows honest fallback: `Did not cross required lines (run detection again for line-by-line detail)`.
- Added summary above the table: `Speed measured: n of N vehicles. Not measured: x did not cross a line, y crossed only Line 1, z crossed only Line 2.` (only non-zero parts shown).
- No counting/tracking/speed calculation/threshold logic changed.

**3) Cache-bust (so browser loads updated JS)**

- `frontend/assets/js/app.js`: `detection.js?v=20261213a` -> `detection.js?v=20261214a`
- `frontend/index.html`: `/assets/js/app.js?v=20261213a` -> `/assets/js/app.js?v=20261214a`

### Verification (real det-71 inputs, this session)

- Server restarted with exact `START.bat` command (`Start-Process cmd.exe /c START.bat` in project root); `/api/health` returned `{"status":"ok",...,"uptime_seconds":12.2,...}`.
- Real re-run via API (`POST /api/traffic/upload`) using det-71 inputs on `Untitled design.mp4` (same source bytes as det 71): `video_source=real`, `scene_type=intersection`, `confidence=0.35`, `speed_limit=10`, same two zones (Line 1 / Line 2, frame coords) and same calibration (`two_line`, 10 m, `["Line 1","Line 2"]`), `save_traffic_record=false`.
- Result (detection id 74): **total vehicles 41**, **measured speeds 9**, not measured by reason: **Did not cross either line = 27**, **Crossed only Line 1 = 1**, **Crossed only Line 2 = 4** (matches expected 9/27/1/4). `crossed_lines` present on tracks.
- Measured tracks (all expected): 6=7.8 Within Limit, 10=8.7 Within Limit, 14=8.9 Within Limit, 20=10.4 Within Safety Margin, 30=10.5 Within Safety Margin, 46=11.2 Within Safety Margin, 52=11.6 Within Safety Margin, 57=12.6 Within Safety Margin, 78=9.3 Within Limit.
- Annotated video checked (`data/uploads/processed/detected_2133b697c6344816ac392dfb17c842bc.mp4`, frame 400): yellow/cyan counting-line pixels present at Line 1 (859,652)-(1797,656) and Line 2 (246,921)-(1768,954) sample points (117-144 yellow pixels in 12px radius samples). Crops saved to temp for inspection.
- `py_compile` passed for `backend/app/ai/vehicle_detection.py`; `node --check` passed for `frontend/assets/js/pages/detection.js` and `frontend/assets/js/app.js`.
- Full pytest: `1 error in 7.10s` during collection (`tests/test_algos.py` import/graph validation error: `Road RD-03 references unknown target J07`) + `StarletteDeprecationWarning` from `starlette.testclient`. Same known test-side collection issue as previously reported baseline (24 passed, 1 failed, 1 collection error caused by tests); not caused by these display-only edits. This run stopped at collection error before executing tests.

### Not verified / still limited

- Real browser click-through for the newly created detection row was not fully captured by Playwright (login/history automation did not land on the det-74 row; script then timed on a missing locator). API result confirms exact counts/reasons for the same UI data source; manual hard refresh (Ctrl+F5) and opening the newest Untitled design.mp4 detection should show the new summary/reasons.
- Old stored detections (e.g. det 71) do not have `crossed_lines` in result_json (field newly stored). They show the honest fallback reason until re-run.
- Oracle `highway_demo_25s.mp4` remains unverified/unfixed (outside scope).

### Backups (.bak8 / .bak7)

- `.bak8` (this task): `backend/app/ai/vehicle_detection.py.bak8`, `frontend/assets/js/pages/detection.js.bak8`, `frontend/assets/js/app.js.bak8`, `frontend/index.html.bak8`, `CHANGES.md.bak8`.
- `.bak7` missing copies created from current originals before this task: `frontend/assets/js/app.js.bak7`, `frontend/index.html.bak7` (earlier `.bak7` backups for `vehicle_detection.py`, `detection.js`, `CHANGES.md` already existed).

### Changed files (this follow-up)

1. `backend/app/ai/vehicle_detection.py` (display-only: visible line drawing + store `crossed_lines` names)
2. `frontend/assets/js/pages/detection.js` (display-only: not-measured reasons + summary)
3. `frontend/assets/js/app.js` (cache-bust `v=20261214a`)
4. `frontend/index.html` (cache-bust `v=20261214a`)
5. `CHANGES.md`
6. `fix.patch` (regenerated)

## Line-crossing decision and timing fix (det 71 / Untitled design.mp4) - 2026-12-15

- File: `backend/app/ai/vehicle_detection.py` (backup `.bak10`, created before this edit).
- Replaced the bbox-intersection/straddle triggers with a reference-point (centroid) signed-distance sign flip. Bbox height now only sets a tolerance gate: `max(15 px, 0.6 * bbox height)`. Bbox edge is never used as a timestamp.
- Crossing time is interpolated from reference-point distances between adjacent frames. Crossings require real crosswise movement and a projection on the line segment (or within the tolerance band near its ends). One pass per track/line; stationary jitter is rejected; no fragment stitching was added because it was not proven safe on real evidence.
- Real det-71 rerun (10 m / two-line / conf 0.35, no DB write): 41 tracks, 8 measured, 0 verified/challans. Final speeds: id 6=7.8, 10=8.7, 14=8.9, 20=10.4, 30=10.5, 46=11.3, 52=11.6, 57=12.5 km/h. All 8 are within 10% of stored det-71 speeds (7.6/8.2/8.5/10.0/10.3/11.1/11.4/12.1). Remaining 33: 27 no line, 1 only Line 1, 5 only Line 2.
- Synthetic validation: 30/50/80 km/h reference-point cases each 0.00% speed error; bottom-centre with perspective height change +3.33%; 0.5 px jitter +0.12%; far-outside-segment and stationary-near-line cases correctly rejected.
- Focused tests added: `backend/tests/test_line_crossing.py` (8 passed). Full suite: 35 passed, 1 pre-existing collection error in `tests/test_algos.py` (`GraphValidationError: Road RD-03 references unknown target J07`).
- Server was not restarted and no API/DB rerun was performed for this edit; validation was in-process against the same code path used by the API.

## Road-aligned line / perspective crossing fix (det 71 / Untitled design.mp4) - 2026-12-16

### Investigation result (exact technical cause)

- **Not a canvas/video scaling bug.** Frontend `loadFrame()` sets `#zone-canvas` to `img.naturalWidth/naturalHeight`, and `zPos()` maps pointer events with `(clientX-rect.left)*(canvas.width/rect.width)` into those frame pixels. Backend `analyse_video()` consumes `zone["points"]` directly in frame coordinates. The saved det-71 lines are already in 1920x1080 frame space.
- **Real cause is geometric mismatch between the drawn line and the vehicle reference path.** In the det-71 video the road is perspective-distorted/slightly tilted. For several vehicles the bbox/road-contact path visibly passes over a drawn line while the bbox centroid stays on one side of the mathematical line. The old crossing rule required a centroid signed-distance sign flip, so those real passes were rejected. Track 78 was a separate timing bug: a real centroid sign flip was rejected by the old adjacent-frame `>=1 px` motion gate (step ~0.75 px); fixed earlier by 12-frame window motion.
- No reliable road-boundary/road-region or homography calibration is stored with det-71, so automatic road detection/warping was **not** invented. Manual line placement is preserved.

### Scope / files

- Changed only crossing recognition/timing in `backend/app/ai/vehicle_detection.py` and focused tests in `backend/tests/test_line_crossing.py`.
- No changes to frontend UI/design, YOLO/ByteTrack config, counting, track IDs, speed formula, 10 m calibration, speed limit/safety margin, challan rules, DB schema, or unrelated modules. No DB writes.

### Exact implementation

1. Centroid remains the primary reference. Exact sign flips are interpolated only from observed reference-point distances; no extrapolation beyond the observed window is allowed.
2. Window-based motion validation (`LINE_CROSS_MOTION_WINDOW=12`, `>=2.0 px` total, `>=0.75 px` crosswise, `>=2` frames span) replaces the old adjacent-frame 1 px gate.
3. **Road-contact fallback:** when the centroid never produces a crossing, the bbox bottom-centre (road-contact point) may supply recognition only if all of these hold: real window motion, road point on the finite segment, bbox actually intersects the line, centroid within `min(tol_px, 40 px)` of the line, centroid not moving away, and an observed bottom-centre signed-distance sign flip. Timestamp is interpolated from that observed bottom-centre sign flip. It never overrides a centroid crossing and never extrapolates.
4. `_provisional_crossing_time()` requires the fitted zero crossing to be inside the observed evidence window. Previously it extrapolated past the last sample; that was removed.
5. Conservative crossing-only fragment stitching (`_merge_fragment_crossings`) pairs line events across confirmed continuous fragments; tracker IDs/counts are not rewritten.

### Real-video validation (det-71 inputs, in-process `analyse_video`, no DB write)

Config: `Untitled design.mp4` (`1e3edd00e24e41ea8b831bf5424daaf4.mp4`), 1920x1080, 994 frames @ 30 fps, `confidence=0.35`, two-line calibration 10 m, limit 10 km/h, saved lines Line 1 `(859.28,652.24)-(1797.36,656.40)`, Line 2 `(246.10,921.07)-(1768.23,954.33)`.

| Metric | Result |
|---|---:|
| Raw detections / unique track IDs / valid tracks | 7438 / 64 / 41 |
| Recognized Line 1 | 13 (2,6,10,14,20,30,46,52,57,58,70,77,78) |
| Recognized Line 2 | 13 (1,6,10,14,20,30,46,52,57,70,78,117,124) |
| Both lines / paired / measured | 10 (6,10,14,20,30,46,52,57,70,78) |
| Verified overspeed / challans | 0 / 0 |

Measured speeds: 6=7.8, 10=8.7, 14=8.9, 20=10.4, 30=10.5, 46=11.3, 52=11.6, 57=12.5, 70=8.2, 78=9.3 km/h. Track 78 still works (`Line 2 @752.734`, `Line 1 @868.977`, 9.3 km/h).

Road-fallback evidence: track 58 L1 road-contact crossing at frame `575.759` (centroid stayed ~23-43 px below the line, bbox intersected it); track 77 L1 at `964.748` (no L2, so not measured). Tracks 3 and 86 had bottom-centre flips but were rejected because the centroid was far from the line/moving away. Fragment chain 58/69/70 produced the track-70 measurement using track 58's road L1 and track 70's centroid L2 (`706.785`); this replaced the earlier unsafe extrapolated 10.6 km/h with an observed-evidence 8.2 km/h.

Original 8 vs stored det-71 baseline: 6 7.6->7.8 (+2.63%), 10 8.2->8.7 (+6.10%), 14 8.5->8.9 (+4.71%), 20 10.0->10.4 (+4.00%), 30 10.3->10.5 (+1.94%), 46 11.1->11.3 (+1.80%), 52 11.4->11.6 (+1.75%), 57 12.1->12.5 (+3.31%). All within 10%.

No false-positive or duplicate crossing was observed. Remaining unmeasured tracks were one-line-only, same-side/no observed crossing, stationary, or fragments without an observed second crossing (e.g. 1,2,3,58-only,77,117,124,86,25,7,19,8).

### Tests / patch

- Focused: `backend/tests/test_line_crossing.py` = **16 passed** (added tilted-line sign flip, near-line bbox rejection, no-extrapolation tests).
- Full backend suite: **43 passed, 6 warnings** (existing Starlette/httpx deprecation and `datetime.utcnow()` warnings).
- `py_compile backend/app/ai/vehicle_detection.py` OK.
- `fix.patch` regenerated from `.bak10` baseline (whole crossing-fix series), 2 files, `git apply --check` rc 0, actual apply produced byte-identical current code/test files.

### Backups (none overwritten)

- Code: `backend/app/ai/vehicle_detection.py.bak11` ... `.bak24`.
- Tests: `backend/tests/test_line_crossing.py.bak11` ... `.bak14`.
- Report: `CHANGES.md.bak11`.

### Not verified / limits

- A manual frame-by-frame visual count of "~25-30 vehicles visibly passing both lines" was not available; evidence above is from the saved det-71 geometry/track data, not an invented ground truth.
- No API/server rerun or DB write after this edit; validation was in-process against the same `analyse_video` code path.
- No automatic road-plane homography/road-boundary detection was added: det-71 has no stored calibration for it, and guessing one would be unsafe. Manual alignment is preserved.

## Backend stability + ANPR budget (Step 2 completion) - 2026-12-18

### Confirmed root causes

1. Historical supervisor `rc=3` was a duplicate-launch artifact. Starting a second Uvicorn while the healthy server owned port 8000 reproduced exactly `rc=3` after the normal startup banner. `diagnose_imports.py` passed 27/27 with no FAIL, and `/api/health` stayed 200 with ~23 h uptime, so this was not a DLL/import crash of the live server.
2. Step 2 stayed at 95% for minutes because `anpr.read_plate()` runs EasyOCR over four variants for every valid track. A real `Highway Video.mp4` job with 163 valid tracks spent 844.39 s in ANPR postprocess. Progress was honest; the frontend correctly waited for `status=completed`.
3. A post-finalize progress race was found: `finalize()` deletes the output then the progress file, and the monitor thread could wake between those deletions and recreate a misleading `failed` progress record even though finalization had succeeded.

### Changes (minimal, detection algorithms untouched)

- `backend/run_supervised.py`: probe `/api/health` first; if a healthy backend already serves the port, exit 0 without starting a duplicate Uvicorn. Updated the stale DLL-abort comment and failure text.
- `backend/app/ai/vehicle_detection.py`: added `ANPR_TIME_BUDGET_S = 180.0`, an optional `anpr_time_budget_s` argument, a real per-track deadline in the ANPR postprocess loop, live progress every 5 tracks, honest `OCR Unavailable` status for skipped plates, and `anpr_ocr_processed` / `anpr_ocr_skipped` / `anpr_time_budget_s` in `overall` plus a note in `summary.notes`. No YOLO/ByteTrack, confidence, crossing, speed, counting, helmet/seatbelt/wrong-way, or challenge-rule change.
- `backend/app/services/detection_worker.py`: pass the ANPR budget through from job options (default remains 180 s).
- `backend/app/services/detection_runner.py`: do not recreate a failed progress record when finalization cleanup already removed the progress file.
- Frontend files were not edited.

### Backups (none overwritten)

- `data/backups/stability_20261218_193406/`: `backup_backend__run_supervised.py`, `backup_backend__app__ai__vehicle_detection.py`, `backup_backend__app__services__detection_worker.py`, `backup_CHANGES.md`.
- `data/backups/stability_20261218_194728/backup_backend__app__services__detection_runner.py`.

### Real-run evidence

- API-driven API job `7d504f3360e7426f91a7839ac3f73740`: 909 frames, 163 vehicles, DB row 88, final progress `completed / done / 100`, finalize HTTP 201. Worker: loop 209.00 s, postprocess 181.10 s, ANPR 180.93 s over 45 crops, 118 skipped. Result: 14 readable/low-confidence plates, 27 no plate, 4 unreadable, 118 unavailable; Line 1=23, Line 2=44, both=16, measured=16; speeds 9.0-15.4 km/h; 0 verified violations/challans (limit 80).
- Headless UI job `885ef8dee965440bb066af7c7d1f1d1c`: real Edge drove upload -> Setup -> Run Detection -> Step 3. DB row 89, 163 vehicles, progress shown through 100%, Step 3 active with 328 rows, tabs (Vehicles / Speed & plates / Violations), annotated video and Download controls. ANPR 184.77 s, 52 processed, 111 skipped, total 342.68 s. Default canvas lines were not manually aligned to the highway perspective, so this UI check had 0 crossings/measurements; the calibrated API run above verifies crossing/speed behavior.
- Media: original 9,888,077 bytes and annotated 110,328,867 bytes both returned HTTP 200 `video/mp4`.
- Challan PDF/QR: this run had no eligible violation, so 0 challans were expected. Existing challans 83/82/81 returned valid PDFs (39,036/38,818/39,357 bytes) with embedded images (QR), HTTP 200.
- Supervisor: healthy port 8000 run printed "already running and healthy", RC=0, no new Uvicorn. Unused port 8013 started normally, `/api/health` returned 200, then the test process tree was cleaned up.

### Verification

- `py_compile` OK for all four changed backend files.
- `backend/tests/test_line_crossing.py`: 16 passed. Full `backend/tests`: 43 passed, 6 pre-existing warnings.
- `diagnose_imports.py`: 27/27 PASS, log `data/logs/diagnose_imports_20261218_193500.txt`.
- Monitor-race regression script: after simulated finalize cleanup, no failed progress file was recreated.
- No detection workers remained after completion; port 8000 stayed healthy (HTTP 200) throughout.

## OCR optimization + supervised foreground logs / graceful Ctrl+C (investigation + staged implementation) - 2026-12-18

### Backups (timestamped; none overwritten)

- `data/backups/ocr_supervisor_20261218_224045/` contains pre-edit backups:
  - `backup_backend__app__ai__anpr.py`, `backup2/3/4_backend__app__ai__anpr.py` (stage snapshots before/while editing)
  - `backup_backend__app__ai__vehicle_detection.py`
  - `backup_backend__app__services__detection_worker.py`
  - `backup_backend__app__services__detection_runner.py`
  - `backup_backend__run_supervised.py`, `backup2_backend__run_supervised.py`
  - `backup_START.bat`, `backup2_START.bat`
  - `backup_backend__app__main.py`
  - `backup_CHANGES.md`, `backup2_CHANGES.md`
- Prior backup folders were not modified.

### Baseline / root-cause evidence (no running port-8000 backend disturbed)

- Existing DB evidence (all `Highway Video.mp4`, 163 valid tracks, 180s global budget active in 88-90):
  - #87 (pre-budget): `processing_ms=1252161.33`, ANPR 844.39s reported earlier, `anpr_ocr_processed=163`, statuses `Low Confidence=21, No Plate Detected=121, Unreadable=19, Readable=2` (no `OCR Unavailable`).
  - #88: `processing_ms=403130.68`, `anpr_ocr_processed=45`, `anpr_ocr_skipped=118`, statuses `Low Confidence=13, No Plate Detected=27, Unreadable=4, Readable=1, OCR Unavailable=118`.
  - #89: `processing_ms=342683.78`, processed 52 / skipped 111.
  - #90: `processing_ms=616320.47`, processed 22 / skipped 141, statuses `Low Confidence=8, No Plate Detected=13, Unreadable=1, OCR Unavailable=141`.
- Code-confirmed cause (unchanged by this note): `backend/app/ai/anpr.py` lazily loads one global EasyOCR reader and `read_plate()` ran `reader.readtext()` sequentially over up to 4 preprocessed variants per crop with no early exit. Budget enforcement in `vehicle_detection.py` is global postprocess deadline (kept).
- Crop path mapping for saved results: DB stores `/media/uploads/processed/crops/track_*.jpg` which resolves to `data/uploads/processed/crops/track_*.jpg` (319 crop files present; sample path resolution confirmed).

### OCR code change (conservative, accuracy-preserving)

- `backend/app/ai/anpr.py` only:
  - Added `import time` and `_STRONG_READ_CONFIDENCE = 0.85` (conservative; above existing `Readable` threshold 0.6).
  - `_preprocess()` now returns ordered named variants `[("gray", ...), ("thr", ...), ("crop", ...), ("eq", ...)]` (same variants, reordered by usefulness) instead of unnamed list; returns `[]` on unreadable image.
  - `read_plate()` accepts optional `early_exit=True` and `return_stats=False` (defaults preserve old behavior/call shape).
  - Early exit only when a valid plate candidate is already clearly readable (`conf >= 0.85`) after a variant; otherwise continues through remaining variants. No confidence-threshold lowering, no status remap, no validator/regex change.
  - For missing reader, returns existing `OCR Unavailable` result (and optional stats). For empty/failed preprocessing, falls back to original image path as before.
  - Optional `_stats` (ocr calls, variants used/total, early-exit reason, ms) is attached only when `return_stats=True` (used by benchmark; production callers unaffected).
  - Exported `_preprocess` in `__all__` for benchmark/diagnostic use.

### Original-vs-optimized OCR benchmark (identical saved crops, same machine)

- Benchmark scripts/logs (temp): `C:\Users\Abdullah Awais\AppData\Local\Temp\opencode\ocr_bench.py`, `ocr_benchmark_sample.json`, `ocr_bench_original.json`, `ocr_bench_optimized.json`, `ocr_bench_original2.log`, `ocr_bench_optimized.log`, `ocr_variant_diag.log`.
- Sample (34 saved crops from real Highway detections, path-resolved): 1 Readable, 8 Low Confidence, 1 Unreadable, 12 No Plate Detected, 12 OCR Unavailable-labeled tracks with existing crops. (Small sample because only saved crops present; includes the only readable crop found in #89.)
- Original (`backup_backend__app__ai__anpr.py`): `n=34, total_ms=179673.73, avg_ms=5284.52, total_ocr_calls=136, avg_calls=4.0`, statuses `Readable=1, Low Confidence=10, Unreadable=4, No Plate Detected=19`.
- Optimized (`backend/app/ai/anpr.py`): `n=34, total_ms=182055.81, avg_ms=5354.58, total_ocr_calls=134, avg_calls=3.941`, statuses identical.
- Exact-result comparison: **0 diffs** (same status/text/conf/raw_text for all 34 crops), **0 false upgrades** from No Plate/Unreadable/OCR Unavailable to Readable/Low Confidence.
- Early exit observed only on the clearly-readable plate (`track_73`, `DCLY`, conf 0.943): 2 OCR calls instead of 4 (`strong_readable:thr:0.943`). All other sampled crops had no strong readable candidate and conservatively used all 4 variants.
- Interpretation (honest): this proves no accuracy regression on the sampled real crops and confirms the safe early-exit path works; however throughput gain on this sample is small (1/34 crops hit early exit). A larger gain is expected only when many crops are clearly readable; uncertain/no-plate crops still require fallbacks.

### Supervisor / startup changes

- `backend/run_supervised.py` rewritten for foreground/live-log supervision while preserving safe reuse behavior:
  - Still probes `/api/health` first; if healthy backend already serves target port, exits 0, prints clear "does not own that backend / Ctrl+C will NOT stop it" message, and starts no Uvicorn.
  - Starts managed Uvicorn in foreground (`stdout/stderr` inherited) so backend logs appear live in the same CMD window.
  - Tracks owned child PID/config; startup-probe and steady-state loops handle `KeyboardInterrupt`/handled signals.
  - Graceful stop: marks stop requested, gives child grace window (Ctrl+C already reaches same-console child), waits for cleanup, confirms port no longer serves health; last-resort `terminate()`/`kill()` only after timeout and only for the managed child PID (no `taskkill`, no unrelated processes).
  - Supports `--host`/`--port` for isolated testing.
- `START.bat` updated to run supervisor in the same CMD window (foreground live logs) instead of `start ... cmd /k` separate window; opens browser via a background health-wait helper; prints Ctrl+C graceful-shutdown message and final exit code.

### Tests / verification executed

- `py_compile` OK: `backend/app/ai/anpr.py`, `backend/run_supervised.py`, `backend/app/main.py`, `backend/app/services/detection_worker.py`, `backend/app/services/detection_runner.py`.
- `pytest backend/tests/test_line_crossing.py -q` => **16 passed**.
- `pytest backend/tests -q` => **43 passed, 6 warnings** (existing FastAPI/Pydantic/Starlette/httpx/datetime deprecations; no new failures).
- Isolated supervisor tests (did not touch port 8000):
  - Port 8016 (managed child, steady-state): healthy, Ctrl+C/CTRL_BREAK handled, supervisor printed graceful/shutdown messages, exited `rc=0`, port no longer serving `/api/health`.
  - Port 8015 (startup window): signal produced graceful startup-interrupt path, exit 130, port released (confirms handler works; message says "startup probe" in that window).
  - Port 8017 (pre-existing healthy backend simulation): real uvicorn started first; supervisor detected healthy backend, exited `rc=0`, printed ownership warning ("will not start another uvicorn / Ctrl+C will NOT stop it"), and the pre-existing backend remained healthy after supervisor exit. Test-owned backend was then cleaned up by the test harness only.

### Not executed / remaining limits (important)

- **No full Highway `Highway Video.mp4` rerun was executed after this OCR change** in this session (would require long processing and careful isolated-port handling; user also asked not to disturb port 8000). Therefore no new end-to-end claim that processed/skipped counts improved on the full 163-track video.
- Original-vs-optimized benchmark was run on 34 saved crops (real, identical files), not the full 163-crop set. The selected sample contained only 1 clearly-readable plate; this limits observed throughput gain.
- Manual ground-truth vehicle count (~25-30) remains untested.
- Worker-failure UI overlay was not re-tested end-to-end (only prior static/flow evidence exists).
- Existing uncommitted prior fixes remain in the working tree as before.
- I did not increase/remove the 180s budget and did not change detection/counting/speed/YOLO/tracker/schema/frontend design.


## 2026-12-19 - Speed-coverage diagnostics + OCR budget safety fix (isolated diagnostics; port 8000 untouched)

- Backups (new timestamped folder, no overwrites): `data/backups/speed_ocr_fix_20261219_135229/`
  - `backup_backend__app__ai__anpr.py`
  - `backup_backend__app__ai__vehicle_detection.py`
  - `backup_backend__app__services__detection_worker.py`
  - `backup_backend__app__services__detection_runner.py`
  - `backup_backend__app__api__traffic.py`
  - `backup_CHANGES.md`

- `backend/app/ai/vehicle_detection.py`
  - Raised default ANPR safety budget from `180.0s` to `3600.0s` (`ANPR_TIME_BUDGET_S`) so normal jobs attempt OCR for every eligible crop; budget remains as a safety cap (not a normal early cutoff). Updated budget-exceeded note text to "Plate OCR safety time limit reached..." (only when exceeded).
  - Added conservative crossing-detection fallback: finite segment intersection (`_segments_intersect`) for centroid/road-contact point trajectories, used only when existing movement/window checks pass. Preserves sign-change interpolation as primary timestamp source; does not fabricate crossings.
  - Added `overall.speed_measurement_diagnostics` (track/crossing/rejection counts) for evidence/debugging; does not affect counts/speeds.
  - Preserved YOLO/ByteTrack/confidence/counting formulas/calibration handling/frontend contracts.

- Preserved Iteration 2 ANPR optimization in `backend/app/ai/anpr.py` (no-text early exit after gray+thr; strong-readable early exit). No confidence/validation/status semantic changes.

- Validation (actual):
  - `python -m py_compile` passed for `backend/app/ai/vehicle_detection.py`, `backend/app/ai/anpr.py`, `backend/app/services/detection_worker.py`, `backend/app/services/detection_runner.py`, `backend/app/api/traffic.py`.
  - Live system inspected without restart: port 8000 healthy (`/api/health` ok, uptime ~148438s). Latest completed detection identified as **#93** (`Highway Video.mp4`, 2026-12-19 08:28:57Z, 163 vehicles, 19 measured speeds, 23/140 OCR processed/unavailable, budget 180s, speed_limit 5, calibration two_line 10m Line1/Line2). Port 8000 left untouched.
  - Isolated local diagnostic run (no port 8000, no API/UI interruption): `analyse_video` on `data/uploads/ab5caaadbde84688bd1dd656fbf76ab9.mp4` with camera preset 2 line coords (`Line 1 [859.283264616966,652.2438080108034]-[1797.3642449932595,656.4009531938408]`, `Line 2 [246.1040450497656,921.0745702909976]-[1768.2312976587705,954.3319854892378]`), calibration two_line 10m, speed_limit 5, `anpr_time_budget_s=1.0` (intentional to skip OCR for speed-only diagnostic). Evidence: `data/logs/diag_speed_preset2_local.json`, `C:\Users\Abdullah Awais\AppData\Local\Temp\opencode\diag_speed_preset2c.log`. Result: 163 valid tracks, Line1 crossings 26, Line2 46, both 23, measured eligible 23, rejection reasons = crossed_line_2_only_missing_line_1:23, crossed_line_1_only_missing_line_2:3, near_line_but_no_confirmed_crossing:18, trajectory_never_reached_line_segment:96, invalid_elapsed_time:0.

- Limitations / not executed:
  - Full isolated 163-crop OCR regression with new 3600s budget not executed in this turn (long CPU runtime). Code/default now allows full-crop attempts; needs a real isolated run for measured OCR totals.
  - Speed target 120/163 not achievable for this video/calibration by evidence: only 23 tracks crossed both configured lines in diagnostic (19 in #93 actual); remaining tracks do not cross both configured measurement lines.
  - #93 exact zone line coordinates are not stored in `result_json` (only zone report/calibration names present). Diagnostic used camera preset 2 coordinates (matching names/scene) as best available evidence.


## 2026-12-19 - Speed crossing diagnostic instrumentation (isolated investigation only; no speed logic change)

- Backups (new timestamped folder, no overwrites): `data/backups/speed_diag_instrument_20261219_155535/`
  - `backup_backend__app__ai__vehicle_detection.py`
  - `backup_backend__app__services__detection_worker.py`
  - `backup_backend__app__services__detection_runner.py`
  - `backup_CHANGES.md`

- `backend/app/ai/vehicle_detection.py` (diagnostic-only; crossing/speed decisions unchanged)
  - Added per-track per-line diagnostic capture in `_line_diag` / `_line_diag_points`: min/max signed distance, min abs distance + frame, centroid/road-contact crossing flags + kind, bbox intersected/near-ever flags, movement-gate-passed-ever, segment-intersection centroid/road flags, provisional-candidate flag, bounded trajectory samples (frame/timestamp/ref+road points/distances/bbox flags/window flags).
  - Added per-track final diagnostic classification (`valid_measured`, `crossed_line_1_only`, `crossed_line_2_only`, `near_line_but_no_confirmed_crossing`, `trajectory_never_reached_line_segment`, `invalid_elapsed_time_or_distance`) and rejection reason.
  - Saves a NEW timestamped JSON artifact per analysis run: `data/logs/speed_track_diagnostics_<YYYYMMDD_HHMMSS>.json` (never overwrites; auto-suffix if collision). Path recorded in `overall.speed_measurement_diagnostics.diagnostics_json`.
  - No changes to YOLO/ByteTrack, crossing thresholds, speed formula, calibration handling, FPS/time math, speed-limit rules, or frontend/API schemas.

- Validation:
  - `python -m py_compile` passed for `backend/app/ai/vehicle_detection.py`, `backend/app/services/detection_worker.py`, `backend/app/services/detection_runner.py`.
  - Isolated local diagnostic run started (no port 8000): same Highway video `job_c10819d774dc41a9b05c69dfc39a7dfd.mp4`, verified #88/#94 calibration (Line 1 `[484.7167988878196,386.18448642488164]-[1802.9132931458291,413.8989250843489]`, Line 2 `[-10.543305798496291,808.8307622801942]-[1927.7687817222113,829.616678495837]`, distance 10m, speed_limit 80), `anpr_time_budget_s=1.0` to avoid long OCR. Console log: `data/logs/speed_diag_instrument_run_console.log`. Awaiting completion for track-level evidence report.

- Safety/constraints:
  - Port 8000 untouched. No DB reset/schema change. No deletions. No duplicate regression job.

- Follow-up fix (same investigation): corrected diagnostics JSON save path from non-existent `paths.BASE_DIR` to `paths.DATA_DIR` in `backend/app/ai/vehicle_detection.py`; backup at `data/backups/speed_diag_instrument_fix_20261219_160353/`. Re-running isolated diagnostic to emit the required timestamped JSON artifact.
