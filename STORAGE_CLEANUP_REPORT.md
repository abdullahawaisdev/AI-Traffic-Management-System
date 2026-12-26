# AITMS Storage Cleanup Report

**Date:** 2026-12-25
**Target:** `C:\Projects\AI-Traffic-Management-System`
**Scope:** Full recursive storage audit, verified SQLite database backup and record clearing, removal of disposable media/logs/caches, `.venv` relocation outside the project (per user approval), storage optimization, and end-to-end verification. No application source, UI, algorithms, model weights, configuration, schema, or migrations were modified.

---

## 1. Summary

| Metric | Before | After | Recovered |
|---|---:|---:|---:|
| Total project size | **11,270.74 MB** (11.01 GiB) | **95.84 MB** (incl. this report) | **11,174.90 MB** (10.91 GiB, **99.15%**) |
| Total files | 42,403 | 382 (incl. this report) | 42,021 |

- Files deleted inside the project (SHA-256 manifest retained): **1,708 files / 9,713.27 MB**
- `.venv/` moved out of the project to `C:\Users\Abdullah Awais\AppData\Local\Temp\opencode\aitms_venv_backup` (per user decision): **40,327 files / 1,462.54 MB**
- Additional 95 regenerated `.pyc` files created during verification and removed afterward (~1.91 MB)
- New verified backup added under `data/backups/storage_cleanup_20261225_231740/`: **8.44 MB**

---

## 2. Phase 1 — Complete Storage Audit

### Top-level breakdown (before cleanup)

| Directory / File | Current size | Files | Largest files | Recommended cleanup | Estimated recovery |
|---|---:|---:|---|---|---:|
| `data/` | 8,539.51 MB | 1,672 | `detected_9fe09cdd343f42f8a05ef1a037222a95.mp4` (105.55 MB), `detected_3823ab3da84f4167a97185f468e0b107.mp4` (105.48 MB), `detected_22d6f6c3e5774efc9bca452f086fa666.mp4` (105.44 MB) | Purge `uploads/`, `logs/`, `cache/`, 0-byte `aitms.db`, WAL sidecars; keep `database/`, `maps/`, `backups/` | **8,520.55 MB** |
| `data/uploads/` | 8,127.38 MB | 695 | 335 `.mp4` (8,021.25 MB), 319 `.jpg` crops (3.24 MB), 41 `.png` (102.88 MB) | All historical uploaded test videos, processed/annotated videos, OCR crops, evidence images | 8,127.38 MB |
| `data/logs/` | 338.92 MB | 775 | 3 `diag_speed_*tmp_out*/detected_*.mp4` (315.88 MB), `speed_track_diagnostics_20261219_160852.json` (4.73 MB) | Temporary diagnostic video outputs, extracted `.jpg` frames, diagnostic JSON and regression logs | 338.92 MB |
| `data/cache/overpass/` | 51.20 MB | 16 | `33_6494_73_0123_33_7355_73_0927.json` (5.85 MB) | Regenerable Overpass road-graph cache | 51.20 MB |
| `data/database/` | 8.03 MB | 1 (+2 WAL sidecars) | `traffic_management.db` (8.03 MB) | Clear records + `VACUUM`; preserve schema | ~7.63 MB |
| `data/backups/` | 13.97 MB | 183 | `tree_structure.txt` (2.03 MB), `traffic_management.db.bak` (1.77 MB), `traffic_management_20261201_140159.db` (1.62 MB) | Preserve all (user decision) | 0 MB |
| `.venv/` | 1,462.54 MB | 40,327 | `torch_cpu.dll` (295.17 MB), `_polars_runtime.pyd` (155.88 MB), `cv2.pyd` (85.86 MB) | Move outside project (user decision); `START.bat` recreates on demand | **1,462.54 MB** |
| `releases/` | 1,193.85 MB | 1 | `AITMS_Portable_Test.zip` (1,193.85 MB) | Delete truncated/invalid test ZIP (no central directory) | **1,193.85 MB** |
| `models/` | 64.41 MB | 8 | `random_forest__congestion_index.joblib` (23.11 MB), `random_forest__vehicle_count.joblib` (23.11 MB), `yolov8n.pt` (6.25 MB) | **Preserve** — required model weights/artifacts | 0 MB |
| `tests/` | 4.83 MB | 31 | 10 detection screenshots + 1 verification PNG (4.69 MB) | Preserve test code; screenshots listed for manual review | 0 MB |
| `backend/` | 3.13 MB | 284 | `openh264-2.7.0-win64.dll` (0.93 MB), `__pycache__` bytecode (1.92 MB) | Clean `__pycache__`; preserve all source, DLL, migrations | ~1.93 MB |
| `frontend/` | 0.77 MB | 26 | `chart.umd.js` (0.20 MB), `leaflet.js` (0.14 MB) | **Preserve** — all UI/CSS/JS/assets | 0 MB |
| `docs/` | 0.25 MB | 3 | `openapi_generated.json` (0.24 MB) | Preserve / manual review | 0 MB |
| `__pycache__/` + `.pytest_cache/` | 0.17 MB | 14 | `vehicle_detection.cpython-314.pyc` (0.09 MB) | Regenerable bytecode/caches | 0.17 MB |
| Root `.py`, `.bat`, `.dll`, docs | ~1.2 MB | ~25 | `openh264-2.7.0-win64.dll` (0.93 MB), `CHANGES.md` (0.06 MB), `fix.patch` (0.03 MB) | **Preserve** — source, startup scripts, configs, required DLL | 0 MB |

