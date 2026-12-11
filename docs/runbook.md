# Runbook

For whoever operates the connector. The admin calls need the header `X-Admin-Api-Key`.

## Deploying

1. Run `alembic upgrade head` once, as a job, before starting the new version. The app never changes
   the schema itself.
2. Start the API, the Celery worker, one Celery beat, and Redis (`deploy/compose.yaml`). Run only one
   beat. Workers can be scaled freely. Compose runs the migrations and loads the crosswalks first.

No registry worker is needed: this service writes the register tables, history and ids itself.

**After every registry upgrade**, regenerate the schema and run the tests before deploying:
`scripts/dump_registry_schema.sh <postgres container> <database>`. This service writes the registry's internal tables and repeats its derived
fields (`registry/derive.py`), so an upgrade can break it. A column it doesn't recognise stops the write with `SchemaMismatch` rather than losing data.

## What a state means

| State | Meaning | What to do |
|---|---|---|
| `validated`, `media_ready`, `ready` | Being prepared | Nothing |
| `waiting_for_head` | Held until the household head is registered | Nothing. Ends in `rejected` after 7 days |
| `write_failed` | Write failing (database, MinIO or id service); retrying with backoff | Check those services if it stays here |
| `registered` | Done, with an FR- id; `operation` says `created` or `updated` | Nothing |
| `skipped` | Left alone on purpose: an ODK farmer, or updates are off | Nothing |
| `dead` | Gave up | Read `error_detail`, fix the cause, requeue |
| `rejected`, `superseded`, `cancelled` | Finished | Nothing |

## Running on this machine

Everything runs in Docker under the project `oan-pula`. With the local registry stack up:

```bash
scripts/local_env.sh                 # writes .env, once
scripts/compose.sh up -d --build     # database, Redis, migrations, crosswalks, API, worker, beat
scripts/compose.sh ps
scripts/compose.sh logs -f worker
scripts/compose.sh down              # stops it; the database volume stays
```

`scripts/compose.sh down -v` also deletes this service's database. The registry is not affected.

This service has its own database (`ledger`), holding intake records, queue state, crosswalks and the audit
log. It and Redis sit on a private network and aren't published to the host. To look inside:

```bash
scripts/compose.sh exec ledger psql -U oan_pula -d oan_pula
```

`examples/` has synthetic records to send. Swagger is at `http://127.0.0.1:8010/docs`: choose **Authorize**,
enter `local-dev-key` under "Pula API key", then pick a sample request under **Try it out**.

## Common jobs

**Requeue one message.** Allowed from `dead` and `write_failed`.

```bash
curl -X POST -H "X-Admin-Api-Key: $KEY" "$URL/admin/submissions/$ID/requeue?actor=$YOU"
```

A retry can't write a farmer twice: the record id is fixed by the message.

**After a database outage.** With the defaults a record gives up after about an hour of failures, so a
long outage leaves records `dead`. There is no bulk requeue yet: list them and requeue each one.

```sql
SELECT id FROM submission WHERE state = 'dead' AND error_code = 'transient';
```

**Cancel a record.** Only before it is written.

```bash
curl -X POST -H "X-Admin-Api-Key: $KEY" "$URL/admin/submissions/$ID/cancel?actor=$YOU"
```

**Change a crosswalk.** Load the new file, then reload. Other replicas pick it up within 5 minutes.
Records already accepted keep the values they were mapped with.

```bash
uv run oan-pula-crosswalk --codes codes.csv --geo geo.csv
curl -X POST -H "X-Admin-Api-Key: $KEY" "$URL/admin/crosswalk/reload"
```

**Rebuild the crosswalks from a new pack.** Use `openg2p-data` at the ref pinned in farmer-registry's
`docker/db-seed/Dockerfile`. The pinned ref is recorded in `data/eth_oan_codes.json`.

```bash
python scripts/build_geo_crosswalk.py KebeleList.csv <openg2p-data>/packs/ETH-OAN data/crosswalk_geo.draft.csv
python scripts/build_code_lists.py <openg2p-data>/packs/ETH-OAN data/eth_oan_codes.json <ref>
```

**Local stack only.** Its Master Data still has the legacy catalogue, so load the local file instead:

```bash
scripts/compose.sh run --rm crosswalk
```

The loader refuses that file without the flag. Never use it outside the local stack.

**See what happened to a record.**

```bash
curl -H "X-Admin-Api-Key: $KEY" "$URL/admin/submissions/$ID/events"
```

**Export failures for Pula or ATI.**

```bash
curl -H "X-Mavuno-Api-Key: $KEY" "$URL/mavuno/imports/failures?format=csv&since=2026-11-01T00:00:00Z"
```

## If Redis goes down

Nothing is lost: records stay in the ledger, and beat re-sends whatever is due once Redis is back. To
clear a backlog after an incident, flush Redis freely; the ledger still holds everything.

## Monitoring

`GET /metrics` gives `oan_pula_submissions{state}`, `oan_pula_submission_errors{error_code}` and
`oan_pula_oldest_runnable_seconds`. Logs are JSON on stdout, with URL query strings removed.
`GET /mavuno/status` is a small status page.
