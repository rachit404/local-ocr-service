# Local OCR Service — Technical Specification

**Repository:** `local-ocr-service`
**Document version:** 1.0
**Status:** Project blueprint
**Primary target:** Windows laptop, 16 GB RAM, Intel Iris Xe iGPU, CPU-first inference
**Deployment target:** Local Windows service initially; Docker/Linux compatibility later

## 1. Project definition

Local OCR Service is a standalone, self-hosted OCR microservice. It accepts documents and images through a versioned REST API, selects an appropriate local extraction path, and returns standardized machine-readable results.

It is infrastructure, not a user-facing PDF editor or chatbot. Existing and future applications must be able to consume it without integrating individual OCR libraries themselves.

### Core principles

1. **Privacy first:** Document contents stay within the configured host.
2. **Local inference:** No cloud OCR, LLM, embedding or document-processing fallback.
3. **Engine independence:** OCR engines are replaceable behind adapters.
4. **CPU-first:** V1 must run without NVIDIA CUDA or a dedicated GPU.
5. **Application independence:** Consumers use a stable REST API.
6. **Bounded resources:** Large documents are processed incrementally.
7. **Honest results:** Preserve recognized text and uncertainty; never invent corrections.

## 2. Goals and non-goals

### V1 goals

- Extract existing text from digitally generated PDFs without unnecessary OCR.
- OCR scanned PDFs and supported image formats.
- Support page-level processing and page ranges.
- Return standardized text, bounding boxes and confidence values when available.
- Provide synchronous processing for small jobs and asynchronous jobs for larger documents.
- Offer JSON, TXT and Markdown output; searchable PDF is optional if implemented safely.
- Provide health, engine discovery, job status, result and deletion endpoints.
- Persist job metadata locally using SQLite.
- Offer native Windows execution and a CPU-only Docker deployment.
- Provide tests, API documentation and reproducible setup instructions.

### Out of scope for V1

- Cloud OCR or cloud AI providers.
- Public internet hosting or remote access by default.
- A web dashboard or end-user chat interface.
- LLM-based document interpretation or summarization.
- Unrestricted autonomous agents.
- Guaranteed handwriting recognition.
- Distributed processing or mandatory GPU inference.
- Multi-user authentication for public deployment.

## 3. Target hardware and constraints

Initial hardware: Windows 11, 16 GB LPDDR5 RAM, Intel CPU, Intel Iris Xe integrated graphics, no dedicated VRAM, NVMe SSD.

The actual CPU model must be detected and recorded in benchmark reports.

The service must:
- Work on CPU-only hardware.
- Avoid CUDA requirements.
- Render and process PDF pages incrementally.
- Limit worker concurrency and batch sizes.
- Avoid loading multiple large models simultaneously by default.
- Release intermediate images and tensors promptly.
- Make file size, page count, DPI, dimensions, timeouts and concurrency configurable.

Do not promise a fixed pages-per-minute rate before benchmarking this machine.

## 4. Recommended technology baseline

| Layer | Technology | Role |
|---|---|---|
| Language | Python 3.12 | Application |
| API | FastAPI | REST interface |
| Validation | Pydantic v2 | Request/response contracts |
| Primary OCR integration | RapidOCR | Lightweight ONNX-oriented OCR integration |
| Primary model family | Compatible PP-OCR artifacts | Detection and recognition |
| Inference | ONNX Runtime CPU | Baseline execution |
| Optional optimization | OpenVINO | Benchmark Intel acceleration |
| Fallback | Tesseract 5 | Independent OCR engine |
| PDF processing | PyMuPDF | Inspection, text extraction, rendering |
| Image processing | OpenCV + Pillow | Preprocessing and conversion |
| Persistence | SQLite + SQLAlchemy | Job metadata and state |
| Workers | Bounded in-process worker system | Asynchronous processing |
| Tests | Pytest | Automated verification |
| Packaging | Docker / Docker Compose | Optional deployment |

Use `pyproject.toml` and a lockfile as the preferred dependency source. A generated requirements file may be provided for compatibility.

ONNX Runtime and OpenVINO are alternative inference backends, not sequential mandatory layers. Benchmark both only where model/runtime compatibility is verified.

### Model version discipline

