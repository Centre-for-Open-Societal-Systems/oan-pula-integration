#!/bin/sh
# One-time setup of oan-pula-integration on the dev cluster (registry-dev), the dev counterpart of
# scripts/local_gen2_setup.sh. Run it as a cluster admin (the kubeconfig must read Secrets in commons
# and exec into pods in farmer and commons). Safe to run again: whatever exists already is kept.
#
#   1. Namespace farmer-services and farmer:farmer-ci's access to it (ci/k8s/farmer-services-deploy-rbac.yaml).
#   2. Keycloak (commons-keycloak, realm staff): client pula-writer with a service account, given the
#      farmer-registry-staff-portal roles "Data Editor" and "Intake Officer". An existing client keeps its secret.
#   3. Registry database (commons-postgresql, database farmer_registry): login pula_reader with SELECT on the
#      tables the service reads.
#   4. Partner Management: partner pula-partner with the RS256 public key pula-dev-1, approved.
#   5. The Secret oan-pula-integration in farmer-services, which the Jenkinsfile's "Deploy (dev)" checks for.
#      Values already in it are kept, so the service's own database password and the signing key never change
#      on a re-run.
#
# Needs kubectl, openssl and jq where it runs.
# Usage:  KUBECONFIG=<cluster-admin kubeconfig for dev> scripts/dev_gen2_setup.sh
# Then re-run the develop build. The script prints MAVUNO_API_KEY when it makes a new one: give it to Pula.
set -eu
cd "$(dirname "$0")/.."

NS=farmer-services
SECRET=oan-pula-integration
CLIENT=pula-writer
PARTNER=pula-partner
KID=pula-dev-1
REGISTRY_DB=farmer_registry
REGISTRY_DB_HOST=commons-postgresql.commons.svc.cluster.local
KEYCLOAK_URL=http://commons-keycloak.commons.svc.cluster.local
PARTNER_API=deploy/farmer-registry-partner-api   # namespace farmer
POSTGRES=statefulset/commons-postgresql            # namespace commons

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
umask 077

secret_value() {  # existing value of a key of a Secret, empty if there is none
    kubectl -n "$1" get secret "$2" -o "jsonpath={.data.$3}" 2>/dev/null | base64 -d 2>/dev/null || true
}
existing() { secret_value "$NS" "$SECRET" "$1"; }
random() { openssl rand -hex 24; }

# 1. Namespace and access.
kubectl apply -f ci/k8s/farmer-services-deploy-rbac.yaml

# Values kept from an earlier run, or new ones.
pg_password=$(existing POSTGRES_PASSWORD); pg_password=${pg_password:-$(random)}
api_key=$(existing MAVUNO_API_KEY); new_api_key=${api_key:+no}; api_key=${api_key:-$(random)}
reader_url=$(existing MAVUNO_GEN2_REGISTRY_DATABASE_URL)
reader_password=$(printf '%s' "$reader_url" | sed -n 's|^postgresql://pula_reader:\([^@]*\)@.*|\1|p')
reader_password=${reader_password:-$(random)}
existing MAVUNO_GEN2_SIGNING_PRIVATE_KEY_PEM > "$work/pula.key"
if [ ! -s "$work/pula.key" ]; then
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$work/pula.key" 2>/dev/null
fi
openssl pkey -in "$work/pula.key" -pubout -out "$work/pula.pub"

# 2 and 4. Keycloak and Partner Management, from inside the partner API pod: it has Python with httpx and
# the Partner Management admin credentials (REGISTRY_PARTNER_API_PARTNER_MGMT_ADMIN_*). The Keycloak admin
# password and the public key go in on stdin, never on a command line.
kc_password=$(secret_value commons commons-keycloak admin-password)
[ -n "$kc_password" ] || { echo "cannot read Secret commons/commons-keycloak (admin-password)" >&2; exit 1; }
cat > "$work/setup.py" <<'PY'
import json, secrets, sys

import httpx

