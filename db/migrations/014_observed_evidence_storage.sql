-- Enterprise-owned observed Evidence storage. Not exposed by any HTTP route.
-- Server must authenticate principal and authorize tenant ownership of Core Run
-- before inserting or reading rows. Never trust a client-supplied tenant alone.
create extension if not exists pgcrypto;
-- Enterprise server-managed ownership binding. Only a trusted provisioning path
-- may populate this mapping; client requests must never create or change it.
create table if not exists aiops.observed_run_owners (
    run_id text primary key references aiops.runs(run_id),
    tenant_id text not null check (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}
    evidence_id text primary key,
    tenant_id text not null,
    run_id text not null,
    external_id text not null,
    idempotency_key text not null,
    source_sha256 text not null check (source_sha256 ~ '^[0-9a-f]{64}$'),
    source_bytes bytea not null check (octet_length(source_bytes) between 1 and 65536),
    constraint observed_source_digest_matches check (
        encode(digest(source_bytes, 'sha256'), 'hex') = source_sha256
    ),
    created_at timestamptz not null default now(),
    foreign key (run_id, tenant_id) references aiops.observed_run_owners(run_id, tenant_id),
    unique (tenant_id, run_id, idempotency_key),
    unique (tenant_id, run_id, external_id),
    check (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$'),
    check (run_id ~ '^RUN-[A-F0-9]{16}$'),
    check (idempotency_key ~ '^[0-9a-f]{64}$')
);
-- Reuse the existing append-only trigger to prevent silent source mutation.
drop trigger if exists trg_observed_evidence_immutable on aiops.observed_evidence;
create trigger trg_observed_evidence_immutable
before update or delete on aiops.observed_evidence
for each row execute function aiops.prevent_append_only();
-- No grants to PUBLIC or application roles here. Authenticated read/write
-- access must be explicitly designed and qualified in a separate change.
),
    bound_at timestamptz not null default now(),
    unique (run_id, tenant_id)
);
drop trigger if exists trg_observed_run_owners_immutable on aiops.observed_run_owners;
create trigger trg_observed_run_owners_immutable
before update or delete on aiops.observed_run_owners
for each row execute function aiops.prevent_append_only();

create table if not exists aiops.observed_evidence (
    evidence_id text primary key,
    tenant_id text not null,
    run_id text not null references aiops.runs(run_id),
    external_id text not null,
    idempotency_key text not null,
    source_sha256 text not null check (source_sha256 ~ '^[0-9a-f]{64}$'),
    source_bytes bytea not null check (octet_length(source_bytes) between 1 and 65536),
    constraint observed_source_digest_matches check (
        encode(digest(source_bytes, 'sha256'), 'hex') = source_sha256
    ),
    created_at timestamptz not null default now(),
    unique (tenant_id, run_id, idempotency_key),
    unique (tenant_id, run_id, external_id),
    check (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$'),
    check (run_id ~ '^RUN-[A-F0-9]{16}$'),
    check (idempotency_key ~ '^[0-9a-f]{64}$')
);
-- Reuse the existing append-only trigger to prevent silent source mutation.
drop trigger if exists trg_observed_evidence_immutable on aiops.observed_evidence;
create trigger trg_observed_evidence_immutable
before update or delete on aiops.observed_evidence
for each row execute function aiops.prevent_append_only();
-- No grants to PUBLIC or application roles here. Authenticated read/write
-- access must be explicitly designed and qualified in a separate change.
