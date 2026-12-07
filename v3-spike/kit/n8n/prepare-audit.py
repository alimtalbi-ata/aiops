"""Generate ephemeral CLI imports and audit real execution output, never print credentials."""
import json
import os
from pathlib import Path
import re
import sys

FAMILIES = ("VCENTER_API_DOWN", "NAS_PROTOCOL_UNAVAILABLE", "NETWORK_PACKET_LOSS")
CRED = "V3N8NCRED0000001"
NAME = "V3 LAB intake"
NODE = "Create canonical DEMO incident and Run"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def prepare(root):
    token = os.environ["V3_N8N_INTAKE_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{64}", token), "credential format")
    credentials = [{"id":CRED, "name":NAME, "type":"httpHeaderAuth",
                    "data":{"name":"Authorization","value":"Bearer "+token}}]
    (root/"credentials.json").write_text(json.dumps(credentials))
    enriched = os.environ.get("V3_N8N_ENRICHED") == "1"
    template = json.loads(Path("integration/n8n/v3/incident-to-run-enriched.json" if enriched else "integration/n8n/v3/incident-to-run.json").read_text())
    require(template["active"] is False and len(template["nodes"]) == (5 if enriched else 2), "template")
    workflows = []
    for i, family in enumerate(FAMILIES):
        w = json.loads(json.dumps(template))
        w["id"] = f"V3N8NWORKFLOW00{i+1}"
        w["name"] += " " + family
        # Only the disposable browser campaign needs persisted manual results.
        if os.environ.get("V3_CAPTURE_CONSOLES") == "1":
            w["settings"].update(saveManualExecutions=True, saveDataSuccessExecution="all")
        node, = [n for n in w["nodes"] if n["type"]=="n8n-nodes-base.httpRequest"]
        node["credentials"] = {"httpHeaderAuth":{"id":CRED,"name":NAME}}
        payload={"event_id":"DEMO1","family":family,"synthetic":True,"tenant":"synthetic-demo"}
        if enriched:
            normalizer, = [n for n in w["nodes"] if n["name"]=="Normalize synthetic alert"]
            normalizer["parameters"]["jsCode"]="return [{json:"+json.dumps(payload)+"}];"
            require(node["parameters"]["jsonBody"]=="={{ $json }}","enriched admission input")
        else:
            node["parameters"]["jsonBody"] = "={{ " + json.dumps(payload) + " }}"
        workflows.append(w)
    (root/"workflows.json").write_text(json.dumps(workflows))


def gateway_sequence(root):
    prefix = "V3_N8N_GATEWAY_RECEIPT "
    previous = []
    for count, name in enumerate(("0", "1", "2", "3", "1-repeat")):
        raw = (root/("gateway-"+name+".log")).read_bytes()
        require(len(raw)<=65536, "gateway log bound")
        lines = raw.decode("utf-8").splitlines()
        require(all(line.startswith(prefix) for line in lines), "unexpected gateway stdout")
        current = [json.loads(line[len(prefix):]) for line in lines]
        require(len(current)==count and current[:count-1]==previous if count else current==[],
                "gateway receipt sequence")
        previous = current
    return previous


def core_checkpoint(root, sha):
    rows = json.loads((root/"core-rows.json").read_text())
    expected = {"INC-N8N-LAB-"+family+"-DEMO1" for family in FAMILIES}
    require(len(rows)==3 and {row["incident_id"] for row in rows}==expected
            and len({row["run_id"] for row in rows})==3, "canonical set")
    for row in rows:
        require(re.fullmatch(r"RUN-[A-F0-9]{16}", row["run_id"]) and
                row["mode"]=="DEMO" and row["status"]=="CREATED" and
                row["scenario_id"]=="N8N-SYNTHETIC-INTAKE" and row["synthetic"] is True and
                row["tenant"]=="synthetic-demo" and row["execution_receipts"]==0 and
                row["nonpending_stages"]==0 and row["gates"]==0, "canonical readback")
    print(json.dumps({"classification":"V3_N8N_CORE_SQL_ONLY","result":"PASS","source_sha":sha,
                      "canonical_runs":3,"canonical_incidents":3,"execution_receipts":0,
                      "cases":[{"incident_id":r["incident_id"],"run_id":r["run_id"]} for r in rows],
                      "cli_receipts_verified":False,"duplicate_receipt_verified":False,
                      "production_authorized":False},sort_keys=True,indent=2))


