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

def console_images(docker,root,source_sha,*,signed_images=None):
    """Use only previously admitted signed roles in installed mode."""
    if signed_images is None:
        images=json.loads((root/"named-demo-images.json").read_text())
        require(images["source_sha"]==source_sha and images["production_authorized"] is False,
                "foreign demo image manifest")
        ui=images["temporal_ui"]
        browser=images["browser_id"]
        require(re.fullmatch(r"temporalio/ui@sha256:[a-f0-9]{64}",ui)
                and re.fullmatch(r"sha256:[a-f0-9]{64}",browser),"immutable demo images required")
        expected_ui=None
    else:
        require(set(signed_images)=={"temporal-ui","enterprise-browser"},"exact signed console roles")
        for role,row in signed_images.items():
            require(re.fullmatch(r"127[.]0[.]0[.]1:15080/aiops-v3/"+role+r"@sha256:[a-f0-9]{64}",row["reference"])
                    and re.fullmatch(r"sha256:[a-f0-9]{64}",row["engine_image_id"]),
                    "immutable signed console image required")
        ui=signed_images["temporal-ui"]["reference"]
        browser=signed_images["enterprise-browser"]["engine_image_id"]
        expected_ui=signed_images["temporal-ui"]["engine_image_id"]
        inspected,=json.loads(docker("image","inspect",signed_images["enterprise-browser"]["reference"]))
        require(inspected["Id"]==browser and signed_images["enterprise-browser"]["reference"] in inspected["RepoDigests"],
                "foreign restored browser image")
    inspect=lambda ref:json.loads(docker("image","inspect",ref))[0]
    ui_image=inspect(ui)
    browser_image=inspect(browser)
    require(ui in ui_image["RepoDigests"] and browser_image["Id"]==browser
            and (expected_ui is None or ui_image["Id"]==expected_ui)
            and browser_image["Config"]["Labels"]["org.opencontainers.image.revision"]==source_sha,"demo image identity")
    return ui,browser,ui_image


