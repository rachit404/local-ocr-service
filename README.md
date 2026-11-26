# Local OCR Service

Privacy-first, self-hosted OCR for local Windows and CPU-only deployments.

See [Getting Started](docs/GETTING_STARTED.md) for Windows terminal and Docker
startup commands.

The service uses a local FastAPI application, SQLite job metadata, PyMuPDF,
RapidOCR/ONNX Runtime, and optional Tesseract. It does not send documents to
cloud services or fetch models at runtime. Installing the RapidOCR package
includes its bundled model files.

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

RapidOCR is the primary package adapter. Its current dependency includes
PP-OCRv4 ONNX model files in the installed package. The project has not yet
verified their upstream license, checksums or redistribution terms. Tesseract
is optional and requires a system `tesseract.exe` installation plus language
data.

An optional complete PP-OCRv4 model set in the ignored `models/` folder
overrides the dependency-bundled files; see [MODELS.md](docs/MODELS.md).

No model is downloaded by this repository at startup or during tests. Installing
the current RapidOCR dependency includes its bundled model files; see
[Model Supply Chain](docs/MODELS.md) and [Deployment](docs/DEPLOYMENT.md).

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
The current RapidOCR dependency includes bundled model artifacts in the image;
this is a documented release limitation, not a claim that model files are
excluded.

## Tests

```cmd
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check .
```
