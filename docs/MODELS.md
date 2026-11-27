# OCR Engine and Model Supply Chain

## RapidOCR

- Python package: `rapidocr-onnxruntime==1.4.4` (pinned in `pyproject.toml`)
- Package metadata license: Apache-2.0
- Inference runtime: ONNX Runtime CPU
- Adapter: `app/engines/rapidocr.py`
- Model family: PP-OCRv4 detector/recognizer with the PP-OCR mobile angle
  classifier; the package exposes them under the filenames below.
- Initialization: lazy, in one reusable worker process; the worker is stopped
  on timeout, cancellation, or application shutdown.

The local package artifacts were hashed and matched the official RapidOCR
`default_models.yaml` entries at ModelScope release `v3.10.0`. RapidOCR's
upstream `MODEL_LICENSES.md` states that models registered in that manifest,
including PP-OCRv4 and the legacy angle-classification model, are Apache-2.0;
it attributes upstream model weights to Baidu/PaddleOCR rights holders.

| File | SHA-256 | Official ModelScope artifact |
| --- | --- | --- |
| `ch_PP-OCRv4_det_infer.onnx` | `d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9` | [detector](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_mobile.onnx) |
| `ch_PP-OCRv4_rec_infer.onnx` | `48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b` | [recognizer](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/rec/ch_PP-OCRv4_rec_mobile.onnx) |
| `ch_ppocr_mobile_v2.0_cls_infer.onnx` | `e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c` | [classifier](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx) |

The adapter verifies these hashes before reporting RapidOCR available or
initializing inference. A complete external set in `OCR_MODEL_DIR` takes
precedence only after verification. No files are downloaded by the application.
Installing the Python wheel places its bundled models in a native environment;
the Dockerfile removes all `.onnx` files from the installed package in the
same build layer. This is intended to keep model weights out of the final image,
but the image build and contents could not be verified without a Docker daemon.
To enable OCR in Docker, supply a verified complete model set in the read-only
mounted `models/` directory.

An optional external override is read from `OCR_MODEL_DIR`. It must contain all
three files, with these exact names:

- `ch_PP-OCRv4_det_infer.onnx`
- `ch_PP-OCRv4_rec_infer.onnx`
- `ch_ppocr_mobile_v2.0_cls_infer.onnx`

The override takes precedence only when the complete set is present. The
`models/` directory is ignored by Git and is mounted read-only in Docker.
Any replacement model set is rejected unless all three byte-for-byte hashes
match the verified artifacts above.

## Tesseract

- Optional system executable
- Adapter: `app/engines/tesseract.py`
- Availability: detected with `shutil.which("tesseract")`
- Language data: must be installed separately
- Windows setup: install Tesseract 5 and add its executable directory to `PATH`
  only if the service is to use that engine

## Prohibited claims

No PP-OCRv5/v6 model version, accuracy result, or hardware-performance claim
is made. License and checksums above describe only the verified bundled
PP-OCRv4 artifact set, not arbitrary renamed/replaced files.
