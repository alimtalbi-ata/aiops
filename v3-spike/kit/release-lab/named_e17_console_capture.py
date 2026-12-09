"""Capture the same live E17 Run from private, native read-only consoles."""
import base64
import hashlib
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def capture(docker,root,network,emit,episode,report,source_sha,*,gamma):
    # Reuse the pinned private GAMMA network namespace, like retained GLPI.
    gamma_id=gamma['Id']
    require(re.fullmatch(r'[a-f0-9]{64}',gamma_id) and gamma['State']['Running'] is True
            and set(gamma['NetworkSettings']['Networks'])=={network}
            and not gamma['HostConfig']['PortBindings'] and not gamma['HostConfig']['Privileged'],
            'unverified GAMMA namespace')
    images=json.loads((root/"named-demo-images.json").read_text())
    require(images["source_sha"]==source_sha and images["production_authorized"] is False,
            "foreign demo image manifest")
    ui=images["temporal_ui"]
    browser=images["browser_id"]
    require(re.fullmatch(r"temporalio/ui@sha256:[a-f0-9]{64}",ui)
            and re.fullmatch(r"sha256:[a-f0-9]{64}",browser),"immutable demo images required")
    inspect=lambda ref:json.loads(docker("image","inspect",ref))[0]
    ui_image=inspect(ui)
    browser_image=inspect(browser)
    require(ui in ui_image["RepoDigests"] and browser_image["Id"]==browser
            and browser_image["Config"]["Labels"]["org.opencontainers.image.revision"]==source_sha,"demo image identity")
    name="e17-native-temporal-ui"
    require(not docker("ps","-aq","--filter","name=^/"+name+"$").strip(),"existing UI")
    temporal=json.loads((root/"named-temporal-native.json").read_text())
    verified=report["verification"]["verification"]
    require(temporal["source_sha"]==source_sha and temporal["workflow_id"]==episode["run_id"]
            and temporal["action_receipt_sha256"]==verified["action_receipt_sha256"],"foreign native proof")
    pins={"source_sha":source_sha,"run_id":episode["run_id"],"incident_id":episode["incident_id"],
          "comparison_run_id":verified["comparison_run_id"],"original_evidence":verified["original_evidence"],
          "measurements":verified["measurements"],"action_receipt_id":verified["action_receipt_id"],
          "action_receipt_sha256":verified["action_receipt_sha256"],"temporal":temporal}
    cid=docker("run","-d","--name",name,"--network",network,"--pull","never","--cap-drop","ALL",
               "--security-opt","no-new-privileges","-e","TEMPORAL_ADDRESS=temporal:7233",
               "-e","TEMPORAL_UI_PORT=8080","-e","TEMPORAL_DISABLE_WRITE_ACTIONS=true",ui).decode().strip()
    require(re.fullmatch(r"[a-f0-9]{64}",cid),"missing private UI")
    try:
        row=json.loads(docker("inspect","--type","container",cid))[0]
        require(row["Image"]==ui_image["Id"] and set(row["NetworkSettings"]["Networks"])=={network}
                and not row["HostConfig"]["PortBindings"] and not row["HostConfig"]["Privileged"]
                and "TEMPORAL_DISABLE_WRITE_ACTIONS=true" in row["Config"]["Env"],"UI confinement")
        raw=docker("run","--rm","-i","--network","container:"+gamma_id,"--pull","never","--user","1000:1000","--read-only",
                   "--cap-drop","ALL","--security-opt","no-new-privileges",
                   "--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777","--shm-size","256m",
                   "-e","HOME=/tmp","--entrypoint","python",browser,"-B","-c",
                   (HERE/"e17_demo_console_browser.py").read_text(),data=json.dumps(pins).encode(),timeout=210,diagnostic=True)
        require(0<len(raw)<=14000000,"invalid screenshot envelope")
        data=json.loads(raw)
        expected={"gamma-context-1920x1080.png":[1920,1080],"gamma-verify-1920x1080.png":[1920,1080],
                  "gamma-verify-1440x900.png":[1440,900],"temporal-history-1920x1080.png":[1920,1080]}
        phase_names={"INPUT","TEMPORAL_API_PRECHECK","CHROMIUM_LAUNCH","GAMMA_NAVIGATION","GAMMA_CATALOGUE",
                     "GAMMA_CONTEXT","GAMMA_CONTEXT_CAPTURE","GAMMA_VERIFY_SELECTION","GAMMA_VERIFY_READBACK",
                     "GAMMA_VERIFY_CAPTURE","TEMPORAL_UI_NAVIGATION","TEMPORAL_UI_CAPTURE","FINAL_READBACK"}
        status=data["result"]
        names={c["file"] for c in data["captures"]}
        require(status in ("PASS","FAIL") and data["phase"] in phase_names and data["production_authorized"] is False
                and len(names)==len(data["captures"]) and names<=set(expected)
                and (data["same_origin_write_attempts"]==0 or not names)
                and (status!="PASS" or (names==set(expected) and data["same_origin_write_attempts"]==0 and data["phase"]=="FINAL_READBACK")), "unexpected browser evidence")
        receipts=[]
        for item in data["captures"]:
            name=item["file"]
            png=base64.b64decode(item["png"],validate=True)
            size=[int.from_bytes(png[16:20],"big"),int.from_bytes(png[20:24],"big")]
            require(24<len(png)<=2500000 and png[:8]==b"\x89PNG\r\n\x1a\n" and png[12:16]==b"IHDR"
                    and size==item["viewport"]==expected[name],"invalid screenshot")
            with (root/name).open("xb") as f:
                f.write(png)
            receipts.append({"file":name,"viewport":size,"sha256":hashlib.sha256(png).hexdigest(),
                             "run_id":pins["run_id"],"source_sha":source_sha})
        emit("named-console-capture.json",{"classification":"V3_E17_NATIVE_CONSOLE_CAPTURE","result":status,"phase":data["phase"],
             "error_type":data.get("error_type") if data.get("error_type") in {"ValueError","AssertionError","TimeoutError","Error","OSError","KeyError","TypeError","RuntimeError","ConnectionRefusedError","OTHER"} else None,
             "source_sha":source_sha,"run_id":pins["run_id"],"comparison_run_id":pins["comparison_run_id"],
             "temporal_run_id":temporal["temporal_run_id"],"action_receipt_sha256":pins["action_receipt_sha256"],
             "temporal_event_projection_sha256":temporal["event_projection_sha256"],
             "captures":receipts,"browser_id":browser,"temporal_ui":ui,"same_origin_write_attempts":data["same_origin_write_attempts"],
             "blocked_background_requests":data["blocked_background_requests"],
             "gamma_container_id":gamma_id,"gamma_origin":"http://127.0.0.1:18080",
             "named_operator_browser_qualified":False,"production_authorized":False})
        require(status=="PASS","browser phase failed: "+data["phase"])
    finally:
        docker("rm","-f",cid,timeout=30)
