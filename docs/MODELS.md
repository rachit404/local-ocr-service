# OCR Engine and Model Supply Chain

## RapidOCR

- Package: `rapidocr-onnxruntime`
- Inference: ONNX Runtime CPU
- Adapter: `app/engines/rapidocr.py`
- Default status: enabled, lazy initialization
- Model artifact status: **not downloaded or verified by this project**
- License: verify the selected package and artifact licenses before release
- Source revision/checksum: not claimed until the maintainer supplies or
  verifies an artifact

The adapter loads the package engine only when a scanned image needs OCR.
The package is expected to use its compatible packaged artifacts or explicitly
configured model paths, but no unapproved download is performed by repository
code.

## Tesseract

- Optional system executable
- Adapter: `app/engines/tesseract.py`
- Availability: detected with `shutil.which("tesseract")`
- Language data: must be installed separately
- Windows setup: install Tesseract 5 and add its executable directory to `PATH`
  only if the service is to use that engine

## Prohibited claims

No PP-OCRv5/v6 model version, hardware benchmark, accuracy result, license,
checksum or compatibility result is claimed until verified from official
sources and measured locally.
