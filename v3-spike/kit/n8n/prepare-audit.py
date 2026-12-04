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
    template = json.loads(Path("integration/n8n/v3/incident-to-run.json").read_text())
    require(template["active"] is False and len(template["nodes"]) == 2, "template")
    workflows = []
    for i, family in enumerate(FAMILIES):
        w = json.loads(json.dumps(template))
        w["id"] = f"V3N8NWORKFLOW00{i+1}"
        w["name"] += " " + family
        node = w["nodes"][1]
        node["credentials"] = {"httpHeaderAuth":{"id":CRED,"name":NAME}}
        node["parameters"]["jsonBody"] = "={{ " + json.dumps(
            {"event_id":"DEMO1","family":family,"synthetic":True,"tenant":"synthetic-demo"}) + " }}"
        workflows.append(w)
    (root/"workflows.json").write_text(json.dumps(workflows))


def execution_document(path):
    # n8n may emit startup notices around the raw JSON. Select exactly one
    # complete execution envelope; do not mistake a log object for a receipt.
    raw = path.read_bytes()
    require(0 < len(raw) <= 4 * 1024 * 1024, "CLI output size")
    content = re.sub(r"\x1b\[[0-9;]*m", "", raw.decode("utf-8-sig"))
    decoder = json.JSONDecoder()
    candidates = []
    for m in re.finditer(r"(?m)^[ \t]*\{", content):
        try:
            obj, end = decoder.raw_decode(content, m.end()-1)
        except ValueError:
            continue
        if type(obj) is dict and type(obj.get("data")) is dict and type(obj["data"].get("resultData")) is dict:
            candidates.append(obj)
    require(len(candidates)==1, "expected exactly one CLI execution envelope")
    return candidates[0]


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
    for name in ("1", "2", "3", "1-repeat"):
        i = int(name[0])-1
        doc = execution_document(root/(name+".json"))
        data = doc["data"]["resultData"]
        require(not data.get("error"), "workflow error")
        items = data["runData"][NODE][-1]["data"]["main"][0]
        require(len(items)==1, "unexpected item count")
        item = items[0]["json"]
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
             "cases":results[:3],"execution_receipts":0,"actions_authorized":False,
             "production_authorized":False,"enterprise_runtime_qualified":False}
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
