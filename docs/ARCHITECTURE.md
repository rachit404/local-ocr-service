# Architecture — Local OCR Service

## 1. Architectural objective

Build a modular, single-host OCR service whose public API remains stable while internal OCR engines and inference backends can change.

The first deployment is a Windows laptop running CPU inference. Docker/Linux support is a portability goal, not a reason to make Windows development dependent on containers.

## 2. Logical architecture

```text
Consuming applications
  pdf-craft / LocalMind / future clients
                 |
             HTTP REST
                 |
          FastAPI application
                 |
       Request validation & limits
                 |
             Job service
                 |
       Document inspection service
           /              \
   Digital PDF text      Scanned/image
      extraction              |
                         Engine router
                       /       |       \
                  RapidOCR  Tesseract  Advanced
                       \       |       /
                        Result normalizer
                                |
                       Result persistence
                                |
                         API result/export
```

## 3. Suggested source layout

```text
local-ocr-service/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── dependencies.py
│   │   ├── routes/
│   │   └── schemas/
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── errors.py
│   │   └── security.py
│   ├── domain/
│   │   ├── models.py
│   │   ├── enums.py
│   │   └── contracts.py
│   ├── engines/
│   │   ├── base.py
│   │   ├── registry.py
│   │   ├── rapidocr/
│   │   ├── tesseract/
│   │   └── advanced/
│   ├── services/
│   │   ├── document_inspector.py
│   │   ├── pdf_service.py
│   │   ├── image_service.py
│   │   ├── preprocessing.py
│   │   ├── routing.py
│   │   ├── job_service.py
│   │   └── result_service.py
│   ├── persistence/
│   │   ├── database.py
│   │   ├── models.py
│   │   └── repositories/
│   ├── workers/
│   └── storage/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   └── fixtures/
├── scripts/
├── docs/
├── data/                 # ignored by Git
├── models/               # ignored by Git
├── pyproject.toml
├── .env.example
├── .gitignore
└── README.md
```

This is a proposed layout, not a mandate to create empty folders. Add modules when the corresponding phase requires them.

## 4. Dependency direction

Keep dependencies flowing inward:

- API routes depend on application services and schemas.
- Services depend on domain contracts and interfaces.
- Engine adapters implement the engine interface.
- Persistence repositories implement storage access.
- Domain contracts must not import FastAPI, OCR libraries or SQLAlchemy.
- OCR engine packages must not import API routes.
- Consuming applications must not depend on internal Python modules.

Avoid circular imports and global mutable model state.

## 5. Engine interface

Define a typed engine protocol or abstract base class. It should expose:

- Stable engine identifier.
- Model/version metadata.
- Capability metadata.
- Readiness/availability check.
- Initialization lifecycle.
- Page/image recognition method.
- Normalized result type.
- Cleanup method.

The registry should resolve an engine by ID and verify availability before processing. Unknown or unavailable engines should produce structured errors.

Keep inference-backend details inside the adapter or engine configuration. Do not leak ONNX/OpenVINO-specific objects into API responses.

## 6. Document orchestration

The orchestration service owns the decision between native PDF extraction and OCR.

For PDFs:
1. Inspect metadata and pages.
2. Attempt native text extraction.
3. Evaluate whether the extracted content is usable using documented heuristics.
4. Use native extraction where appropriate.
5. OCR pages that require recognition.
6. Preserve page-level extraction method and warnings.

Do not use one document-level boolean if some pages contain text and others are scans. Support page-level decisions where feasible.

For images:
1. Validate and decode safely.
2. Record dimensions and orientation.
3. Apply only configured preprocessing.
4. Invoke the selected engine.
5. Normalize and release image resources.

## 7. Result normalization

The canonical result contract is owned by the domain layer.

All engines map their raw output into:
- Document metadata.
- Page results.
- Ordered text blocks.
- Bounding boxes with declared coordinate units.
- Nullable confidence.
- Extraction method.
- Warnings.
- Processing metadata.

