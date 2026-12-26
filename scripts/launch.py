"""Launch the AITMS FastAPI server."""
from __future__ import annotations

import argparse
import sys
import threading
import time
import webbrowser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))


def _open_browser(url: str) -> None:
    time.sleep(2.5)
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001 - browser opening is best effort
        pass


def main() -> int:
    from app.core.config import settings

    parser = argparse.ArgumentParser(description="Start the AITMS server")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--log-level", default=settings.log_level.lower())
    args = parser.parse_args()

    import uvicorn

    url = f"http://{args.host if args.host != '0.0.0.0' else '127.0.0.1'}:{args.port}"
    print(f"Starting AITMS at {url}")
    print("Press Ctrl+C to stop the server.")
    if not args.no_browser and not args.reload:
        threading.Thread(target=_open_browser, args=(url,), daemon=True).start()

    try:
        uvicorn.run(
            "app.main:app",
            host=args.host,
            port=args.port,
            reload=args.reload,
            log_level=args.log_level,
        )
    except KeyboardInterrupt:
        print("\nAITMS stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
