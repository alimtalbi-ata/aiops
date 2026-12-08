"""Lossless bounded archive for enterprise proxy measurements, no vendor authority.

These CMDB roots are related synthetic contexts, not equivalent asset identities.
The local observation Run is not a Core Run; Core creates its own canonical Run.
"""
from datetime import datetime, timezone
import json
import re
from copy import deepcopy
from lab_enterprise_component_proxies import KINDS, N, count, digest, require
from incident_adapter_contract import validate_observation, validate_advice, candidate_for_policy
from ingestion_demo import ingest

SOURCE = "lab-enterprise-proxy-archive"
ROOTS = {"NETWORK_PACKET_LOSS": "NODE-CI-ENT-NET-PAR",
         "VCENTER_API_DOWN": "NODE-CI-ENT-ESXI-PAR",
         "NAS_PROTOCOL_UNAVAILABLE": "NODE-CI-ENT-NAS-LYO"}
PHASES = ("baseline", "fault", "after")
STATUS = ("SUCCESS", "UNAVAILABLE", "INVALID_RESPONSE")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def utc(value):
    require(type(value) is str and value.endswith("Z"), "UTC required")
    dt = datetime.fromisoformat(value[:-1] + "+00:00")
    require(dt.tzinfo is not None, "UTC required")
    return dt


def validate_projection(p):
    require(type(p) is dict and set(p) == {"kind", "target", "local_run", "receipt_sha256", *PHASES},
            "archive fields")
    require(p["kind"] in ROOTS and re.fullmatch(r"[a-f0-9]{32}", p["target"]) is not None
            and re.fullmatch(r"RUN-[a-f0-9]{32}", p["local_run"]) is not None
            and re.fullmatch(r"[a-f0-9]{64}", p["receipt_sha256"]) is not None, "archive identity")
    stamps = []
    for phase in PHASES:
        probe = p[phase]
        require(type(probe) is dict and set(probe) == {"samples", "observed_at"}, "probe fields")
        stamps.append(utc(probe["observed_at"]))
        count(probe, "SUCCESS" if phase == "baseline" else "UNAVAILABLE" if phase == "fault" else None)
        require(all(s["elapsed_ns"] <= 60_000_000_000 for s in probe["samples"]), "sample duration")
    require(stamps == sorted(stamps) and (stamps[-1]-stamps[0]).total_seconds() <= 600, "phase time")
    return "RECOVERED" if count(p["after"]) == N else "NOT_RECOVERED"


def project(receipt):
    raw = receipt["observation"]
    scope = {k: raw[k] for k in ("tenant_id", "asset_id", "run_id")}
    require(scope["tenant_id"] == "DEMO-ENTERPRISE" and scope["asset_id"] == "PROXY-"+receipt["target_id"],
            "local observation scope")
    obs = validate_observation(raw, **scope, now=utc(raw["window_end"]))
    handoff = candidate_for_policy(obs, validate_advice(receipt["advice"], obs))
    require(handoff == receipt["handoff"] and obs.incident_type == receipt["incident_type"]
            and handoff["state"] == "DIAGNOSIS_ONLY" and handoff["resolution_candidate"] is None,
            "diagnostic binding")
    require({e.ref_id: e.sha256 for e in obs.evidence} ==
            {"EV-baseline": digest(receipt["baseline"]), "EV-fault": digest(receipt["fault"])},
            "measured evidence binding")
    require({e.ref_id: e.observed_at for e in obs.evidence} ==
            {"EV-baseline": receipt["baseline"]["observed_at"], "EV-fault": receipt["fault"]["observed_at"]},
            "measured time binding")
    require(all(receipt[k] is False for k in ("production_authorized", "action_authorized",
                  "vendor_connection", "ai_inference", "learn_eligible"))
            and all(type(receipt[k]) is int and receipt[k] == 0 for k in ("worker_executions","policy_admissions"))
            and receipt["operational_decision"] == "DENY" and receipt["root_cause"] == "UNKNOWN"
            and receipt["classification"] == KINDS[obs.incident_type], "authority boundary")
    p = {"kind": obs.incident_type, "target": receipt["target_id"], "local_run": obs.run_id,
         "receipt_sha256": digest(receipt), **{k: deepcopy(receipt[k]) for k in PHASES}}
    require(validate_projection(p) == receipt["component_verdict"], "verdict mismatch")
    return p


