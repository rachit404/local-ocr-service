# Changelog

All notable project changes should be recorded here.

The format is inspired by Keep a Changelog. Versions should follow Semantic Versioning once releases begin.

## [Unreleased]

### Added
- Initial project specification.
- Initial architecture and development guidelines.
- Initial security and privacy policy.
- FastAPI application with localhost health and engine discovery endpoints.
- Pydantic environment configuration and privacy-safe logging.
- SQLite job persistence foundation and bounded asynchronous worker.
- RapidOCR and optional Tesseract engine adapters.
- PDF/image routing, native text extraction, OCR normalization and exports.
- REST OCR, batch, job status, result and deletion endpoints.
- Dockerfile, Compose configuration and Windows deployment instructions.
- Built-in Jinja2/HTML dashboard served directly by FastAPI.
- Docker listens on the container interface while publishing only on host loopback.
- Added lifecycle hardening for bounded jobs, cancellation, progress, recovery and retention.
- Added PDF page-range support, original-preserving searchable output and local previews.
- Added getting-started commands for Windows terminal and Docker Compose.
- Added loopback-origin checks for browser state-changing requests while keeping CORS disabled.
- Corrected startup progress reporting and engine/language capability presentation.
- Pinned RapidOCR 1.4.4 and verified PP-OCRv4 hashes against official RapidOCR model records.
- Isolated RapidOCR in a reusable worker process with enforceable timeout, cancellation, and shutdown cleanup.
- Removed bundled ONNX model files from Docker image output and documented the required verified model mount.
- Updated the benchmark harness to await completion and report measured job/pipeline timings with runtime and model metadata.

### Planned
- Representative authorized-corpus accuracy and memory benchmarks.
- Docker image build and runtime verification on a machine with a Docker daemon.

## [1.0.0] - Not released

V1 will be recorded here only after all acceptance criteria in `MICROSERVICE_OCR.md` have been verified.