Do not discard raw engine output during debugging if it is needed for tests, but do not persist sensitive raw payloads by default.

Keep the public JSON schema versioned independently of the engine version.

## 8. Job processing model

V1 uses a bounded, single-instance worker design.

Recommended separation:
- API accepts and validates work.
- Job service creates persisted job state.
- Worker processes the document.
- Result service stores canonical output.
- API exposes status and results.

Do not run long OCR operations directly on the event loop. Use an appropriate worker thread/process strategy after measuring library thread-safety and memory behavior.

Avoid multiple concurrent model copies. Prefer one controlled engine instance per worker process or another verified safe lifecycle.

Persist enough state to identify jobs interrupted by process termination. On startup, reconcile stale `PROCESSING` jobs and mark them failed/retryable according to a documented policy. Do not silently claim they completed.

## 9. Persistence model

SQLite stores job metadata and result references. Large files should remain on disk rather than being stored as database blobs.

Potential tables:
- `jobs`
- `job_events` (optional, metadata only)
- `engine_registry` (optional; static configuration may be preferable)

Use transactions for state transitions. Add indexes for job ID, status, creation time and expiry. Define cleanup behavior before deleting database rows or files to avoid orphaned data.

## 10. Configuration

Use validated settings for:
- Host and port.
- Data and model directories.
- Maximum upload bytes.
- Maximum pages.
- Maximum image pixels/dimensions.
- Rendering DPI.
- Worker count.
- Queue capacity.
- Job timeout.
- Retention duration.
- Default engine.
- Enabled engines.
- Inference backend.
- Log level.

Safe defaults must be privacy-preserving. Do not store secrets in source control.

## 11. Error model

Use domain-specific exceptions and map them to stable API errors.

Distinguish:
- Invalid/unsupported input.
- Resource limit exceeded.
- Engine unavailable.
- Engine processing failure.
- Job not found.
- Storage failure.
- Internal unexpected failure.

Do not expose stack traces or absolute sensitive paths to clients. Keep detailed diagnostics in local logs with sensitive content redacted.

## 12. Performance architecture

- Render PDFs page by page.
- Bound worker and batch counts.
- Avoid loading all page images into memory.
- Reuse initialized models when safe.
- Do not load advanced models at startup unless explicitly enabled.
- Measure cold-start and warm inference separately.
- Record timing by pipeline stage.
- Add cancellation and timeout behavior where practical.
- RapidOCR inference is isolated in a reusable spawned process so the parent
  can terminate a hung inference at the configured deadline or on cancellation.
  The process is started lazily, preserving one model instance per service
  process and bounding active inference to one job at a time.

## 13. Web interface

The built-in interface is served by FastAPI itself. Jinja2 templates provide
HTML pages and the static assets use local CSS and vanilla JavaScript. The
browser consumes the existing `/health`, `/v1/engines`, `/v1/ocr`,
`/v1/jobs`, result and deletion endpoints; it does not implement a separate OCR
pipeline or job mechanism.

The interface is not a separate frontend deployment, server or build artifact.
It introduces no external CDNs or runtime network dependencies.

## 14. Deployment architecture

### Native Windows
Run FastAPI as a local process using the user's manually created Python environment. Store models and runtime data in configurable directories outside the source tree.

### Docker
Use a CPU-only image, non-root user, explicit volume mounts and health check.
Keep localhost binding and port publishing explicit. The Dockerfile removes
the wheel's bundled ONNX files in the same build layer and expects verified
model files to be supplied through the read-only `/app/models` mount. The
Docker build was not executed in this environment because a Docker daemon was
unavailable, so final image contents still require verification.

## 15. Architecture decision records

When making a consequential change, add a short record under `docs/adr/` containing:
- Context.
- Decision.
- Alternatives considered.
- Consequences.
- Date and status.

Examples: worker execution model, model artifact choice, inference backend, result schema versioning and retention strategy.
