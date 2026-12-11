# How the Pula integration works

What `oan-pula-integration` does with a record, file by file, and how it is connected to the
Farmer Registry's Partner API. Paths in Part 1 are relative to this repo; paths in Part 2 are
relative to `farmer-extension/src/openg2p_registry_farmer_extension/` in the farmer-registry repo
(`/home/odoo-user/farmer-registry`, branch `local-stack-latest`, uncommitted).

Checked against the code on 27 November 2026.

```
Pula ──► our API ──► ledger (oan_pula DB) ──► Celery worker ──► Partner API ──► registry pipeline
         validate,      intake, submission,     fetch files,      signature       enrich, form,
         map            media, events           sign, send,       check           checks, AWE
                                                 track                                │
         status API ◄── ledger ◄──────────────── tracker reads registry tables ◄───────┤
                                                 approver ──► AWE decisions ◄──────────┘
```

---

## Part 1. What our service does

### 1.1 The parts

| Part | Started by | Code |
|---|---|---|
| API | `uvicorn oan_pula.api.app:app` (`deploy/Dockerfile`) | `src/oan_pula/api/` |
| Worker | `celery -A oan_pula.celery_app:celery_app worker` | `src/oan_pula/tasks.py`, `worker.py` |
| Beat (one only) | `celery ... beat` | schedule in `src/oan_pula/celery_app.py` |
| Ledger database | `postgres:16-alpine`, service `ledger` | tables in `src/oan_pula/db.py`, migrations in `alembic/versions/` |
| Redis | service `redis` | carries submission ids only |
| Migrations, crosswalk load | one-off services `migrate`, `crosswalk` | `alembic/`, `src/oan_pula/crosswalk/loader.py` |

All of them are in `deploy/compose.yaml`; `deploy/compose.local.yaml` puts the worker and beat on
the registry's Docker network (`farmer-upstream-trial`) so they can reach
`farmer-registry-partner-api` and the registry database. `scripts/compose.sh` runs compose with
both files and `.env`. Settings are `OAN_PULA_*` environment variables, read by
`src/oan_pula/config.py` (`Settings`).

### 1.2 Pula sends a record

**`src/oan_pula/api/app.py`** builds the FastAPI app, refuses bodies over
`max_request_bytes` (64 MB), and mounts four routers.

**`src/oan_pula/api/auth.py`**: every Pula call needs the header `X-Mavuno-Api-Key`
(`OAN_PULA_API_KEY`); admin calls need `X-Admin-Api-Key`.

**`src/oan_pula/api/routes_imports.py`**:

| Endpoint | Function | Then |
|---|---|---|
| `POST /mavuno/imports/batch` | `import_batch` | `intake.receive(kind="farmer")` per record |
| `POST /mavuno/imports/update` | `update_farmer` | `intake.receive(kind="update")` |
| `POST /mavuno/imports/land-information` | `land_information` | `intake.receive_land` |

Each record is received in its own transaction (`_receive_one`), so one bad record never affects
another. After the commit, `tasks.enqueue` puts the new submission ids on Redis. If Redis is
down nothing is lost: beat finds the rows later.

The Swagger examples come from `examples/*.json` through `examples()`.

### 1.3 Checking and mapping (`src/oan_pula/intake.py`, `receive`)

1. **Hash.** `redacted()` removes URL credentials and file bytes, then `payload_hash()` hashes the
   result. A resend whose photo links were only renewed counts as the same record.
2. **Contract.** `FarmerRecord.model_validate` (`src/oan_pula/contract/models.py`) checks the
   shape. Failures become `contract_invalid` issues.
3. **Duplicate.** If the latest accepted record for this `farm_id` has the same hash, the answer
   is `queued` with `duplicate: true`, and nothing else happens.
