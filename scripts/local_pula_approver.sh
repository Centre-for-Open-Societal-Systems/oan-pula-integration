#!/bin/sh
# Set up the Pula approver on the local registry stack. Safe to run again.
#
#  * Keycloak: a service account, pula-approver, in the farmer realm.
#  * AWE: on both stages of the farmer intake and change request policies, a rule that adds
#    it as an approver when import_source is PULA. The officers stay on the stage, so
#    anything it leaves undecided waits for a person, and other records are unaffected.
#  * Registry: passes import_source to AWE, which is how the rule can see it.
#
# The client secret goes into .env, which git ignores.
set -eu
cd "$(dirname "$0")/.."
client=pula-approver
account=service-account-$client
secret=$(sed -n 's/^OAN_PULA_APPROVER_CLIENT_SECRET=//p' .env 2>/dev/null || true)
secret=${secret:-$(openssl rand -hex 24)}

docker exec -e CLIENT="$client" -e SECRET="$secret" farmer-upstream-keycloak sh -c '
    kc=/opt/keycloak/bin/kcadm.sh
    $kc config credentials --server http://localhost:8080 --realm master --config /tmp/kc.cfg \
        --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1
    id=$($kc get clients -r farmer -q clientId="$CLIENT" --fields id --format csv --noquotes --config /tmp/kc.cfg)
    if [ -z "$id" ]; then
        $kc create clients -r farmer --config /tmp/kc.cfg -s clientId="$CLIENT" -s enabled=true \
            -s publicClient=false -s serviceAccountsEnabled=true -s standardFlowEnabled=false \
            -s directAccessGrantsEnabled=false -s secret="$SECRET" >/dev/null 2>&1
        echo "keycloak: created $CLIENT"
    else
        echo "keycloak: $CLIENT already exists"
    fi
    # A name, so AWE records "Pula Approver" as the actor rather than a raw id.
    user=$($kc get users -r farmer -q username="service-account-$CLIENT" --fields id --format csv --noquotes --config /tmp/kc.cfg)
    $kc update "users/$user" -r farmer --config /tmp/kc.cfg -s firstName=Pula -s lastName=Approver'

docker exec -i farmer-upstream-postgres psql -U postgres -d farmer_awe -q -v ON_ERROR_STOP=1 -1 <<SQL
INSERT INTO approver_rule (id, stage_id, rule_type, rule_value, kind, required, created_at, updated_at)
SELECT md5('pula-approver:' || s.id::text)::uuid::text, s.id, 'expression',
       '{"logic": {"if": [{"==": [{"var": "import_source"}, "PULA"]}, ["$account"], []]}}'::json,
       'approver', FALSE, NOW(), NOW()
FROM approval_stage s JOIN approval_policy p ON p.id = s.policy_id
WHERE p.policy_key IN ('registry.intake_form.farmer.default', 'registry.change_request.farmer.default')
ON CONFLICT (id) DO NOTHING;
SQL
echo "awe: rule on $(docker exec farmer-upstream-postgres psql -U postgres -At -d farmer_awe -c "select count(*) from approver_rule where rule_type='expression'") stages"

docker exec farmer-upstream-postgres psql -U postgres -d farmer_registry_db -q -c \
    "UPDATE g2p_registry_awe_policy_configurations SET context_field_names = '[\"import_source\"]'::json
     WHERE policy_key IN ('registry.intake_form.farmer.default', 'registry.change_request.farmer.default')"
echo "registry: import_source passed to AWE"

grep -v -E '^OAN_PULA_(APPROVER_|AWE_URL)' .env > .env.tmp
cat >> .env.tmp <<ENV
OAN_PULA_APPROVER_ENABLED=true
OAN_PULA_AWE_URL=http://awe:8000
OAN_PULA_APPROVER_TOKEN_URL=http://keycloak:8080/realms/farmer/protocol/openid-connect/token
OAN_PULA_APPROVER_CLIENT_ID=$client
OAN_PULA_APPROVER_CLIENT_SECRET=$secret
ENV
mv .env.tmp .env
chmod 600 .env
echo "wrote approver settings to .env"
