"""Read the actual installed GAMMA using independently re-read campaign receipts."""
import hashlib
import json
from pathlib import Path
import re
import sys
import struct
from urllib.request import Request, build_opener, ProxyHandler

from audit_worker_history import audit, require, digest
from capacity_learn_browser import readback_views, NoRedirect
from capacity_navigation_contract import validate_navigation

ORIGIN = "http://127.0.0.1:18080"


def expected_catalogs(report, readback, source):
    audit(report, readback, source, strict=True)
    records = {}
    def add(run, cases):
        require(isinstance(run,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",run)
                and run not in records,"duplicate or invalid browser Run")
        records[run] = {"classification":"SYNTHETIC_MEASURED_RESOLUTION_CATALOG",
            "run_id":run,"state":"REFERENCES_ONLY" if cases else "NO_LOCAL_REFERENCE",
            "cases":cases,"limit":20,"observed_evidence":False,
            "production_authorized":False,"operational_decision":"DENY"}
    for case in report["cases"]:
        learned=case["learn"]["record"]
        require(digest(learned)==case["learn"]["case_sha256"]
            and learned["source_run_id"]==case["original_run_id"]
            and learned["comparison_run_id"]==case["comparison_run_id"],"invalid Learn binding")
        row={"case":learned,"case_sha256":case["learn"]["case_sha256"]}
        add(case["original_run_id"],[row])
        add(case["comparison_run_id"],[row])
        add(case["fresh_observation"]["run_id"],[])
    for case in report["negative_cases"]:
        add(case["original_run_id"],[])
        add(case["fresh_observation"]["run_id"],[])
    require(len(records)==15,"unexpected browser inventory")
    return records


def main(report_path, readback_path, source, out, width=1600, height=1000):
    viewport=(int(width),int(height))
    require(viewport in ((1366,768),(1600,1000),(1920,1080)),"unsupported installed desktop viewport")
    report=json.loads(Path(report_path).read_text())
    readback=json.loads(Path(readback_path).read_text())
    expected=expected_catalogs(report,readback,source)
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def call(path,payload):
        require(path=="/api/v1/ai-decision","unapproved browser API")
        req=Request(ORIGIN+path,data=json.dumps(payload).encode(),
            headers={"Origin":ORIGIN,"Content-Type":"application/json"})
        with opener.open(req,timeout=20) as res:
            return json.load(res)
    result=readback_views(report,None,call,ORIGIN,out,
        catalog_reader=expected.__getitem__,read_only_network=True,viewport=viewport)
    require(result["source_sha"]==source and result["result"]=="PASS"
        and result["viewport"]=={"width":viewport[0],"height":viewport[1]}
        and result["positive_views"]==6 and result["negative_views"]==9
        and len(result["views"])==15 and len(result["recurrence_views"])==3
        and result["inference_performed"] is False
        and result["production_authorized"] is False,"incomplete browser proof")
    positive={c["original_run_id"]:c for c in report["cases"]}
    operator=result["operator_views"]
    require(len(operator)==9 and {(v["run_id"],v["stage"]) for v in operator}==
            {(rid,stage) for rid in positive for stage in ("context","worker-verify","ai-decision")},
            "incomplete same-Run operator journey")
    require(all(v["review_id"]==positive[v["run_id"]]["review"]["review_id"]
                and v["incident_type"]==positive[v["run_id"]]["incident_type"] for v in operator),
            "foreign operator identity")
    hashes=set()
    for row in result["views"]+result["recurrence_views"]+operator:
        name=row["screenshot"]
        require(Path(name).name==name and name.endswith(".png"),"invalid screenshot path")
        raw=(Path(out)/name).read_bytes()
        sha=hashlib.sha256(raw).hexdigest()
        require(raw[:8]==b"\x89PNG\r\n\x1a\n" and raw[16:24]==struct.pack(">II",*viewport)
            and sha==row["screenshot_sha256"] and sha not in hashes,"invalid screenshot")
        hashes.add(sha)
    require(set(expected)=={v["run_id"] for v in result["views"]},"browser run inventory")
    validate_navigation(report,result,strict=True)
    result["target"]="INSTALLED_OCI_GAMMA"
    result["read_only_network"]=True
    return result


if __name__=="__main__":
    if len(sys.argv) not in (5,7):raise SystemExit("capacity_oci_browser.py REPORT READBACK SOURCE OUT [WIDTH HEIGHT]")
    print(json.dumps(main(*sys.argv[1:]),sort_keys=True))
