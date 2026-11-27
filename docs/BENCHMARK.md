# Benchmark Methodology

The harness measures actual asynchronous job wall time and pipeline elapsed
time. It records document size and SHA-256 (not the document path or name),
runtime versions, model hashes, page count, and page extraction methods. It
uses an already-running local service and does not download models.

```cmd
.venv\Scripts\python.exe scripts\benchmark.py C:\authorized-documents\sample.pdf --iterations 3
```

Iteration one includes lazy model initialization only if the service has not
already initialized the engine. The harness does not independently measure
peak RAM, CPU utilization, PDF render-stage time, CER/WER, or accuracy. Those
require an explicitly authorized corpus and additional measurement tooling.
Do not treat a smoke run as an accuracy benchmark.

No representative corpus or ground-truth accuracy benchmark has been run for
this project. Record the full hardware, OS, Python/engine versions, model
checksums, document characteristics, DPI, preprocessing, and trial counts
alongside any reported timings. Use synthetic or authorized documents only.
