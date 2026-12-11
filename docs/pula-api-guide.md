# Pula import API: what changes

<!-- DRAFT. Not ready to send: settle the items marked REVIEW first. -->

The paths, the API key header and the request format stay the same. What changes is what happens
after you send a record, and how you find out the result.

## What is different

| | Before | Now |
|---|---|---|
| A farmer is registered | When the import finishes | **Shortly after validation passes** |
| Bad data | Found later, in the background | **Most of it is refused in the response** |
| Finding the result | No way through the API | **Status endpoints, below** |
| Resending a changed record | Updates the farmer | Updates the farmer, as before |
| `POST /mavuno/imports/land-information` | Available | Available, as before |

## Sending records

`POST /mavuno/imports/batch` takes 1 to 10 records with the header `X-Mavuno-Api-Key`, as today.

Each record gets its own result. `queued` means it passed validation and is waiting to be written. It
does not mean the farmer is registered yet.

```json
{ "index": 0, "record_id": "mavuno-ET-1", "status": "queued", "intake_id": 42, "warnings": [] }
```

`rejected` lists every problem with the record, so you can fix them all at once:

```json
{
  "index": 0, "record_id": "mavuno-ET-1", "status": "rejected", "intake_id": 43,
  "reason": "location_unmapped", "error": "farmer.location: kebele not found under the woreda sent",
  "errors": [{ "code": "location_unmapped", "field": "farmer.location", "message": "..." }]
}
```

Records are independent: one rejected record does not affect the others in the request.

## Rules to check on your side

- **Send location codes.** `region_code`, `zone_code`, `woreda_code` and `kebele_code`. Names are
  matched only as a fallback, and many do not match.
- **Languages:** `dwr` (Dawuro) and `gof` (Gofa) aren't accepted yet.
- **Send `total_land_area` for every land**, at least 0.01 hectares.
- **Amharic and Tigrinya names must be in Ge'ez script.** Do not put Latin text in `names.amharic`.
- **Every farmer needs an id.** `source_metadata.farm_id` is required. Each additional farmer needs their own
  `source_metadata.farm_id` or `reference_id`; a record without one is refused.
- **A farmer who is not the head** needs the head's id in
  `household.registration_links.member_reference_id`.
- **Image links** are fetched as soon as the record arrives, from S3 over HTTPS. A link that fails
  leaves the land without a certificate and adds a warning. The record still goes ahead.

<!-- REVIEW: the Ge'ez rule depends on ATI's decision (Q11), and the languages on Q18. -->

## Finding out what happened

All of these use the same API key.

| Call | Gives you |
|---|---|
| `GET /mavuno/imports/{intake_id}` | One record and its farmers |
| `GET /mavuno/imports/by-farm-id/{farm_id}` | Every record for a farm id |
| `GET /mavuno/imports/batches/{batch_reference}` | Every record in a batch |
| `GET /mavuno/imports/summary` | Totals by status |
| `GET /mavuno/imports/failures?format=csv&since=...` | Everything that failed |

Each farmer in a record has a `state`. Additional farmers wait for their head, so they start later.

| `state` | Meaning |
|---|---|
| `validated`, `media_ready`, `ready`, `write_failed` | In progress |
| `waiting_for_head` | Waiting for the household head to be registered |
| `sent`, `pending_approval` | With the registry, waiting for its checks and approval |
| `held_as_draft` | The registry kept it as a draft: something it requires is missing. See `error_detail` |
| `registered` | Done. `functional_record_id` is the farmer's registry number, and `operation` says `created` or `updated` |
| `skipped` | Nothing changed, on purpose: the farmer came from ODK. See `error_detail` |
| `rejected`, `rejected_by_reviewer`, `dead` | Failed. See `error_code` and `error_detail` |

## Resending

| You send | Result |
|---|---|
| The same record again, even with new image links | `queued`, `duplicate: true`. Nothing new happens |
| A changed record not yet written | Replaces the old one |
| A changed record for a registered farmer | **Updates the farmer** |

Updates work as they did before:

- `POST /mavuno/imports/batch` updates a farmer only when the `farm_id` matches.
- Send the **complete** record. An empty value leaves the stored value alone; it never clears it.
- A land with an existing `land_id` is updated. Crops and livestock are matched by type.
- Farmers registered through ATI's own field app (ODK) are not changed. The record ends as `skipped`.
- A national ID already held under a different `farm_id` is refused as `id_duplicate`.

## Updating a farmer: `/update`

`POST /mavuno/imports/update` takes the same request as `/batch`, but it only updates.

- The farmer is found by `farm_id`, then by national ID.
- The `farm_id` is the farmer's Mavuno ID in the registry and is **never changed**. If the national ID
  belongs to a farmer registered under a different `farm_id`, the record fails with `farmer_mismatch`
  and nothing is changed. Contact ATI if a `farm_id` really needs correcting.
- A farmer registered with no `farm_id` (for example, before Mavuno IDs were recorded) is found by
  national ID and gets the `farm_id` you send.
- It never creates a farmer: no match fails with `farmer_not_found`.
- If `farm_id` and the national ID match different farmers, it fails with `farmer_mismatch`.
- ODK farmers are left alone, as above.

## Adding or updating land only

`POST /mavuno/imports/land-information` adds or updates lands for a farmer who already exists. It never
creates a farmer.

```json
{
  "batch_reference": "mavuno-land-batch-001",
  "records": [{
    "record_id": "mavuno-ET-0001",
    "farm_id": "ET-0001",
    "national_id": { "type": "uid", "value": "111122223333" },
    "land_information": [{
      "land_id": "LAND-2", "ownership_type": "tenant", "total_land_area": 0.75,
      "kebele_code": "70203888013"
    }]
  }]
}
```

- Every item needs a `land_id`. A missing one fails the whole request with `422`.
- Owned land also needs a kebele and a certificate.
- A kebele must be in the farmer's registered woreda.
- The `farm_id` must be the farmer's registered one. A match on `national_id` under another `farm_id` fails
  with `id_duplicate`; correct it through the update endpoint first.
- If `farm_id` and `national_id` match different farmers, the record fails with `farmer_mismatch`.
- If no farmer matches, it fails with `farmer_not_found`. Send the farmer through the batch endpoint first.
- A record that arrives while its farmer is still being processed waits for it.

The response has the same shape as the batch endpoint, and the status endpoints work the same way.

## Error codes

| Code | Meaning |
|---|---|
| `contract_invalid` | A required field is missing or malformed |
| `code_unmapped` | A value has no match in the registry's lists |
| `location_unmapped` | The kebele was not found under that woreda |
| `id_invalid` | The national ID has the wrong format |
| `id_duplicate` | Another farmer already holds this national ID |
| `farmer_not_found`, `farmer_mismatch` | See Adding or updating land only |
| `head_not_registered` | The household head failed or was not registered in time |
| `in_registry_review` | The previous record for this farmer is still awaiting the registry's approval; resend once it is registered |
| `registry_rejected` | The registry refused the record. See `error_detail` |
| `reviewer_rejected` | A registry officer rejected the record. See `error_detail` |
