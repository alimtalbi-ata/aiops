BEGIN;
CREATE TABLE aiops.keep_connector_lab_grants (
    tenant_id text NOT NULL CHECK (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$'),
    issuer text NOT NULL CHECK (length(issuer) BETWEEN 1 AND 255),
    audience text NOT NULL CHECK (length(audience) BETWEEN 1 AND 255),
    subject text NOT NULL CHECK (length(subject) BETWEEN 1 AND 255),
    permission text NOT NULL CHECK (permission IN ('keep:read','keep:configure')),
    expires_at bigint NOT NULL CHECK (expires_at > 0),
    revoked boolean NOT NULL DEFAULT false,
    PRIMARY KEY (tenant_id,issuer,audience,subject,permission)
);
REVOKE ALL ON aiops.keep_connector_lab_grants FROM PUBLIC;
COMMIT;
