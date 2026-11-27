"""Measure end-to-end job and pipeline time for an authorized local document."""

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import httpx

MODEL_FILENAMES = (
    "ch_PP-OCRv4_det_infer.onnx",
    "ch_PP-OCRv4_rec_infer.onnx",
    "ch_ppocr_mobile_v2.0_cls_infer.onnx",
)


def _package_version(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as document:
        for chunk in iter(lambda: document.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _model_hashes() -> dict[str, str]:
    external_dir = Path(os.environ.get("OCR_MODEL_DIR", "models"))
    external_paths = [external_dir / filename for filename in MODEL_FILENAMES]
    if all(path.is_file() for path in external_paths):
        model_paths = external_paths
    else:
        spec = importlib.util.find_spec("rapidocr_onnxruntime")
        package_dir = Path(spec.origin).parent if spec and spec.origin else None
        bundled_paths = (
            [package_dir / "models" / filename for filename in MODEL_FILENAMES]
            if package_dir
            else []
        )
        model_paths = [path for path in bundled_paths if path.is_file()]
    return {path.name: _sha256(path) for path in model_paths}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("document", type=Path)
    parser.add_argument("--iterations", type=int, default=1)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--poll-interval", type=float, default=0.25)
    args = parser.parse_args()
    if not args.document.is_file():
        raise SystemExit("document not found")
    if args.iterations < 1 or args.timeout <= 0 or args.poll_interval <= 0:
        raise SystemExit("iterations, timeout, and poll interval must be positive")

    measurements = []
    with httpx.Client(timeout=args.timeout) as client:
        for iteration in range(1, args.iterations + 1):
            started = time.perf_counter()
            with args.document.open("rb") as stream:
                response = client.post(
                    f"{args.url.rstrip('/')}/v1/ocr",
                    files={"file": (args.document.name, stream)},
                    data={"engine": "rapidocr", "language": "auto", "output_format": "json"},
                )
            response.raise_for_status()
            job_id = response.json()["job_id"]
            deadline = started + args.timeout
            while True:
                status_response = client.get(f"{args.url.rstrip('/')}/v1/jobs/{job_id}")
                status_response.raise_for_status()
                job = status_response.json()
                if job["status"] not in {"QUEUED", "PROCESSING"}:
                    break
                if time.perf_counter() >= deadline:
                    raise SystemExit(f"job {job_id} exceeded benchmark timeout")
                time.sleep(args.poll_interval)
            if job["status"] != "COMPLETED":
                raise SystemExit(
                    f"job {job_id} ended with status {job['status']} "
                    f"({job.get('error_code') or 'no error code'})"
                )
            result_response = client.get(
                f"{args.url.rstrip('/')}/v1/jobs/{job_id}/result"
            )
            result_response.raise_for_status()
            result = result_response.json()
            measurements.append({
                "iteration": iteration,
                "job_elapsed_seconds": round(time.perf_counter() - started, 6),
                "pipeline_elapsed_ms": result["processing"]["elapsed_ms"],
                "pages_processed": len(result["pages"]),
                "page_methods": [page["method"] for page in result["pages"]],
                "status": job["status"],
            })

    print(json.dumps({
        "document_sha256": _sha256(args.document),
        "document_bytes": args.document.stat().st_size,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "logical_cpu_count": os.cpu_count(),
            "rapidocr_onnxruntime": _package_version("rapidocr-onnxruntime"),
            "onnxruntime": _package_version("onnxruntime"),
            "model_sha256": _model_hashes(),
        },
        "iterations": measurements,
        "note": (
            "The first iteration includes lazy model initialization only if the service "
            "had not already initialized its engine. Results are measurements, not "
            "accuracy claims; provide hardware and corpus context when publishing them."
        ),
    }, indent=2))


if __name__ == "__main__":
    main()
