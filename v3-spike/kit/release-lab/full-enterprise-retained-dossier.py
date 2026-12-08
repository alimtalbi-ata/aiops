"""Read the original installed n8n diagnosis from the signed GAMMA image.

Receiver-side QA only. Caller owns the existing cold signature/BOM checks,
model warm-up and CLI/GLPI intake. No new incident or source/image build.
"""
import json,os,re,secrets,subprocess,time
from pathlib import Path
from oci_transport import require

PROJECT="v3-full-technical-ci"
NETWORK=PROJECT+"_backend"
JOURNAL="v3-retained-n8n-journal"
GUARD="v3-retained-n8n-guard"
SOURCE="b812ad4b412b55571aadc262c4fdd3e6d490e252"
OWNER="v3-retained-n8n-owner"
SECURE=["--pull","never","--user","1000:1000","--cap-drop","ALL",
        "--security-opt","no-new-privileges","--read-only"]

def cmd(*args,env=None,timeout=300):
    return subprocess.check_output(["docker",*args],env=env,timeout=timeout,stderr=subprocess.PIPE)

def inspect(kind,name):
    row,=json.loads(cmd(kind,"inspect",name))
    return row

OLLAMA="ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99"
MODELS=(("v3-enterprise-a","qwen2.5:0.5b-instruct"),("v3-enterprise-c","qwen2.5:7b-instruct"))

def warm_models():
    """Same pinned external LAB model appliance as the qualified source run."""
    require(inspect("network",NETWORK)["Internal"] is True,"isolated model backend")
    existing=cmd("ps","-a","--format","{{.Names}}").decode().splitlines()
    require(not any(n in existing for n,_ in MODELS),"model owner already present")
    cmd("pull","--platform","linux/amd64",OLLAMA,timeout=420)
    row=inspect("image",OLLAMA)
    require(row["Os"]=="linux" and row["Architecture"]=="amd64" and OLLAMA in row["RepoDigests"],"model image identity")
    for name,model in MODELS:
        cmd("run","-d","--name",name,"--network","bridge","--pull","never","--cap-drop","ALL",
            "--security-opt","no-new-privileges","-e","OLLAMA_NUM_PARALLEL=1",
            "-e","OLLAMA_MAX_LOADED_MODELS=1","-e","OLLAMA_CONTEXT_LENGTH=4096",
            "-e","OLLAMA_KEEP_ALIVE=10m",OLLAMA)
        for i in range(60):
            try:cmd("exec",name,"ollama","list",timeout=10);break
            except subprocess.CalledProcessError:
                if i==59:raise
                time.sleep(1)
        cmd("exec",name,"ollama","pull",model,timeout=420)
        cmd("exec",name,"ollama","run",model,"Reply with OK only.",timeout=120)
        cmd("network","connect","--alias",name,NETWORK,name)
        cmd("network","disconnect","bridge",name)