PP-OCRv6 Small is a candidate, not an assumed working dependency. Before adopting it, verify:
- Official model availability.
- Model artifact format.
- RapidOCR compatibility.
- Supported languages.
- License and redistribution terms.
- Actual CPU inference behavior.

If the selected v6 artifact is not compatible or reproducible, use a verified PP-OCRv5 artifact. Do not fabricate a conversion or compatibility path.

## 5. OCR engine strategy

### Primary: RapidOCR with verified PP-OCR artifacts

Expected capabilities, subject to the chosen model:
- Text detection and recognition.
- Bounding boxes.
- Confidence scores.
- Configured language support.
- CPU inference through a supported ONNX backend.

### Fallback: Tesseract 5

Use as an independently configurable alternative for:
- Printed text.
- Language-specific recognition.
- Alternative recognition of difficult pages.
- Benchmark comparison.

Tesseract must not be required if the user installs only the primary engine.

### Advanced: PaddleOCR-VL

Optional experimental engine for complex layouts, tables, formulas, charts and document structure. It must not load by default. Evaluate resource use and CPU feasibility before claiming support.

### Future: Unlimited-OCR-2

Keep an adapter extension point for future evaluation. Its model size and documented GPU-oriented serving requirements make it unsuitable as the default for the initial 16 GB CPU-first laptop deployment. Do not make it a V1 dependency.

### Adapter contract

Each engine adapter must provide:
- Initialization and readiness checks.
- Engine/model metadata and capabilities.
- Supported input types and languages.
- Page/image recognition.
- Configuration validation.
- Conversion to the common result schema.
- Clear error reporting.
- Resource cleanup.

API routes and consuming applications must not import model-specific classes.

## 6. Document processing pipeline

1. Receive and validate the input.
2. Generate a server-side job identifier and safe temporary filename.
3. Enforce file size, type, page count and image dimension limits.
4. Inspect PDF metadata and existing text layer.
5. Extract digital text where it is usable.
6. Render scanned pages individually at configurable DPI.
7. Apply optional, conservative preprocessing.
8. Select the requested/default OCR engine.
9. Process pages incrementally.
10. Normalize results to the common schema.
11. Record warnings and processing metadata.
12. Persist results according to retention policy.
13. Return or expose results through the API.
14. Clean temporary artifacts.

### Digital PDF extraction

Use PyMuPDF before OCR. Inspect extracted text, page count, page geometry and image coverage. A usable digital text layer should be extracted directly. Allow callers to explicitly request OCR where needed. Do not assume all PDFs are scanned.

### Rendering

Start with a configurable default around 200 DPI. Render one page or a small bounded batch at a time. Higher DPI can improve recognition but increases time and memory. Preserve original page numbering and page dimensions.

### Preprocessing

Make orientation correction, deskewing, grayscale, contrast enhancement, denoising, thresholding, resizing and border handling optional/configurable. Do not apply every operation blindly: aggressive preprocessing can destroy punctuation, decimal points and thin characters.

### Routing

- Usable digital PDF text: native extraction.
- Scanned PDF: primary OCR.
- Supported image: primary OCR.
- Explicit fallback or configured low-confidence condition: Tesseract.
- Complex layout: optional advanced parser.

Do not run all engines on every page by default. Confidence values from different engines are not directly comparable unless calibrated.

## 7. Standard result contract

Every engine must produce the same internal response model.

A document result should include:
- `job_id`
- `status`
- `source` metadata (safe filename, media type, size)
- `document` metadata (page count and dimensions where known)
- `processing` metadata (method, engine, model/version, timings)
- `pages`
- `warnings`
- `created_at` and `completed_at` where applicable

Each page should include:
- Original one-based page number.
- Width and height.
- Full extracted text.
- Ordered text blocks.
- Bounding boxes where available.
- Confidence values where available.
- Extraction method (`native_text` or `ocr`).
- Page-level warnings.

Each text block should include text, bounding box, confidence (nullable), block order and optional type if the engine provides it.

Document and coordinate conventions must be explicit. Prefer pixel coordinates relative to the rendered page and include rendered dimensions. Do not mix PDF points and image pixels without identifying the coordinate system.

### Accuracy preservation