### Duplicate / disposable media findings

- SHA-256 comparison of all 320 videos larger than 1 MB found **23 duplicate content groups**:
  - 105.22 MB annotated video duplicated 7 times across `logs/diag_speed_instrument_tmp_out*` and `data/uploads/processed/`
  - 9.43 MB source video duplicated 26 times; 17.51 MB source video duplicated 78 times; 7.59 MB duplicated 26 times; 7.25 MB duplicated 24 times; 5.04 MB duplicated 15 times
  - Multiple identical annotated outputs (63.97 MB × 13, 63.97 MB × 10, 63.33 MB × 4, etc.)
- All duplicates lived in `data/uploads/` and `data/logs/` and were removed together with their parent disposable data.
- 715 temporary OCR/diagnostic `.jpg` crops in `data/logs/` and 319 OCR track crops in `data/uploads/processed/crops/` were confirmed disposable (referenced only by cleared detection/challan records).
- No `.tmp`/`.temp` files were present. No `outputs/` directory was present.
- `data/aitms.db` was a 0-byte stray empty SQLite file; `traffic_management.db-wal`/`-shm` were WAL sidecars.

---

## 3. Phase 2 — Database Cleanup

### Databases inspected

| Database | Before | Tables | Action |
|---|---:|---:|---|
| `data/database/traffic_management.db` | 8,417,280 B | 29 | Backed up, all application records deleted, `VACUUM`; now 397,312 B |
| `data/aitms.db` | 0 B | 0 | 0-byte stray file deleted |
| `data/backups/traffic_management_20261201_140159.db` | 1,695,744 B | 21 | Preserved untouched (historical backup) |

### Verified backup created first

`data/backups/storage_cleanup_20261225_231740/traffic_management.db`

- Created via SQLite online backup API from the live WAL-mode database.
- `PRAGMA integrity_check` = `ok` on both source and backup; **all 29 tables, 61 indexes, schemas and per-table row counts verified identical** (`traffic_records`: 4,433; `vehicle_detections`: 97; `challans`: 127; `algorithm_results`: 353; `users`: 6; etc.).
- Standalone checkpointed file hash: `f5b37242da71b8e5c2b3dadc7e003dcf4c681cf1e70695829d0894e33aa704eb` (differs from WAL-mode source hash by design).
- Manifest of all deleted files (path, bytes, SHA-256, reason): `data/backups/storage_cleanup_20261225_231740/deleted_files_manifest.tsv`.
- Verification note: `data/backups/storage_cleanup_20261225_231740/backup_verification.txt`.

### Table record counts before / after