4. **Mapping.** `map_record` (`src/oan_pula/mapping/farmer.py`) turns Pula's payload into the
   registry form's sections, listed in `SECTIONS`:
   - `FarmerMapper` maps each field. Codes go through the crosswalk tables
     (`src/oan_pula/crosswalk/table.py`, loaded by `crosswalk/loader.py` from
     `data/crosswalk_codes.draft.csv` and `data/crosswalk_geo.*.csv`). The kebele is resolved with
     `mapper.kebele`.
   - Text, phones, names, dates and the Ethiopian calendar are handled in
     `src/oan_pula/normalise/text.py`.
   - The household head also gets `household_information` and `hh_members` from
     `src/oan_pula/mapping/household.py` (`household_sections`).
   - Each farmer in the record becomes a `MappedFarmer` (`src/oan_pula/mapping/result.py`): the head
     or member, plus one for each additional farmer.
   - Problems go into a `Report`. Errors reject the record; warnings are returned with it.
5. **Resend rules** (`_resend_issues`). A national ID held by another farmer on its way is
   `id_duplicate`. A farmer whose earlier payload is still in the registry's hands (`sent`,
   `held_as_draft`, `pending_approval`) gets `in_registry_review`. An older unsent payload is
   replaced (`_supersede`).
6. **Store.** One `intake` row for the record, one `submission` row per farmer, one `event` row
   per state change, and one `media` row per file (`_store_media`). Inline base64 files are
   checked now; URLs are fetched by the worker.
   - `message_id` is `pula:{farm_id}:{role}:{index}:{hash[:12]}:{intake_id}`. It never changes,
     which is what makes a retry safe on the registry's side.
7. **Order.** `_dependency` holds an additional farmer at `waiting_for_head` until its head is
   registered; `depends_on_submission_id` links them.

The response is a `RecordResult` per record: `queued` or `rejected` with every issue.

### 1.4 The worker (`src/oan_pula/tasks.py`, `src/oan_pula/worker.py`)

| Task | When | Does |
|---|---|---|
| `oan_pula.process_submission` | Each id from Redis | `worker.process(id)` |
| `oan_pula.dispatch_due` | Beat, every `dispatch_interval_seconds` (30) | Releases waiting members whose head is registered or too old (`sweep_waiting`), and re-sends every due row (`queue/jobs.py`, `due`) |
| `oan_pula.review_approvals` | Beat, same interval, only if `OAN_PULA_APPROVER_ENABLED` | The Pula approver (1.6) |

`worker.process` handles one row:

1. **Lease** (`queue/jobs.py`, `claim_one`). The row is locked with `SKIP LOCKED` and leased for
   `lease_seconds`. A duplicate message, or a row another worker holds, does nothing.
2. **Prepare** (`prepare`), from `validated`. Each file URL is fetched (`media/files.py`, `fetch`):
   HTTPS only, from hosts in `media_allowed_host_suffixes`. It is then checked as JPEG, PNG or PDF
   under the size limits (`check_file`). Identical files are stored once (by SHA-256). A file
   that fails is dropped with a warning and never fails the farmer (`strip_ref`). The payload is
   then frozen (`frozen_at`). State goes `media_ready`, then `ready`.
3. **Route** (`goes_by_pipeline`). It takes the pipeline only when **all** of these are true:
   - `OAN_PULA_DELIVERY=pipeline`;
   - the row is not a land update, and not from `/update`;
   - the farmer isn't already in the register (`registry/pipeline.py`, `already_registered`, by
     farm id, national ID or RID).

   Anything else goes to `write` (1.7).
4. **Send** (`send`), from `ready` or `write_failed`:
   - `pipeline_message` builds the message. Files are embedded as
     `{"__type": "File", "name", "type", "data": <base64>}` where the payload had
     `{"__media_ref": ...}` (`media/files.py`, `embed`). Internal keys are removed
     (`strip_internal`), and empty sections are dropped.
   - `registry/partner.py`, `signed_envelope`, signs it (section 2.3).
   - `PartnerClient.send` posts it, and `parse_response` reads the answer:

   | Answer | State |
   |---|---|
   | A `correlation_id` | `sent`, checked again after `track_interval_seconds` (15) |
   | A code starting `REQ-` (the request itself is wrong) | `rejected`, `registry_rejected` |
   | Anything else: network, HTTP error, `SYS-ERR-001`, no JSON | `write_failed`, retried with backoff (`retry_later`); `dead` after `max_attempts` (8) |
