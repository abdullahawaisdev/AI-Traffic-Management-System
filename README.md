# AITMS — AI-Based Intelligent Traffic Management System

Local-first traffic management console: **FastAPI + SQLite + vanilla JavaScript SPA**. Provides offline graph routing, real-world OpenStreetMap routing, YOLO/OpenCV vehicle detection on uploaded images/videos, measured speed evidence, and a challan workflow. Simulated and estimated values are explicitly labelled as such.

- **Default URL:** http://127.0.0.1:8000
- **Windows launch:** double-click `START.bat`
- **Detailed change history:** `CHANGES.md` · **Cleanup record:** `CLEANUP_REPORT.md` · **Testing guide:** `tests/README.md`

---

## 1. Project Overview

AITMS is a Windows-oriented, local-first application for traffic monitoring and route analysis. It combines:

- A FastAPI backend with SQLAlchemy ORM, Alembic migrations and JWT role-based authentication.
- A static HTML/CSS/ES-module frontend with no build step (Leaflet and Chart.js are vendored).
- Six offline graph search algorithms plus real-world OSRM/Nominatim/Overpass integration.
- Offline AI inference (Ultralytics YOLOv8n + ByteTrack, OpenCV fallback, EasyOCR plate OCR, optional helmet/seatbelt models).
- Persistent SQLite storage for users, maps, traffic records, detections, speed evidence, challans and settings.

All detection results, crops, challans, QR codes and the database live under `data/` and are preserved across restarts and cleanups.

---

## 2. Features & Implementation Status

Status reflects source-verified active code in this workspace (not historical feature lists).

| Area | Status | Notes |
|---|---|---|
| Login, JWT auth, admin/operator/viewer roles | Implemented | scrypt password hashing, HS256 PyJWT, 8-hour token |
| Dashboard summary | Implemented | `/api/dashboard/summary`, charts |
| Local graph map builder (maps/nodes/roads CRUD) | Implemented | Offline graph + validation/import/export |
| Six search algorithms & comparison | Implemented | BFS, DFS, UCS, Dijkstra, Greedy Best-First, A* |
| Real-world geocode/reverse/route | Implemented | Nominatim + OSRM; requires internet |
| Real-world Overpass graph mode | Partially Implemented | Depends on external service/cache |
| Image/video upload & YOLO/OpenCV detection | Implemented | Worker subprocess, annotated media |
| ByteTrack tracking, unique counting, zone/line counting | Implemented | `MIN_TRACK_FRAMES = 5` |
| Traffic density / congestion estimation | Implemented | Rule-based; speed from density is labelled estimate |
| Calibrated two-line speed measurement | Partially Implemented | Manual 2-line pixel calibration; no homography/ground-truth validation |
| ANPR / EasyOCR plate reading | Partially Implemented | Crop-based, evidence-labelled statuses; no dedicated plate detector |
| Helmet / seatbelt / wrong-way detection | Partially Implemented | Optional models / 2D heuristics; conservative status labels |
| Challan draft, review, PDF/QR, ZIP export | Implemented | Auto-draft only for verified measured overspeed; duplicate-protected |
| System settings, backups, administrator notes | Implemented | Admin-only operations |
| Prediction / recommendation / signal / incident / emergency modules | Partially Implemented | DB tables, ORM models and some artifacts exist; several active API/AI `.py` sources are absent |
| Frontend automated tests & CV accuracy benchmarks | Future Work | No frontend test suite or labeled CV evaluation dataset in repo |

---

## 3. Technology Stack

| Layer | Components |
|---|---|
| Runtime | Python 3.12+ (`.python-version` = 3.12; local `.venv` observed on 3.14.7), Windows batch launchers |
| Backend | FastAPI, Uvicorn, Pydantic / Pydantic-Settings, SQLAlchemy 2.x, Alembic, PyJWT (PyJWT API), httpx |
| AI / CV | Ultralytics YOLOv8n (COCO), ByteTrack, OpenCV (H.264 via Cisco OpenH264 DLL), EasyOCR, scikit-learn + joblib |
| Data | SQLite (`data/database/traffic_management.db`), filesystem media under `data/uploads/` |
| Frontend | HTML5, CSS3 (`tokens.css`, `styles.css`), vanilla JS ES modules, Leaflet, Chart.js |
| External services | Nominatim (geocoding), OSRM (route geometry), Overpass API (road graph); optional internet only for these |

