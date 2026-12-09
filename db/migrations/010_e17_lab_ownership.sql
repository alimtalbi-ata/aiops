-- Additive, empty on installation. No historical ownership backfill.
CREATE TABLE IF NOT EXISTS aiops.e17_lab_ownership (
    incident_id text PRIMARY KEY REFERENCES aiops.incidents(incident_id),
    run_id text NOT NULL UNIQUE REFERENCES aiops.runs(run_id),
    tenant_id text NOT NULL CHECK (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$'),
    batch_sha256 text NOT NULL CHECK (batch_sha256 ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now()
);