5. **Track** (`track`), from `sent`, `held_as_draft` or `pending_approval`. `registry/pipeline.py`,
   `progress`, reads the registry database (`OAN_PULA_REGISTRY_DATABASE_URL`), with no API call:

   | It finds | Stage | Our state |
   |---|---|---|
   | No row in `incoming_raw_data` for our partner and message id | waiting | stays `sent` |
   | `FAILED` in classification, transformation or ingestion (`incoming_classified_data`) | failed | `rejected`, `registry_rejected` |
   | `g2p_intake_form_submissions.draft_status` not `FINAL` | draft | `held_as_draft`, with the registry's `remarks` |
   | `approval_status` `REJECTED` or `CANCELLED` | rejected | `rejected_by_reviewer` |
   | Approved, but no FR- number yet (`TEMP-`) | approved | stays as is |
   | An `ACTIVE` farmer in `g2p_register_farmers` with this `pula_id` and an FR- number | registered | `registered` |

   When it's `registered`, the FR- number and ids go into `farmer_map`, and `release` lets the
   waiting household members run. When the head fails, `cascade` fails them with
   `head_not_registered`.
6. **Errors.** Any unexpected error counts as a failed attempt, so a broken row cannot loop
   forever.

### 1.5 Where Pula sees the result

`src/oan_pula/api/routes_status.py`, all under `/mavuno/imports`:

| Endpoint | Gives |
|---|---|
| `GET /{intake_id}` | One record and its farmers |
| `GET /by-farm-id/{farm_id}` | Every record for a farm id |
| `GET /batches/{batch_reference}` | A batch |
| `GET /summary` | Totals by status |
| `GET /failures?format=csv&since=` | Everything that failed (`reports/failures.py`) |

Also:
- `GET /mavuno/status` is a small status page (`api/dashboard.py`).
- `GET /mavuno/health` and `GET /metrics` are for operations.
- The admin calls, which need the admin key, are in `api/routes_admin.py`: requeue, cancel,
  reload the crosswalk, and list a submission's events. Cancel is refused once the registry has
  the record.

The states are listed in `src/oan_pula/states.py`, and the error codes in `src/oan_pula/errors.py`.

### 1.6 The Pula approver (`src/oan_pula/approver.py`)

`run_reviews`, run by `review_approvals`:
1. `AweClient` gets a token from Keycloak as `pula-approver` (client credentials,
   `OAN_PULA_APPROVER_*`).
2. It lists that account's open tasks: `GET {OAN_PULA_AWE_URL}/v1/awe/tasks?status=open`.
3. For an intake task, `_read_intake` reads the farmer on the form from `g2p_intake_form_farmers`
   and anyone already holding the national ID in `g2p_register_farmers`. `review` then needs all
   of these: `import_source` `PULA`, a farm id, a national ID or RID, a location, and no other
   holder of the national ID.
4. If they pass, it approves: `POST /v1/awe/tasks/{id}/decision` with `{"action": "approve"}`.
   Otherwise it leaves the task for the officers. It never rejects, and leaves change request
   tasks alone.
5. Every decision is recorded in `approver_review`, so a task is looked at once.

### 1.7 The direct route (until the pipeline replaces it)

`write` calls `src/oan_pula/registry/writer.py` (`RegistryWriter.write`, `write_lands`). It writes
the register and history tables in one transaction, with:
- FR- and HH- numbers from the ID service (`registry/id_service.py`);
- files stored in MinIO (`MinioStore`);
- derived fields repeated from the registry (`registry/derive.py`).