`requirements.txt` and `requirements-lock.txt` contain known pre-existing formatting/pinning defects (documented in Section 17). The working `.venv` and `START.bat`'s import checks are the authoritative local environment.

---

## 4. Quick Start & Installation

**Recommended (Windows):**

1. Double-click `START.bat`. It detects Python 3.12+, creates/preserves `.venv`, verifies imports, creates directories, preserves/migrates the SQLite database, checks model weights, validates `frontend/index.html`, starts the FastAPI app through `backend/run_supervised.py`, waits for `/api/health`, and opens the browser.
2. Log in with an account configured for the deployment (see `.env.example` for demo/seeding flags). Set `AITMS_SECRET_KEY` in `.env` before any non-local use.

**Manual backend start:**

```bat
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --loop asyncio
```

**Supervised / isolated-port start:**

```bat
\.venv\Scripts\python.exe backend\run_supervised.py --host 127.0.0.1 --port 8013
```

`run_supervised.py` first probes `/api/health`: if a healthy backend already owns the port, it exits 0 without starting a duplicate Uvicorn. Otherwise it runs Uvicorn in the foreground with live logs and handles Ctrl+C gracefully. Only its own child process is stopped.

**Other root batch scripts:** `setup.bat` (idempotent environment setup), `run.bat` (start configured app), `repair.bat` (repair dependencies without deleting user data), `build_portable_release.bat` (create a portable ZIP excluding `.venv`, caches and temp files).

---

## 5. Configuration (.env)

Copy `.env.example` to `.env` and adjust. All settings use the `AITMS_` prefix (`backend/app/core/config.py`, pydantic-settings).

| Group | Representative variables |
|---|---|
| Application | `AITMS_APP_NAME`, `AITMS_ENVIRONMENT`, `AITMS_DEBUG`, `AITMS_HOST`, `AITMS_PORT`, `AITMS_LOG_LEVEL` |
| Security | `AITMS_SECRET_KEY`, `AITMS_ACCESS_TOKEN_EXPIRE_MINUTES` (480), `AITMS_ALGORITHM` (HS256), `AITMS_ALLOW_SELF_REGISTRATION`, `AITMS_ALLOW_DEMO_CREDENTIALS`, `AITMS_SEED_DEMO_DATA`, `AITMS_MEDIA_AUTH_REQUIRED`, `AITMS_REDACT_PLATE_TEXT_FOR_VIEWER` |
| Database & retention | `AITMS_DATABASE_URL` (default `sqlite:///data/database/traffic_management.db`), `AITMS_RETENTION_DAYS_DETECTIONS`, `AITMS_RETENTION_DAYS_LOGS`, `AITMS_ENABLE_BACKGROUND_JOBS` |
| API / CORS / rate limit | `AITMS_CORS_ALLOW_ORIGINS`, `AITMS_ENABLE_DOCS`, `AITMS_RATE_LIMIT_ENABLED`, `AITMS_RATE_LIMIT_LOGIN_PER_MINUTE`, `AITMS_RATE_LIMIT_REGISTER_PER_MINUTE`, `AITMS_RATE_LIMIT_API_PER_MINUTE` |
| Map providers | `AITMS_NOMINATIM_URL`, `AITMS_OSRM_URL`, `AITMS_GOOGLE_MAPS_API_KEY` (optional), `AITMS_HTTP_USER_AGENT`, `AITMS_PROVIDER_TIMEOUT_SECONDS` |
| Models / detection | `AITMS_YOLO_MODEL_NAME`, `AITMS_YOLO_CONFIDENCE`, `AITMS_ALLOW_MODEL_AUTO_DOWNLOAD`, `AITMS_HELMET_MODEL_NAME`, `AITMS_HELMET_CONFIDENCE`, `AITMS_SEATBELT_MODEL_NAME`, `AITMS_SEATBELT_CONFIDENCE` |
| Speed evidence | `AITMS_SPEED_VIOLATION_MARGIN_KMH`, `AITMS_MIN_TRACK_FRAMES_FOR_VIOLATION` |

The built-in `INSECURE_DEFAULT_SECRET` in `config.py` is for local development only; override it in `.env` for production.

---

## 6. Final Directory Structure