| Table | Before | After | Table | Before | After |
|---|---:|---:|---|---:|---:|
| administrator_notes | 1 | 0 | recommendations | 18 | 0 |
| alembic_version | 1 | **1*** | roads | 0 | 0 |
| algorithm_results | 353 | 0 | roles | 3 | 0 |
| app_settings | 12 | 0 | signal_optimization_results | 0 | 0 |
| camera_presets | 2 | 0 | signal_phases | 16 | 0 |
| challan_settings | 1 | 0 | signal_plan_phases | 0 | 0 |
| challans | 127 | 0 | signal_plans | 0 | 0 |
| custom_maps | 1 | 0 | signal_recommendations | 34 | 0 |
| emergency_events | 0 | 0 | signal_settings | 6 | 0 |
| emergency_routes | 0 | 0 | system_logs | 0 | 0 |
| incidents | 3 | 0 | traffic_predictions | 1 | 0 |
| intersections | 6 | 0 | traffic_records | 4,433 | 0 |
| map_edges | 50 | 0 | traffic_signals | 4 | 0 |
| map_nodes | 20 | 0 | users | 6 | 0 |
| | | | vehicle_detections | 97 | 0 |

`*` `alembic_version` retains the single migration head stamp `f5a6b7c8d9e0` — migration metadata required by `ensure_schema()` / Alembic, not application data. All 28 application tables are empty.

- **BLOB fields:** none (0 BLOB columns across all 29 tables). Largest text/JSON payload was `vehicle_detections.result_json` (6.29 MB total, max single cell 354,072 bytes) — cleared.
- **Media references:** 97 `vehicle_detections.stored_path`/`processed_path` and 127 `challans` image/video URL references all pointed at `data/uploads/` files; those DB rows and all referenced media were removed consistently, leaving no broken references.
- Foreign keys were disabled during ordered child→parent deletion and re-enabled with `PRAGMA foreign_key_check` returning `[]` (no violations).
- `sqlite_sequence` was not present (SQLAlchemy Integer PKs without explicit SQLite `AUTOINCREMENT` sequence table); primary keys and autoincrement behavior remain intact.
- `VACUUM` executed after the verified backup: fragmentation eliminated (`freelist_count` 1,958 → **0**, page count 2,055 → 97).

---

## 4. Phase 3 — Files Deleted / Cleaned

Full per-file SHA-256 record: `data/backups/storage_cleanup_20261225_231740/deleted_files_manifest.tsv`.

| Target | Files | MB | Reason |
|---|---:|---:|---|
| `data/uploads/` | 695 | 8,127.38 | Uploaded test videos, processed annotated videos, OCR crops, evidence PNGs |
| `releases/AITMS_Portable_Test.zip` | 1 | 1,193.85 | Invalid/truncated ZIP (no central directory), abandoned portable test artifact (user approved) |
| `data/logs/` | 775 | 338.92 | `diag_speed_*tmp_out*` videos/crops, speed diagnostic JSON, temporary regression/e2e/supervisor logs |
| `data/cache/` | 16 | 51.20 | Regenerable Overpass road-graph cache |
| `__pycache__`, `.pytest_cache`, `backend/**/__pycache__`, `scripts/**/__pycache__`, `tests/**/__pycache__` | 215 | 1.91 | Regenerable Python/pytest bytecode caches |
| `backend/logs/crash.log` | 1 | 0.00 | Empty crash log |
| `data/aitms.db`, `*.db-wal`, `*.db-shm` | 3 | 0.00 | Stray 0-byte DB and SQLite WAL sidecars |
| `.venv/` | 40,327 | 1,462.54 | Moved (not deleted) to temp backup outside project, per user decision |

Directories cleaned: `data/uploads/` and subdirectories (`processed/`, `processed/crops/`), `data/logs/` and three `diag_speed_*tmp_out*/` trees, `data/cache/overpass/`, `releases/` (now empty), all project `__pycache__` and `.pytest_cache` directories.

---

## 5. Phase 4 — Important Components Preserved

