# Pula → Farmer Registry through the ingestion pipeline: implementation plan

Status: draft for review (2026-11-11). Replaces the delivery part of
[implementation-plan.md](implementation-plan.md); the API, validation, mapping and ledger stay.

## 1. Decision

Pula records reach the registry through its own ingestion pipeline, not by direct database
insertion:

- **New farmers** go through the Partner API, a thin **Pula enricher** in the registry, and an
  intake form.
- **Updates and land information** go through **change requests** made with the Staff API.
- **Approval** is done by a **Pula approver**: a service account that AWE assigns tasks to. It
  approves what passes its checks and leaves the rest to the officers on the same stage.

The registry then creates every farmer on its normal path: its own validation, history, FR- ids,
outgest, deduplication and scores. Nothing here writes registry tables.

Direct insertion stays available behind a setting until the new route is proven, then is removed.

## 2. Flow

```
Pula ─► our API: validate, map ─► ledger ─► Celery worker
                                               │ new farmer: signed POST /partner/ingest_data
                                               │ update / land: Staff API create_change_request
                                               ▼
        Registry: classify ─► Pula enricher ─► template ─► intake form ─► finalize
                  (new farmer)                                │  registry checks run here
                                                              ▼
        AWE: stage 1 task, stage 2 task ─► Pula approver (our Celery beat) approves,
                                           or leaves it for the officers
                                                              ▼
        Registry: register rows, history, FR- id, outgest, dedup, scores
                                                              ▼
        our tracker ─► ledger state "registered" ─► Pula status API
```

## 3. What changes in this service

| Part | Today | After |
|---|---|---|
| API, contract, validation, ledger, media | Keep | Keep |
| Mapping (`mapping/`) | OAN section names from the old `oan-extension` | Rename to `develop`'s section mnemonics (§7) |
| Delivery | `registry/writer.py` writes register tables | Signed Partner API sender + Staff API change requests |
| Derived fields (`registry/derive.py`) | Repeated here | Removed: the registry does them |
| Tracking | None needed | Poll the pipeline and approval status until registered |
| Approval | None | Pula approver (`approver.py`, built and unit tested) |
| Code-list guard | Required | Kept as a pre-check; the registry's own checks now also run |

## 4. Registry changes (PR to `farmer-registry`, branch from `local-stack-latest`)

| # | Change | Notes |
|---|---|---|
| R1 | Data model `pula_to_farmer_intake`: key paths, semantic pattern to the farmer intake form, template, enricher class | New `meta_data/zz-oan/61_pula_ingestion.sql`, modelled on `60_odk_ingestion.sql` |
| R2 | Signature and send-once checks for Pula, not only ODK | `odk/ingest.py` compares against one model id; make it a set. Without this the endpoint accepts unsigned writes |
| R3 | `PulaToFarmerIntakeEnricher` | Thin: store embedded files (reuse `replace_files`), give each land a UUID and link its crops, livestock and inputs, resolve an additional farmer's household by the head's `pula_id`, drop anything a partner must not set |
| R4 | Template `pula_farmer_transform.j2` | Returns the enriched sections; seed image must copy it (as the ODK template is copied) |
| R5 | Partner `pula-partner` in Partner Management, with its RS256 key | Seed or ops |
| R6 | AWE: Pula approver rule on both stages of the farmer intake and change request policies; `import_source` passed to AWE | Done on the local stack by `scripts/local_pula_approver.sh`; turn into seed SQL |
| R7 | Keycloak clients: `pula-approver` (AWE tasks) and a Pula Staff API client (`changeRequest:create`, `incomingMessage:view`, `register:view`) | Local: script. Environments: ops |
| R8 | Required fields for Pula: identity document, membership section | **Needs ATI's decision (§10).** Until then Pula intakes stay as drafts |
| R9 | Local stack: `seed.py` loads only top-level AWE seeds, so the `zz-oan` approval policies never load | One-line glob fix in `local/upstream/seed.py` |
| R10 | Throughput: the pipeline beats process a few records per 20 s per stage | Tune for loads like the 2,100-record ATI file |

## 5. Changes in this service

| # | Change |
|---|---|
| S1 | Rename mapped sections to `develop`'s mnemonics, and check them against the live form in a test |
| S2 | Sender: RS256-signed envelope, message id fixed per submission so retries are safe, files embedded as base64 for the enricher |
| S3 | Tracker: read classification, transformation and ingestion status; then approval status; then the register row and FR- id |
| S4 | Pula approver: already built (`approver.py`, 12 tests). Extend `review` to change request tasks |
| S5 | Updates: one Staff API change request per changed section, with ADD / UPDATE rows matched to what the register holds |
| S6 | `/land-information`: change requests that ADD or UPDATE land rows under the farmer |
| S7 | Setting `delivery = direct \| pipeline`; remove `registry/writer.py` and `derive.py` once the pipeline is proven |
| S8 | States: add `sent`, `held_as_draft`, `pending_approval`, `rejected_by_reviewer`; codes `registry_rejected`, `reviewer_rejected`, `in_registry_review`; keep the status API shape |

### Progress (2026-11-11)

| Item | State |
|---|---|
| R1–R4, R6 | Written in `farmer-registry-pula-develop` (branch `feature/pula-ingestion-develop`, uncommitted); `pula/sections.py` has 8 tests. Not yet run in a registry image |
| R5, R7 | Not started (Partner Management key; Staff API client) |
| R8 | Waiting on D1, D2 |
| R9 | Fix known (`rglob` in `local/upstream/seed.py`); not applied |
| S1 | Done |
| S2 | Done: `registry/partner.py`, signed as `odk/signature.py` verifies; tested against those checks |
| S3 | Done: `registry/pipeline.py`, reading the pipeline, intake and register tables |
| S7 | Done for new farmers: `OAN_PULA_DELIVERY=pipeline`. Known farmers, `/update` and `/land-information` still go directly |
| S8 | Done, migration `0003` |
| S4 (change requests), S5, S6 | Phase 3 |