```text
AI-Traffic-Management-System/
├── START.bat                       # One-click launcher (health-checked)
├── setup.bat / run.bat / repair.bat / build_portable_release.bat
├── README.md                       # Primary documentation (this file)
├── CHANGES.md                      # Detailed dated change history
├── CLEANUP_REPORT.md               # Organizational cleanup change-control record
├── .env.example / .gitignore / .python-version
├── requirements.txt / requirements-lock.txt / alembic.ini
├── openh264-2.7.0-win64.dll        # REQUIRED: loaded via PROJECT_ROOT by detection runner/worker
├── fix.patch                       # Historical verified patch referenced by CHANGES.md
├── backend/
│   ├── app/
│   │   ├── ai/                     # vehicle_detection.py, anpr.py, seatbelt.py, traffic_analysis.py
│   │   ├── algorithms/             # graph.py, registry.py, bfs/dfs/ucs/dijkstra/greedy/astar.py
│   │   ├── api/                    # auth, challan, dashboard, maps, realworld, routes, system, traffic
│   │   ├── core/                   # config.py, paths.py, database.py, deps.py, security.py
│   │   ├── models/                 # SQLAlchemy ORM models
│   │   ├── schemas/                # Pydantic request/response schemas
│   │   ├── services/               # detection_runner/worker, challan, maps, backup, migrations, ...
│   │   └── utils/                  # settings_store and helpers
│   ├── migrations/versions/        # Alembic 0001_initial_schema, 0002_challan_settings, 0003_camera_presets
│   ├── tests/                      # ACTIVE pytest suite (do not relocate)
│   ├── logs/                       # crash.log etc.
│   ├── openh264-2.7.0-win64.dll    # Worker cwd copy
│   ├── run_supervised.py           # Foreground supervisor with graceful Ctrl+C
│   └── diagnose_imports.py         # Referenced by supervisor failure message
├── frontend/
│   ├── index.html / login.html
│   └── assets/                     # css/, fonts/, images/, js/, pages/, vendor/
├── data/
│   ├── database/traffic_management.db   # Live SQLite database (preserved)
│   ├── uploads/                     # Original/annotated media, crops, QR/challan artifacts
│   ├── logs/                        # Runtime, diagnostic and supervisor logs
│   ├── backups/                     # Historical DB/code backups + cleanup_<timestamp>/
│   ├── cache/overpass/              # Overpass response cache
│   ├── maps/                        # Map data
│   ├── samples/                     # Sample inputs (not a labeled training dataset)
│   └── aitms.db                     # Empty legacy DB file (retained)
├── models/
│   ├── yolo/yolov8n.pt
│   ├── helmet_best.pt
│   ├── yolo_safedrive.pt
│   └── prediction/                  # *.joblib + metadata.json
├── scripts/                         # generate_default_map.py, health_check.py, init_database.py, launch.py, seed_data.py, verify_environment.py
├── tests/
│   ├── test_algos.py / test_algos2.py / test_edge_cases.py   # Legacy scripts kept in place (see tests/README.md)
│   ├── scripts/                     # list_routes.py, verify_ai.py, verify_map.py
│   └── reports/screenshots/         # Historical verification screenshots
├── docs/
│   └── openapi_generated.json       # Generated OpenAPI/Swagger spec
├── offline_packages/wheelhouse/     # Offline dependency wheels
├── releases/                        # Portable release ZIP(s)
├── .venv/                           # Local Python virtual environment
└── *.py (root), *.patch, *.log      # Legacy/debug source retained pending explicit approval; see CLEANUP_REPORT.md
```

**Important:** both `openh264-2.7.0-win64.dll` copies are required. `backend/app/services/detection_runner.py` and `detection_worker.py` resolve the root copy via `paths.PROJECT_ROOT`, and the backend copy is used for the worker's working directory.

---

## 7. Database & Migrations

- **Engine / path:** SQLite at `data/database/traffic_management.db` (`AITMS_DATABASE_URL`).
- **ORM & migrations:** SQLAlchemy declarative models in `backend/app/models/`; Alembic config `alembic.ini` with versions `0001_initial_schema.py`, `0002_challan_settings.py`, `0003_camera_presets.py`; runtime `ensure_schema()` in `backend/app/services/migrations.py`.
- **Preservation:** startup checks for an existing database and applies pending migrations without resetting or deleting records.
- **Live tables (29):** `administrator_notes`, `alembic_version`, `algorithm_results`, `app_settings`, `camera_presets`, `challan_settings`, `challans`, `custom_maps`, `emergency_events`, `emergency_routes`, `incidents`, `intersections`, `map_edges`, `map_nodes`, `recommendations`, `roads`, `roles`, `signal_optimization_results`, `signal_phases`, `signal_plan_phases`, `signal_plans`, `signal_recommendations`, `signal_settings`, `system_logs`, `traffic_predictions`, `traffic_records`, `traffic_signals`, `users`, `vehicle_detections`.
- **Backup API:** `GET/POST /api/system/backups`, `POST /api/system/backups/restore`, `DELETE /api/system/backups/{filename}`.

