#!/bin/sh
# docker compose for the local stack, from any directory:
#   scripts/compose.sh up -d --build
#   scripts/compose.sh logs -f worker
set -eu
cd "$(dirname "$0")/.."
exec docker compose --env-file .env -f deploy/compose.yaml -f deploy/compose.local.yaml "$@"
