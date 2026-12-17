"""Isolated logical restore after the signed OCI receiver's synthetic GAMMA journey."""
from contextlib import contextmanager
import json
import os
import re
import subprocess
import time

from e17_pg_restore import MAX_BYTES, require, sha, snapshot

BRANCH = "qa/v3-c-oci-temporal-restore-20261217"
PSQL = ("psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", "aiops", "-d", "aiops")


def inventory(query, rid, evidence):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", rid) and len(evidence) == len(set(evidence)) == 4
            and all(re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", e) for e in evidence), "journey identity")
    require(query("SELECT count(*) FROM aiops.runs WHERE run_id='"+rid+"';").strip() == b"1",
            "missing GAMMA Run")
    rows = json.loads(query("SELECT coalesce(json_object_agg(evidence_id,payload_hash),'{}')::text "
                            "FROM aiops.evidence WHERE payload->>'run_id'='"+rid+"' "
                            "AND provenance->>'run_id'='"+rid+"';"))
    require(set(rows) == set(evidence) and all(re.fullmatch("[a-f0-9]{64}", h) for h in rows.values()),
            "GAMMA evidence mismatch")

    # Preserve column order, ignoring only holes in physical numbering after DROP COLUMN.
    def logical(sql):
        if "FROM information_schema.columns" in sql:
            key = "column_name,ordinal_position,data_type"
            require(sql.count(key) == 1, "unknown E17 metadata projection")
            sql = sql.replace(key, "column_name,row_number() over (partition by table_name "
                                   "order by ordinal_position) as ordinal_position,data_type")
        return query(sql)
    return dict(snapshot(logical, enterprise=True), evidence_sha256=sha(json.dumps(rows, sort_keys=True).encode()))


def admit(raw, expected, query):
    require(0 < len(raw) <= MAX_BYTES and sha(raw) == expected, "backup digest")
    require(query("SELECT count(*) FROM pg_namespace WHERE nspname='aiops';").strip() == b"0",
            "destination occupied")


def compare(before, restored, after):
    require(before == after, "source changed")
    require(before == restored, "restore mismatch")


def checked_source(docker, source, daemon, role):
    require(role in ("postgres", "temporal-postgres"), "unexpected source")
    require(os.getenv("GITHUB_REF_NAME") == BRANCH and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_ACTIONS") == "true" and os.getuid() != 0
            and os.getenv("DOCKER_HOST") == f"unix:///run/user/{os.getuid()}/docker.sock"
            and docker("info", "--format", "{{.ID}}") == daemon
            and "name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"), "receiver scope")
    src, image = source["container_id"], source["image_id"]
    row, = json.loads(docker("inspect", src))
    require(row["Id"] == src and row["Image"] == image and row["State"]["Running"]
            and row["Config"]["Labels"]["com.docker.compose.project"] == "v3-full-technical-ci"
            and row["Config"]["Labels"]["com.docker.compose.service"] == role, "source identity")

    return row


def execute(cid, *args, data=None):
    return subprocess.check_output(["docker", "exec", "-i", cid, *args], input=data or b"",
                                   stderr=subprocess.PIPE, timeout=90)

@contextmanager
def isolated_clone(docker, row):
    src, image = row["Id"], row["Image"]
    # Private Unix socket only. No host paths, inherited credentials or published ports.
    cid = docker("run", "-d", "--pull", "never", "--network", "none", "--user", "postgres",
                 "--security-opt", "no-new-privileges", "--entrypoint", "sh", image, "-ec",
                 "initdb -D /tmp/restore -U aiops --auth-local=trust --auth-host=reject >/dev/null; "
                 "exec postgres -D /tmp/restore -k /tmp -c listen_addresses=''")
    require(re.fullmatch("[a-f0-9]{64}", cid) and cid != src, "destination identity")
    try:
        info, = json.loads(docker("inspect", cid))
        require(info["Id"] == cid and info["Image"] == image and info["HostConfig"]["NetworkMode"] == "none"
                and not info["HostConfig"]["PortBindings"] and not info["HostConfig"]["Binds"]
                and not {x["Source"] for x in info["Mounts"]} & {x["Source"] for x in row["Mounts"]},
                "destination isolation")
        for _ in range(60):
            try:
                execute(cid, "pg_isready", "-h", "/tmp", "-U", "aiops", "-d", "postgres")
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        else:
            raise ValueError("isolated PostgreSQL unavailable")
        yield cid
    finally:
        docker("rm", "-f", "-v", cid)


def prove(docker, source, daemon, rid, evidence):
    row = checked_source(docker, source, daemon, "postgres")
    src, image = row["Id"], row["Image"]
    def query(cid, sql):
        return execute(cid, *PSQL, data=("SET TIME ZONE 'UTC';\n"+sql).encode())

    before = inventory(lambda sql: query(src, sql), rid, evidence)
    raw = execute(src, "pg_dump", "-Fc", "--schema=aiops", "--no-owner", "--no-privileges",
                  "-U", "aiops", "-d", "aiops")
    checksum = sha(raw)
    with isolated_clone(docker, row) as cid:
        execute(cid, "createdb", "-h", "/tmp", "-U", "aiops", "aiops")
        def dest(sql):
            return execute(cid, *PSQL, "-h", "/tmp", data=("SET TIME ZONE 'UTC';\n"+sql).encode())
        admit(raw, checksum, dest)
        execute(cid, "pg_restore", "-h", "/tmp", "--single-transaction", "--exit-on-error",
                "--no-owner", "--no-privileges", "-U", "aiops", "-d", "aiops", data=raw)
        restored = inventory(dest, rid, evidence)
        try:
            admit(raw, checksum, dest)
        except ValueError as exc:
            require(str(exc) == "destination occupied", "unexpected rejection")
        else:
            raise ValueError("overwrite permitted")
        compare(before, restored, inventory(lambda sql: query(src, sql), rid, evidence))
        require(docker("info", "--format", "{{.ID}}") == daemon, "receiver changed")
    return dict(result="PASS", run_id=rid, evidence_count=4, backup_sha256=checksum,
                backup_bytes=len(raw), image_id=image, receiver_daemon=daemon, snapshot=restored,
                network="none", overwrite_rejected=True, source_unchanged=True, synthetic=True,
                temporal_restore="NOT_RUN", collector_restore="NOT_RUN", production_authorized=False,
                runtime_qualified=False)
