# Local OCR Service

Privacy-first, self-hosted OCR for local Windows and CPU-only deployments.

See [Getting Started](docs/GETTING_STARTED.md) for Windows terminal and Docker
startup commands.

The service uses a local FastAPI application, SQLite job metadata, PyMuPDF,
RapidOCR/ONNX Runtime, and optional Tesseract. It does not send documents to
cloud services or fetch models at runtime. Model artifact versions, licensing
and checksums are documented in [MODELS.md](docs/MODELS.md).

## Windows setup

Use the existing Python 3.12 environment you manage. See
[Getting Started](docs/GETTING_STARTED.md) for the install and startup commands.

Run:

```cmd
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs`.

The built-in dashboard is also available at
`http://127.0.0.1:8000/`. It provides document upload, OCR configuration,
job history, results viewing, text copy, exports and job deletion.

## API

- `GET /health`
- `GET /v1/engines`
- `POST /v1/ocr`
- `POST /v1/ocr/batch`
- `GET /v1/jobs/{job_id}`
- `GET /v1/jobs/{job_id}/result`
- `DELETE /v1/jobs/{job_id}`

Example:

```cmd
curl.exe -F "file=@C:\authorized-documents\sample.pdf" -F "engine=rapidocr" -F "output_format=json" http://127.0.0.1:8000/v1/ocr
```

All accepted submissions return HTTP 202 and are processed by one bounded
SQLite-backed worker.

## Model setup

RapidOCR is pinned to `rapidocr-onnxruntime==1.4.4`. Its PP-OCRv4 ONNX model
artifacts are verified by SHA-256 against upstream model records; see
[Model Supply Chain](docs/MODELS.md) for sources, licensing and hashes.
Installing the dependency provides models for native Windows use. The Docker
image strips bundled weights and requires the verified files in the ignored
`models/` directory, mounted read-only. The application never downloads models.
Tesseract is optional and requires a system `tesseract.exe` installation plus
language data.

## Data and privacy

Defaults are loopback-only and store runtime data under `data/`. Uploads,
temporary pages, results, SQLite metadata and model directories are ignored by
Git. Document text is not written to application logs.

Delete a job explicitly:

```cmd
curl.exe -X DELETE http://127.0.0.1:8000/v1/jobs/JOB_ID
```

## Docker

```cmd
docker compose up --build
```

Docker publishes only `127.0.0.1:8000`. User documents are stored in a volume.
The Dockerfile is configured to remove the installed package's bundled ONNX
files; the image build has not been verified because a Docker daemon was
unavailable. To run OCR in Docker, place the verified model set documented in
[MODELS.md](docs/MODELS.md) in the local `models/` folder before starting
Compose; otherwise the service starts normally but reports RapidOCR unavailable.

## Measured CPU smoke test

The local benchmark harness was run against a synthetic one-page PNG
(1400 by 320 pixels, 16,183 bytes; SHA-256
`3bc1d254df8d7d7a8904a30f9350c5376274671d66ee7b5ce1c411938734cae9`).
Both asynchronous OCR jobs completed using the `ocr` page method.
The extracted text exactly matched the synthetic source: `LOCAL OCR 12345`.

| Run | End-to-end job time | Pipeline elapsed |
| --- | ---: | ---: |
| First request (includes lazy model startup) | 5.625 s | 5,187 ms |
| Second request (model already initialized) | 1.851 s | 1,469 ms |

Measured environment: Windows 11, Python 3.12.10, RapidOCR 1.4.4,
ONNX Runtime 1.32.0, 16 logical CPUs; the development machine has 16 GB RAM
and Intel Iris Xe graphics, while inference used the CPU runtime. These are
two smoke-test timings on a synthetic input, not a representative throughput,
accuracy, or cold-start benchmark. No CER/WER, peak-memory, or CPU-utilization
measurement is claimed. See [Benchmark Methodology](docs/BENCHMARK.md) and run
the harness on authorized documents before using timings for capacity planning.

## Tests

Run the checks from **Command Prompt** in the repository root, using the
existing `.venv`:

```cmd
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check .
```

## Try the service

Start the application from the repository root:

```cmd
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the dashboard at <http://127.0.0.1:8000/> or the API documentation at
<http://127.0.0.1:8000/docs>. Stop the service with `Ctrl+C`.

To submit a local test document from Command Prompt:

```cmd
curl.exe -F "file=@C:\path\to\sample.png" -F "engine=rapidocr" -F "language=auto" -F "output_format=json" http://127.0.0.1:8000/v1/ocr
```

Accepted submissions return HTTP 202 and a `job_id`. Replace `JOB_ID` below
with that value to poll the status and retrieve the result:

```cmd
curl.exe http://127.0.0.1:8000/v1/jobs/JOB_ID
curl.exe http://127.0.0.1:8000/v1/jobs/JOB_ID/result
```

Docker is an alternative; Docker Desktop must be running:

```cmd
docker compose up --build
```

The service is published on `127.0.0.1:8000`. See [Deployment](docs/DEPLOYMENT.md)
for the documented Docker model-artifact limitation.
