"""Logical restore of the synthetic #845 schema on a fresh isolated PostgreSQL volume."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from xml.etree import ElementTree as ET

from e17_pg_restore import MAX_BYTES, WRITERS, require, sha, snapshot
from installed_latency_845 import CONVERGED_BRANCH, identity_allowed

BRANCH = "qa/v3-d-e4e006c-845-pg-restore-20261220"
PG = "127.0.0.1:15080/aiops-v3/postgres@sha256:a21b89cba8b1d2fde2c32d6bf5b50d540ab370ac05e93dfc63ad36a8893341ae"
PSQL = ("psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", "aiops", "-d", "aiops")


def verify_dossier(query, report):
    rid, iid = report["run_id"], report["incident_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", rid) and
            re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", iid), "unexpected dossier")
    runs = json.loads(query("SELECT coalesce(json_agg(json_build_array(incident_id,mode,scenario_id)),"
                            "'[]') FROM aiops.runs WHERE run_id='" + rid + "';"))
    require(runs == [[iid, "DEMO", "CI-INGEST"]], "Run binding")
    evidence = json.loads(query("SELECT coalesce(json_agg(json_build_array(evidence_id,payload_hash)),"
                                "'[]') FROM aiops.evidence WHERE payload->>'run_id'='" + rid +
                                "' AND payload->>'incident_id'='" + iid + "' AND provenance->>'run_id'='" +
                                rid + "' AND source='v3-synthetic-ingestion';"))
    require(len(evidence) == len(report["evidence"]) == 4 and dict(evidence) == report["evidence"],
            "Evidence binding")


def restore(raw, expected, query, apply):
    require(0 < len(raw) <= MAX_BYTES and sha(raw) == expected, "backup digest mismatch")
    require(query("SELECT count(*) FROM pg_namespace WHERE nspname='aiops';").strip() == b"0",
            "restore destination not empty")
    apply(raw)


def refuse(fn, expected):
    try:
        fn()
    except ValueError as exc:
        require(str(exc) == expected, "wrong refusal")
    else:
        raise ValueError("unsafe restore accepted")


def prove_restore(run, ids, images, out):
    require(os.getenv("GITHUB_REF_NAME") in (BRANCH, CONVERGED_BRANCH) and os.getenv("GITHUB_ACTIONS") == "true"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted" and os.getuid() != 0
            and os.getenv("DOCKER_HOST") == f"unix:///run/user/{os.getuid()}/docker.sock"
            and out.resolve() == Path("/tmp/aiops-v3-rootless-ci/full-receiver-proof"), "private CI only")
    report = json.loads((out / "latency-845/report.json").read_bytes())
    restart = json.loads((out / "d-restart.json").read_bytes())
    keys = ("source_sha", "receiver_sha", "producer_run", "run_id", "incident_id", "evidence", "production_authorized")
    result = {k: report[k] for k in keys}
    require(report["synthetic"] is True and report["production_authorized"] is False
            and identity_allowed(report["source_sha"], report["producer_run"], os.environ["GITHUB_REF_NAME"])
            and report["receiver_sha"] == os.environ["GITHUB_SHA"] and restart["result"] == "PASS"
            and all(result[k] == restart[k] for k in keys), "foreign restart")
    result.update(result="FAIL", scope="FRESH_POSTGRES_AIOPS_SCHEMA_ONLY", l4="HOLD",
                  job_run=os.environ["GITHUB_RUN_ID"], temporal_restore="NOT_RUN",
                  learn_restore="NOT_RUN", same_daemon=True, api_on_destination="NOT_RUN")
    suite = ET.Element("testsuite", name="D845Restore")
    def step(name):
        result["phase"] = name
        return ET.SubElement(suite, "testcase", name=name)
    def docker(*args, data=None, extra=None):
        return subprocess.check_output(["docker", *args], input=data, timeout=120,
                                       stderr=subprocess.PIPE, env={**os.environ, **(extra or {})})
    def inspect(cid):
        return json.loads(docker("inspect", "--type", "container", cid))[0]
    def query(cid):
        return lambda sql: docker("exec", "-i", cid, *PSQL, data=("SET TIME ZONE 'UTC';\n" + sql).encode())
    tag = "d845-" + secrets.token_hex(12)
    volume = None
    dest = None
    case = step("source")
    try:
        source = ids["postgres"]["container_id"]
        require("name=rootless" in docker("info","--format","{{json .SecurityOptions}}").decode()
                and run("ps","-q","postgres").decode().strip() == source
                and images["postgres"]["reference"] == PG
                and inspect(source)["Image"] == images["postgres"]["engine_image_id"], "source identity")
        run("stop", *WRITERS, timeout=180)
        require(all(not inspect(ids[role]["container_id"])["State"]["Running"] for role in WRITERS),
                "active source writer")
        verify_dossier(query(source), report)
        before = snapshot(query(source), named_enterprise=True)
        dump = docker("exec", source, "pg_dump", "-Fc", "--schema=aiops", "--no-owner",
                      "--no-privileges", "-U", "aiops", "-d", "aiops")
        require(dump.startswith(b"PGDMP") and len(dump) <= MAX_BYTES, "invalid dump")
        expected = sha(dump)
        run("stop", "postgres")
        require(not inspect(source)["State"]["Running"], "source still running")
        case = step("fresh destination")
        # Docker assigns a new anonymous volume. No data directory or host port is inherited.
        volume = docker("volume","create","--label","d845="+tag).decode().strip()
        require(re.fullmatch("[a-f0-9]{64}", volume), "volume identity")
        dest = docker("run","-d","--pull","never","--network","none","--name",tag,
                      "--mount",f"type=volume,source={volume},target=/var/lib/postgresql/data",
                      "-e","POSTGRES_DB=aiops","-e","POSTGRES_USER=aiops","-e","POSTGRES_PASSWORD",PG,
                      extra={"POSTGRES_PASSWORD":secrets.token_hex(24)}).decode().strip()
        require(re.fullmatch("[a-f0-9]{64}", dest) and dest != source, "destination identity")
        info = inspect(dest)
        require(info["Image"] == ids["postgres"]["image_id"] and not info["HostConfig"]["PortBindings"]
                and info["HostConfig"]["NetworkMode"] == "none" and not info["HostConfig"]["Privileged"]
                and len(info["Mounts"]) == 1 and info["Mounts"][0]["Name"] == volume
                and all(m.get("Name") != volume for m in inspect(source)["Mounts"]), "destination isolation")
        for _ in range(60):
            try:
                docker("exec",dest,"pg_isready","-h","127.0.0.1","-U","aiops","-d","aiops")
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        else:
            raise ValueError("database not ready")
        read = query(dest)
        def apply(raw):
            docker("exec","-i",dest,"pg_restore","--exit-on-error","--single-transaction","--no-owner",
                   "--no-privileges","-U","aiops","-d","aiops",data=raw)
        case = step("wrong digest")
        refuse(lambda: restore(dump, "sha256:"+"0"*64, read, apply), "backup digest mismatch")
        case = step("restore and match")
        restore(dump, expected, read, apply)
        after = snapshot(read, named_enterprise=True)
        require(before == after, "schema or data drift")
        verify_dossier(read, report)
        case = step("refuse overwrite")
        refuse(lambda: restore(dump, expected, read, apply), "restore destination not empty")
        require(snapshot(read, named_enterprise=True) == before and not inspect(source)["State"]["Running"],
                "overwrite changed snapshot or source restarted")
        result.update(backup_bytes=len(dump), backup_sha256=expected, snapshot=after,
                      tables=len(after["tables"]), rows=sum(t["rows"] for t in after["tables"].values()),
                      wrong_digest_refused=True, overwrite_refused=True, database_image=PG,
                      network="none", published_ports=0, fresh_volume=True, source_stopped=True)
    except Exception as exc:
        ET.SubElement(case, "failure", type=type(exc).__name__)
        raise
    finally:
        try:
            if dest and re.fullmatch("[a-f0-9]{64}", dest):
                docker("rm","-f",dest)
            if volume and re.fullmatch("[a-f0-9]{64}", volume):
                docker("volume","rm",volume)
            if not suite.findall(".//failure"):
                result["result"] = "PASS"
        except Exception as exc:
            ET.SubElement(step("cleanup"), "failure", type=type(exc).__name__)
            raise
        finally:
            suite.set("tests",str(len(suite)))
            suite.set("failures",str(len(suite.findall(".//failure"))))
            ET.ElementTree(suite).write(out / "d-restore.xml")
            (out / "d-restore.json").write_text(json.dumps(result, indent=2)+"\n")