---

## 8. REST API Overview

Routers are registered in `backend/app/main.py` (71 endpoints across the active routers, plus `/api/health`, OpenAPI docs and SPA fallback).

| Group | Key endpoints |
|---|---|
| Auth | `POST /api/auth/login`, `POST /api/auth/register`, `GET/PUT /api/auth/me`, `POST /api/auth/me/password` |
| Traffic | `POST /api/traffic/upload`, `/analyze`, `/prepass`, `/accuracy`, `/plate`, `POST/GET/PUT/DELETE /api/traffic/presets`, `GET /api/traffic/detections`, `/detections/{id}`, `/records`, `/records/series`, `/density`, `/summary`, `/intersections`, `/model-status`, `GET /api/traffic/media/{detection_id}/{kind}` |
| Challans | `GET /api/challans` (supports `detection_id`, `status`, `violation`, `limit`, `offset`), `POST /api/challans/{id}/status`, `PUT /api/challans/{id}/plate`, `GET /api/challans/{id}/pdf`, `GET /api/challans/export.zip`, `GET/PUT /api/challans/settings` |
| Maps | `GET/POST /api/maps`, `GET/PUT/DELETE /api/maps/{id}`, `/nodes`, `/roads`, `/graph`, `/validate`, `/export`, `/import`, `/reset`, `/duplicate`, `/incidents` |
| Routes | `GET /api/routes/algorithms`, `POST /api/routes/find`, `POST /api/routes/compare`, `GET /api/routes/history`, `GET /api/routes/graph/{map_id}` |
| Real-world | `GET /api/realworld/config`, `/status`, `/geocode`, `/reverse`, `POST /api/realworld/route` |
| Dashboard | `GET /api/dashboard/summary` |
| System | `GET /api/system/info`, `/database`, `/settings`, `/backups`, `/notes`; `PUT /api/system/settings/{key}`, notes/backups mutations |
| Health | `GET /api/health` → `{"status":"ok","database":"ok",...}` |

Interactive OpenAPI docs are available when `AITMS_ENABLE_DOCS=True`; a generated copy is stored at `docs/openapi_generated.json`.

---

## 9. Authentication, Roles & Security

- **Password hashing:** `hashlib.scrypt` (memory-hard, stdlib); no plaintext passwords stored or returned.
- **Tokens:** HS256 JWT via **PyJWT** (`jwt.encode` / `jwt.decode`), `sub/exp/iat/role/username` claims, default 8-hour expiry.
- **Roles:** `admin (3) > operator (2) > viewer (1)` enforced by `require_admin`, `require_operator`, `require_viewer` in `backend/app/core/deps.py`. Admin cannot deactivate their own account; at least one active admin must remain.
- **Protections:** Pydantic input validation, SQLAlchemy parameterized queries, upload suffix/size checks, in-memory fixed-window login/API rate limiting, configurable CORS, protected media serving and optional plate text redaction for viewers.
- **Production hardening still required:** set a strong `AITMS_SECRET_KEY` in `.env`, restrict `AITMS_CORS_ALLOW_ORIGINS`, review localStorage token storage.
- **Historical incident (fixed):** earlier `.venv` installed `jwt==1.4.0` (GehirnInc python-jwt) instead of PyJWT, causing `AttributeError: module 'jwt' has no attribute 'encode'` (HTTP 500 on login) and `JWTException` import errors. `START.bat` and `requirements.txt` now enforce/check PyJWT and `deps.py` uses `PyJWTError`.

---

## 10. Maps & Routing Algorithms

- **Graph model** (`backend/app/algorithms/graph.py`): `GraphNode` (key, name, x/y, optional lat/lon) and `GraphEdge` (distance_km, speed_limit_kmh, road_type, traffic_condition, congestion_level, status, bidirectional, lanes). Blocked statuses (`blocked`, `road_closure`, `closed`) are excluded from adjacency.
- **Cost modes:** `shortest_distance` = distance; `fastest_time` = free-flow minutes; `traffic_aware` = free-flow × congestion multiplier + incident penalty.
- **Algorithms (all implemented):**

