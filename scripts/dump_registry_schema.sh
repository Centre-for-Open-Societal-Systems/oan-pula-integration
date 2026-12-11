#!/bin/sh
# tests/fixtures/registry_schema.sql from a running registry database.
# Run against a stack on the target build, after every registry upgrade:
#   scripts/dump_registry_schema.sh farmer-upstream-postgres farmer_registry_db
set -eu
container=$1
database=$2
tables=""
for name in farmers households household_members farmer_phones lands crops farm_inputs livestocks membership_details; do
    tables="$tables -t g2p_register_$name -t g2p_register_history_$name"
done
# shellcheck disable=SC2086
docker exec "$container" pg_dump -U postgres -d "$database" --schema-only --no-owner --no-privileges $tables \
    -t g2p_intake_form_farmers -t g2p_intake_form_submissions -t incoming_raw_data -t incoming_classified_data \
    -t g2p_registry_documents -t g2p_register_definitions -t g2p_register_sections \
    -t g2p_intake_form_ui_tabs -t g2p_intake_form_ui_tab_sections |
    grep -v -E '^(\\|SET |SELECT pg_catalog|--|$)' |
    grep -v -E 'USING gin' > tests/fixtures/registry_schema.sql