def capture(cid,dossier,images,out):
    """Use the signed browser appliance on GAMMA's actual loopback."""
    import base64,hashlib,struct
    name="v3-retained-n8n-browser"
    expected=hashlib.sha256(json.dumps(dossier,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
    script=r"""import base64,hashlib,json,sys
from playwright.sync_api import sync_playwright
run_id,want=sys.argv[1:]
url="http://127.0.0.1:18080/"
shots={}
with sync_playwright() as p:
    browser=p.chromium.launch(args=["--no-sandbox"])
    for w,h in ((1920,1080),(1440,900)):
        page=browser.new_page(viewport={"width":w,"height":h},device_scale_factor=1)
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        with page.expect_response(lambda r:r.url==url+"api/v1/n8n-referral?run_id="+run_id) as event:
            page.goto(url,wait_until="domcontentloaded")
        assert event.value.status==200
        d=event.value.json()
        digest=hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
        assert digest==want and d["run_id"]==run_id and d["persisted_evidence_count"]==4 and d["operational_decision"]=="DENY"
        page.locator("#n8n-referral-content").wait_for(state="visible")
        assert page.locator("#n8n-referral-run").input_value()==run_id
        assert "DENY" in page.locator("#n8n-referral-kpis").inner_text()
        assert page.locator("#n8n-referral-models .gamma-summary-card").count()==2
        assert page.locator("#n8n-referral-evidence li").count()==4
        assert not errors and page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        shots[f"gamma-{w}x{h}.png"]=base64.b64encode(page.screenshot(full_page=False)).decode("ascii")
        foreign="RUN-0000000000000000" if run_id!="RUN-0000000000000000" else "RUN-1111111111111111"
        assert page.request.get(url+"api/v1/n8n-referral?run_id="+foreign).status==403
        assert page.request.post(url+"api/v1/n8n-referral?run_id="+run_id,data={}).status==403
        page.close()
    browser.close()
print(json.dumps(shots))
"""
    cmd("create","--name",name,"--network","container:"+cid,*SECURE,
        "--shm-size","256m","--tmpfs","/tmp:rw,nosuid,nodev,size=512m",
        "-e","HOME=/tmp","--entrypoint","python",images["enterprise-browser"]["reference"],
        "-c",script,dossier["run_id"],expected)
    row=inspect("container",name)
    require(row["Image"]==images["enterprise-browser"]["engine_image_id"]
            and row["HostConfig"]["NetworkMode"]=="container:"+cid
            and not row["HostConfig"]["Privileged"]
            and row["HostConfig"]["ReadonlyRootfs"]
            and not any(m["Type"]=="bind" for m in row["Mounts"]),"browser image and namespace")
    data=cmd("start","-a",name,timeout=180)
    require(len(data)<=16*1024*1024,"bounded screenshot output")
    shots=json.loads(data)
    expected_sizes={"gamma-1920x1080.png":(1920,1080),"gamma-1440x900.png":(1440,900)}
    require(set(shots)==set(expected_sizes),"desktop capture inventory")
    proof={}
    for filename,size in expected_sizes.items():
        raw=base64.b64decode(shots[filename],validate=True)
        require(len(raw)<=6*1024*1024 and raw[:8]==bytes.fromhex("89504e470d0a1a0a")
                and struct.unpack(">II",raw[16:24])==size,"PNG dimensions")
        with (out/filename).open("xb") as f:f.write(raw)
        proof[filename]={"width":size[0],"height":size[1],"sha256":hashlib.sha256(raw).hexdigest()}
    with (out/"n8n-retained-browser.json").open("x") as f:
        json.dump({"result":"PASS","run_id":dossier["run_id"],"dossier_sha256":expected,
                   "source_sha":SOURCE,"browser_image_id":row["Image"],"captures":proof,
                   "foreign_run_rejected":True,"post_rejected":True,"production_authorized":False},f,sort_keys=True)


def run_once(bundle,out,images,env,intake,source):
    require(source==SOURCE and os.getenv("GITHUB_ACTIONS")=="true"
            and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted","exact retained CI only")
    rid=intake["canonical"]["run_id"];iid=intake["canonical"]["incident_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and iid=="INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"
            and intake["source_sha"]==source and intake["result"]=="PASS","foreign intake")
    require(inspect("network",NETWORK)["Internal"] is True,"isolated backend")
    for role in ("enterprise-owner","gamma","enterprise-browser"):
        row=inspect("image",images[role]["reference"])
        require(row["Id"]==images[role]["engine_image_id"],"cold image changed")
    warm_models()
    for name in ("v3-enterprise-a","v3-enterprise-c"):
        row=inspect("container",name)
        require(row["State"]["Running"] and set(row["NetworkSettings"]["Networks"])=={NETWORK}
                and not row["HostConfig"]["PortBindings"] and not row["HostConfig"]["Privileged"],"model isolation")
    for name in (JOURNAL,GUARD):
        require(name not in cmd("volume","ls","-q").decode().splitlines(),"foreign retained volume")
    require(OWNER not in cmd("ps","-a","--format","{{.Names}}").decode().splitlines(),"owner exists")
    owner_image=images["enterprise-owner"]["reference"]
    for volume,target in ((JOURNAL,"/state/n8n-journal"),(GUARD,"/state/n8n-guard")):
        cmd("volume","create","--label","io.aiops.scope=retained-n8n-disposable-ci",volume)
        cmd("run","--rm","--network","none","--pull","never","--user","0:0",
            "--cap-drop","ALL","--cap-add","CHOWN","--security-opt","no-new-privileges","--read-only",
            "--mount",f"type=volume,source={volume},target={target}","--entrypoint","python",owner_image,
            "-c","import os,sys; p=sys.argv[1]; assert not os.listdir(p); os.chmod(p,0o700); os.chown(p,1000,1000)",target)
    key=secrets.token_hex(32)
    print("::add-mask::"+key,flush=True)
    owner_env=dict(env,V3_GAMMA_N8N_GUARD_TOKEN=key,V3_N8N_RETAIN_STATE="1",
                   V3_N8N_RETAINED_EVENT_ID="INSTALLED1",V3_N8N_RETAINED_RUN_ID=rid,
                   V3_CLIENT_SOURCE_SHA=source,AIOPS_N8N_REAL_MODEL_LAB="1",
                   GITHUB_ACTIONS="true",RUNNER_ENVIRONMENT="github-hosted")
    names=("V3_GAMMA_N8N_GUARD_TOKEN","V3_N8N_RETAIN_STATE","V3_N8N_RETAINED_EVENT_ID",
           "V3_N8N_RETAINED_RUN_ID","V3_CLIENT_SOURCE_SHA","V3_LAB_TOKEN","V3_DB_PASSWORD",
           "AIOPS_N8N_REAL_MODEL_LAB","GITHUB_ACTIONS","RUNNER_ENVIRONMENT")
    args=[a for n in names for a in ("-e",n)]
    report_path=out/"n8n-retained-owner.json"
    try:
        raw=cmd("run","--name",OWNER,"--network",NETWORK,*SECURE,
                "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=128m",*args,
                "--mount",f"type=volume,source={JOURNAL},target=/state/n8n-journal",
                "--mount",f"type=volume,source={GUARD},target=/state/n8n-guard",
                "--entrypoint","python",owner_image,"/lab/qa/n8n_source_integrated_diagnosis.py",
                env=owner_env,timeout=240)
        report=json.loads(raw)
    except subprocess.CalledProcessError as e:
        # Owner emits a bounded receipt; never publish raw logs or credentials.
        try:
            failure=json.loads(e.output)
            if failure.get("source_sha")==source and failure.get("result")=="FAIL":
                with report_path.open("x") as f:json.dump(failure,f,sort_keys=True)
        except (ValueError,TypeError):pass
        raise RuntimeError("retained owner failed") from None
    with report_path.open("x") as f:json.dump(report,f,sort_keys=True)
    require(report["source_sha"]==source and report["result"]=="PASS_INTEGRATED_REAL_MODEL_PAIR"
            and report["admission_source"]=="EXISTING_CANONICAL_N8N_RUN"
            and report["gateway_receipt"] is None and report["retained_owner_state"] is True
            and report["gamma"]["run_id"]==rid and report["gamma"]["incident_id"]==iid
            and report["gamma"]["persisted_evidence_count"]==4
            and report["gamma"]["action_eligible_evidence_count"]==0
            and report["worker_executions"]==0,"retained owner receipt")
    owner_row=inspect("container",OWNER)
    require(owner_row["State"]["Status"]=="exited" and owner_row["State"]["ExitCode"]==0
            and owner_row["Image"]==images["enterprise-owner"]["engine_image_id"]
            and owner_row["HostConfig"]["ReadonlyRootfs"]
            and not owner_row["HostConfig"]["Privileged"],"owner must stop")
    def store_hashes():
        raw=cmd("run","--rm","--network","none",*SECURE,
                "--mount",f"type=volume,source={JOURNAL},target=/state/n8n-journal,readonly",
                "--mount",f"type=volume,source={GUARD},target=/state/n8n-guard,readonly",
                "--entrypoint","python",owner_image,"-c",
                "import hashlib,json,pathlib; ps=[pathlib.Path(p) for p in ('/state/n8n-journal/enterprise-e2/world.sqlite3','/state/n8n-journal/dossier.ready.json','/state/n8n-guard/authority.db','/state/n8n-guard/witness.db')]; print(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ps}))")
        result=json.loads(raw)
        require(set(result)=={"world.sqlite3","dossier.ready.json","authority.db","witness.db"}
                and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in result.values()),"retained store fingerprints")
        return result
    originals=store_hashes()
    overlay=bundle/"compose.gamma-n8n-history-lab.yml"
    require(overlay.is_file() and not overlay.is_symlink(),"signed historical overlay missing")
    cenv=dict(env,V3_GAMMA_N8N_RUN_ID=rid,V3_GAMMA_N8N_GUARD_TOKEN=key,
              V3_GAMMA_N8N_JOURNAL_VOLUME=JOURNAL,V3_GAMMA_N8N_GUARD_VOLUME=GUARD)
    compose=["compose","--project-name",PROJECT,"-f",str(bundle/"compose.yml"),
             "-f",str(bundle/"compose.consoles.yml"),"-f",str(overlay)]
    cfg=json.loads(cmd(*compose,"config","--format","json",env=cenv))
    g=cfg["services"]["gamma"]
    require(g["image"]==images["gamma"]["reference"] and "build" not in g
            and not g.get("privileged") and g.get("read_only") is True
            and all(p["host_ip"]=="127.0.0.1" for p in g.get("ports",[]))
            and {v["target"]:v.get("read_only",False) for v in g["volumes"]
                 if v["target"].startswith("/state/n8n-")}==
                 {"/state/n8n-journal":True,"/state/n8n-guard":False},"resolved GAMMA profile")
    cmd(*compose,"up","-d","--no-deps","--no-build","--pull","never","--force-recreate","gamma",env=cenv)
    cid=cmd(*compose,"ps","-q","gamma",env=cenv).decode().strip()
    require(re.fullmatch(r"[a-f0-9]{12,64}",cid),"GAMMA container identity")
    row=inspect("container",cid)
    require(row["Image"]==images["gamma"]["engine_image_id"] and row["HostConfig"]["ReadonlyRootfs"]
            and not row["HostConfig"]["Privileged"],"installed GAMMA image")
    # Use local namespace and the actual trusted origin, not a bypass header.
    reader="""import json,sys,urllib.request
url='http://127.0.0.1:18080/api/v1/n8n-referral?run_id='+sys.argv[1]
with urllib.request.urlopen(url,timeout=8) as r:
    assert r.status==200
    print(json.dumps(json.load(r)))
"""
    for i in range(30):
        try:
            dossier=json.loads(cmd("exec",cid,"python","-c",reader,rid,timeout=12))
            break
        except subprocess.CalledProcessError:
            if i==29:raise RuntimeError("historical GAMMA unavailable") from None
            time.sleep(2)
    require(dossier==report["gamma"],"installed dossier differs from original")
    with (out/"n8n-retained-gamma.json").open("x") as f:json.dump(dossier,f,sort_keys=True)
    try:
        capture(cid,dossier,images,out)
    except (ValueError,RuntimeError,AssertionError,subprocess.SubprocessError,OSError) as exc:
        with (out/"gamma-retained-capture-failure.json").open("x") as f:
            json.dump({"result":"FAIL","source_sha":source,"run_id":rid,
                       "error_type":type(exc).__name__,"production_authorized":False},f,sort_keys=True)
        print("GAMMA capture not qualified; retained dossier evidence preserved",flush=True)
    require(store_hashes()==originals,"retained stores changed during consultation")
    with (out/"n8n-retained-store-hashes.json").open("x") as f:
        json.dump({"result":"PASS","source_sha":source,"run_id":rid,
                   "before_and_after":originals,"owner_stopped":True,
                   "read_only_fingerprint_appliance":True,"production_authorized":False},f,sort_keys=True)
    return cid,dossier