| Algorithm | Module | Approach |
|---|---|---|
| BFS | `bfs.py` | FIFO deque, parent/edge maps |
| DFS | `dfs.py` | LIFO stack, stable neighbor order |
| UCS | `ucs.py` | heapq by cumulative cost |
| Dijkstra | `dijkstra.py` | heapq by `g`, skips stale entries |
| Greedy Best-First | `greedy.py` | heapq by heuristic `h(n)` only (not optimal) |
| A* | `astar.py` | heapq by `f = g + h`, admissible scaled heuristic |

- **Integrations:** `POST /api/routes/find` and `/compare` store `AlgorithmResult` rows; Local Graph page (`#/local-map`) and Algorithm Lab (`#/algorithm-lab`) consume them. Real-world mode uses Nominatim/OSRM and optionally an Overpass-extracted graph (`backend/app/services/overpass.py`, cached under `data/cache/overpass/`).

---

## 11. AI / Computer Vision Modules

| Module | Implementation & evidence |
|---|---|
| Vehicle detection | `backend/app/ai/vehicle_detection.py` lazily loads YOLOv8n (`models/yolo/yolov8n.pt`), maps COCO classes car(2), motorcycle(3), bus(5), truck(7); OpenCV fallback for animated/simulated footage; `analyse_image()` / `analyse_video()` |
| Tracking & counting | ByteTrack via `model.track(..., persist=True, tracker="bytetrack.yaml")`, majority-vote class per track, `MIN_TRACK_FRAMES=5`, unique totals, zone counts and line crossings |
| Density / congestion | Rule-based `classify_density`, `congestion_index`, `analyse_counts` (low/moderate/high/critical); density-derived speed is labelled `density_estimate`, not measured |
| ANPR / EasyOCR | CPU EasyOCR on ordered crop variants (`gray`, `thr`, `crop`, `eq`); regex cleanup; statuses `Readable`, `Low Confidence`, `Unreadable`, `No Plate Detected`, `OCR Unavailable`. Conservative early exit only when candidate confidence ≥ 0.85; global safety budget `ANPR_TIME_BUDGET_S = 3600.0` (skipped plates reported honestly) |
| Helmet detection | Optional `models/helmet_best.pt` on motorcycle crops; `with_helmet/without_helmet` or `Uncertain`/`Model Unavailable` |
| Seatbelt detection | Optional `models/yolo_safedrive.pt`; conservative statuses when interior/seatbelt is not visible |
| Wrong-way detection | Zone + dominant movement vector vs configured `allowed_direction`; evidence-labelled statuses |
| Prediction artifacts | `models/prediction/*.joblib` + `metadata.json` (trained on 4,326 synthetic/simulated samples; Random Forest R² 0.9414 for both `vehicle_count` and `congestion_index`). Training source code is not present in the repo |

**Honest limitations:** no labeled CV dataset, precision/recall/F1/mAP benchmarks, or ground-truth speed-accuracy validation exist in this repository; do not treat heuristic results as legally certified measurements.

---

## 12. Detection, Calibration, Speed & Challans

1. **Upload & worker:** `POST /api/traffic/upload` validates media, saves the upload, and launches `backend/app/services/detection_runner.py` → `detection_worker.py`. Results are persisted as `VehicleDetection` + `TrafficRecord` along with annotated media under `data/uploads/`.
2. **Confidence field:** the "Minimum confidence" input is a YOLO confidence threshold; default 0.35. A high value such as 0.95 is *strict* and can yield 0 tracks (with `MIN_TRACK_FRAMES=5`). `result_json.overall` records `raw_detections`, `unique_track_ids`, `valid_tracks`, `confidence_threshold`, and the UI shows a zero-count explanation banner.
3. **Two-line calibration:** user draws Line 1 / Line 2 in frame coordinates and supplies real distance in metres (e.g. 10 m). `pixels_per_metre = |line2_y - line1_y| / distance_m`. No homography or camera intrinsics are used.
4. **Line-crossing recognition:** centroid signed-distance sign flip with tolerance `max(15 px, 0.6 × bbox height)`; 12-frame window motion gate; observed-only interpolated timestamp; conservative road-contact fallback and fragment crossing stitching; no extrapolation or stationary jitter acceptance.
5. **Speed formula:** `distance_m / dt_s × 3.6`, clamped to `[0, 300] km/h`; results carry `measurement_status` and `speed_violation_status/reason`.
6. **Challan gating:** auto-draft only when `violation == True`, `speed_violation_status == "Verified"`, speed and `track_id` exist; `create_draft()` prevents duplicates on `(detection_id, track_id, violation_type)`. Review/status/plate editing, PDF+QR generation and ZIP export are available under `/api/challans`.
7. **UI correctness fixes (from `CHANGES.md`):** `GET /api/challans` filters by `detection_id` to avoid cross-upload challan bleed; image snapshots fall back to `result_json.detections` for display; cache-bust query strings and `Cache-Control: no-cache` on `index.html` prevent stale JS.
8. **Video playback:** writer tries `avc1` → `H264` → `mp4v`; Chrome playback requires H.264, provided by the Cisco OpenH264 2.7.0 DLL in both `PROJECT_ROOT` and `backend/`.