Never silently:
- Change dates, account numbers, identifiers or financial values.
- Correct ambiguous characters.
- Invent missing words or table cells.
- Remove unusual-looking text.
- Claim semantic correctness.

Preserve raw recognized text. If a future normalization layer is added, retain the original and label normalized output separately.

### Output formats

- JSON: canonical machine-readable format.
- TXT: plain extracted text.
- Markdown: readable text representation; do not invent structure.
- Searchable PDF: optional V1 feature; text positioning and output fidelity must be tested.

Tables should only be represented as structured tables when the selected engine actually provides reliable structure. Otherwise return recognized text and a warning/limitation.

## 8. REST API

Base URL by default: `http://127.0.0.1:8000`

All public endpoints are versioned under `/v1`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | Service health and version |
| `GET /v1/engines` | Available engines, models and capabilities |
| `POST /v1/ocr` | Submit one document |
| `POST /v1/ocr/batch` | Submit multiple documents |
| `GET /v1/jobs/{job_id}` | Job status and progress |
| `GET /v1/jobs/{job_id}/result` | Retrieve canonical result/export |
| `DELETE /v1/jobs/{job_id}` | Delete job data |

### Request options

Where applicable, support engine, language, output format, page range, DPI and preprocessing configuration. Validate all options. Small jobs may be synchronous; large jobs must be asynchronous and return HTTP 202 with a job ID.

### HTTP behavior

- 200: completed synchronous request or successful retrieval.
- 202: asynchronous job accepted.
- 400: invalid request.
- 404: job not found.
- 413: upload too large.
- 415: unsupported media type.
- 422: schema/validation failure.
- 429: configured capacity/concurrency limit reached.
- 500: unexpected internal failure.
- 503: requested engine unavailable.

Errors must use a consistent structured schema and must not expose secrets, stack traces or sensitive absolute filesystem paths.

### API compatibility

- Maintain `/v1` compatibility.
- Document breaking changes.
- Keep engine-specific options namespaced or clearly documented.
- Provide OpenAPI documentation from FastAPI.
- Include example requests and responses.

## 9. Asynchronous jobs

Use a bounded local worker design in V1. Do not add Redis, Celery or RabbitMQ without a demonstrated requirement.

Initial job states:
- `QUEUED`
- `PROCESSING`
- `COMPLETED`
- `FAILED`
- `CANCELLED`
- `EXPIRED`

Requirements:
- Unique IDs.
- Validated state transitions.
- Persisted job metadata.
- Bounded concurrency.
- Incremental page processing.
- Safe error summaries.
- Restart recovery or explicit failed state.
- No duplicate execution where avoidable.
- Cancellation behavior documented.
- Worker failure must not corrupt job metadata.

SQLite is suitable for the initial single-instance service. Do not imply that this design is a distributed job queue.

## 10. Database and filesystem

Use SQLite for metadata, with SQLAlchemy.

Store only necessary metadata:
- Job ID, safe original filename, checksum, size and media type.
- Page count.
- Engine/model/version and configuration.
- Status and timestamps.
- Error summary.
- Result location and expiry.

Do not store extracted document text in logs or unnecessary metadata columns.

Use configurable, separate directories for:
- Incoming files.
- Temporary rendered pages.
- Results.
- Searchable PDFs.
- Logs.
- Backups.

Default retention:
- Delete rendered temporary pages after processing.
- Retain outputs only according to caller/configuration policy.
- Retain minimal job metadata for a configurable period.
- Support explicit deletion.
- Clean expired and orphaned files safely.

The data directory must be outside source control and must be relocatable through configuration.

## 11. Privacy and security

Privacy is a non-negotiable acceptance requirement.

### Network

- Bind to `127.0.0.1` by default.
- Never bind to `0.0.0.0` unless explicitly configured.
- Do not enable public hosting, tunnels or remote access by default.
- No external OCR/LLM/embedding APIs.
- No cloud fallback when local processing fails.
- No analytics, telemetry or automatic error reporting.
- Normal inference must not require internet access.

Model and dependency downloads are explicit setup/update operations. Pin versions where possible, use trusted sources and verify checksums when published.

### Upload security