- **All Python source files** (112 `.py` files): `backend/app/**`, `vehicle_detection.py`, `detection_runner.py`, `detection_worker.py`, `anpr.py`, `run_supervised.py`, `scripts/**`, `tests/**`.
- **FastAPI application & API routes** (19 routes), authentication/JWT, security config.
- **Frontend** HTML/CSS/JS, vendor libraries, fonts, UI design and layouts (`frontend/` 26 files).
- **YOLO / OCR / prediction models** (`models/` 64.41 MB): `yolov8n.pt`, `yolo_safedrive.pt`, `helmet_best.pt`, both random-forest joblib artifacts, `metadata.json`, linear-regression joblib artifacts. No weights compressed or altered.
- **Required DLLs:** `openh264-2.7.0-win64.dll` in root and `backend/`.
- **Configuration/startup:** `requirements.txt`, `requirements-lock.txt`, `.env.example`, `alembic.ini`, `START.bat`, `setup.bat`, `run.bat`, `repair.bat`, `build_portable_release.bat`, `.python-version`, `.gitignore`.
- **Database schema/migrations/initialization:** `backend/migrations/**`, `scripts/init_database.py`, `backend/app/services/migrations.py`, `data/database/traffic_management.db` (29 tables, 61 indexes), `data/maps/default_city_map.json`.
- **Algorithms:** BFS, DFS, UCS, Dijkstra, Greedy, A*, ByteTrack/tracking, speed calibration, violation detection, challan/PDF/QR code generation — all untouched.
- **Documentation/reporting:** `README.md`, `CHANGES.md`, `CLEANUP_REPORT.md`, `tests/README.md`, `docs/openapi_generated.json`, plus all 15 `data/backups/` folders (user chose to keep backups).

**Important behavioral note (unchanged by design):** `backend/app/main.py` auto-seeds demonstration data on startup when `users` is empty and `AITMS_SEED_DEMO_DATA` is not disabled (default `true` in development). Starting `START.bat` with default settings will therefore repopulate demo records. Verification below used `AITMS_SEED_DEMO_DATA=false` and an isolated `AITMS_DATA_DIR` so the cleaned live database stayed empty.

---

## 6. Phase 5 — Storage Optimization

- Duplicate media eliminated (23 SHA-256 duplicate groups) via removal of disposable `uploads/` and `logs/` data.
- Temporary diagnostic outputs, extracted frames, OCR crops and logs purged.
- Regenerable caches purged (`.venv` bytecode, project `__pycache__`, `.pytest_cache`, Overpass road-graph cache).
- SQLite `VACUUM` performed **after** the verified backup; `freelist_count` = 0, database 8.03 MB → 0.38 MB.
- Large files now living outside the project: `.venv` staged at `C:\Users\Abdullah Awais\AppData\Local\Temp\opencode\aitms_venv_backup` (1,462.54 MB). `START.bat` checks for `.venv` and recreates/repairs it with `requirements-lock.txt` + `requirements.txt` if absent; to restore instantly without reinstall, move that folder back to `C:\Projects\AI-Traffic-Management-System\.venv`.
- No model weights were compressed, modified, or removed; no dependencies or accuracy settings were changed.

---

## 7. Phase 6 — Final Verification (Executed)

No application was running on port 8000 before or after cleanup; port 8000 was left untouched. All startup tests used isolated port **8019** and an isolated `AITMS_DATA_DIR`, and all test server process trees were terminated afterward.

