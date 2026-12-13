#!/usr/bin/env bash
# Every time the codespace starts: database up, schema up to date.
set -e
cd "$(dirname "$0")/.."
docker compose -f deploy/docker-compose.yml up -d postgres
for _ in $(seq 1 30); do
  docker compose -f deploy/docker-compose.yml exec -T postgres pg_isready -q -U skillsgen && break
  sleep 2
done
sleep 2
(cd backend && alembic upgrade head)
echo
echo "Pronto. Per avviare l'APP:  cd backend && uvicorn skillsgen.api.main:app --host 0.0.0.0"
