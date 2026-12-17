"""Cold Enterprise LAB only. Restore both Temporal databases without starting a Worker."""
import json
from e17_temporal_restore import DATABASES, MAX_BYTES, require, require_equal_snapshots, sha, snapshot
from gamma_pg_restore import checked_source, execute, isolated_clone


def admit(db, data, digest, query):
    require(db in DATABASES and 0 < len(data) <= MAX_BYTES and sha(data) == digest, "backup digest")
    require(query(db, "SELECT count(*) FROM pg_tables WHERE schemaname='public';").strip() == b"0",
            "destination occupied")


def stopped(docker, ids):
    for service in ("worker", "temporal"):
        source = ids[service]
        row, = json.loads(docker("inspect", source["container_id"]))
        require(row["Id"] == source["container_id"] and row["Image"] == source["image_id"]
                and row["State"]["Running"] is False and row["State"]["Status"] == "exited",
                "Temporal writer still active")


def prove_temporal(docker, run, ids, daemon):
    source = ids["temporal-postgres"]
    row = checked_source(docker, source, daemon, "temporal-postgres")
    run("stop", "worker", "temporal", timeout=120)
    stopped(docker, ids)

    def query(cid, user, db, sql, *socket):
        return execute(cid, "psql", *socket, "-X", "-qAt", "-v", "ON_ERROR_STOP=1",
                       "-U", user, "-d", db, data=("SET TIME ZONE 'UTC';\n"+sql).encode())

    def original(db, sql):
        return query(row["Id"], "temporal", db, sql)

    names = original("postgres", "SELECT datname FROM pg_database WHERE NOT datistemplate;")
    require(set(names.decode().splitlines()) == {"postgres", *DATABASES}, "unexpected Temporal databases")
    before = {db:snapshot(original, db) for db in DATABASES}
    dumps = {db:execute(row["Id"], "pg_dump", "-Fc", "--no-owner", "--no-privileges",
                        "-U", "temporal", "-d", db) for db in DATABASES}
    hashes = {db:sha(data) for db,data in dumps.items()}
    with isolated_clone(docker, row) as cid:
        def dest(db, sql):
            return query(cid, "aiops", db, sql, "-h", "/tmp")
        for db in DATABASES:
            execute(cid, "createdb", "-h", "/tmp", "-U", "aiops", db)
            admit(db, dumps[db], hashes[db], dest)
            execute(cid, "pg_restore", "-h", "/tmp", "--single-transaction", "--exit-on-error",
                    "--no-owner", "--no-privileges", "-U", "aiops", "-d", db, data=dumps[db])
        restored = {db:snapshot(dest, db) for db in DATABASES}
        require_equal_snapshots(before, restored, "after_restore_before_server_start")
        for db in DATABASES:
            for expected, reason in ((sha(b""), "backup digest"), (hashes[db], "destination occupied")):
                try:
                    admit(db, dumps[db], expected, dest)
                except ValueError as exc:
                    require(str(exc) == reason, "unexpected rejection")
                else:
                    raise ValueError("unsafe restore admission")
        require_equal_snapshots(restored, {db:snapshot(dest, db) for db in DATABASES}, "after_overwrite_refusal")
    stopped(docker, ids)
    checked_source(docker, source, daemon, "temporal-postgres")
    require_equal_snapshots(before, {db:snapshot(original, db) for db in DATABASES}, "source_recheck")
    databases = {db:dict(backup_bytes=len(dumps[db]), backup_sha256=hashes[db],
                         tables=len(s["tables"]), rows=sum(t["rows"] for t in s["tables"].values()),
                         table_digests=s["tables"], schema_sha256=s["schema_sha256"],
                         ordinals_compacted=before[db]["physical_ordinal_sha256"] != s["physical_ordinal_sha256"])
                 for db,s in restored.items()}
    return dict(result="PASS", classification="OCI_TEMPORAL_DATABASES_ONLY", databases=databases,
                receiver_daemon=daemon, image_id=row["Image"], network="none", writers_stopped=True,
                source_unchanged=True, rejected=4, server_history_replay="NOT_RUN",
                collector_restore="NOT_RUN", atomic_restore=False, production_authorized=False,
                runtime_qualified=False)
