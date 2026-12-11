#!/bin/sh
# Write .env for running in Docker against the local registry stack (farmer-upstream-*).
# Hostnames are the ones containers use. Secrets stay in .env, which git ignores, and the
# ledger password is kept on a re-run, because the database is created with it.
set -eu
cd "$(dirname "$0")/.."
setting() { docker exec "$1" printenv "$2"; }
worker=farmer-upstream-celery-worker
existing=$(sed -n 's/^OAN_PULA_LEDGER_PASSWORD=//p' .env 2>/dev/null || true)
ledger_password=${existing:-$(openssl rand -hex 24)}
# Kept from the approver and partner scripts, and your delivery choice.
approver=$(grep -E '^OAN_PULA_(APPROVER_|AWE_URL|SIGNING_|SENDER_ID|PARTNER_API_URL|DELIVERY)' .env 2>/dev/null || true)
cat > .env <<ENV
OAN_PULA_LEDGER_PASSWORD=$ledger_password
OAN_PULA_DATABASE_URL=postgresql+psycopg://oan_pula:$ledger_password@ledger:5432/oan_pula
OAN_PULA_CELERY_BROKER_URL=redis://redis:6379/0
OAN_PULA_API_KEY=local-dev-key
OAN_PULA_ADMIN_API_KEY=local-admin-key
OAN_PULA_REGISTRY_DATABASE_URL=postgresql+psycopg://postgres:$(setting farmer-upstream-postgres POSTGRES_PASSWORD)@postgres:5432/farmer_registry_db
OAN_PULA_ID_SERVICE_URL=http://id-generator:8000/v1
OAN_PULA_MINIO_ENDPOINT=minio:9000
OAN_PULA_MINIO_ACCESS_KEY=$(setting "$worker" REGISTRY_CELERY_WORKERS_MINIO_ACCESS_KEY)
OAN_PULA_MINIO_SECRET_KEY=$(setting "$worker" REGISTRY_CELERY_WORKERS_MINIO_SECRET_KEY)
OAN_PULA_DISPATCH_INTERVAL_SECONDS=5
ENV
[ -z "$approver" ] || printf '%s\n' "$approver" >> .env
chmod 600 .env
echo "wrote .env"
