# Getting Started

Local OCR is served by one FastAPI process. The HTML dashboard and REST API
share the same service, port, validation, and job pipeline.

## Start locally on Windows

Run these commands in **Command Prompt** from the repository root, using your
existing Python 3.12 environment. The service does not create or activate an
environment for you.

```cmd
.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
```

Start the application on loopback:

```cmd
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open:

- Dashboard: <http://127.0.0.1:8000/>
- API docs: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health>

Stop the service with `Ctrl+C`.

### OCR engine setup

The application does not fetch models during startup or inference. The
`rapidocr-onnxruntime` dependency supplies its default ONNX artifacts as part
of dependency installation. Check `GET /v1/engines` for readiness and supported
language modes. Tesseract is optional; install Tesseract 5 and language packs
separately if you want to use that engine. The UI disables unavailable
Tesseract languages and reports unavailable engines.

To override the bundled RapidOCR artifacts, place a complete, compatible
detector/recognizer/classifier set in `models\` using the filenames documented
in [MODELS.md](./MODELS.md). The service uses that set only when all three
files are present; otherwise it falls back to the dependency's bundled set.
No separate model fetch occurs; the normal Python dependency installation
includes the bundled artifact files.

## Start with Docker Compose

Docker Desktop must be running. From the repository root:

```cmd
docker compose up --build
```

The process listens on `0.0.0.0:8000` **inside the container** so Docker can
forward traffic. Compose publishes it only on `127.0.0.1:8000` on the host.
Open <http://127.0.0.1:8000/>. Compose persists runtime data and provides a
read-only bind mount from the local `models\` folder for optional model
overrides. The current RapidOCR Python dependency bundles its default ONNX
model files in the installed package, so those files are also part of the
image; the bind mount does not relocate or remove them.

Stop the service:

```cmd
docker compose down
```

## Submit a document with the dashboard

Use the dashboard to choose a PDF or supported image, engine, available
language, output format, and optional PDF page range. The browser reports upload
transfer progress, then shows persisted OCR job progress and the result.
Alternatively, submit a local file from Command Prompt:

```cmd
curl.exe -F "file=@C:\documents\sample.pdf" -F "engine=rapidocr" -F "language=en" -F "output_format=json" http://127.0.0.1:8000/v1/ocr
```

The service returns a job ID. Query `GET /v1/jobs/{job_id}` for status and
progress, and `GET /v1/jobs/{job_id}/result` when completed.

## Privacy and configuration

The default listener is `127.0.0.1`; do not expose the service to a LAN or the
public internet without a separate security design. The browser interface is
same-origin and the API does not enable CORS. State-changing requests with an
`Origin` header are limited to the same loopback origin. No external frontend
resources, telemetry, cloud OCR or automatic model downloads are used at
runtime.

Copy `.env.example` to `.env` for local settings. `.env` is ignored by Git.
Never put credentials or private values into `.env.example` or commit a
populated `.env`. The current service does not require API credentials.

For detailed settings and deployment notes, see [DEPLOYMENT.md](./DEPLOYMENT.md)
and [SECURITY.md](./SECURITY.md).