def capture(docker,root,network,emit,episode,report,source_sha,*,gamma,signed_images=None):
    # Reuse the pinned private GAMMA network namespace, like retained GLPI.
    gamma_id=gamma['Id']
    require(re.fullmatch(r'[a-f0-9]{64}',gamma_id) and gamma['State']['Running'] is True
            and set(gamma['NetworkSettings']['Networks'])=={network}
            and not gamma['HostConfig']['PortBindings'] and not gamma['HostConfig']['Privileged'],
            'unverified GAMMA namespace')
    ui,browser,ui_image=console_images(docker,root,source_sha,signed_images=signed_images)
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
        expected_by_console={
            "gamma":{"gamma-context-1920x1080.png":[1920,1080],"gamma-verify-1920x1080.png":[1920,1080],
                     "gamma-verify-1440x900.png":[1440,900]},
            "temporal":{"temporal-history-1920x1080.png":[1920,1080]}}
        phase_names={"INPUT","TEMPORAL_API_PRECHECK","CHROMIUM_LAUNCH","GAMMA_NAVIGATION","GAMMA_CATALOGUE",
                     "GAMMA_CONTEXT","GAMMA_CONTEXT_CAPTURE","GAMMA_VERIFY_SELECTION","GAMMA_VERIFY_READBACK",
                     "GAMMA_VERIFY_CAPTURE","TEMPORAL_UI_NAVIGATION","TEMPORAL_UI_DOM_IDENTITY","TEMPORAL_UI_DOM_TERMINAL",
                     "TEMPORAL_UI_CAPTURE","FINAL_READBACK",
                     "PROCESS_OR_ENVELOPE"}
        errors={"ValueError","AssertionError","TimeoutError","Error","OSError","KeyError","TypeError","RuntimeError",
                "ConnectionRefusedError","OTHER"}
        navigation_codes={"ERR_ABORTED","ERR_CONNECTION_REFUSED","ERR_CONNECTION_RESET","ERR_NAME_NOT_RESOLVED",
                          "ERR_TIMED_OUT","ERR_FAILED","ERR_BLOCKED_BY_CLIENT","ERR_EMPTY_RESPONSE",
                          "ERR_ADDRESS_UNREACHABLE","OTHER","NO_RESPONSE"}
        receipts=[]
        pending=[]
        outcomes={}
        total_writes=0
        total_blocked=0
        for console,namespace in (("gamma",gamma_id),("temporal",cid)):
            expected=expected_by_console[console]
            try:
                raw=docker("run","--rm","-i","--network","container:"+namespace,"--pull","never",
                           "--user","1000:1000","--read-only","--cap-drop","ALL",
                           "--security-opt","no-new-privileges",
                           "--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777","--shm-size","256m",
                           "-e","HOME=/tmp","--entrypoint","python",browser,"-B","-c",
                           (HERE/"e17_demo_console_browser.py").read_text(),
                           data=json.dumps({**pins,"console":console}).encode(),timeout=210,diagnostic=True)
                require(0<len(raw)<=14000000,"invalid screenshot envelope")
                data=json.loads(raw)
                status=data["result"]
                names={c["file"] for c in data["captures"]}
                require(status in ("PASS","FAIL") and data["phase"] in phase_names
                        and data["console"]==console and data["run_id"]==pins["run_id"]
                        and data["source_sha"]==source_sha and data["production_authorized"] is False
                        and len(names)==len(data["captures"]) and names<=set(expected)
                        and type(data["same_origin_write_attempts"]) is int and data["same_origin_write_attempts"]>=0
                        and type(data["blocked_background_requests"]) is int and data["blocked_background_requests"]>=0
                        and (data["same_origin_write_attempts"]==0 or not names)
                        and (status!="PASS" or (names==set(expected) and data["same_origin_write_attempts"]==0
                                               and data["phase"]=="FINAL_READBACK")), "unexpected browser evidence")
                total_writes+=data["same_origin_write_attempts"]
                total_blocked+=data["blocked_background_requests"]
                checked=[]
                for item in data["captures"]:
                    name=item["file"]
                    png=base64.b64decode(item["png"],validate=True)
                    size=[int.from_bytes(png[16:20],"big"),int.from_bytes(png[20:24],"big")]
                    require(24<len(png)<=2500000 and png[:8]==b"\x89PNG\r\n\x1a\n" and png[12:16]==b"IHDR"
                            and size==item["viewport"]==expected[name],"invalid screenshot")
                    checked.append((name,png,{"file":name,"viewport":size,"sha256":hashlib.sha256(png).hexdigest(),
                                     "run_id":pins["run_id"],"source_sha":source_sha}))
                pending.extend(checked)
                code=data.get("navigation_code")
                outcomes[console]={"result":status,"phase":data["phase"],
                    "error_type":data.get("error_type") if data.get("error_type") in errors else None,
                    "navigation_code":code if isinstance(code,str) and
                        (code in navigation_codes or re.fullmatch(r"HTTP_[1-5][0-9]{2}",code)) else None,
                    "capture_count":len(checked)}
            except (RuntimeError,ValueError,TypeError,KeyError,OSError) as exc:
                outcomes[console]={"result":"FAIL","phase":"PROCESS_OR_ENVELOPE",
                    "error_type":type(exc).__name__ if type(exc).__name__ in errors else "OTHER",
                    "navigation_code":None,"capture_count":0}
        # Preserve qualified captures across independent navigation failures;
        # never export a PNG if either browser attempted a local write.
        if total_writes==0:
            for name,png,receipt in pending:
                with (root/name).open("xb") as f:
                    f.write(png)
                receipts.append(receipt)
        else:
            for outcome in outcomes.values():
                outcome["result"]="FAIL"
                outcome["capture_count"]=0
        failed=next((v for v in outcomes.values() if v["result"]!="PASS"),None)
        status="FAIL" if failed else "PASS"
        phase=failed["phase"] if failed else "FINAL_READBACK"
        emit("named-console-capture.json",{"classification":"V3_E17_NATIVE_CONSOLE_CAPTURE","result":status,"phase":phase,
             "error_type":failed["error_type"] if failed else None,"console_results":outcomes,
             "source_sha":source_sha,"run_id":pins["run_id"],"comparison_run_id":pins["comparison_run_id"],
             "temporal_run_id":temporal["temporal_run_id"],"action_receipt_sha256":pins["action_receipt_sha256"],
             "temporal_event_projection_sha256":temporal["event_projection_sha256"],
             "captures":receipts,"browser_id":browser,"temporal_ui":ui,"same_origin_write_attempts":total_writes,
             **({"signed_console_images":signed_images} if signed_images is not None else {}),
             "blocked_background_requests":total_blocked,
             "gamma_container_id":gamma_id,"gamma_origin":"http://127.0.0.1:18080",
             "temporal_ui_container_id":cid,"temporal_origin":"http://127.0.0.1:8080",
             "named_operator_browser_qualified":False,"production_authorized":False})
        require(status=="PASS","browser phase failed: "+phase)
    finally:
        docker("rm","-f",cid,timeout=30)


def deferrable_navigation_failure(receipt, *, source, run_id, signed_images, failure):
    """Allow independent companions to run after a bounded read-only UI failure.

    Never convert failure to success; caller must fail the aggregate campaign.
    Identity, envelope, write-fence, verification-readback and cleanup failures
    must remain immediate hard stops.
    """
    try:
        if not (receipt["classification"]=="V3_E17_NATIVE_CONSOLE_CAPTURE"
                and receipt["result"]=="FAIL" and receipt["source_sha"]==source
                and receipt["run_id"]==run_id and receipt["signed_console_images"]==signed_images
                and type(receipt["same_origin_write_attempts"]) is int
                and receipt["same_origin_write_attempts"]==0
                and receipt["production_authorized"] is False
                and receipt["named_operator_browser_qualified"] is False
                and str(failure)=="browser phase failed: "+receipt["phase"]):
            return False
        outcomes=receipt["console_results"]
        if set(outcomes)!={"gamma","temporal"}:
            return False
        allowed={"gamma":{"GAMMA_NAVIGATION","GAMMA_CATALOGUE","GAMMA_VERIFY_SELECTION"},
                 "temporal":{"TEMPORAL_UI_NAVIGATION","TEMPORAL_UI_DOM_IDENTITY"}}
        failed=[]
        for name,row in outcomes.items():
            if row["result"]=="PASS" and row["phase"]=="FINAL_READBACK":
                continue
            if (row["result"]!="FAIL" or row["phase"] not in allowed[name]
                    or row["error_type"] not in {"TimeoutError","AssertionError"}):
                return False
            failed.append(row["phase"])
        return bool(failed) and receipt["phase"]==failed[0]
    except (TypeError, KeyError, ValueError):
        return False
