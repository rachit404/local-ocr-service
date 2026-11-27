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
named volume persists runtime data. The image build removes package-bundled
`.onnx` files in the same build layer where dependencies are installed. The
local `models/` directory is mounted read-only at `/app/models`; place the
three checksum-verified model files documented in [MODELS.md](MODELS.md) there
to enable OCR. Without those files, the API and dashboard start but report
RapidOCR unavailable. A Docker image build could not be verified where no
Docker daemon is available.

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
