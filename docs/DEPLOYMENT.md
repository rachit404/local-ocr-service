# Deployment

## Native Windows

1. Use an existing Python 3.12 environment that you manage.
2. Install with `.venv\Scripts\python.exe -m pip install -e ".[dev]"`.
3. Copy `.env.example` to `.env` if local settings are needed.
4. Keep `OCR_HOST=127.0.0.1`.
5. Start with Uvicorn as shown in [Getting Started](GETTING_STARTED.md).
6. Verify `http://127.0.0.1:8000/health`.

The project does not download model files at runtime. Installing
`rapidocr-onnxruntime` through the package manager includes the package's
bundled ONNX artifacts; verify that dependency and model licensing before
redistribution. Tesseract is optional and its language data must be installed
separately.

## Docker

The CPU image is non-root and publishes port 8000 only on host loopback. A
named volume persists runtime data. The local `models/` directory is mounted
read-only at `/app/models` for optional user-supplied model overrides. The
current RapidOCR dependency includes bundled ONNX files, so they are baked into
the image during dependency installation. The override directory does not
remove those bundled defaults. This does not meet the stricter requirement to
exclude model weights from container images; check the V1 security checklist
before redistributing the image.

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