| Check | Method | Result |
|---|---|---|
| Project structure intact | Recursive listing | **PASS** — 382 files, 95.84 MB (incl. this report); all core directories/files present |
| Essential files present | 35 critical paths checked | **PASS** — 0 missing (models, DLLs, configs, scripts, schema, startup, frontend) |
| Python sources compile | `compile()` over all 112 non-backup `.py` files | **PASS** — 111 OK; 1 pre-existing syntax error in legacy `tests/scripts/verify_ai.py` line 70 (untouched) |
| FastAPI import | `from app.main import app` with staged venv | **PASS** — 19 routes |
| SQLite tables exist | `sqlite_master` | **PASS** — 29 tables, 61 indexes |
| SQLite tables empty | Per-table `COUNT(*)` | **PASS** — all 28 application tables empty; only `alembic_version` retains migration head |
| DB integrity / FKs | `PRAGMA integrity_check`, `foreign_key_check`, `freelist_count` | **PASS** — `ok`, `[]`, `0` |
| DB accepts new records | Insert + delete test on all 28 application tables inside a rolled-back transaction | **PASS** — all 28 tables accepted inserts and deletes; rollback restored empty state |
| Backup valid | `PRAGMA integrity_check` + row counts on backup DB | **PASS** — `ok`, 29 tables, 4,433 traffic records, 97 detections, 127 challans recoverable |
| FastAPI startup | `run_supervised.py --port 8019` (isolated data dir) | **PASS** — `/api/health` 200 `{"status":"ok","database":"ok",...}` |
| Frontend pages / assets | HTTP GET on isolated port | **PASS** — `/` 200, `/login` 200, `/assets/js/app.js` 200, `/assets/css/styles.css` 200, `/docs` 200, `/openapi.json` 200, `/api/routes/algorithms` 200 |
| Required models present | Size/existence checks | **PASS** — all 3 YOLO/helmet weights (18.18 MB) + prediction joblibs (46.22 MB) |
| Dependencies intact | Imports via staged venv | **PASS** — FastAPI, SQLAlchemy, Alembic, YOLO, OpenCV, OCR, JWT, Uvicorn all import |
| Startup script | `START.bat` token/static check | **PASS** — all referenced paths present; script auto-creates `.venv` if missing |
| Port 8000 untouched | `Get-NetTCPConnection` | **PASS** — no listener touched |

---

## 8. Files Recommended for Manual Review (Preserved)

| Item | Size | Reason |
|---|---:|---|
| `data/backups/` (15 folders, incl. new `storage_cleanup_20261225_231740/`) | 22.41 MB | User chose to keep all backups. New folder contains verified pre-cleanup DB, manifest and verification note. Older 14 snapshots can be pruned later if no longer needed. |
| `C:\Users\Abdullah Awais\AppData\Local\Temp\opencode\aitms_venv_backup` | 1,462.54 MB | Relocated `.venv` kept until verification is complete; move back for instant startup or delete after confirming `START.bat` reinstall works. |
| `tests/reports/screenshots/` (11 old PNGs) | 4.69 MB | Historical UI verification screenshots, no runtime references; kept as test evidence. |
| `docs/openapi_generated.json` | 0.24 MB | Generated Swagger spec; harmless, potentially useful. |
| `docs/archive/START_bat_backup.bat`, `start_bat_minimal.bat` | 0.01 MB | Legacy batch backups. |
| `releases/` (empty directory) | 0 MB | Kept so `build_portable_release.bat` has its output folder. |
| `tests/temporary/tmp_patch_traffic.py`, `tests/benchmarks/*`, `backend/_tmp_progress_smoke*.py`, `backend/timing_*.py`, `fix.patch`, root duplicate `.py` files | ~0.10 MB | Development artifacts / documented root script copies; protected as source files. |
| `models/prediction/*` | 46.22 MB | Large prediction artifacts; kept as required model dependencies. |
| `F:\2nd Semester\AI-Traffic-Management-System` | 9,808.12 MB | Unrelated mirror copy outside the target project; inspected read-only only, **not modified or deleted**. Contains identical historical uploads/DB if any pre-cleanup media needs recovery. |

---

## 9. Recovery

- **Database:** copy `data/backups/storage_cleanup_20261225_231740/traffic_management.db` over `data/database/traffic_management.db`.
- **Deleted media/files:** every removed path, byte count and SHA-256 is listed in `data/backups/storage_cleanup_20261225_231740/deleted_files_manifest.tsv`; historical copies of most media also exist in the `F:\2nd Semester\AI-Traffic-Management-System` mirror.
- **Virtual environment:** move `C:\Users\Abdullah Awais\AppData\Local\Temp\opencode\aitms_venv_backup` back to `C:\Projects\AI-Traffic-Management-System\.venv`, or run `START.bat` to recreate it.
