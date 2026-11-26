# OCR Engine and Model Supply Chain

## RapidOCR

- Package: `rapidocr-onnxruntime`
- Inference: ONNX Runtime CPU
- Adapter: `app/engines/rapidocr.py`
- Default status: enabled when package artifacts are present, lazy initialization
- Installed package observed in development: `rapidocr-onnxruntime` 1.4.4
- Model family: PP-OCRv4 ONNX detector, recognizer and classifier files bundled
  by that package
- Model artifact license, checksums and official upstream revision: **not yet
  verified by this project**

The adapter loads the package engine only when a scanned image needs OCR. The
ONNX files are obtained as part of explicitly installing the Python dependency,
not fetched by application startup or inference. Consequently, the current
Docker build includes these files in the image. This is a known mismatch with
the stricter image-artifact exclusion requirement and must be fixed before
redistribution.

An optional external override is read from `OCR_MODEL_DIR`. It must contain all
three files, with these exact names:

- `ch_PP-OCRv4_det_infer.onnx`
- `ch_PP-OCRv4_rec_infer.onnx`
- `ch_ppocr_mobile_v2.0_cls_infer.onnx`

The override takes precedence only when the complete set is present. The
`models/` directory is ignored by Git and is mounted read-only in Docker.
External artifacts still require independent source, version, license and
checksum verification before use.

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