It is used for `/update`, `/land-information` and known farmers in both modes, and for
everything when `OAN_PULA_DELIVERY=direct`.

### 1.8 The ledger (`src/oan_pula/db.py`)

| Table | Holds |
|---|---|
| `intake` | Each record as received (credentials removed), its hash, errors and warnings |
| `submission` | One per farmer: state, attempts, lease, `message_id`, the mapped payload, ids from the registry |
| `media` | Each file: where it came from, checks, bytes |
| `farmer_map` | `pula_id` → registry ids, once registered |
| `crosswalk_code`, `crosswalk_geo` | Pula codes and places → country pack |
| `approver_review` | The approver's decisions |
| `event` | Every state change, with who and why |

Migrations: `alembic/versions/0001_ledger.py`, `0002_approver_review.py`, `0003_pipeline_states.py`.

---

## Part 2. How the Partner API is connected

### 2.1 What has to exist

| Piece | Where it lives | Set up by |
|---|---|---|
| Partner `pula-partner`, active, with public key `pula-local-1` (RS256) | Partner Management database (`partner_management_db`: `pm_partners`, `pm_partner_keys`) | `scripts/local_pula_partner.sh` |
| The matching private key and sender settings | Our `.env`: `OAN_PULA_SIGNING_PRIVATE_KEY_PEM` (one line, `\n` for line breaks), `OAN_PULA_SIGNING_KID`, `OAN_PULA_SENDER_ID`, `OAN_PULA_PARTNER_API_URL` | Same script |
| Data model `PULA_TO_FARMER_INTAKE` and its settings | Registry database | `meta_data/zz-oan/61_pula_ingestion.sql`, loaded by the seed |
| Signature check and send-once check for Pula | Partner API image | `odk/__init__.py`, `odk/ingest.py` |
| Enricher and template | Celery image | `pula/`, `templates/pula_to_farmer_intake.j2` |

### 2.2 Registering the partner (`scripts/local_pula_partner.sh`)

1. **Key.** It reuses the key in `.env`, or makes a 2048-bit RSA key with `openssl`.
2. **Partner Management.** It copies the public key into `farmer-upstream-partner-api`, then runs
   Python there with that container's own settings:
   - It gets a token from `REGISTRY_PARTNER_API_PARTNER_MGMT_ADMIN_TOKEN_URL` as the
     `commons-services-staff-portal` client, which has the `partner_manager` role.
   - If the partner is new: `POST {pm-staff-api}/partners/requests/onboarding` with
     `{partner_id, name, keys: [{public_key, kid, algorithm}]}`. If it exists without this key:
     `POST /partners/requests/key-update`.
   - Then `POST /partners/requests/{id}/approve`, and enable the partner if it isn't active.
   - Finally it checks that `GET {pm-partner-api}/keys/pula-partner/pula-local-1` serves the key.
     This is the call the registry makes for every message.
3. **Master Data.** It adds a `g2p_partners` row only if that table exists. On this platform
   version it doesn't: partners come from Partner Management.
4. **.env.** It writes the sender settings. Delivery is left as it is.

Before 27 November the Partner Management step ran `docker exec` without `-i`. The code never
reached Python, nothing was registered, and the script still reported success. Check with the
last command in 2.6.

### 2.3 The message we send (`src/oan_pula/registry/partner.py`)

```
POST {OAN_PULA_PARTNER_API_URL}/partner/ingest_data?data_model=PULA_TO_FARMER_INTAKE
{
  "signature": "<JWT>",
  "header": {
    "message_id": "pula:ET-PIPE-0001:head:0:ab12cd34ef56:7",
    "sender_id": "pula-partner",
    "signature_algorithm": "RS256"
  },
  "message": {
    "search_response": [{"data": {
      "reg_type": "Farmer",
      "reg_record_type": "Farmer",
      "reg_records": [{"pula_id": ..., "head_pula_id": ..., "actor": ..., "sections": {...}}]
    }}]
  }
}
```

