# AITMS Organizational Cleanup Report

**Date:** 2026-12-24
**Scope:** Conservative organizational cleanup of `C:\Projects\AI-Traffic-Management-System` — redundant/temporary files removed, testing resources organized, Markdown documentation consolidated into `README.md`, with **zero changes to application functionality, source logic, test logic, database contents, or configuration**.

---

## 1. Backup & Recoverability (Created First)

- **Timestamped cleanup backup:** `data/backups/cleanup_20261224_225810/`
- **Never overwrote any existing backup:** directory name generated with `yyyyMMdd_HHmmss` plus collision counter; all 14 pre-existing `data/backups/*` folders untouched.
- **Contents:** byte-exact copies of every removed file, every moved file/directory, plus pre-cleanup `README.md` and `CHANGES.md`.
- **Verification:** SHA-256 hash of every removed file (and file-count of every moved directory) compared between source and backup **before** any deletion or move; manifest at `data/backups/cleanup_20261224_225810/backup_manifest.txt`.
- **Recovery:** restore any file from the matching relative path under the backup folder; all deletions are reversible.

---

## 2. Inspected (Reference & Dependency Checks)

- Full project inventory excluding `.venv` and `offline_packages` (~2,016 non-venv files, mostly bulk media/logs under `data/uploads/` and `data/logs/`).
- Full Markdown inventory: 25 `.md` files before cleanup (excluding `.venv`), including `README.md`, `CHANGES.md` + 5 `.bak*` snapshots, 10 `docs/documentation/audit/*.md`, `docs/documentation/PROJECT_TECHNICAL_AUDIT.md`, 5 `docs/archive/*.md` reports, 2 `.pytest_cache/README.md`, and 7 `data/backups/**/backup*_CHANGES.md`.
- Scanned all non-venv, non-`offline_packages`, non-`data/uploads|logs|backups` sources (`.py`, `.bat`, `.js`, `.html`, `.css`, `.ini`, `.json`, `.txt`, `.md`) for every removal/move candidate name and relative path.
- Verified startup/config: `START.bat`, `setup.bat`, `run.bat`, `repair.bat`, `build_portable_release.bat`, `backend/app/core/paths.py`, `backend/app/core/config.py`, `backend/run_supervised.py`, `.env.example`, `requirements*.txt`, `alembic.ini`.
- Verified root DLL is **required**: `backend/app/services/detection_runner.py:213` and `detection_worker.py:52` load `paths.PROJECT_ROOT / "openh264-2.7.0-win64.dll"`; both root and `backend/` copies kept.
- Verified `backend/diagnose_imports.py` is referenced in `backend/run_supervised.py:266` (and root `run_supervised.py:81`) → kept.
- Verified `fix.patch` is referenced throughout `CHANGES.md` → kept.
- Verified `tests/test_algos*.py` / `test_edge_cases.py` use `Path(__file__).resolve().parents[1]`; `scripts/verification/*.py` use `parents[2]`; `run_tests.py` (later moved to `tests/scripts/run_tests.py` with cwd still project root) uses cwd-relative `'backend'` and root `.bat` paths → test logic left untouched.
- Verified `docs/screenshots` had no application/code references (only in removed audit docs).
- Baseline before cleanup: `pytest backend/tests -q` → 43 passed; `compileall` → only pre-existing syntax error in `scripts/verification/verify_ai.py`.

---

## 3. Removed (76 files + 2 pytest cache directories)

All removed items are recorded with original path and SHA-256 in `backup_manifest.txt` and are recoverable from `data/backups/cleanup_20261224_225810/`.

| Category | Count | Original paths / pattern | Reason | Reference check |
|---|---:|---|---|---|
| Redundant `.bak*` snapshots | 54 | `backend/app/ai/vehicle_detection.py.bak6..bak24` + `.bak_*`; `backend/app/api/traffic.py.bak_*`; `backend/app/services/detection_{runner,worker}.py.bak*`; `backend/tests/test_line_crossing.py.bak10..bak14`; `frontend/assets/js/app.js.bak7,bak8`; `frontend/assets/js/pages/detection.js.bak*`; `frontend/index.html.bak7,bak8`; `CHANGES.md.bak6,bak7,bak8,bak10,bak11`; `fix.patch.bak10` | Superseded incremental developer snapshots; formal timestamped backups already exist under `data/backups/` | No code/config/HTML references; only historical mentions in `CHANGES.md` |
| Draft patch files | 2 | `_d_detection.patch`, `_d_index.patch` | One-off diff drafts; `fix.patch` (verified, referenced) kept | 0 references |
| Temp debug logs / pid | 4 | `vd_200.log`, `vd_500.log`, `vd_500b.log`, `vd_500.pid` | One-off profiling artifacts | 0 references |
| Generated tree dump | 1 | `docs/archive/tree_structure.txt` (2,131,856 B; mostly `.venv` listing) | Stale generated dump | 0 references |
| Outdated / duplicate Markdown | 16 | `docs/archive/{FINAL_PROJECT_STATUS_REPORT,INDEPENDENT_VERIFICATION_REPORT,LOGIN_API_ERROR_INVESTIGATION,START_BAT_FINAL_FIX_REPORT,STEP37_START_BAT_FIX_REPORT}.md`; `docs/documentation/PROJECT_TECHNICAL_AUDIT.md`; `docs/documentation/audit/01..10-*.md` | Outdated/historical reports (described 16 frontend pages, 22 tables and modules whose source is absent); unique technical details incorporated into `README.md` | Referenced only among themselves or in `PROJECT_TECHNICAL_AUDIT.md` |
| Regenerable pytest caches | 2 dirs | `.pytest_cache/`, `backend/.pytest_cache/` (incl. 2 auto-generated `README.md` files) | Regenerated on next pytest run | No app references |
| Stale verification cache | 1 dir | `scripts/verification/__pycache__` (and now-empty `scripts/verification/`, `docs/archive/`, `docs/documentation/`) | Bytecode left after script move | No app references |

