-- Empty by default. Only the trusted LAB provisioner may issue explicit grants.
CREATE TABLE IF NOT EXISTS aiops.e17_lab_decision_grants (
    run_id text NOT NULL REFERENCES aiops.e17_lab_ownership(run_id),
    incident_id text NOT NULL REFERENCES aiops.incidents(incident_id),
    tenant_id text NOT NULL CHECK (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$'),
    issuer text NOT NULL CHECK (length(issuer) BETWEEN 1 AND 255),
    audience text NOT NULL CHECK (length(audience) BETWEEN 1 AND 255),
    subject text NOT NULL CHECK (length(subject) BETWEEN 1 AND 255),
    resource text NOT NULL CHECK (resource ~ '^NODE-CI-[A-Z0-9-]{1,80}$'),
    target_id text NOT NULL CHECK (target_id ~ '^[a-f0-9]{32}$'),
    action text NOT NULL CHECK (action = 'RESET_LAB_HTTP_DELAY'),
    context_sha256 text NOT NULL CHECK (context_sha256 ~ '^[a-f0-9]{64}$'),
    permission text NOT NULL CHECK (permission = 'e17:decide'),
    expires_at bigint NOT NULL CHECK (expires_at > 0),
    revoked boolean NOT NULL DEFAULT false,
    PRIMARY KEY (run_id,issuer,audience,subject,permission)
);
