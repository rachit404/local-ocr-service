# Local OCR Service

Privacy-first, self-hosted OCR for local Windows and CPU-only deployments.

The service uses a local FastAPI application, SQLite job metadata, PyMuPDF,
RapidOCR/ONNX Runtime, and optional Tesseract. It does not send documents to
cloud services and does not automatically download OCR model artifacts.

## Windows setup

The repository assumes the user owns and activates `.venv`.

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -e ".[dev]"
copy .env.example .env
```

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

Files below 2 MB may complete synchronously. Larger documents receive HTTP 202
and are processed by one bounded SQLite-backed worker.

## Model setup

RapidOCR is the primary package adapter. Its runtime must initialize with a
verified artifact present locally. The package is not evidence that model
weights have been downloaded or verified. Tesseract is optional and requires a
system `tesseract.exe` installation plus language data.

No model is downloaded by this repository at startup or during tests.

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

Docker publishes only `127.0.0.1:8000`. Model artifacts and documents are stored
in volumes and are not baked into the image.

## Tests

```cmd
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check .
```