A resend for a farmer the registry is still reviewing is refused as `in_registry_review`: the
registry holds that payload and decides it there. Admin cancel is refused for the same reason.

## 6. The Pula approver

- **Identity:** Keycloak service account `pula-approver` (`service-account-pula-approver` to AWE),
  named "Pula Approver" so decisions show a readable actor.
- **Routing:** an AWE expression rule adds it to a stage when `import_source` is `PULA`. The
  officers stay on the stage, so ODK records are unaffected and anything left open has a human.
- **Checks before approving:** Pula import source, a farm id, a national id, a location, and no
  other farmer holding the national id. The registry's own form checks have already run at
  finalize.
- **It never rejects.** A record it can't vouch for is recorded as `left_for_officer` with the
  reason, and an officer decides it.
- **Both stages** are approved by the same account. That meets the registry's process but is not
  independent review: ATI must accept it (§10).

Proven on the local stack: a service-account decision on both stages made the registry create the
farmer (`FR-9153021605`). Not yet proven: the approver running inside our Docker worker.

## 7. Mapping changes

`develop` merged OAN into `farmer-extension` and renamed the form's sections. Live mnemonics:

| Ours today | `develop` |
|---|---|
| `fr_farmer_household_lookup` | `farmer_household_lookup` |
| `oan_fr_farmer_identity` | `farmer_identity` |
| `oan_fr_farmer_name`, `oan_fr_farmer_personal_details` | `farmer_personal_details` (names now in it) |
| `oan_fr_farmer_photo` | `farmer_photo` |
| `oan_fr_farmer_phones` | `farmer_phones` |
| (email inside personal details) | `farmer_email` |
| `oan_fr_farmer_socio_and_health` | `farmer_socio_economic_health` |
| `oan_hh_information`, `hh_members` | `household_information`, `hh_members` |
| `oan_fr_farmer_location` | `farmer_location` |
| `oan_fr_farmer_land` | `farmer_lands` |
| `oan_intake_fr_farmer_crops`, `_farm_input`, `_livestocks` | `farmer_crops_intake`, `farmer_farm_inputs_intake`, `farmer_livestock_intake` |
| `oan_fr_farmer_membership` | `farmer_membership` (**required** on the form) |
| `oan_fr_docs` | `farmer_documents` (identity document **required**) |

Location is written as the ETH-OAN pack's plain P-codes. The registry's own sample loader writes
the hierarchy with `level`, `level_id`, `level_mnemonic` and a `lowest_level_value_id`; match that
shape, and confirm on dev whether the country level is included.

## 8. Phases

| Phase | Work | Done when |
|---|---|---|
| **0. Decisions** | §10 answered | ATI has decided on the identity document, membership and auto-approval |
| **1. Registry PR** | R1–R7, R9, and R8 once decided | One signed synthetic Pula record becomes an intake on the local stack |
| **2. New farmers** | S1–S4, S7, S8 | A synthetic household goes from our API to `registered`, approved by the Pula approver, with nobody touching it |
| **3. Updates and land** | S5, S6, S4 for change requests | A re-send and a land update reach the register as approved change requests |
| **4. Switch-over** | Delivery set to `pipeline`; Pula guide updated; direct writer removed | All tests pass on the pipeline; the ATI file's sample loads at an acceptable rate (R10) |
| **5. Dev and staging** | Production location ids checked against dev Master Data; keys and clients set up by ops | A staging run with real configuration |

Phases 1 and 2 can run side by side once Phase 0 is answered.

## 9. Testing

- **Unit:** mapping to `develop` sections, against the form's live section list; signing, against
  the registry's own verification code; the approver's `review`.
- **Local stack, end to end:** new household; additional farmer joining the head's household;
  update; land added and updated; record left for an officer; duplicate national id; ODK farmer
  left alone; expired image.
- **Load:** a slice of the ATI file (synthetic or with ATI's agreement), to size R10.

## 10. Decisions needed

| # | Question | Owner |
|---|---|---|
| D1 | Relax the identity document requirement for `import_source=PULA`? Pula has no ID scans, so without this every new farmer stays a draft | ATI |
| D2 | Make the membership section optional for Pula, or have Pula send it? | ATI, Pula |
| D3 | Accept one service account approving both stages, with no person involved? | ATI |
| D4 | Additional farmers: accept `reference_id` as their id, or require their own `farm_id`? | Project lead |
| D5 | Are outgest, deduplication and scores wanted for Pula farmers? (They now run automatically) | ATI |

## 11. Risks

| Risk | Mitigation |
|---|---|
| D1 is refused | Pula must start collecting ID scans; nothing else gets new farmers past finalize |
| Pipeline throughput | Tune beats (R10); load in batches and watch queue depth |
| Message size with embedded certificates | Confirm the Partner API's body limit; cap files as today |
| Update semantics differ from the old service | One change request per section, built from a diff against the register; covered by Phase 3 tests |
| Local stack reset drops AWE policies and approver setup | R9 fix; keep `scripts/local_pula_approver.sh` |
| Registry upgrades | Far less exposure than direct insertion: only the section mnemonics and the change request API are depended on |
