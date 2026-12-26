BEGIN;
CREATE TABLE aiops.keep_connector_lab (
    tenant_id text NOT NULL CHECK (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$'),
    instance_id text NOT NULL CHECK (instance_id ~ '^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$'),
    provider text NOT NULL CHECK (provider IN ('prometheus','grafana','zabbix')),
    secret_ref text NOT NULL CHECK (
        secret_ref ~ '^secret://[A-Za-z0-9][A-Za-z0-9_-]{0,63}/[A-Za-z0-9][A-Za-z0-9_-]{0,63}$'
        AND split_part(secret_ref,'/',3)=tenant_id
    ),
    PRIMARY KEY (tenant_id,instance_id)
);
REVOKE ALL ON aiops.keep_connector_lab FROM PUBLIC;
COMMIT;
