-- Optional, administrator-applied least-privilege observed Evidence roles.
-- This file is NOT part of the automatic migration sequence.
-- Execute only after authenticated Enterprise service identity and separate
-- PostgreSQL credentials are provisioned by deployment operators.
-- Never use the PostgreSQL owner/superuser credential for the receiver.
do $roles$
begin
  if not exists (select 1 from pg_roles where rolname='aiops_observed_reader') then
    create role aiops_observed_reader nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname='aiops_observed_writer') then
    create role aiops_observed_writer nologin;
  end if;
end $roles$;

grant usage on schema aiops to aiops_observed_reader, aiops_observed_writer;
revoke all on aiops.observed_run_owners from aiops_observed_reader, aiops_observed_writer;
revoke all on aiops.observed_evidence from aiops_observed_reader, aiops_observed_writer;
grant select (run_id,tenant_id) on aiops.observed_run_owners
  to aiops_observed_reader, aiops_observed_writer;
grant select (evidence_id,tenant_id,run_id,external_id,source_sha256,source_bytes)
  on aiops.observed_evidence to aiops_observed_reader;
grant select (evidence_id,tenant_id,run_id,external_id,idempotency_key,source_sha256,source_bytes),
      insert (evidence_id,tenant_id,run_id,external_id,idempotency_key,source_sha256,source_bytes)
  on aiops.observed_evidence to aiops_observed_writer;
-- Neither role may insert/update/delete observed_run_owners.
-- Neither role receives UPDATE or DELETE on observed_evidence.
-- No LOGIN credentials or membership grants are created here.
