# Build from the repository root:  docker build -f backend/Dockerfile .
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SKILLSGEN_METHODOLOGY_DIR=/app/methodology

COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN pip install --no-cache-dir ".[parsing]"

COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY methodology ./methodology

EXPOSE 8000
CMD ["uvicorn", "skillsgen.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