def audit(root, sha, images):
    results = []
    for i, item in zip((0,1,2,0), gateway_sequence(root), strict=True):
        external = "N8N-LAB-"+FAMILIES[i]+"-DEMO1"
        require(item["classification"]=="V3_N8N_SYNTHETIC_INTAKE_ONLY" and
                item["incident_id"]=="INC-"+external and
                re.fullmatch(r"RUN-[A-F0-9]{16}", item["run_id"]) and
                item["core_status"]=="CREATED" and item["execution_submitted"] is False and
                item["action_authorized"] is False and item["production_authorized"] is False,
                "unexpected gateway receipt")
        results.append({"family":FAMILIES[i],"incident_id":item["incident_id"],"run_id":item["run_id"]})
    require(len({x["run_id"] for x in results[:3]})==3 and results[0]==results[3], "identity or replay")
    rows = json.loads((root/"core-rows.json").read_text())
    require(len(rows)==3 and {x["run_id"] for x in rows}=={x["run_id"] for x in results[:3]}, "canonical run set")
    for item in results[:3]:
        row, = [x for x in rows if x["run_id"]==item["run_id"]]
        require(row["incident_id"]==item["incident_id"] and row["mode"]=="DEMO" and
                row["status"]=="CREATED" and row["scenario_id"]=="N8N-SYNTHETIC-INTAKE" and
                row["synthetic"] is True and row["tenant"]=="synthetic-demo" and
                row["execution_receipts"]==0 and row["nonpending_stages"]==0 and row["gates"]==0,
                "canonical readback")
    receipt={"classification":"V3_N8N_REAL_SOURCE_LAB_INTAKE_ONLY","result":"PASS","source_sha":sha,
             "images":images,"executions":4,"canonical_runs":3,"duplicate_reused":True,
             "proof_method":"SEQUENTIAL_GATEWAY_RECEIPTS_AND_CANONICAL_SQL","cli_internal_receipts_verified":False,
             "cases":results[:3],"execution_receipts":0,"actions_authorized":False,
             "production_authorized":False,"enterprise_runtime_qualified":False}
    if os.environ.get("V3_N8N_INSTALLED") == "1":
        base_path=Path(os.environ["V3_ROOT"])/"receiver-proof/receipt.json"
        companion_path=Path(os.environ["RUNNER_TEMP"])/"n8n-cold-proof/receipt.json"
        base=json.loads(base_path.read_text())
        companion=json.loads(companion_path.read_text())
        require(base["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
                and base["result"]=="PASS" and base["production_authorized"] is False
                and companion["result"]=="PASS" and companion["enterprise_daemon_load"] is True
                and companion["production_authorized"] is False,"installed proof identity")
        receipt.update(classification="V3_N8N_INSTALLED_ENTERPRISE_LAB_INTAKE_ONLY",
                       enterprise_intake_qualified=True,
                       enterprise_runtime_qualified=False,
                       enterprise_source_sha=base["source_sha"],
                       enterprise_bom_sha256=base["bom_sha256"],
                       enterprise_archive_sha256=base["archive_sha256"],
                       receiver_daemon=base["receiver_daemon"],
                       companion_manifest_sha256=companion["manifest_sha256"])
    enriched=os.environ.get("V3_N8N_ENRICHED")=="1"
    imported=json.loads((root/"workflows.json").read_text())
    require(len(imported)==3,"workflow inventory")
    for w in imported:
        require(len(w["nodes"])==(5 if enriched else 2),"workflow profile identity")
        if enriched:
            require({n["name"] for n in w["nodes"]}=={"Manual LAB trigger","Normalize synthetic alert","Validate LAB admission","Create canonical DEMO incident and Run","Validate canonical receipt"},"enriched node inventory")
    receipt.update(workflow_profile="enriched" if enriched else "standard",
                   workflow_nodes=5 if enriched else 2,
                   workflow_definition_sha256=__import__("hashlib").sha256((root/"workflows.json").read_bytes()).hexdigest())
    print(json.dumps(receipt,sort_keys=True,indent=2))


if __name__=="__main__":
    root=Path(sys.argv[2])
    if sys.argv[1]=="prepare":
        prepare(root)
    elif sys.argv[1]=="checkpoint":
        core_checkpoint(root, os.environ["GITHUB_SHA"])
    elif sys.argv[1]=="audit":
        audit(root, os.environ["GITHUB_SHA"],{"n8n":os.environ["V3_N8N_IMAGE"],"gateway":os.environ["V3_N8N_GATEWAY_IMAGE"]})
    else:
        raise SystemExit("unknown operation")
