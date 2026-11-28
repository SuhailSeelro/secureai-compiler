# One container serves the API *and* the built frontend (FastAPI mounts frontend/dist).
# Stage 1: build the React app
FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: Python runtime
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=ui /ui/dist frontend/dist
# Hosted on the internet => public demo mode: no code execution, no saving, no AI. See docs/DEPLOY.md
ENV SECUREAI_PUBLIC_DEMO=true \
    SECUREAI_DATABASE_URL=sqlite:////tmp/secureai.db
RUN useradd --create-home --uid 10001 app
USER app
WORKDIR /app/backend
EXPOSE 8000
# Render (and most hosts) provide the port in $PORT
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
