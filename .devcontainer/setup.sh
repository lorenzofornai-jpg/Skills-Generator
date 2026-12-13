#!/usr/bin/env bash
# Once, when the codespace is created: dependencies and frontend build.
set -e
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
(cd backend && pip install -e ".[dev]")
(cd frontend && (npm ci || npm install) && npm run build)
