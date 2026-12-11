# oan-pula-integration

The service that takes farmer records collected by **Pula** (the Mavuno app) and gets them into the
**OAN Farmer Registry**. It receives the records, checks them against the registry's rules, and
delivers them. It then tracks each farmer until it is registered, and reports the result back to Pula.

It replaces `pula-import_api`, the first-generation importer. That importer wrote Pula records
straight into the registry's tables, with no review. This service keeps Pula's API, so Pula sends
the same requests to the same paths. New farmers now go through the registry's own intake pipeline
instead, and its approval workflow reviews them like any other farmer.

> **Status: not deployed.** It runs end to end against the local registry stack. Open decisions
> are in [docs/decisions-and-findings.md](docs/decisions-and-findings.md).

---

## Contents

- [What it does](#what-it-does)
- [How it fits together](#how-it-fits-together)
- [What happens to a record](#what-happens-to-a-record)
- [The rules a record must meet](#the-rules-a-record-must-meet)
- [Files: photos and land certificates](#files-photos-and-land-certificates)
- [Delivery: pipeline and direct](#delivery-pipeline-and-direct)
- [The Pula approver](#the-pula-approver)
- [States](#states)
- [API](#api)
- [Configuration](#configuration)
- [Running it locally](#running-it-locally)
- [Deploying](#deploying)
- [Testing](#testing)
- [What the registry needs](#what-the-registry-needs)
- [Repository layout](#repository-layout)
- [Further documentation](#further-documentation)

---

## What it does

- **Accepts Pula's records** over HTTP, with an API key: new farmers in batches, updates to known
  farmers, and land information.
- **Validates each record on its own** against the shape Pula agreed to, and against the
  registry's rules: required fields, Ethiopian national ID, phone numbers, place codes, coordinates
  and land certificates. A bad record is rejected with every problem listed. Other records in the
  same batch are not affected.
- **Maps** Pula's fields and codes to the registry's intake form sections. It uses crosswalk
  tables built from the ETH-OAN country pack.
- **Fetches and checks files** (farmer photos and land certificates) from Pula's S3 storage, and
  embeds them in the message.
- **Delivers** new farmers to the registry's Partner API as signed messages. From there they go
  through the registry's enrichment, form checks and approval workflow (AWE).
- **Tracks** each farmer from sent to draft, pending approval and registered. It records the
  registry's FR- number and reports it to Pula.
- **Orders households:** additional farmers wait until their household head is registered.
- **Optionally approves** Pula's farmers in AWE automatically, when they pass a fixed set of
  checks. Anything else is left for an officer.
- **Exposes status** for Pula and operators: per record, per farm, per batch, totals, a failures
  report (CSV), a status page, health and Prometheus metrics.

## How it fits together

```
           X-Mavuno-Api-Key
 Pula ────────────────────────► API (FastAPI)
                                 │  validate, map, store
                                 ▼
                          ledger DB (Postgres, "oan_pula")
                                 │  submission id only
                                 ▼
                               Redis ──► Celery worker ───────────────► Registry Partner API
                                          │ fetch + check files          (signed RS256 message)
                                          │ sign, send                          │
                                          │ track (reads registry DB) ◄─────────┤ enrich, form checks
                                          │                                     ▼
                         Celery beat ─────┤ Pula approver ──────────────► AWE (approval workflow)
                         (one only)       │   (optional)                        │
                                          ▼                                     ▼
                                   ledger: registered, FR-…      registry: farmer, household, FR-/HH- ids

 Pula ◄──── status API (reads the ledger)
```

| Part | What it is | Code |
|---|---|---|
| **API** | FastAPI app, served by uvicorn | `src/oan_pula/api/` |
| **Worker** | Celery worker: prepares, sends and tracks submissions | `src/oan_pula/tasks.py`, `src/oan_pula/worker.py` |
| **Beat** | Celery beat, **one instance only**: re-dispatches due rows, releases waiting household members, runs the approver | `src/oan_pula/celery_app.py` |
| **Ledger** | This service's own Postgres database: everything received, every state change | `src/oan_pula/db.py`, `alembic/` |
| **Redis** | Celery broker. Carries **only a submission id** | |

**Why Redis carries only an id:** the ledger row holds the state. The worker locks the row
(`SELECT … FOR UPDATE SKIP LOCKED`) and reads its state before doing anything. A stale message
in Redis therefore can't run a row that has already failed, been cancelled or been replaced. This
fixes a real incident with the old importer (2026-10-18). If Redis is lost, nothing is lost: beat
finds due rows in the ledger and queues them again.

## What happens to a record

1. **Received.** `POST /mavuno/imports/batch` (or `/update`, `/land-information`). Each record is
   handled in its own transaction (`src/oan_pula/intake.py`).
2. **Hashed.** URL credentials and file bytes are removed first. A re-send whose photo links were
   only renewed therefore counts as the same record. An identical re-send of the latest accepted
   record returns `queued` with `duplicate: true` and does nothing else.
3. **Checked against the contract.** `src/oan_pula/contract/models.py` defines the shape Pula
   agreed to.
4. **Mapped.** `src/oan_pula/mapping/` turns the record into the registry's intake sections: the
   farmer, location, contacts, IDs, land, crops, livestock, inputs and household. Each problem
   becomes an issue. An error rejects the record, and warnings go back with it.
5. **Re-send rules:**
   - A national ID held by another farmer in flight is `id_duplicate`.
   - A farmer whose earlier payload is still with the registry (`sent`, `held_as_draft`,
     `pending_approval`) gets `in_registry_review`.
   - An older payload that hasn't been sent yet is `superseded`.
6. **Stored.** The ledger gets one `intake` row per record, one `submission` per farmer (the head,
   plus each additional farmer), one `media` row per file and one `event` per state change. Each
   submission gets a fixed `message_id`, so a retry is always safe on the registry's side.
7. **Queued.** The submission id goes to Redis once the transaction commits.
8. **Prepared by the worker.** Files are fetched and checked, and the payload is frozen.
9. **Delivered.** The message goes to the pipeline, or is written directly (see
   [Delivery](#delivery-pipeline-and-direct)).
10. **Tracked.** For a pipeline message, the worker reads the registry's tables (no API call) and
    moves the submission through `sent` → `held_as_draft` / `pending_approval` → `registered`. On
    `registered` it saves the FR- number in `farmer_map` and releases the household members that
    were waiting.

Pula reads the outcome with `GET /mavuno/imports/{intake_id}` or `/by-farm-id/{farm_id}`.

## The rules a record must meet

These are checked in this service, before anything reaches the registry. Most of them are in
`src/oan_pula/mapping/farmer.py`.

| Area | Rule |
|---|---|
| **Identity** | Pula's `farm_id` is the farmer's `pula_id` (the Mavuno farmer ID in the registry). Once stored it is **never changed**: `/update` refuses a farmer registered under a different `farm_id` (`farmer_mismatch`), and only fills it in for a farmer with none. A Fayda national ID (FIN) or RID is checked for format. A national ID already held by another farmer is rejected. |
| **Farmer number** | The registry generates the FR- number (and HH- for households). This service never sends one. |
| **Names** | Normalised, and checked for Ge'ez script. Non-Ge'ez names are rejected by default (`non_geez_name_policy`). |
| **Birth date and age** | With a birth date, the age is computed from it. With **only an age**, the birth date is estimated as 1 September of `(this year − age)`, as `pula-import_api` did. It is recorded in both the Gregorian and the Ethiopian calendar. |
| **Phones** | Primary, secondary and other numbers are normalised to Ethiopian format. |
| **Location** | Pula's region, zone, woreda and kebele codes must resolve through the geo crosswalk to ETH-OAN location ids. Otherwise the record gets `location_unmapped`. |
| **Coordinates** | **Required** (`require_coordinates`). The format is `[longitude, latitude]`, inside Ethiopia. A pair that looks like `[latitude, longitude]` is rejected with a message saying so. An additional farmer without their own point takes the head's. |
| **Codes** | Crops, livestock, inputs, land tenure and the like go through the code crosswalk. A code that doesn't map gets `code_unmapped`. |
| **Land** | Each parcel gets a `land_ref` that links its crops, inputs and livestock. With no land, the section is left out by default (`no_land_policy`). |
| **Land certificate** | **Required for owned land.** It must be a usable image or PDF (inline, or an allowed URL). If it can't be fetched or fails the checks, the farmer is **rejected**. Tenant land needs none. `certificate: true` without an image does not count. |
| **Farmer flag** | Every Pula record is sent with `is_farmer: true`. |
| **Household** | A household head creates the household (`household_information`, `hh_members`). Additional farmers join it once the head is registered. They wait up to `head_wait_timeout_days` (7). If the head fails, they fail with `head_not_registered`. |

Error codes are defined in `src/oan_pula/errors.py`:

- **record:** `contract_invalid`, `code_unmapped`, `location_unmapped`, `id_invalid`, `id_duplicate`
- **files:** `media_fetch_failed`, `media_expired`, `media_too_large`, `media_invalid`
- **farmer:** `head_not_registered`, `farmer_not_found`, `farmer_mismatch`
- **flow:** `superseded`, `in_registry_review`, `registry_rejected`, `reviewer_rejected`
- **retry:** `transient`

## Files: photos and land certificates

Code: `src/oan_pula/media/files.py`. Pula sends files as signed S3 links or inline base64
(`data:` URLs). The worker:

- **Fetches** only over the allowed schemes (`https`) from the allowed hosts (`.amazonaws.com`),
  with a timeout. Local testing can add `http` and the registry's MinIO.
  Never allow that in a deployment.
- **Checks** the file's real type from its bytes, not its name:
  - **Allowed types:** JPEG, PNG, WebP (up to 5 MB) and PDF (up to 10 MB), matching the
    registry's upload rules.
  - **Refused:** GIF and anything else.
- **Stores each file once** by SHA-256, then embeds it in the message as a file object. The
  registry stores it in its own object store (MinIO) as a registry document.
- **Keeps a certificate the registry already has.** On a re-send, a land that already has a
  certificate keeps it, and the file isn't fetched again.
- **On failure:** a required file (an owned land's certificate) rejects the farmer. An optional
  file (such as a photo) is dropped, and the record gets a warning.

This matches how `pula-import_api` handled images (download, convert to base64, store), with
stricter checks on what is accepted.

## Delivery: pipeline and direct

`OAN_PULA_DELIVERY` chooses how **new farmers** reach the registry:

| Mode | What happens |
|---|---|
| **`pipeline`** (target) | The farmer is sent to the registry's **Partner API** as a signed message (`PULA_TO_FARMER_INTAKE`). The registry enriches it, builds the intake form, runs its required-field and household checks, and starts the **AWE** approval workflow. A failed check leaves a draft with the reasons. Approval registers the farmer and allocates the FR- number. |
| **`direct`** (default, being retired) | The farmer is written straight to the register and history tables in one transaction. FR-/HH- ids come from the ID service and files go to MinIO, as `pula-import_api` did. |

**Updates (`/update`), land information (`/land-information`) and farmers already in the
register** are written directly in both modes, until they move to the registry's change requests.

**The signed message** (`src/oan_pula/registry/partner.py`): `POST
{partner_api_url}/partner/ingest_data?data_model=PULA_TO_FARMER_INTAKE`, with an RS256 JWT
signature. The JWT carries `iss` = sender id, `kid`, a 5-minute expiry, the `message_id` and the
SHA-256 of the message as canonical JSON. The registry checks it against the public key that
**Partner Management** holds for `pula-partner`.

How the registry answers:

| Answer | Result |
|---|---|
| A correlation id | `sent`. Tracking starts. |
| A `REQ-…` error | `rejected` (`registry_rejected`) |
| Anything else (network, HTTP, `SYS-ERR-001`) | `write_failed`, retried with backoff, then `dead` after `max_attempts` |

## The Pula approver

Code: `src/oan_pula/approver.py`. It is off unless `OAN_PULA_APPROVER_ENABLED=true`. When on, beat
runs it every `dispatch_interval_seconds`. It signs in to Keycloak as the service account
`pula-approver` and reads that account's open AWE tasks. It **approves** an intake task only when
all of these hold:

- the form's `import_source` is `PULA`;
- it has a farm id;
- it has a national ID or RID;
- it has a location;
- no other registered farmer holds the national ID.

Otherwise it leaves the task for an officer. It **never rejects**, and it doesn't touch change
request tasks. Every decision is recorded in the `approver_review` table, so each task is looked
at once. The registry routes Pula's intake tasks to this account through an AWE policy stage
(`60_pula_approver.sql` in the registry).

## States

Every submission (one per farmer) has one state, defined in `src/oan_pula/states.py`:

| State | Meaning |
|---|---|
| `validated` | Accepted, waiting for the worker |
| `waiting_for_head` | An additional farmer waiting for their household head to be registered |
| `media_ready`, `ready` | Files fetched and checked. Payload frozen. |
| `write_failed` | Sending or writing failed. Retrying with backoff. |
| `sent` | Accepted by the Partner API. The registry is processing it. |
| `held_as_draft` | The registry's form checks failed. `error_detail` gives the reasons. |
| `pending_approval` | Waiting in AWE for the approver or an officer |
| `registered` | Done. Has an FR- number. |
| `rejected` | Failed validation, files or the registry's processing |
| `rejected_by_reviewer` | Rejected in AWE |
| `skipped` | Left alone on purpose (for example, updates turned off) |
| `superseded` | Replaced by a newer payload before being sent |
| `cancelled` | Cancelled by an operator |
| `dead` | Gave up after `max_attempts`. Fix the cause and requeue. |

The worker acts only on the states that can run, so a row in any other state never runs, whatever
is left in Redis.

## API

Swagger is at `/docs`, with an example for each import endpoint.

**Pula** (header `X-Mavuno-Api-Key`):

| Method and path | Purpose |
|---|---|
| `POST /mavuno/imports/batch` | New farmers (and households), one result per record |
| `POST /mavuno/imports/update` | Update a known farmer |
| `POST /mavuno/imports/land-information` | Land for a known farmer |
| `GET /mavuno/imports/{intake_id}` | One record and the state of each farmer in it |
| `GET /mavuno/imports/by-farm-id/{farm_id}` | Every record received for a farm |
| `GET /mavuno/imports/batches/{batch_reference}` | A batch |
| `GET /mavuno/imports/summary` | Totals by state |
| `GET /mavuno/imports/failures?format=csv&since=` | Everything that failed, as JSON or CSV |

**Operators** (header `X-Admin-Api-Key`):

| Method and path | Purpose |
|---|---|
| `POST /admin/submissions/{id}/requeue` | Retry a `dead` or `write_failed` submission |
| `POST /admin/submissions/{id}/cancel` | Cancel one (refused once the registry has it) |
| `POST /admin/crosswalk/reload` | Reload the crosswalk tables |
| `GET /admin/submissions/{id}/events` | A submission's full history |

**Open:** `GET /mavuno/status` (status page), `GET /mavuno/health` and `GET /metrics`
(Prometheus).

Requests over `max_request_bytes` (64 MB) are refused. The guide for Pula's developers is
[docs/pula-api-guide.md](docs/pula-api-guide.md) (draft).

## Configuration

All settings are environment variables with the prefix `OAN_PULA_`. They are read by
`src/oan_pula/config.py`, from the environment or `.env`.
[deploy/env.example](deploy/env.example) lists the ones a deployment must set. The main ones:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | local `oan_pula` | The ledger database |
| `API_KEY`, `ADMIN_API_KEY` | empty | Keys for Pula and for operators |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis |
| `REGISTRY_DATABASE_URL` | | The registry's database: read for tracking and checks, written in direct mode |
| `DELIVERY` | `direct` | `pipeline` or `direct` |
| `PARTNER_API_URL` | `http://farmer-registry-partner-api:8000` | The registry's Partner API |
| `SENDER_ID` | `pula-partner` | The partner id in Partner Management |
| `SIGNING_KID`, `SIGNING_PRIVATE_KEY_PEM` | empty | The signing key. Its public half is registered in Partner Management. The PEM goes on one line, with `\n` for line breaks. |
| `DATA_MODEL` | `PULA_TO_FARMER_INTAKE` | The registry's data model |
| `APPROVER_ENABLED` | `false` | Turns on the Pula approver |
| `AWE_URL`, `APPROVER_TOKEN_URL`, `APPROVER_CLIENT_ID`, `APPROVER_CLIENT_SECRET` | | AWE, and the approver's Keycloak client credentials |
| `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY` | | The registry's object store (direct mode) |
| `ID_SERVICE_URL` | | FR-/HH- ids (direct mode) |
| `MEDIA_ALLOWED_HOST_SUFFIXES` | `[".amazonaws.com"]` | Hosts files may be fetched from |
| `MEDIA_ALLOWED_SCHEMES` | `["https"]` | `http` only for local testing |
| `MAX_IMAGE_BYTES`, `MAX_PDF_BYTES` | 5 MB, 10 MB | File limits |
| `REQUIRE_COORDINATES` | `true` | Farm GPS required |
| `ALLOW_UPDATES` | `true` | When off, a known farmer is skipped (as `MAVUNO_IMPORT_ALLOW_UPDATES`) |
| `DISPATCH_INTERVAL_SECONDS` | `30` | How often beat runs |
| `TRACK_INTERVAL_SECONDS` | `15` | How often a sent farmer is checked |
| `MAX_ATTEMPTS`, `BACKOFF_BASE_SECONDS`, `BACKOFF_MAX_SECONDS` | 8, 30, 3600 | Retries |
| `HEAD_WAIT_TIMEOUT_DAYS` | `7` | How long an additional farmer waits for the head |
| `NO_LAND_POLICY`, `NON_GEEZ_NAME_POLICY` | `omit`, `reject` | Defaults for open decisions |

Never commit `.env`: it holds the keys.

## Running it locally

You need Docker and the local Farmer Registry stack running (`local/upstream/stack.py up all` in
the farmer-registry repo, with the Pula changes built in).

```bash
scripts/local_env.sh                 # write .env from the running registry's settings (once)
scripts/local_pula_partner.sh        # register pula-partner and its signing key; set the sender settings
scripts/local_pula_approver.sh       # optional: create the pula-approver account and its AWE stage
scripts/compose.sh up -d --build     # ledger, Redis, migrations, crosswalks, API, worker, beat
```

Swagger is then at <http://127.0.0.1:8010/docs> (local API key `local-dev-key`), with a sample
request for each import endpoint.

`scripts/compose.sh` runs compose with `deploy/compose.yaml`, `deploy/compose.local.yaml` (which
joins the registry's Docker network) and `.env`. Use it for `ps`, `logs -f worker` and `down`.

## Deploying

1. Copy `deploy/env.example` to `.env` and fill it in: keys, database URLs, Partner API, signing
   key, approver credentials.
2. Use `deploy/compose.yaml` on its own. It builds `deploy/Dockerfile` and starts:
   - `ledger` (Postgres 16) and `redis`;
   - the one-off `migrate` (`alembic upgrade head`) and `crosswalk` (loads `data/`) jobs;
   - `api`, `worker` and **exactly one** `beat`.
3. Workers can be scaled freely. Beat must not be.
4. Register `pula-partner` and its public key in the registry's Partner Management, and make sure
   the registry has the Pula data model, enricher and approver stage
   ([What the registry needs](#what-the-registry-needs)).

Operating it, including what to do in each state, requeueing and upgrades, is covered in
[docs/runbook.md](docs/runbook.md). After a registry upgrade, regenerate
`tests/fixtures/registry_schema.sql` with `scripts/dump_registry_schema.sh`, then run the tests.
This service reads the registry's tables (and writes them in direct mode), so a schema change can
break it.

## Testing

You need Python 3.12, [uv](https://docs.astral.sh/uv/) and the PostgreSQL server binaries.

```bash
uv sync
uv run ruff check src tests scripts alembic
uv run mypy
uv run pytest
```

- **Unit tests** (`tests/unit/`) cover mapping, normalisation, signing (checked against the
  registry's own verification code), files and states. A golden-file test pins the full mapped
  household.
- **Integration tests** (`tests/integration/`) start a throwaway Postgres from the local
  binaries. The queue therefore runs against real `SKIP LOCKED`. The registry's tables come from
  `tests/fixtures/registry_schema.sql`, dumped from a running registry, so a wrong column fails a
  test.
- **CI** (`.github/workflows/ci.yml`) runs the same four commands on every pull request.

All test data is synthetic. Real Pula or ATI exports must never be committed: `.gitignore`
excludes `ATI_*.json`.

## What the registry needs

Pipeline delivery depends on changes in the farmer-registry repo (`farmer-extension`):

| Piece | Where |
|---|---|
| Data model `PULA_TO_FARMER_INTAKE`: key paths, pattern, template, AWE policy fields | `meta_data/zz-oan/61_pula_ingestion.sql` |
| Signature and send-once checks for Pula messages | `odk/__init__.py` (`SIGNED_DATA_MODELS`), `odk/ingest.py` |
| Pula enricher: allowed sections, land links, household lookup, files to documents | `pula/`, `templates/pula_to_farmer_intake.j2` |
| Enumerator recorded as the form's creator | `odk/actor.py` |
| AWE stage for the Pula approver | `awe_meta_data/zz-oan/60_pula_approver.sql` |
| Household roster fix in the Celery worker | `runtime.py` (`install_household_roster_head`) |
| Partner `pula-partner` with its public key | Partner Management (`scripts/local_pula_partner.sh` locally) |

[docs/how-it-works.md](docs/how-it-works.md) part 2 describes each piece, and how to check it.

## Repository layout

| Path | What |
|---|---|
| `src/oan_pula/api/` | FastAPI app, auth, import, status and admin routes, status page |
| `src/oan_pula/contract/` | The record shape Pula sends (Pydantic) |
| `src/oan_pula/intake.py` | Receiving a record: hash, validate, map, re-send rules, store |
| `src/oan_pula/mapping/` | Pula record → registry intake sections (pure functions): farmer, household, results |
| `src/oan_pula/normalise/` | Names, phones, IDs, dates, Ethiopian calendar, age ↔ birth date |
| `src/oan_pula/crosswalk/` | Code and place crosswalks: loader, lookup, guards |
| `src/oan_pula/media/` | Fetching, checking and embedding files |
| `src/oan_pula/worker.py`, `tasks.py`, `celery_app.py` | What the worker does with a submission. Tasks and beat schedule. |
| `src/oan_pula/queue/` | Leasing (`SKIP LOCKED`), due rows, backoff |
| `src/oan_pula/registry/partner.py` | Signing and sending to the Partner API |
| `src/oan_pula/registry/pipeline.py` | Tracking a sent farmer in the registry's tables |
| `src/oan_pula/registry/writer.py`, `derive.py`, `id_service.py` | Direct writes, derived fields, FR-/HH- ids |
| `src/oan_pula/approver.py` | The Pula approver |
| `src/oan_pula/states.py`, `errors.py` | States and error codes |
| `src/oan_pula/db.py` | Ledger tables |
| `src/oan_pula/reports/`, `metrics.py`, `logs.py` | Failures report, Prometheus metrics, logging |
| `alembic/` | Ledger migrations (0001–0004) |
| `data/` | Crosswalks built from the ETH-OAN pack (drafts, not yet signed off), and the pack's valid codes |
| `deploy/` | Dockerfile, compose files, `env.example` |
| `scripts/` | Local setup, compose wrapper, crosswalk and mapping-sheet builders, schema dump |
| `examples/` | Synthetic request bodies, used as Swagger's examples |
| `tests/` | Unit and integration tests, fixtures |
| `docs/` | Design, operation and testing documents |

## Further documentation

| Document | For |
|---|---|
| [docs/how-it-works.md](docs/how-it-works.md) | File-by-file walkthrough of the service and the Partner API connection |
| [docs/ingestion-plan.md](docs/ingestion-plan.md) | Moving from direct writes to the registry pipeline |
| [docs/decisions-and-findings.md](docs/decisions-and-findings.md) | Decisions made, findings, open questions |
| [docs/runbook.md](docs/runbook.md) | Operating it |
| [docs/pula-api-guide.md](docs/pula-api-guide.md) | Guide for Pula's developers (draft) |
