# Benchmark Methodology

Benchmarking is not completed until authoritative test documents, engine
versions and target hardware are available.

## Recorded measurements

- CER and WER against manually verified authorized ground truth
- End-to-end seconds per page/document
- PDF rendering seconds
- OCR inference seconds
- Cold-start and warm-start timings
- Peak resident memory
- CPU utilization
- Native text versus OCR routing

## Offline harness

`scripts/benchmark.py` sends authorized documents to a running local service:

```cmd
.venv\Scripts\python.exe scripts\benchmark.py C:\authorized-documents\sample.pdf --iterations 3
```

It does not invent accuracy or performance values. Each report must include
hardware, software versions, model revision/checksum, DPI, preprocessing and
document characteristics.
