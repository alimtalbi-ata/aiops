-- Empty by default. No identities, grants, or privileges are provisioned here.
CREATE TABLE IF NOT EXISTS aiops.e33_lab_decision_grants (
    run_id text NOT NULL REFERENCES aiops.runs(run_id) CHECK (run_id ~ '^RUN-[A-F0-9]{16}$'),
    incident_id text NOT NULL REFERENCES aiops.incidents(incident_id)
      CHECK (incident_id ~ '^INC-N8N-LAB-(VCENTER_API_DOWN|NAS_PROTOCOL_UNAVAILABLE|NETWORK_PACKET_LOSS)-[A-Z0-9]{1,32}$'),
    tenant_id text NOT NULL CHECK (tenant_id = 'synthetic-demo'),
    issuer text NOT NULL CHECK (length(issuer) BETWEEN 1 AND 255),
    audience text NOT NULL CHECK (length(audience) BETWEEN 1 AND 255),
    subject text NOT NULL CHECK (length(subject) BETWEEN 1 AND 255),
    review_id text NOT NULL CHECK (review_id ~ '^N8N-[a-f0-9]{32}$'),
    target_id text NOT NULL CHECK (target_id ~ '^[a-f0-9]{32}$'),
    plan_sha256 text NOT NULL CHECK (plan_sha256 ~ '^[a-f0-9]{64}$'),
    permission text NOT NULL CHECK (permission = 'e33:decide'),
    expires_at bigint NOT NULL CHECK (expires_at > 0),
    revoked boolean NOT NULL,
    PRIMARY KEY (run_id,issuer,audience,subject,permission)
);
REVOKE ALL ON TABLE aiops.e33_lab_decision_grants FROM PUBLIC;
