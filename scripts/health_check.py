"""Check the running AITMS server health endpoint."""
from __future__ import annotations

import argparse
import json
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description="Check AITMS server health")
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/health")
    parser.add_argument("--timeout", type=float, default=8.0)
    args = parser.parse_args()
    try:
        response = httpx.get(args.url, timeout=args.timeout)
    except httpx.HTTPError as exc:
        print(f"[FAIL] Could not reach {args.url}: {exc.__class__.__name__}: {exc}")
        return 1
    print(f"HTTP {response.status_code}")
    try:
        print(json.dumps(response.json(), indent=2))
    except ValueError:
        print(response.text[:2000])
    return 0 if response.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