Implement:
- Extension, MIME and file-signature checks.
- Configurable file size and page limits.
- Image dimension and pixel-count limits.
- Safe generated filenames.
- Path traversal prevention.
- Malformed file handling.
- Decompression-bomb protections where relevant.
- Upload and processing timeouts.
- Cleanup of partial uploads.
- No trust in client-supplied paths.

### Filesystem isolation

- Use dedicated storage directories.
- Do not grant unrestricted access to the user's home directory.
- Use least-privilege permissions.
- In Docker, run as non-root and mount only required directories.

### Logging

Log operational metadata such as job ID, status, engine, timings and safe error codes. Never log document text, full document contents, secrets or sensitive personal data.

### Meaning of privacy

Local inference prevents document transmission to a cloud OCR provider, but it does not by itself guarantee that the host is secure. OS permissions, malware, backups, logs, network configuration and consuming applications remain part of the security boundary. Document this honestly.

## 12. Deployment

### Native Windows

Primary development and initial usage path:
- User-created Python virtual environment.
- Installed and pinned Python dependencies.
- Explicitly installed OCR model artifacts.
- Tesseract installed separately if fallback is enabled.
- Local SQLite and storage directories.
- Localhost-only service.

The user will create and manage the Python environment manually. Development instructions must provide commands and dependency declarations, but must not assume an AI coding agent can or should create/activate the user's environment.

### Docker

Provide a CPU-only Dockerfile and Compose configuration:
- Non-root runtime user.
- Health check.
- Persistent data/model volumes.
- Configurable resource limits.
- No model weights baked into the image.
- No documents baked into the image.
- No GPU requirement.
- No external network dependency during inference.

Docker is an additional deployment option, not a prerequisite for Windows development.

## 13. Benchmarking

Benchmark before claiming speed or accuracy.

Measure:
- Character Error Rate (CER).
- Word Error Rate (WER).
- Table structure accuracy where applicable.
- Processing time per page and per document.
- Model cold-start time.
- Peak resident memory.
- CPU utilization.
- PDF rendering time.
- OCR inference time.
- End-to-end latency.

Create a test corpus with authorized or synthetic samples:

| Category | Suggested count |
|---|---:|
| Clean digital PDFs | 10 |
| Scanned PDFs | 10 |
| Low-quality scans | 5 |
| Financial statements | 10 |
| Multi-column documents | 5 |
| Hindi/English documents | 5 |
| Rotated/skewed documents | 5 |

Maintain manually verified ground truth. Do not commit confidential documents or personal data to GitHub. Use the same page resolution and preprocessing when comparing engines. Record hardware, model versions and settings with every benchmark.

## 14. Limitations

- OCR is probabilistic and cannot guarantee perfect transcription.
- Image quality, fonts, language, rotation and compression affect accuracy.
- Printed-text support does not imply handwriting support.
- Text recognition is not the same as table reconstruction.
- OCR does not understand financial or legal meaning.
- Confidence scores are model-specific and not necessarily calibrated.
- Complex vision-language models may be too slow or memory-intensive on the target laptop.
- Language support must be verified for the actual model artifact, not inferred from the framework.
- Searchable PDF output may not preserve the original document's visual appearance.
- Native PDF extraction can also produce reading-order issues on complex layouts.

The API and documentation must communicate warnings rather than silently presenting uncertain results as verified facts.

## 15. V1 acceptance criteria

V1 is acceptable only when:
1. The service starts natively on the target Windows machine.
2. Health and engine-discovery endpoints work.
3. A digital PDF uses native extraction when appropriate.
4. A scanned PDF can be OCR-processed.
5. Supported images can be OCR-processed.
6. Primary and fallback engines return the canonical schema.
7. Asynchronous jobs, status, results and deletion work.
8. Large documents are processed incrementally within configured limits.
9. Errors are structured and do not expose sensitive paths or stack traces.
10. No cloud OCR or telemetry is present.
11. Runtime binds to localhost by default.
12. Temporary files and retention rules work.
13. Automated tests pass.
14. Benchmark results and known limitations are documented.
15. Docker CPU deployment is verified if included in the V1 release scope.

See `ARCHITECTURE.md`, `DEVELOPMENT.md`, `SECURITY.md` and `CHANGELOG.md` for implementation and operational guidance.
