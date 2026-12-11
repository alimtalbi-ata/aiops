"""Rebind native diagnostic receipts to new Core Runs in a disposable source stack."""
import base64
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
import zipfile

from nas_cli_archive import ORIGINAL_SHA, ORIGINAL_ARTIFACT, PHASES, WITNESS, ROOT, rows_for, require
from nas_wire_verify import PROTOCOLS
from core_ingest import create_and_persist
from evidence_retrieval import index_references
from enterprise_context import Graph, normalize
from http_demo import server
from lab_context import get
from multidomain_capacity_persistence import NoRedirect, port

SOURCE_RUN=48773917873
READINGS_SHA="2d1398c25e4385340cecbfbba6f929b403a84679e7b779b07a3e182217249cf7"
METRICS_SHA="ed63896492fef63b78a77cb2ba383cd5aee467fdfa5d5fabbf4e681675c8e54d"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_plan(path):
    require(path.stat().st_size==7553 and sha(path.read_bytes())==ORIGINAL_SHA,"foreign CLI artifact")
    with zipfile.ZipFile(path) as z:
        require(set(z.namelist())=={"readings.jsonl","wire-observations.om",
                *(f"{v}-{p}-service.log" for v in WITNESS for p in PHASES)}
                and z.testzip() is None,"foreign CLI archive members")
        raw,metrics=z.read("readings.jsonl"),z.read("wire-observations.om")
    require(sha(raw)==READINGS_SHA and sha(metrics)==METRICS_SHA,"CLI input is not the measured evidence")
    groups=defaultdict(list)
    for line in raw.splitlines():
        x=json.loads(line)
        groups[x["binding"]["sim_run_id"]].append(x)
    require(len(groups)==3 and {v[0]["binding"]["profile"] for v in groups.values()}==set(WITNESS),"wrong episodes")
    plan=[]
    for sim,episodes in groups.items():
        b0=episodes[0]["binding"]
        profile=b0["profile"]
        protocol,mode,symptom=WITNESS[profile]
        require([v["binding"]["phase"] for v in episodes]==list(PHASES),"invalid CLI chronology")
        meta={"r":sim,"v":profile,"p":protocol,"m":mode,"h":ORIGINAL_SHA}
        probes=[]
        for i,v in enumerate(episodes):
            b=v["binding"]
            require(b["protocol"]==protocol and b["profile"]==profile and b["target"]=="lab-nas-share-01"
                    and b["simulator_instance"]==b0["simulator_instance"] and b["revision"]==(1,2,3,3)[i]
                    and v["lab_fault"]==mode and v["observed_container_state"]==
                    ("running" if i in (0,3) else "paused" if mode=="PROCESS_STALL" else "exited"),"wrong intervention witness")
            require([t["protocol"] for t in v["cli"]]==list(PROTOCOLS),"wrong CLI order")
            for t in v["cli"]:
                p=t["protocol"]
                out,err=(base64.b64decode(t[n+"_base64"],validate=True) for n in ("stdout","stderr"))
                require(sha(out)==t["stdout_sha256"] and sha(err)==t["stderr_sha256"] and
                        len(out)==t["stdout_bytes"] and len(err)==t["stderr_bytes"]
                        and t["schema"]=="aiops-nas-wire-cli/v1" and t["production_authorized"] is False
                        and t["measured_on"]=="DISPOSABLE_GENERIC_LAB_CLIENT","foreign probe bytes")
                code=t["native_command_exit"]
                require((code==0)==b["wire"][p]["available"] and
                        (sha(out) if code==0 else None)==b["wire"][p]["file_sha256"],"CLI and network proof differ")
                if code==0: k="READ_OK"
                elif code==10 and p=="nfs" and b"Can not resolv" in err: k="CLIENT_NAME_UNRESOLVED"
                elif code==1 and p=="smb" and b"NT_STATUS_NOT_FOUND" in err: k="SMB_TARGET_NOT_FOUND"
                elif code==124 and len(err)==0 and t["elapsed_ns"]>=6_000_000_000: k="CLIENT_DEADLINE"
                else: raise ValueError("unrecognized measured CLI result")
                probes.append({"i":len(probes),"a":t["observed_at"],"x":code,"d":t["elapsed_ns"],
                               "s":sha(out),"e":sha(err),"k":k})
        h,rows=rows_for(meta,probes)
        plan.append((sim,symptom,mode,h,rows))
    return plan


def run(plan, capture_output=None):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("V3_ROOT")=="/tmp/aiops-nas-cli-ci"
            and subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()==os.getenv("GITHUB_SHA"),
            "disposable exact-checkout LAB required")
    cp,tp,ep=port("core",810),port("twin",811),port("evidence",812)
    token=os.environ["V3_LAB_TOKEN"]
    graph=Graph(get(tp,"/api/twin/graph"))
    for *_,rows in plan:
        for row in rows:
            graph.validate_signal(ROOT,normalize(row["enterprise"],"event"))
    reports=[]
    with server(core_config=(cp,token,"RUN-CI-CONTEXT"),
                context_config=(tp,ep,"NODE-CI-ROOT","INC-CI-CONTEXT")) as gamma:
        thread=threading.Thread(target=gamma.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{gamma.server_port}"
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def call(path):
            req=Request(origin+path,headers={"Origin":origin})
            with opener.open(req,timeout=30) as reply:
                return json.load(reply)
        try:
            for sim,symptom,mode,h,rows in plan:
                # The nine enriched records exceed GAMMA's 4 KiB browser POST
                # budget. Keep that guard; use the existing server-owned LAB publisher.
                publication=create_and_persist(rows,cp,token,ep)
                core=publication["core"]["run"]; rid=core["run_id"]
                path="/api/v1/component-verification?run_id="+rid
                verified=call(path)
                require(verified==call(path) and rid==verified["run_id"]!=sim and sim==verified["sim_run_id"]
                        and core["incident_id"]==verified["incident_id"] and core["mode"]=="DEMO"
                        and verified["client_symptom"]==symptom and verified["lab_intervention_witness"]==mode
                        and verified["receipt_sha256"]==h and verified["source_artifact_id"]==ORIGINAL_ARTIFACT
                        and len(index_references(verified["evidence"]))==9
                        and index_references(verified["evidence"])==index_references(publication["stored_evidence"])
                        and verified["root_cause"]=="UNKNOWN" and verified["causality_established"] is False
                        and verified["ai_inference_performed"] is False and verified["action_authorized"] is False,
                        "wrong CLI diagnosis readback")
                reports.append(verified)
            try:
                call("/api/v1/component-verification?run_id="+plan[0][0])
            except HTTPError as e:
                require(e.code==503 and json.load(e)["error"]=="COMPONENT_VERIFY_UNVERIFIED","wrong foreign Run outcome")
            else:
                raise ValueError("simulator Run passed as Core Run")
            if capture_output is not None:
                from nas_cli_gamma_browser import capture
                capture(origin,reports,capture_output,os.environ["GITHUB_SHA"])
        finally:
            gamma.shutdown();thread.join(5)
    require(len({x["run_id"] for x in reports})==3,"Core identity collision")
    return {"result":"NAS_CLI_DIAGNOSIS_ARCHIVE_PASS","archive_artifact":ORIGINAL_ARTIFACT,"wire_replayed":False,
            "historical_only":True,"production_authorized":False,"cases":reports}


if __name__=="__main__":
    require(len(sys.argv) in (2,3),"original CI archive and optional capture path")
    print(json.dumps(run(read_plan(Path(sys.argv[1])),sys.argv[2] if len(sys.argv)==3 else None),sort_keys=True))