def archive_rows(receipt):
    p = project(receipt)
    h = digest(p)
    root = ROOTS[p["kind"]]
    result = []
    def add(phase, stamp, body):
        message = canonical(body)
        require(len(message) <= 256, "archive message too large")
        result.append({"id": f"ep-{h[:32]}-{phase}", "kind": "event", "source": SOURCE,
                       "resource": root, "tenant": "synthetic-demo", "synthetic": True,
                       "severity": "critical" if phase == "fault" else "warning",
                       "enterprise": {"asset_id": root, "occurred_at": utc(stamp).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                      "message": message}})
    add("meta", p["baseline"]["observed_at"], {"h": h, "k": p["kind"], "t": p["target"],
        "r": p["local_run"], "c": p["receipt_sha256"]})
    for phase in PHASES:
        q = p[phase]
        add(phase, q["observed_at"], {"h": h, "p": phase, "a": q["observed_at"],
            "s": [[STATUS.index(s["status"]), s["elapsed_ns"]] for s in q["samples"]]})
    return result


def read_archive(signals, root):
    require(type(signals) is list and len(signals) == 4 and root in ROOTS.values(), "archive scope")
    meta = None
    phases = {}
    identity = None
    stamps = {}
    for sig in signals:
        require(type(sig) is dict and set(sig) == {"event_id","source","sha256","enterprise"}
                and sig["source"] == "event:"+SOURCE and re.fullmatch(r"[a-f0-9]{64}",sig["sha256"]),
                "signal provenance")
        ent = sig["enterprise"]
        require(set(ent) == {"asset_id","occurred_at","message"} and ent["asset_id"] == root
                and type(ent["message"]) is str and len(ent["message"]) <= 256, "resource boundary")
        row = json.loads(ent["message"])
        require(type(row) is dict and canonical(row) == ent["message"], "canonical archive row")
        h = row["h"]
        require(type(h) is str and re.fullmatch(r"[a-f0-9]{64}",h) and identity in (None,h), "archive identity")
        identity = h
        if set(row) == {"h","k","t","r","c"}:
            require(meta is None and ROOTS.get(row["k"]) == root, "metadata scope")
            meta = {"kind":row["k"],"target":row["t"],"local_run":row["r"],"receipt_sha256":row["c"]}
            phase = "meta"
        else:
            require(set(row) == {"h","p","a","s"} and row["p"] in PHASES and row["p"] not in phases,
                    "phase inventory")
            phase = row["p"]
            require(type(row["s"]) is list and len(row["s"]) == N, "sample inventory")
            samples = []
            for s in row["s"]:
                require(type(s) is list and len(s) == 2 and type(s[0]) is int and 0 <= s[0] < len(STATUS),
                        "sample encoding")
                samples.append({"status": STATUS[s[0]], "elapsed_ns": s[1]})
            phases[phase] = {"observed_at":row["a"],"samples":samples}
        require(sig["event_id"] == f"ep-{h[:32]}-{phase}", "event identity")
        stamps[phase] = ent["occurred_at"]
    require(meta is not None and set(phases) == set(PHASES), "incomplete archive")
    p = {**meta, **phases}
    verdict = validate_projection(p)
    require(digest(p) == identity, "archive projection digest")
    for phase in (*PHASES,"meta"):
        require(stamps[phase] == utc(p["baseline" if phase=="meta" else phase]["observed_at"]).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "normalized timestamp")
    return {"projection":p,"projection_sha256":identity,"component_verdict":verdict,
            "context_root":root,"relationship":"RELATED_PROXY_NOT_EQUIVALENT",
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY",
            "worker_action_verified":False,"learn_eligible":False,"causality_established":False}


def normalized(receipt):
    rows = archive_rows(receipt)
    result = ingest(rows)
    require(len(result["incidents"]) == 1, "single correlated archive required")
    incident = result["incidents"][0]
    proof = read_archive(incident["evidence"], incident["resource"])
    require(proof["projection"] == project(receipt), "normalized archive changed")
    return rows, proof


def publish(receipt, core_port, token, evidence_port):
    """Use existing Core/Evidence/Policy DEMO publication; no admission/Worker call."""
    from core_ingest import create_and_persist
    rows, proof = normalized(receipt)
    result = create_and_persist(rows, core_port, token, evidence_port)
    require(result["production_authorized"] is False and len(result["stored_evidence"]) == 4,
            "publication boundary")
    run = result["core"]["run"]
    require(run["mode"] == "DEMO", "DEMO run required")
    return {**proof, "core_run_id":run["run_id"], "core_incident_id":run["incident_id"],
            "evidence":result["stored_evidence"], "classification":"SYNTHETIC_PROXY_ARCHIVE_PUBLICATION"}
