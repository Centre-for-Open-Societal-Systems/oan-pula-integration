# Decisions needed and findings

For the project lead and ATI. What must be decided before go-live, and what building the connector
found that the plan did not know. Question numbers continue plan §8.

## Design (2026-11-05)

Aligned with `pula-import_api`: an API, a Celery worker and Redis in this service, writing the registry's
final tables directly. No Partner API, no approval, no dependency on the registry's workers.

What that means:

- **No reviewer sees a farmer.** Validation here is the only gate. The registry's own checks
  (`coded_values.py`, `required_fields.py`) run on its save path, which a direct write does not pass through.
  So every code and location is checked here against the ETH-OAN pack, for all lists, and intake stops if a
  crosswalk holds a code outside it.
- **This service repeats registry logic.** History rows, `search_text`, `record_name`, land totals, phone
  lists, Ethiopian dates and FR-/HH- ids are done in `registry/writer.py` and `registry/derive.py`.
- **These are internal tables.** Recheck after every registry upgrade (see the runbook).
- **Not done, because the registry's workers do them on its own path:** outgest to subscribers,
  deduplication, and score and completion-score computation. Decide whether any are needed for Pula
  farmers (Q17).
- **We need write access** to the registry database and MinIO, and access to the id service.

## End-to-end result (2026-11-05)

Tested on the local `local-stack-latest` stack (`1.0.3+oan.1`) with synthetic records: real API, Redis,
Celery, registry database, id generator and MinIO. A household reached `registered` with real FR- and HH-
ids. The registry's staff API then found the farmer, opened it, and returned its sections and history.

**Not proven locally:** production location ids. Local Master Data still has the legacy catalogue, so that
run used `data/crosswalk_geo.local.csv`. Check `data/crosswalk_geo.draft.csv` against dev Master Data before
finalising it.

## Result of running real samples

The four records in `mavuno_ati_sample_3farmer.json` still don't map. Each failure traces to the data:

| Record | Why it is refused | Who can fix it |
|---|---|---|
| 1 | Kebele name not found | Pula sending codes |
| 2 | Kebele name not found (`Mana` is `Mena (Jimma)` in the pack); land has no area, on all 6 lands | Pula (Q13) |
| 3 | Kebele; Latin text in `names.amharic`; land has no area; non-head with no head id | Pula, ATI (Q11, Q13, Q14) |
| 4 | Kebele; Latin text in `names.amharic`; land has no area | Pula, ATI (Q11, Q13) |

These samples predate the October API guide, which asks for codes. The replay of real traffic (task H1)
will show the true rate.

## Updates and land information

Built to `pula-import_api`'s rules: an empty value never clears a field, lands match on `land_id`, ODK
farmers are skipped, and `/land-information` never creates a farmer. Each row that really changes gets a
history row, recorded as `PARTNER`. As this is a direct write, an update lands at once.

Decided with the project lead:

- `/batch` updates a farmer only when the `farm_id` matches. A match on national ID alone is refused
  (`id_duplicate`), including a farmer with no `pula_id` stored.
- `/update` finds the farmer by `farm_id` or national ID and never creates. The `farm_id` is the farmer's
  Mavuno ID and is never changed (decided 2026-12-03): a farmer registered under a different `farm_id` is
  refused (`farmer_mismatch`); a farmer with none stored gets the `farm_id` sent.
- An id is never made up. A farmer with no id in the payload is refused.

Still open:

- Additional farmers: the live samples have no `source_metadata.farm_id` for them, only `reference_id`, so
  `reference_id` is accepted. Confirm that, or require `farm_id` (Q19).
- Household members are matched by name, as there is no column for Pula's member id, so correcting a member's
  name adds a new member (Q20).

## Blocking go-live

| # | Decision | Owner | Status |
|---|---|---|---|
| Q3 | Sign off the kebele crosswalk | ATI | Built from the pinned `ETH-OAN` `id_map.csv`: 19,535 kebeles. 35 rows of Pula's list have no pack id |
| Q4 | Sign off what each Pula code means | ATI | All 99 codes are in the pack. 24 are judgement calls, highlighted in the spreadsheet |
| Q15 | Confirm the pack ids and the hierarchy against dev Master Data | Dev | Written as plain P-codes, region to kebele, as `odk/transform.py` writes them. The country level is not included; confirm that is right |
| Q9 | Where does this run, and what grants write access to the registry database, MinIO and the id service? | Ops | Open |

## Decide before Pula integrates

| # | Decision | Owner | Default in the code |
|---|---|---|---|
| Q5 | Confirm `pula_id`. Additional farmers use their own `farm_id`, then `reference_id` | ATI, Pula | As stated |
| Q6 | Crops, livestock and inputs with no land, or several lands | ATI | No land: dropped with a warning. Several: first land |
| Q7 | Other `survey_images[]` and `narlais_match` | ATI | `farmer_photo` is kept as the record image; the rest are dropped |
| Q11 | Latin text in `names.amharic`, in 2 of 4 samples. OAN refuses it, but local names are optional, so they could be dropped and the English names kept | ATI | Reject. `OAN_PULA_NON_GEEZ_NAME_POLICY=drop` keeps the farmer |
| Q12 | `national_id.type = fayda_qr` is live but not in the guide | Pula | Treated as a RID (29 digits) |
| Q13 | `total_land_area` is null on most sample lands. The old API refused these too | Pula | Reject |
| Q14 | A non-head with `head_registered: true` and no `member_reference_id` cannot be linked | Pula | Reject |
| Q17 | Are outgest, deduplication and scores needed for Pula farmers? This route skips them | ATI, dev | Skipped |
| Q18 | Dawuro and Gofa aren't in the pack's language list, so those farmers are refused as `code_unmapped`. Add them, or map to `OTHER`? | ATI | Refused |
| Q16 | `family_gift` has no target value | ATI | Reject as `code_unmapped` |

## Corrections to the plan

- **`farm_id` is per farmer**, not per household. The real gap is additional farmers with no `farm_id`.
- **`membership_reference_id` is not a personal id.** The API guide says it is, but in the samples it
  equals the head's `reference_id`.
- **Live payloads differ from the template.** They use location names, `names.<language>` blocks and
  image URLs as plain strings.
- **OAN is now part of `farmer-extension`.** Check `__version__` = `1.0.3+oan.1`, not the old import.
- **Location ids are plain P-codes** from the ETH-OAN pack. Kebeles are renumbered, 56 woredas have new
  codes, and 17 duplicates are merged, so a prefix can't simply be stripped.
