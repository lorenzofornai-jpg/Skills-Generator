# Build from the repository root:  docker build -f backend/Dockerfile .
# Stage 1: web interface
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: API + MCP server, serving the built interface
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SKILLSGEN_METHODOLOGY_DIR=/app/methodology \
    SKILLSGEN_FRONTEND_DIST=/app/frontend/dist

COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN pip install --no-cache-dir ".[parsing]"

COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY methodology ./methodology
COPY --from=frontend /frontend/dist ./frontend/dist

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn skillsgen.api.main:app --host 0.0.0.0 --port 8000"]
