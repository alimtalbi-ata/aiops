#!/usr/bin/env bash
# Disposable, local GitHub runner only; no runtime, network target or installed volumes.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted &&
   ${GITHUB_REF_NAME:-} == archive/v3-e17-read-schema-upgrade-20261210 && -d ${RUNNER_TEMP:-/nonexistent} ]]
unset PGHOST PGHOSTADDR PGPORT PGUSER PGSERVICE PGSERVICEFILE PGOPTIONS PGDATABASE
source_db=aiops_e17_schema_source_ci
copy_db=aiops_e17_schema_copy_ci
pg() { sudo -u postgres psql -X -h /var/run/postgresql -v ON_ERROR_STOP=1 "$@"; }

sudo systemctl start postgresql
pg -d postgres -c "CREATE DATABASE $source_db"
for sql in 001_schema.sql 004_operational_model.sql 008_event_idempotency.sql 010_e17_lab_ownership.sql 011_e17_lab_decision_grants.sql; do
  pg -d "$source_db" --single-transaction -f "db/migrations/$sql"
done
pg -d "$source_db" --single-transaction <<'SQL'
INSERT INTO aiops.incidents (incident_id,title,severity,state,opened_at,source,synthetic)
VALUES ('INC-CI-INGEST-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','E17 migration fixture','P1','OPEN',clock_timestamp(),'CI',true);
INSERT INTO aiops.runs (run_id,incident_id,mode,scenario_id,status,idempotency_key)
VALUES ('RUN-AAAAAAAAAAAAAAAA','INC-CI-INGEST-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','DEMO','CI-INGEST','CREATED','e17-migration-fixture');
INSERT INTO aiops.e17_lab_ownership (incident_id,run_id,tenant_id,batch_sha256)
SELECT incident_id,run_id,'ACME',repeat('a',64) FROM aiops.runs WHERE run_id='RUN-AAAAAAAAAAAAAAAA';
INSERT INTO aiops.e17_lab_decision_grants
(run_id,incident_id,tenant_id,issuer,audience,subject,resource,target_id,action,context_sha256,permission,expires_at)
SELECT run_id,incident_id,tenant_id,'lab','portal','operator-fixture','NODE-CI-E17-TEST',
       repeat('0',32),'RESET_LAB_HTTP_DELAY',repeat('b',64),'e17:decide',4102444800
FROM aiops.e17_lab_ownership WHERE run_id='RUN-AAAAAAAAAAAAAAAA';
SQL
snapshot() {
  pg -d "$1" -At <<'SQL'
SELECT jsonb_build_array(
  (SELECT jsonb_agg(to_jsonb(i) ORDER BY i.incident_id) FROM aiops.incidents i),
  (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.run_id) FROM aiops.runs r),
  (SELECT jsonb_agg(to_jsonb(o) ORDER BY o.run_id) FROM aiops.e17_lab_ownership o),
  (SELECT jsonb_agg(to_jsonb(g) ORDER BY g.run_id,g.issuer,g.audience,g.subject,g.permission)
   FROM aiops.e17_lab_decision_grants g));
SQL
}
no_012() {
  [[ $(pg -d "$1" -Atc "SELECT to_regclass('aiops.e17_lab_read_grants') IS NULL") == t ]]
}
empty_012() {
  [[ $(pg -d "$1" -Atc "SELECT count(*) FROM aiops.e17_lab_read_grants") == 0 ]]
}
old=$(mktemp "$RUNNER_TEMP/e17-before.XXXXXX")
new=$(mktemp "$RUNNER_TEMP/e17-after.XXXXXX")
trap 'rm -f -- "$old" "$new"' EXIT
[[ $(pg -d "$source_db" -Atc "SELECT count(*) FROM aiops.e17_lab_decision_grants WHERE permission='e17:decide'") == 1 ]]
no_012 "$source_db"
snapshot "$source_db" > "$old"
pg -d postgres -c "CREATE DATABASE $copy_db TEMPLATE $source_db"
no_012 "$copy_db"
snapshot "$copy_db" > "$new"
cmp -s "$old" "$new"
for attempt in 1 2; do
  pg -d "$copy_db" --single-transaction -f db/migrations/012_e17_lab_read_grants.sql
  empty_012 "$copy_db"
  snapshot "$copy_db" > "$new"
  cmp -s "$old" "$new"
  printf 'Migration application %s: 011 grant and owned dossier unchanged; 012 empty.\n' "$attempt"
done
no_012 "$source_db"
snapshot "$source_db" > "$new"
cmp -s "$old" "$new"
echo 'PASS: original database unchanged, two additive applications on copy, no automatic read grant, no action executed.'
