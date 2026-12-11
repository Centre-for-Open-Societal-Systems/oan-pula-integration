#!/bin/sh
# Register pula-partner and its signing key on the local registry stack. Safe to run again.
#
#  * Key: an RS256 key pair. The private key goes into .env (git ignores it), on one line
#    with \n for line breaks; a re-run reuses it.
#  * Partner Management: an onboarding request for pula-partner with the public key,
#    approved by the commons-services-staff-portal service account (it has the
#    partner_manager role). If the partner exists without this key, a key-update
#    request instead. The registry fetches the key from pm-partner-api to check each
#    message's signature.
#  * Master Data: a g2p_partners row for pula-partner, if this registry version still
#    looks partners up there (it answers PARTNER_NOT_REGISTERED otherwise).
#  * .env: the sender settings. Delivery is left as it is: set OAN_PULA_DELIVERY=pipeline
#    yourself when you want new farmers to go through the pipeline.
set -eu
cd "$(dirname "$0")/.."
partner=pula-partner
kid=pula-local-1
umask 077

pem=$(sed -n 's/^OAN_PULA_SIGNING_PRIVATE_KEY_PEM=//p' .env 2>/dev/null || true)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [ -n "$pem" ]; then
    printf '%b\n' "$pem" | sed '/^$/d' > "$work/private.pem"
    echo "key: reusing the key in .env"
else
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$work/private.pem" 2>/dev/null
    echo "key: generated a new RS256 key"
fi
openssl pkey -in "$work/private.pem" -pubout -out "$work/public.pem"

docker cp "$work/public.pem" farmer-upstream-partner-api:/tmp/pula-public.pem
docker exec -i -e PARTNER="$partner" -e KID="$kid" farmer-upstream-partner-api python - <<'PY'
import os
import sys

import httpx

partner, kid = os.environ["PARTNER"], os.environ["KID"]
public_key = open("/tmp/pula-public.pem").read()
token_url = os.environ["REGISTRY_PARTNER_API_PARTNER_MGMT_ADMIN_TOKEN_URL"]
token = httpx.post(token_url, data={
    "grant_type": "client_credentials",
    "client_id": os.environ["REGISTRY_PARTNER_API_PARTNER_MGMT_ADMIN_CLIENT_ID"],
    "client_secret": os.environ["REGISTRY_PARTNER_API_PARTNER_MGMT_ADMIN_CLIENT_SECRET"]},
    timeout=30).raise_for_status().json()["access_token"]
admin = httpx.Client(base_url=os.environ["REGISTRY_PARTNER_API_PARTNER_MGMT_ADMIN_API_URL"],
                     headers={"Authorization": f"Bearer {token}"}, timeout=30)
fetch = httpx.Client(base_url=os.environ["REGISTRY_PARTNER_API_PARTNER_MGMT_API_URL"], timeout=30)

prefix = ""
for candidate in ("", "/v1"):
    if admin.get(f"{candidate}/partners").status_code != 404:
        prefix = candidate
        break

existing = admin.get(f"{prefix}/partners/{partner}")
key = {"public_key": public_key, "kid": kid, "algorithm": "RS256"}
if existing.status_code == 200:
    kids = {k["kid"]: k.get("status") for k in admin.get(f"{prefix}/partners/{partner}/keys").json()}
    if kid in kids:
        print(f"partner management: {partner} already has key {kid} ({kids[kid]})")
        request = None
    else:
        request = admin.post(f"{prefix}/partners/requests/key-update", json={
            "partner_id": partner, "description": "Local Pula signing key", "keys": [key]})
else:
    request = admin.post(f"{prefix}/partners/requests/onboarding", json={
        "partner_id": partner, "name": "Pula (Mavuno)", "org_name": "Pula",
        "description": "oan-pula-integration, local stack", "keys": [key]})
if request is not None:
    if request.status_code >= 300:
        sys.exit(f"partner management refused the request: {request.status_code} {request.text[:400]}")
    request_id = request.json()["id"]
    approved = admin.post(f"{prefix}/partners/requests/{request_id}/approve",
                          json={"notes": "local stack"})
    if approved.status_code >= 300:
        sys.exit(f"partner management did not approve: {approved.status_code} {approved.text[:400]}")
    print(f"partner management: {request.json()['request_type']} request approved for {partner}")
if admin.get(f"{prefix}/partners/{partner}").json().get("status") != "active":
    admin.post(f"{prefix}/partners/{partner}/enable")

served = fetch.get(f"/keys/{partner}/{kid}")
if served.status_code != 200 or served.json().get("algorithm") != "RS256":
    sys.exit(f"pm-partner-api does not serve the key: {served.status_code} {served.text[:300]}")
print(f"pm-partner-api: serves {partner}/{kid} (RS256)")
PY

docker exec -i farmer-upstream-postgres psql -U postgres -d farmer_master_data_db -q <<SQL
DO \$\$
BEGIN
  IF to_regclass('public.g2p_partners') IS NOT NULL THEN
    INSERT INTO g2p_partners (partner_id, partner_mnemonic, keymanager_reference_id, is_active)
    VALUES ('$partner', '$partner', '$partner', TRUE)
    ON CONFLICT (partner_id) DO UPDATE SET is_active = TRUE;
    RAISE NOTICE 'master data: g2p_partners has $partner';
  ELSE
    RAISE NOTICE 'master data: no g2p_partners table; partners come from Partner Management';
  END IF;
EXCEPTION WHEN others THEN
  RAISE NOTICE 'master data: could not add $partner to g2p_partners (%)', SQLERRM;
END
\$\$;
SQL

one_line=$(awk 'BEGIN{ORS="\\n"} {print}' "$work/private.pem")
touch .env
grep -v -E '^OAN_PULA_(SIGNING_|SENDER_ID|PARTNER_API_URL|DATA_MODEL)' .env > .env.tmp || true
cat >> .env.tmp <<ENV
OAN_PULA_PARTNER_API_URL=http://farmer-registry-partner-api:8000
OAN_PULA_SENDER_ID=$partner
OAN_PULA_SIGNING_KID=$kid
OAN_PULA_SIGNING_PRIVATE_KEY_PEM=$one_line
ENV
mv .env.tmp .env
chmod 600 .env
echo "wrote sender settings to .env (delivery unchanged: $(sed -n 's/^OAN_PULA_DELIVERY=//p' .env | grep . || echo direct))"