No database, DB backup, upload, processed video, detection result, crop, challan, QR code, useful log, model, dependency, `.venv`, `.env`, security config, user data, source `.py` file, or `.bat` file was deleted.

---

## 4. Moved (4 entries, no content or logic changes)

| Original path | Destination | Reason | Reference / path check | Backup |
|---|---|---|---|---|
| `scripts/verification/list_routes.py` | `tests/scripts/list_routes.py` | Group manual verification utilities with testing resources | `parents[2]` still resolves to project root; 0 code/config refs | Yes (SHA-256 verified) |
| `scripts/verification/verify_ai.py` | `tests/scripts/verify_ai.py` | Same | `parents[2]` unchanged; pre-existing syntax error untouched | Yes |
| `scripts/verification/verify_map.py` | `tests/scripts/verify_map.py` | Same | `parents[2]` unchanged; 0 code/config refs | Yes |
| `docs/screenshots/` (10 detection PNGs + `verification/verification_login.png`) | `tests/reports/screenshots/` | Historical verification evidence belongs with testing reports | 0 application/code refs; only in removed audit `06-frontend.md` | Yes (file count verified) |

---

## 5. Markdown Consolidation

**Primary documentation (17 numbered sections):** `README.md` — overview, features/status, tech stack, quick start, configuration, final directory structure, database/migrations, REST API, auth/security, routing algorithms, AI/CV modules, detection/speed/challans, models/data, testing, deployment/portability, backup/change history, troubleshooting/known issues/credits.

**Unique technical information preserved in `README.md`:**
- Live DB schema (29 tables), Alembic versions, API router/endpoint inventory, environment variables.
- Six algorithm modules, cost formulas and heuristic; YOLO/ByteTrack/ANPR/helmet/seatbelt/wrong-way details and honest limitations; prediction artifact metrics.
- Calibration/line-crossing/speed/challan behavior, cache-busting and H.264/OpenH264 requirement.
- PyJWT-vs-`jwt` login incident, `START.bat` fixes, requirements-file defects, supervisor health-probe/Ctrl+C behavior.
- Notable dated fixes from `CHANGES.md` (Dec 2026) with pointer to the full log.

**Retained Markdown (legitimate, non-duplicate):**
- `CHANGES.md` — 65 KB dated change log with unique detailed fix history; history reviewed and summarized in `README.md`, original preserved for full detail.
- `tests/README.md` — new test organization and commands guide.
- `CLEANUP_REPORT.md` — this change-control record.
- `data/backups/**/backup*_CHANGES.md` (7 files) — historical snapshots inside protected `data/backups/`, untouched.

Markdown files outside `data/`: **4** (`README.md`, `CHANGES.md`, `tests/README.md`, `CLEANUP_REPORT.md`). `.pytest_cache/README.md` auto-generated files removed with their caches.

---

## 6. Testing Changes

- **Active pytest suite `backend/tests/` preserved untouched** (pytest discovery depends on it).
- `tests/test_algos.py`, `tests/test_algos2.py`, `tests/test_edge_cases.py` **kept at `tests/` root** — moving them would break `parents[1]` imports without editing test logic (prohibited). `test_algos.py` retains its known pre-existing fixture collection error (`Road RD-03 references unknown target J07`); not removed or altered.
- Verification utilities moved to `tests/scripts/` at identical depth; verification screenshots moved to `tests/reports/screenshots/`.
- Added `tests/README.md`. No duplicate test suites created; no test logic changed.

---

## 7. Retained (Protected / Uncertain — No Approval to Delete)

