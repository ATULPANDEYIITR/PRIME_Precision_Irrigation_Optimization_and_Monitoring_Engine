FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PRIME_HOST=0.0.0.0 \
    PRIME_PORT=8080

ENV PRIME_DATABASE_PATH=/tmp/prime.sqlite3

WORKDIR /app
COPY main.py ./main.py
COPY prime_engine ./prime_engine
COPY web ./web

RUN useradd --system --uid 10001 --create-home prime \
    && mkdir -p /data \
    && chown -R prime:prime /app /data
USER 10001:10001

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=2).read()"]

CMD ["python", "main.py"]