The signature (`signed_envelope`) is an RS256 JWT:
- Header: `kid` = `OAN_PULA_SIGNING_KID`.
- Claims: `iss` (our sender id), `iat`, `exp` (5 minutes later), `message_id`, and `body_sha256`.
  The last is the SHA-256 of `message` written as canonical JSON (`canonical`: sorted keys, no
  spaces).

`tests/unit/test_partner.py` checks this against the registry's own verification code.

The Partner API puts the request inside `{"body": ...}` before matching, which is why the paths
in 2.4 start with `$.body`. It answers HTTP 200 even for errors. The answer is shaped by the data
model's response template (DCI), so `parse_response` reads the body:
- `message.correlation_id` means accepted.
- `message.error.code`, or `errors[]`, means refused.

### 2.4 The registry's configuration (`meta_data/zz-oan/61_pula_ingestion.sql`)

| Table | Row | Says |
|---|---|---|
| `data_models` | `pula_to_farmer_intake` / `PULA_TO_FARMER_INTAKE` | Matches only `$.body.header.sender_id` = `pula-partner`, and answers with the DCI response template |
| `incoming_model_key_paths` | `pula_to_farmer_intake_key_path` | Where to find the message id, sender, signature and signed part: `$.body.header.message_id`, `.sender_id`, `$.body.signature`, and `$.body.message` |
| `incoming_model_semantic_patterns` | `pula_to_farmer_intake_pattern` | Farmer register, the farmer intake form (`farmer_ingestion_intake`), the business payload at `$.body.message.search_response[0].data.reg_records[0]`, and the enricher `G2PDciPulaFarmerCreateEnricherService` |
| `g2p_registry_documents`, `incoming_templates` | `pula_to_farmer_intake_document`, `_template` | The template file, uploaded by the seed (`LOAD_TEMPLATES=true`) |
| `g2p_registry_awe_policy_configurations` | the two farmer policies | Pass `import_source` to AWE, for the approver rule |

There are no register patterns for this model, so classification always treats a message as a
new farmer, never as an update.

### 2.5 What happens to the message in the registry

1. **Partner API, `POST /partner/ingest_data`.** The base controller calls the ingest service.
   The extension's `OdkSignedIngestService` (`odk/ingest.py`) sits in front of the base one
   (`install()`):
   - It finds the data model. Only models in `SIGNED_DATA_MODELS` (`odk/__init__.py`: ODK and
     Pula) get the checks below. Without that set, Pula messages would be accepted unsigned,
     because the base check is switched off.
   - Base: it reads the sender, signature and signed part from the key paths, then asks Partner
     Management for an **active** partner with that id (`require_active_partner`). If there is
     none, the answer is `PARTNER_NOT_REGISTERED`.
   - Extension (`odk/signature.py`, `verify_odk_signature`):
     - The sender must match the partner, with `RS256`.
     - The JWT's `kid` is looked up at `{pm-partner-api}/keys/{partner}/{kid}`.
     - The JWT is checked: issuer, expiry, at most 5 minutes' lifetime, `message_id`, and
       `body_sha256` against the canonical `message`.
     - Any failure is a 401, which comes back as `SYS-ERR-001`.
   - Send-once: a lock on (partner, message id). A known message id with the same content
     returns the first correlation id. With different content, it's refused.
   - Base: it stores `incoming_raw_data` and `incoming_raw_data_payloads`, and returns the
     correlation id.