| Items | Reason |
|---|---|
| `data/database/traffic_management.db` (8,376,320 B), `data/aitms.db` (0 B) | Database files; never deleted or modified |
| `data/uploads/`, `data/logs/`, `data/backups/`, `data/cache/`, `data/maps/`, `data/samples/` | User/runtime data, logs, evidence, existing backups |
| `models/yolo/yolov8n.pt`, `models/helmet_best.pt`, `models/yolo_safedrive.pt`, `models/prediction/*` | YOLO/OCR/prediction models and artifacts |
| `.venv/`, `offline_packages/`, `releases/AITMS_Portable_Test.zip` | Dependencies and release artifacts |
| `.env.example`, `requirements.txt`, `requirements-lock.txt`, `alembic.ini`, `START.bat`, `setup.bat`, `run.bat`, `repair.bat`, `build_portable_release.bat` | Configuration, startup and deployment files |
| `openh264-2.7.0-win64.dll` (root and `backend/`) | Both required by `detection_runner.py` / `detection_worker.py` |
| `fix.patch`, `CHANGES.md` | Referenced by `CHANGES.md`; detailed change history |
| `docs/openapi_generated.json` | Generated Swagger spec; harmless and potentially useful |

### Uncertain / retained pending explicit approval (existing source files)

Root `.py` files are protected by the "no deletion of existing source files without explicit approval" rule. They were inspected and found unreferenced by active code/config, but **kept**:

- Root duplicates/older versions: `anpr.py`, `detection_runner.py`, `detection_worker.py`, `vehicle_detection.py`, `run_supervised.py` (`anpr.py`, `vehicle_detection.py`, `run_supervised.py` differ from their `backend/` counterparts; `detection_runner.py`, `detection_worker.py` are byte-identical copies).
- Root one-off debug/timing/patch scripts (subsequently organized under `tests/` on 2026-12-24 with hash-verified backup `data/backups/root_py_organization_20261224_234503/` and no content changes): `tests/benchmarks/{profile_det_tmp.py,timing_100.py,timing_probe_final.py}`, `tests/temporary/tmp_patch_traffic.py`, `tests/scripts/run_tests.py`.
- Backend one-off debug/timing scripts: `backend/_tmp_progress_smoke.py`, `backend/_tmp_progress_smoke2.py`, `backend/timing_100b.py`, `backend/timing_200b.py`, `backend/timing_500b.py`, `backend/timing_500b2.py`. `backend/diagnose_imports.py` is **actively referenced** by `run_supervised.py` and must stay.
- `docs/archive/START_bat_backup.bat`, `docs/archive/start_bat_minimal.bat` (existing backup/batch source files; tiny, kept conservatively).

All of these are included in the timestamped backup if later approved for removal.

---

## 8. Final Verification (Actually Executed)

| Check | Command / method | Result |
|---|---|---|
| Python compilation | `py_compile` over all non-venv `.py` files | **111 compiled OK**, 1 pre-existing failure: `tests/scripts/verify_ai.py` line 70 (`scalars(self, *a): return 0`) — untouched legacy utility |
| Active pytest suite | `.venv\Scripts\python.exe -m pytest backend/tests -q` | **43 passed, 6 warnings** (pre-existing Starlette/httpx + `datetime.utcnow()` deprecations) |
| Backend imports | `app.main:app`, `core.paths/config`, `ai.*`, `services.*`, `algorithms.registry` | **OK** |
| Isolated startup | `backend/run_supervised.py --port 8013` (port 8000 was free beforehand and left untouched) | `/api/health` HTTP 200 `{"status":"ok","database":"ok",...}`; `/` 200, `/login` 200, `/assets/js/app.js` 200, `/api/routes/algorithms` 200; test-owned process tree terminated afterward |
| DB read-only connectivity | `sqlite3` `mode=ro` on `data/database/traffic_management.db` | OK, 8,376,320 B, 29 tables; no writes performed |
| Frontend assets | Static reference scan across `frontend/**/*.{html,js,css}` | 8 page modules and vendor assets present; no missing assets |
| START.bat static check | Required files referenced by `START.bat` | `requirements-lock.txt`, `requirements.txt`, `data\database\traffic_management.db`, `frontend\index.html`, `backend\run_supervised.py`, `.venv\Scripts\python.exe` all present |
| Models & critical dirs | Existence/size checks | YOLO, helmet, seatbelt models, both OpenH264 DLLs, `backend/tests/`, `tests/scripts/`, `tests/reports/screenshots/`, `data/*`, cleanup backup all present |
| No misplaced files | Scans for `.bak*`, stale paths, Markdown count | 0 leftover `.bak*` outside `data/`; 0 active stale references to removed paths; 4 primary Markdown files outside `data/` |
| Backup integrity | SHA-256 manifest verified before execution | All 76 removed files + 4 moved entries recoverable at `data/backups/cleanup_20261224_225810/` |

**Conclusion:** the project remains functional with identical application behavior; all cleanup actions are documented and reversible.
