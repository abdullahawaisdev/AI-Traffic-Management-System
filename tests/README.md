# AITMS Testing Resources

This directory organizes legacy test scripts, manual verification utilities and historical test evidence. **The active pytest suite remains in `backend/tests/`** because backend imports, fixtures and documented commands depend on that path; it was not relocated or modified.

## Layout

| Path | Contents | Notes |
|---|---|---|
| `backend/tests/` | Active pytest suite (`test_auth_login.py`, `test_challan.py`, `test_enhancements.py`, `test_line_crossing.py`, `test_overpass.py`, `test_overpass_cache.py`, `test_tracking.py`, `test_webster2.py`) | Preserved in place; run with the commands below |
| `tests/test_algos.py`, `tests/test_algos2.py`, `tests/test_edge_cases.py` | Legacy standalone algorithm/edge-case scripts | Kept at `tests/` root to preserve `Path(__file__).resolve().parents[1]` imports without editing test logic. `test_algos.py` has a known pre-existing collection error (`GraphValidationError: Road RD-03 references unknown target J07`); intentionally retained as historical regression evidence |
| `tests/scripts/` | `list_routes.py`, `verify_ai.py`, `verify_map.py`, `run_tests.py` | Manual verification utilities. The first three moved from `scripts/verification/` at identical depth so `parents[2]` resolves to the project root unchanged; `verify_ai.py` has a pre-existing syntax error (`scalars(self, *a): return 0`) and was not modified. `run_tests.py` is the legacy ad-hoc runner moved from root; run it **from the project root** (`.venv\Scripts\python.exe tests/scripts/run_tests.py`) because its `sys.path` and `.bat` checks are cwd-relative |
| `tests/benchmarks/` | `timing_100.py`, `timing_probe_final.py`, `profile_det_tmp.py` | One-off video-detection timing/profiling scripts moved from root; preserved unchanged |
| `tests/temporary/` | `tmp_patch_traffic.py` | One-off development patch script moved from root; preserves the historical edit to `backend/app/api/traffic.py` and is **not** intended for execution |
| `tests/reports/screenshots/` | Historical UI verification screenshots (`detection/`, `verification/verification_login.png`) | Moved from `docs/screenshots/`; preserved as regression evidence |

No duplicate test suites were created and no test logic was changed.

## Running Tests

Active backend suite (from project root):

```bat
.venv\Scripts\python.exe -m pytest backend/tests -q
```

Or from `backend/`:

```bat
cd backend
..\.venv\Scripts\python.exe -m pytest tests -q
```

Focused line-crossing tests:

```bat
.venv\Scripts\python.exe -m pytest backend/tests/test_line_crossing.py -q
```

> Running plain `pytest` from the project root will also collect the legacy `tests/test_algos.py` and hit its pre-existing fixture validation error. Use `pytest backend/tests -q` for the supported suite. Do not delete or alter legacy tests without explicit approval.

## Verification Scripts

- `tests/scripts/list_routes.py` — prints available routes from the backend app.
- `tests/scripts/verify_map.py` — manual map/graph verification helper.
- `tests/scripts/verify_ai.py` — manual AI verification helper (pre-existing syntax error; retained unchanged).

Run utility scripts from the project root with `.venv\Scripts\python.exe tests/scripts/<script>.py`. They are manual helpers, not automated pass/fail proof.

## Baseline Evidence

- Pre-cleanup baseline: `backend/tests` → **43 passed** (warnings: Starlette/httpx deprecation and `datetime.utcnow()` in `challan.py`).
- Final post-cleanup verification results are recorded in `CLEANUP_REPORT.md`.