I = json.load(sys.stdin)
kc = I["keycloak_url"]
token = httpx.post(f"{kc}/realms/master/protocol/openid-connect/token", data={
    "grant_type": "password", "client_id": "admin-cli",
    "username": "admin", "password": I["keycloak_password"]}).raise_for_status().json()["access_token"]
k = httpx.Client(base_url=f"{kc}/admin/realms/staff", headers={"Authorization": f"Bearer {token}"}, timeout=30)

def client_id(name):
    found = k.get("/clients", params={"clientId": name}).raise_for_status().json()
    return found[0]["id"] if found else None

client = I["client"]
cid = client_id(client)
if cid is None:
    k.post("/clients", json={
        "clientId": client, "enabled": True, "publicClient": False, "serviceAccountsEnabled": True,
        "standardFlowEnabled": False, "directAccessGrantsEnabled": False,
        "secret": secrets.token_hex(24)}).raise_for_status()
    cid = client_id(client)
    print(f"keycloak: created {client}", file=sys.stderr)
else:
    print(f"keycloak: {client} already exists, its secret is kept", file=sys.stderr)
client_secret = k.get(f"/clients/{cid}/client-secret").raise_for_status().json()["value"]
user = k.get(f"/clients/{cid}/service-account-user").raise_for_status().json()
user.update(firstName="Pula", lastName="Integration")
k.put(f"/users/{user['id']}", json=user).raise_for_status()
portal = client_id("farmer-registry-staff-portal")
if portal is None:
    sys.exit("keycloak: client farmer-registry-staff-portal not found in realm staff")
# "Intake Officer" stays: the registry asks for it to upload the files of an update.
roles = [k.get(f"/clients/{portal}/roles/{name}").raise_for_status().json()
         for name in ("Intake Officer", "Data Editor")]
k.post(f"/users/{user['id']}/role-mappings/clients/{portal}", json=roles).raise_for_status()
print(f"keycloak: {client} may make change requests", file=sys.stderr)

import os
E = os.environ
P = "REGISTRY_PARTNER_API_PARTNER_MGMT_ADMIN_"
partner, kid = I["partner"], I["kid"]
token = httpx.post(E[P + "TOKEN_URL"], data={
    "grant_type": "client_credentials", "client_id": E[P + "CLIENT_ID"],
    "client_secret": E[P + "CLIENT_SECRET"]}).raise_for_status().json()["access_token"]
pm = httpx.Client(base_url=E[P + "API_URL"], headers={"Authorization": f"Bearer {token}"}, timeout=30)
known = pm.get(f"/partners/{partner}").status_code == 200
keys = pm.get(f"/partners/{partner}/keys").json() if known else []
keys = keys if isinstance(keys, list) else keys.get("keys", [])
if not any(key["kid"] == kid and key["status"] == "active" for key in keys):
    body = {"partner_id": partner, "description": "oan-pula-integration, dev",
            "keys": [{"kid": kid, "algorithm": "RS256", "public_key": I["public_key"]}]}
    if not known:
        body.update(name="Pula (Mavuno)", org_name="Pula")
    made = pm.post("/partners/requests/" + ("key-update" if known else "onboarding"), json=body)
    made.raise_for_status()
    pm.post(f"/partners/requests/{made.json()['id']}/approve",
            json={"notes": "oan-pula-integration dev setup"}).raise_for_status()
print(f"partner management: {partner} signs with {kid}", file=sys.stderr)

print(client_secret)
PY
client_secret=$(
    jq -n --arg keycloak_url "$KEYCLOAK_URL" --arg keycloak_password "$kc_password" \
        --arg client "$CLIENT" --arg partner "$PARTNER" --arg kid "$KID" \
        --rawfile public_key "$work/pula.pub" '$ARGS.named' |
    kubectl -n farmer exec -i "$PARTNER_API" -- python -c "$(cat "$work/setup.py")"
)
[ -n "$client_secret" ] || { echo "no client secret came back from Keycloak" >&2; exit 1; }