2. **Celery beat and worker** (base), every 20 seconds, 4 records per step by default:
   - **Classification** writes `incoming_classified_data` (register, form, action ADD).
   - **Enrichment** (`pula/enricher.py`, `G2PDciPulaFarmerCreateEnricherService`, with `pula/sections.py`,
     `prepare`):
     - only the allowed sections, and keys a partner must not set are removed;
     - each land gets a UUID from its `land_ref`, and its crops, inputs and livestock are linked
       through `link_land_ref`;
     - an additional farmer's household is found through the registered head's `pula_id`;
     - embedded files are stored as registry documents (`odk/enricher.py`, `replace_files`);
     - the result is `{actor, oan_intake_sections}`.
   - **Transformation.** `templates/pula_to_farmer_intake.j2` outputs `oan_intake_sections` as
     JSON, into `incoming_enriched_transformed_data`.
   - **Ingestion** creates the form in `g2p_intake_form_submissions`, saves each section, then
     finalizes. The extension's finalize (`register_domain/services/household_intake.py`):
     - runs the required-field and household checks (`required_fields.py`);
     - on failure, leaves a draft with the reasons in `remarks`. That is `held_as_draft` on our
       side.
     - otherwise gets a token for the worker (`odk/worker_token.py`, `REGISTRY_CELERY_WORKERS_AWE_*`)
       and starts the AWE request.
     - `odk/actor.py` records the Pula enumerator (`actor`) as the form's creator.
3. **AWE.** The farmer intake policy's stages include `service-account-pula-approver` when
   `import_source` is `PULA` (`awe_meta_data/zz-oan/60_pula_approver.sql`; on the local stack, by
   `scripts/local_pula_approver.sh`). Our approver decides (1.6). AWE calls the registry back.
4. **Register.** The base worker writes the register and history, then allocates the FR- number.
   That's when our tracker marks the farmer `registered`.

### 2.6 Checking each piece on the local stack

```bash
# Partner Management serves the key
docker exec farmer-upstream-partner-api python -c "import httpx,os; r=httpx.get(os.environ['REGISTRY_PARTNER_API_PARTNER_MGMT_API_URL']+'/keys/pula-partner/pula-local-1'); print(r.status_code, r.json().get('algorithm'))"
# The Partner API checks Pula signatures
docker exec farmer-upstream-partner-api python -c "from openg2p_registry_farmer_extension.odk import SIGNED_DATA_MODELS; print(sorted(SIGNED_DATA_MODELS))"
# The data model is loaded
docker exec farmer-upstream-postgres psql -U postgres -d farmer_registry_db -c "select data_model_mnemonic, is_active from data_models where data_model_id='pula_to_farmer_intake'"
# Our worker's settings
docker exec oan-pula-worker-1 python -c "from oan_pula.config import get_settings as g; s=g(); print(s.delivery, s.sender_id, s.signing_kid, s.partner_api_url)"
# What the registry received from us
docker exec farmer-upstream-postgres psql -U postgres -d farmer_registry_db -c "select ingest_message_id, classification_status, receipt_date_time from incoming_raw_data where partner_id='pula-partner' order by receipt_date_time desc limit 5"
```

Expected:
- `200 RS256`
- a list containing `pula_to_farmer_intake`
- one active row
- `pipeline pula-partner pula-local-1 http://farmer-registry-partner-api:8000`
- your messages

### 2.7 When a message doesn't get through

| Seen | Where | Usual cause |
|---|---|---|
| `write_failed` with `SYS-ERR-001` | Worker log | Signature: the key isn't in Partner Management, the `kid` differs, or the clock is off by over 5 minutes |
| `PARTNER_NOT_REGISTERED` | Worker log | `pula-partner` missing or inactive in Partner Management |
| `rejected`, `REQ-...` | Status API | The request itself, such as a message id reused with different content |
| Stays `sent`, a row in `incoming_raw_data` | Registry | The registry's worker hasn't reached it yet: 20-second steps |
| `rejected`, `registry_rejected`, after `sent` | Status API | Classification, enrichment or transformation failed. The error is in `incoming_classified_data` |
| `held_as_draft` | Status API, staff portal | The form's checks; `error_detail` lists what's missing |
| Stays `pending_approval` | AWE UI | Approver off, rule missing, or the approver left it for an officer (`approver_review`) |
