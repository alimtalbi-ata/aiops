"""D: bounded recovery check only on the newly provisioned disposable receiver."""
import json
import os
import time
from urllib.error import HTTPError
from xml.etree import ElementTree as ET

from installed_latency_845 import CONVERGED_BRANCH, identity_allowed, check, refs

ROLES = ("postgres", "evidence", "core", "gamma")
PATH = "/api/v1/incident-context/dynamic?run_id="


def deny_missing(get, origin, rid):
    missing = "RUN-" + ("0" if rid[-1] != "0" else "1") * 16
    try:
        get(origin, PATH + missing + "&decision=simulate")
    except HTTPError as exc:
        with exc:
            check(exc.code == 503 and json.loads(exc.read(4096)) ==
                  {"error": "CONTEXT_UNVERIFIED", "policy": "DENY"}, "unexpected refusal")
        return 503
    raise ValueError("unverified context accepted")


def match(doc, report):
    context, cp = doc["context"], doc["copilot"]
    check(doc["production_authorized"] is False and cp["operational_decision"] == context["policy"] == "DENY"
          and context["run_id"] == cp["run_id"] == report["run_id"]
          and cp["incident_id"] == report["incident_id"]
          and cp["analysis"]["root_cause"] == "UNKNOWN"
          and refs(context["evidence"]) == refs(cp["sources"]) == report["evidence"], "changed dossier")


def qualify(run, docker, ids, endpoint, counts, get, out):
    report = json.loads((out / "latency-845/report.json").read_text())
    check(os.environ.get("GITHUB_REF_NAME") in ("qa/v3-d-e4e006c-845-restart-20261220", "qa/v3-d-e4e006c-845-pg-restore-20261220", CONVERGED_BRANCH)
          and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and os.getuid() != 0
          and identity_allowed(report["source_sha"], report["producer_run"], os.environ["GITHUB_REF_NAME"])
          and report["receiver_sha"] == os.environ["GITHUB_SHA"] and report["synthetic"] is True
          and report["production_authorized"] is False and report["result"] == "PASS", "receiver scope")
    rid = report["run_id"]
    result = {k: report[k] for k in ("source_sha", "producer_run", "receiver_sha", "run_id", "incident_id",
                                      "evidence", "production_authorized")}
    result.update(result="FAIL", restore="NOT_RUN", l4="HOLD", job_run=os.environ["GITHUB_RUN_ID"])
    suite = ET.Element("testsuite", name="D845")
    def step(name):
        result["phase"] = name
        return ET.SubElement(suite, "testcase", name=name)
    def started(role):
        ident = ids[role]
        row, = json.loads(docker("inspect", ident["container_id"]))
        check(row["Image"] == ident["image_id"] and row["State"]["Running"]
              and row["State"]["Health"]["Status"] == "healthy"
              and row["Config"]["Labels"]["com.docker.compose.project"] == "v3-full-technical-ci"
              and row["Config"]["Labels"]["com.docker.compose.service"] == role, "service identity")
        return row["State"]["StartedAt"]
    def readback(phase):
        origin = endpoint("gamma", 18080)
        match(get(origin, PATH + rid), report)
        result[phase + "_denial_http"] = deny_missing(get, origin, rid)
        check(counts() == report["counts_after"], "run counters changed")
    case = step("before")
    try:
        readback("before")
        case = step("restart")
        result["before"] = {role: started(role) for role in ROLES}
        for group in (ROLES[:1], ROLES[1:]):
            run("restart", *group, timeout=120)
            for attempt in range(60):
                try:
                    if all(started(role) != result["before"][role] for role in group):
                        break
                except ValueError:
                    pass
                time.sleep(2)
            else:
                raise ValueError("restart not healthy")
        result["after"] = {role: started(role) for role in ROLES}
        case = step("after")
        readback("after")
        result["result"] = "PASS"
    except Exception as exc:
        ET.SubElement(case, "failure", type=type(exc).__name__)
        raise
    finally:
        suite.set("tests", str(len(suite)))
        suite.set("failures", str(len(suite.findall(".//failure"))))
        ET.ElementTree(suite).write(out / "d-845.xml")
        (out / "d-restart.json").write_text(json.dumps(result, indent=2) + "\n")
