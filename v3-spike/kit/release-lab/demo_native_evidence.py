"""Native installed GAMMA LAB contract; no remediation or production authority."""
import hashlib
import json
import os
import re
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from demo_campaign_receipt import SCENARIO_ROOTS

SOURCE = "7001b19b20faf8d466a1f1eeb09244a623874723"
BRANCH = "feat/v3-demo-lab-oci-addon-20261220"
LAB_IDENTITIES = {
    (SOURCE, 50532633100, BRANCH),
    ("628ff586c1acfba02b197a5f92c9bfa1ce9cb930", 51316178003,
     "lab/demo-enterprise-converged-20261223"),
}
SCENARIOS = tuple(SCENARIO_ROOTS)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def require(ok, message):
    if not ok:
        raise ValueError(message)

def scope(origin, source, producer):
    require((source, producer, os.getenv("GITHUB_REF_NAME")) in LAB_IDENTITIES and
            os.getenv("GITHUB_ACTIONS") == "true" and
            os.getenv("RUNNER_ENVIRONMENT") == "github-hosted" and
            os.getuid() != 0, "LAB scope")
    match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]+)", origin)
    require(match and 1024 <= int(match[1]) <= 65535 and
            int(match[1]) not in (7770,7777,7790), "isolated endpoint")

def request(origin, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {} if data is None else {"Origin":origin,"Content-Type":"application/json"}
    with build_opener(ProxyHandler({}), NoRedirect()).open(
            Request(origin+path,data=data,headers=headers),timeout=30) as response:
        raw = response.read(4*1024*1024+1)
        require(len(raw)<=4*1024*1024, "response bound")
        return json.loads(raw)

def refs(rows):
    result = {x["evidence_id"]:x["payload_hash"] for x in rows}
    require(len(rows)==len(result)==4 and all(
        re.fullmatch(r"EVD-[A-F0-9]{16}", k) and re.fullmatch(r"[a-f0-9]{64}", v)
        for k,v in result.items()), "four distinct Evidence references")
    return result

def publish(origin, source, producer, scenario="SAN_MULTIPATH_DEGRADED"):
    require(scenario in SCENARIOS, "unknown scenario")
    scope(origin,source,producer)
    data = request(origin,"/api/v1/ingest/create",{
        "campaign":"ENTERPRISE_DATACENTER_V3","scenario_id":scenario,"tick":1})
    run = data["core"]["run"]
    require(run["mode"]=="DEMO" and data["production_authorized"] is False and
            data["core"]["production_authorized"] is False and data["core"]["policy"]=="DENY",
            "synthetic authority")
    receipt = {"run_id":run["run_id"],"incident_id":run["incident_id"],
               "evidence":refs(data["stored_evidence"])}
    receipt["scenario_binding_sha256"] = readback(origin,source,producer,receipt,scenario)
    return receipt

def readback(origin, source, producer, receipt, scenario):
    scope(origin,source,producer)
    rid = receipt["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid), "run identity")
    data = request(origin,"/api/v1/incident-context/dynamic?run_id="+rid)
    run = data["core"]["run"]
    require(run["run_id"]==rid and run["incident_id"]==receipt["incident_id"] and
            run["mode"]=="DEMO" and data["production_authorized"] is False and
            data["copilot"]["operational_decision"]=="DENY" and
            data["copilot"]["production_authorized"] is False and
            data["copilot"]["run_id"]==rid and
            data["copilot"]["incident_id"]==receipt["incident_id"], "readback authority")
    require(refs(data["context"]["evidence"])==receipt["evidence"]==
            refs(data["copilot"]["sources"]), "Evidence identity/hash continuity")
    return scenario_binding(data, receipt, scenario)

def scenario_binding(data, receipt, scenario):
    """Match the signed GAMMA projection to the requested modeled scenario."""
    enterprise = data.get("enterprise_context", {})
    bindings = enterprise.get("scenario_bindings", [])
    require(isinstance(bindings, list) and len(bindings) == 1, "one modeled scenario binding")
    binding = bindings[0]
    require(isinstance(binding, dict), "modeled scenario binding")
    require(binding.get("scenario_id") == scenario and
            binding.get("classification") == "MODEL_GENERATED_SCENARIO_READBACK" and
            type(binding.get("tick")) is int and binding["tick"] == 1 and
            binding.get("state") == "COMPLETE_MODELED_WINDOW" and
            binding.get("missing_phases") == [] and
            binding.get("run_id") == receipt["run_id"] == enterprise.get("run_id") and
            binding.get("incident_id") == receipt["incident_id"] == enterprise.get("incident_id") and
            binding.get("root") == enterprise.get("root") == SCENARIO_ROOTS.get(scenario) and
            scenario in SCENARIO_ROOTS and
            all(binding.get(key) is False for key in
                ("measurement_performed","observed_outage_established","causality_established",
                 "action_authorized","production_authorized")) and
            binding.get("operational_decision") == "DENY" and
            "worker_submission" in binding and binding["worker_submission"] is None,
            "modeled scenario provenance or authority mismatch")
    phases = binding.get("phases")
    require(isinstance(phases,list) and all(isinstance(p,dict) for p in phases) and
            tuple(p.get("phase") for p in phases) == ("baseline","incident","log","event") and
            refs(phases) == receipt["evidence"], "modeled phase Evidence mismatch")
    claimed = binding.get("binding_sha256")
    body = {k:v for k,v in binding.items() if k != "binding_sha256"}
    digest = hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    require(claimed == digest and receipt.get("scenario_binding_sha256",digest) == digest,
            "modeled scenario binding hash mismatch")
    return digest

def validate_campaign(records):
    require(set(records)==set(SCENARIOS), "complete campaign")
    require(len({r["run_id"] for r in records.values()})==8 and
            len({r["incident_id"] for r in records.values()})==8 and
            all(len(r["evidence"])==4 for r in records.values()) and
            len({e for r in records.values() for e in r["evidence"]})==32,
            "distinct campaign identities")
    require(all(re.fullmatch(r"[a-f0-9]{64}", r.get("scenario_binding_sha256", ""))
                for r in records.values()) and len({r["scenario_binding_sha256"] for r in records.values()})==8,
            "distinct scenario binding hashes")

def publish_campaign(origin, source, producer):
    records = {scenario:publish(origin,source,producer,scenario) for scenario in SCENARIOS}
    validate_campaign(records)
    return records

def readback_campaign(origin, source, producer, records):
    validate_campaign(records)
    for scenario, record in records.items():
        readback(origin,source,producer,record,scenario)
    return True