---

## 13. Models & Data Assets

| Asset | Path | Notes |
|---|---|---|
| YOLOv8n weights | `models/yolo/yolov8n.pt` | 6,549,796 B; pretrained COCO; auto-download controlled by env |
| Helmet model | `models/helmet_best.pt` | 6,246,570 B; external candidate `sharathhhhh/safetyHelmet-detection-yolov8` (Apache-2.0) |
| Seatbelt model | `models/yolo_safedrive.pt` | 6,263,203 B; external candidate `raj5517/safedrive-model` (MIT) |
| Prediction models | `models/prediction/*.joblib`, `metadata.json` | Linear Regression + Random Forest; artifact-reported metrics |
| Live database | `data/database/traffic_management.db` | Preserved; never reset by cleanup |
| Media & evidence | `data/uploads/` | Uploads, processed videos, crops, QR/challan artifacts |
| Logs & diagnostics | `data/logs/` | Runtime, supervisor, speed diagnostic JSON artifacts |
| Backups | `data/backups/` | Historical timestamped backups + cleanup snapshot |
| Caches / map data | `data/cache/overpass/`, `data/maps/`, `data/samples/` | Overpass cache; `data/samples/` is empty |

Prediction metadata (artifact-reported, not recomputed): Linear Regression vehicle_count RMSE 8.9682 / R² 0.7749; Random Forest vehicle_count RMSE 4.5758 / R² 0.9414; Random Forest congestion_index RMSE 0.0458 / R² 0.9414. Features: `hour, day_of_week, is_weekend, month, intersection_code, road_type_code, recent_average, previous_congestion`.

---

## 14. Testing & Quality Assurance

**Primary backend pytest suite (active, preserved in `backend/tests/`):**

```bat
cd backend
..\.venv\Scripts\python.exe -m pytest tests -q
```

Equivalently from the project root: `.venv\Scripts\python.exe -m pytest backend/tests -q` (43 tests passed in the pre-cleanup baseline; warnings are pre-existing Starlette/httpx and `datetime.utcnow()` deprecations).

**Legacy scripts & utilities (see `tests/README.md`):**

- `tests/test_algos.py`, `tests/test_algos2.py`, `tests/test_edge_cases.py` are standalone legacy scripts kept in their original directory to preserve `Path(__file__).resolve().parents[1]` imports without editing test logic. `test_algos.py` has a known pre-existing fixture error (`Road RD-03 references unknown target J07`) during full-root pytest collection; it was intentionally not removed or modified.
- `tests/scripts/{verify_ai.py, verify_map.py, list_routes.py}` are manual verification utilities (same depth as before, imports unchanged).
- `tests/reports/screenshots/` retains historical UI verification evidence.

`tests/scripts/run_tests.py` is a legacy ad-hoc runner (moved from root) that checks the five root `.bat` files and DB tables; run it from the project root and note it is not part of the pytest suite. Additional one-off timing/profiling scripts live in `tests/benchmarks/` and the historical patch script in `tests/temporary/`.

---

## 15. Deployment & Portability

- Root `.bat` scripts stay outside `frontend/`. `build_portable_release.bat` assembles a clean release under `releases/` excluding `.venv`, caches and temporary files.
- `START.bat` preserves `.venv` and the SQLite database, repairs PyJWT if missing, and starts `backend/run_supervised.py` in the foreground (live logs, Ctrl+C graceful shutdown).
- `backend/run_supervised.py` supports `--host` / `--port` for isolated testing and refuses to start a duplicate Uvicorn when the target port already serves a healthy `/api/health`.
- Offline operation (after setup): local graph map, six algorithms, map builder, SQLite, detection with cached weights, density, challans, settings.
- Online-only features: real-world Nominatim/OSRM/Overpass routing, optional model auto-download.

