# Deployment

## Native Windows

1. Create and activate `.venv` manually.
2. Install with `python -m pip install -e ".[dev]"`.
3. Copy `.env.example` to `.env`.
4. Keep `OCR_HOST=127.0.0.1`.
5. Start with Uvicorn.
6. Verify `http://127.0.0.1:8000/health`.

No OCR model download is performed automatically. Install and verify artifacts
before enabling RapidOCR or Tesseract processing.

## Docker

The CPU image is non-root and runs on localhost port 8000. Named volumes persist
job data and models. Documents and models are not copied into the image.

```cmd
docker compose up --build
```

Stop and remove containers:

```cmd
docker compose down
```

## Limits

Configure limits through `OCR_*` environment variables. Defaults protect against
oversized uploads, pages and image pixel counts, bounded workers and retention.