# 3. Registry database login. The SQL, with the password, goes in on stdin; the postgres password is read
# inside the pod. Tables missing on this registry are skipped rather than failing the grant.
kubectl -n commons exec -i "$POSTGRES" -- sh -c \
    'PGPASSWORD="${POSTGRES_PASSWORD:-$(cat "${POSTGRES_PASSWORD_FILE:-/dev/null}")}" \
     psql -h 127.0.0.1 -U postgres -d '"$REGISTRY_DB"' -q -v ON_ERROR_STOP=1' <<SQL
DO \$\$
DECLARE t text;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pula_reader') THEN
        CREATE ROLE pula_reader LOGIN;
    END IF;
    EXECUTE format('ALTER ROLE pula_reader PASSWORD %L', '$reader_password');
    FOREACH t IN ARRAY ARRAY['g2p_register_farmers', 'g2p_register_households', 'g2p_register_household_members',
        'g2p_register_farmer_phones', 'g2p_register_lands', 'g2p_register_crops', 'g2p_register_farm_inputs',
        'g2p_register_livestocks', 'g2p_register_membership_details', 'g2p_register_definitions',
        'g2p_register_sections', 'g2p_register_ui_tabs', 'g2p_register_ui_tab_sections',
        'g2p_register_change_requests', 'g2p_register_change_request_payloads',
        'g2p_intake_form_farmers', 'g2p_intake_form_submissions',
        'incoming_raw_data', 'incoming_classified_data'] LOOP
        IF to_regclass('public.' || t) IS NULL THEN
            RAISE NOTICE 'table % not found, skipped', t;
        ELSE
            EXECUTE format('GRANT SELECT ON public.%I TO pula_reader', t);
        END IF;
    END LOOP;
END \$\$;
GRANT CONNECT ON DATABASE $REGISTRY_DB TO pula_reader;
GRANT USAGE ON SCHEMA public TO pula_reader;
SQL
echo "registry database: pula_reader may read $REGISTRY_DB"

# 5. The Secret. Values go through files, never on a command line; optional keys already there are kept.
printf '%s' "$pg_password" > "$work/POSTGRES_PASSWORD"
printf '%s' "postgresql://mavuno:$pg_password@oan-pula-integration-postgres:5432/mavuno_import" > "$work/DATABASE_URL"
printf '%s' "$api_key" > "$work/MAVUNO_API_KEY"
printf '%s' "$client_secret" > "$work/MAVUNO_GEN2_CLIENT_SECRET"
printf '%s' "postgresql://pula_reader:$reader_password@$REGISTRY_DB_HOST:5432/$REGISTRY_DB" \
    > "$work/MAVUNO_GEN2_REGISTRY_DATABASE_URL"
cp "$work/pula.key" "$work/MAVUNO_GEN2_SIGNING_PRIVATE_KEY_PEM"
for optional in MAVUNO_GEN2_ADMIN_API_KEY MAVUNO_GEN2_APPROVER_CLIENT_SECRET; do
    value=$(existing "$optional")
    [ -z "$value" ] || printf '%s' "$value" > "$work/$optional"
done
set --
for key in POSTGRES_PASSWORD DATABASE_URL MAVUNO_API_KEY MAVUNO_GEN2_CLIENT_SECRET \
           MAVUNO_GEN2_REGISTRY_DATABASE_URL MAVUNO_GEN2_SIGNING_PRIVATE_KEY_PEM \
           MAVUNO_GEN2_ADMIN_API_KEY MAVUNO_GEN2_APPROVER_CLIENT_SECRET; do
    [ -f "$work/$key" ] && set -- "$@" "--from-file=$key=$work/$key"
done
kubectl -n "$NS" create secret generic "$SECRET" "$@" --dry-run=client -o yaml | kubectl apply -f -
echo "secret: $NS/$SECRET is ready"

if [ "${new_api_key:-}" != no ]; then
    echo "New MAVUNO_API_KEY (send it to Pula over a secure channel; it is also in the Secret):"
    echo "  kubectl -n $NS get secret $SECRET -o jsonpath='{.data.MAVUNO_API_KEY}' | base64 -d"
fi
echo "Done. Re-run the develop build of oan-pula-integration."