---

## 16. Backup, Recovery & Change History

- **Database/code backups:** `data/backups/<name>_<timestamp>/` holds many pre-edit snapshots; none were overwritten by the cleanup. Restore DB backups through `/api/system/backups/restore` or by replacing the SQLite file while the server is stopped.
- **Pre-cleanup backup:** `data/backups/cleanup_20261224_225810/` contains byte-verified copies (SHA-256 manifest in `backup_manifest.txt`) of every removed/moved file plus `README.md` and `CHANGES.md`.
- **Change history:** `CHANGES.md` records dated fixes (Dec 2026):
  - Challan `detection_id` scoping, stale-JS cache-busting, image snapshot display fallback, H.264-first writer + OpenH264 DLL.
  - Confidence-threshold semantics (0.95 strict vs 0.35 default), zero-count reason banner and raw tracking totals; missing `import os` in worker.
  - Centroid signed-distance line crossing, 12-frame motion window, road-contact fallback, no extrapolation, conservative fragment stitching; speed diagnostics JSON under `data/logs/`.
  - Supervisor health probe (no duplicate Uvicorn on occupied healthy port), foreground live logs, graceful Ctrl+C; post-finalize progress race fix.
  - EasyOCR conservative early exit (≥ 0.85) and ANPR safety budget raised from 180 s to 3600 s so normal jobs attempt all eligible crops.
  - `fix.patch` is the historical verified patch referenced by `CHANGES.md`; keep it with the changelog.
- **Organizational cleanup:** see `CLEANUP_REPORT.md` for the full inspected/moved/removed/retained change-control record.

---

## 17. Troubleshooting, Known Issues & Credits

| Symptom | Cause / resolution |
|---|---|
| `POST /api/auth/login` returns HTTP 500, `module 'jwt' has no attribute 'encode'` | Wrong `jwt` package installed. Run `START.bat` (repairs to PyJWT) or `pip uninstall -y jwt && pip install PyJWT`; `deps.py` expects `PyJWTError`. |
| `pip install -r requirements.txt` syntax/pin errors | Known pre-existing defects (`(cpu)` suffix and stray `]`, and `requirements-lock.txt` pinning `opencv-python==5.1.0`). Local `.venv` already has working packages; do not modify config files without approval. |
| Processed video shows `0:00` / won't play in Chrome | Output encoded as `mp4v`. Ensure `openh264-2.7.0-win64.dll` is present in both project root and `backend/` for H.264 output. |
| Detection returns 0 vehicles | Check "Minimum confidence": 0.95 is strict; leave blank or use 0.35. Read the zero-count banner for raw detections / valid tracks. |
| Few measured speeds / no challan | Both calibration lines must be crossed by the same track; only verified measured overspeed creates a challan. Static images have no speed. |
| ANPR is slow or many `OCR Unavailable` plates | CPU EasyOCR on multiple crop variants; safety budget default 3600 s. Skip status is reported honestly. |
| Stale UI after deployment | Hard refresh (Ctrl+F5); `index.html` is served with `Cache-Control: no-cache` and module imports are version-busted. |
| Real-world map/geocode fails | Requires internet/Nominatim/OSRM/Overpass; local graph mode works offline. |
| Duplicate backend on port 8000 (`rc=3`) | Start through `run_supervised.py`, which reuses an already healthy backend instead of starting a second Uvicorn. |

**Security / accuracy caveats:** development CORS (`allow_origins=["*"]`) and the default secret key must be hardened before exposing the service; JWTs are stored in `localStorage`; CV/speed heuristics are evidence tools, not certified legal measurement; prediction training source and labeled CV evaluation datasets are not present.

**Credits / licenses:** Ultralytics YOLOv8 (AGPL/Ultralytics license), Cisco OpenH264 2.7.0 (BSD-2-Clause / Cisco binary), external helmet (Apache-2.0) and seatbelt (MIT) candidate model weights, EasyOCR, OpenCV, FastAPI, SQLAlchemy, Leaflet, Chart.js. No third-party binaries were installed system-wide.
