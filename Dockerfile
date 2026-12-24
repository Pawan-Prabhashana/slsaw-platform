# One image for every role: api, ingest, process, analyse and lite.

FROM node:24-alpine AS dashboard
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ src/
RUN uv sync --frozen --no-dev --no-editable
# Bake the sentence encoder in, so containers start without a download.
RUN SLSAW_ENCODER_DIR=/app/models/encoder .venv/bin/slsaw fetch-models && rm -rf models/encoder/.cache

FROM python:3.13-slim
# LightGBM and ONNX Runtime need the OpenMP runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --no-create-home slsaw
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY --from=build /app/models/encoder models/encoder
COPY models/flood models/flood
COPY models/news models/news
COPY models/reports models/reports
COPY --from=dashboard /web/dist web/dist
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    SLSAW_LOG_JSON=true
USER slsaw
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=90s --retries=4 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health/ready', timeout=4)"]
CMD ["slsaw", "lite", "--host", "0.0.0.0"]
