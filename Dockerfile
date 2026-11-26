FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OCR_HOST=127.0.0.1 \
    OCR_DATA_DIR=/app/data

RUN useradd --create-home --uid 10001 ocr
WORKDIR /app

COPY pyproject.toml requirements.txt ./
COPY app ./app
COPY .env.example .env.example
RUN pip install --no-cache-dir -r requirements.txt

RUN mkdir -p /app/data /app/models && chown -R ocr:ocr /app
USER ocr

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health').read()"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"]
