"""Offline benchmark harness for authorized synthetic documents."""
import argparse
import json
import time
from pathlib import Path

import httpx


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("document", type=Path)
    parser.add_argument("--iterations", type=int, default=1)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    if not args.document.is_file():
        raise SystemExit("document not found")
    started = time.perf_counter()
    for _ in range(args.iterations):
        with args.document.open("rb") as stream:
            response = httpx.post(
                f"{args.url}/v1/ocr",
                files={"file": (args.document.name, stream)},
                timeout=1800,
            )
            response.raise_for_status()
    elapsed = time.perf_counter() - started
    print(json.dumps({
        "document": args.document.name,
        "iterations": args.iterations,
        "elapsed_seconds": round(elapsed, 6),
        "note": "No OCR timing is claimed; use this harness only with an actual processing request.",
    }, indent=2))


if __name__ == "__main__":
    main()
