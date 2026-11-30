# API image. Build from the repo root:  docker build -f backend/Dockerfile -t ydn-api .
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv

FROM base AS deps
COPY backend/requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

FROM base AS runtime
COPY --from=deps /install /usr/local
COPY src/ydn ./ydn
COPY backend/app ./app
RUN useradd --create-home --uid 10001 api
USER api
ENV PYTHONPATH=/srv PORT=8080 WEB_CONCURRENCY=2
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')"
# gunicorn manages worker processes (CPU-bound checks scale with processes, not threads); uvicorn serves ASGI
CMD exec gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w ${WEB_CONCURRENCY} -b 0.0.0.0:${PORT} \
    --timeout 30 --graceful-timeout 20 --access-logfile -
