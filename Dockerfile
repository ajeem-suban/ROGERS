# Multi-stage build: Vite frontend + FastAPI backend (single-worker ASGI for SSE + JSON storage)
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_GOOGLE_CLIENT_ID=""
ENV VITE_GOOGLE_CLIENT_ID=$VITE_GOOGLE_CLIENT_ID
RUN npm run build

FROM python:3.11-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    ROGERS_ENV=production

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY run.py ./
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN groupadd --system rogers \
    && useradd --system --gid rogers --uid 10001 --create-home rogers \
    && mkdir -p /app/data /app/generated_projects /app/dist_packages \
    && chown -R rogers:rogers /app

USER rogers

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

# Single worker (--workers 1) is required for in-process SSE subscriber queues and local JSON storage locks
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
