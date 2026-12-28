"""Exercise the existing E17 target and Worker from digest-pinned images only.
Disposable GitHub rootless runner; not a product install or production action.
"""
import json
import hashlib
import urllib.request
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

ROOT = Path("/tmp/aiops-v3-rootless-ci")
PROJECT = "v3-e17-pinned-runtime-ci"
AUDIT = PROJECT + "-audit"
CAMPAIGN_AUDIT = PROJECT + "-campaign-audit"
SERVICES = ("postgres","core","twin","evidence","policy","temporal-postgres","temporal","worker","gamma")
KIT = Path(__file__).resolve().parent.parent

def require(ok, message):
    if not ok:
        raise ValueError(message)

def main():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getuid()!=0
            and ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid()
            and not ROOT.stat().st_mode&0o077, "isolated CI root required")
    require(os.environ.get("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock",
            "dedicated rootless socket required")
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_"))}
    def call(args, data=None, timeout=600):
        result=subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              env=env,cwd=ROOT,timeout=timeout)
        if result.returncode!=0:
            # Only fixed diagnostic codes from the readback probe; no raw output.
            if len(args)>1 and args[1]==str(KIT/"poc-e17-gamma-readback.py"):
                for line in result.stderr.decode(errors="replace").splitlines():
                    if re.fullmatch(r"E17_(?:POSITIVE_HTTP_[0-9]{3}|NEGATIVE_STATUS_[0-9]{3}_EXPECTED_[0-9]{3})",line):
                        print(line,flush=True)
            raise ValueError("command failed: "+" ".join(args[:2])+" exit="+str(result.returncode))
        return result.stdout
    def docker(*args, **kw):
        return call(["docker",*args],**kw)
    require(b"name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}").decode().strip()==str(ROOT/"docker-data"),
            "wrong Docker daemon")
    for kind in ("container","volume","network"):
        require(not docker(kind,"ls","-aq" if kind=="container" else "-q",
                           "--filter","label=com.docker.compose.project="+PROJECT).strip(),"existing project")
    existing_volumes = docker("volume","ls","--format","{{.Name}}").decode().splitlines()
    require(AUDIT not in existing_volumes and CAMPAIGN_AUDIT not in existing_volumes,
            "existing E17 audit")
    bom=json.loads((ROOT/"e17-bom/image-bom.json").read_text())
    base=json.loads((ROOT/"bom/image-bom.json").read_text())
    require(bom["classification"]=="DISPOSABLE_POC_E17_IMAGE_BOM"
            and bom["production_authorized"] is False
            and bom["source_sha"]==base["source_sha"]==os.environ["GITHUB_SHA"]
            and set(bom["images"])==set(SERVICES)|{"e17-target"},"wrong E17 BOM")
    for name in SERVICES:
        require(bom["images"][name]==base["images"][name],"base image changed")
    target=bom["images"]["e17-target"]
    require(re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/e17-target@sha256:[a-f0-9]{64}",target["reference"])
            and target["reference"].endswith("@"+target["manifest_digest"]),"invalid target reference")
    bundle=ROOT/"e17-runtime-bundle"
    call([sys.executable,str(KIT/"release-lab/assemble.py"),str(ROOT/"bom/image-bom.json"),str(bundle)])
    secret=ROOT/"e17-runtime.env"
    fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:
        f.write("V3_DB_PASSWORD="+secrets.token_hex(24)+"\nV3_LAB_TOKEN="+secrets.token_hex(32)
                +"\nV3_E17_ACTIVITY_TOKEN="+secrets.token_hex(32)+"\n")
    overlay={"services":{
        "worker":{"environment":{"AIOPS_V3_E17_TARGET":"http://e17-target:816",
                                  "V3_E17_ACTIVITY_TOKEN":"${V3_E17_ACTIVITY_TOKEN:?required}"}},
        "e17-target":{"image":target["reference"],"profiles":["e17"],
             "user":"1000:1000","read_only":True,"tmpfs":["/tmp:mode=1777"],
             "environment":{"GITHUB_ACTIONS":"true","AIOPS_V3_E17_TARGET":"http://e17-target:816",
                 "AIOPS_INTERNAL_TOKEN":"${V3_LAB_TOKEN:?required}",
                 "V3_E17_ACTIVITY_TOKEN":"${V3_E17_ACTIVITY_TOKEN:?required}",
                 "PYTHONDONTWRITEBYTECODE":"1","NO_PROXY":"127.0.0.1,localhost"},
             "volumes":["e17-audit:/audit"],"networks":["backend"],"cap_drop":["ALL"],
             "security_opt":["no-new-privileges:true"]}},
        "volumes":{"e17-audit":{"external":True,"name":AUDIT}}}
    override=bundle/"e17.json"
    override.write_text(json.dumps(overlay))
    compose=["docker","compose","--project-name",PROJECT,"--project-directory",str(bundle),
             "--env-file",str(secret),"-f",str(bundle/"compose.yml"),"-f",str(override)]
    def run(*args, **kw):
        return call([*compose,*args],**kw)
    audit_created=False
    campaign_created=False
    try:
        cfg=json.loads(run("--profile","e17","config","--format","json"))
        require(set(cfg["services"])==set(bom["images"]),"wrong topology")
        for name,row in cfg["services"].items():
            require(row["image"]==bom["images"][name]["reference"] and "build" not in row
                    and not row.get("privileged") and not row.get("devices")
                    and not row.get("network_mode"),"unsafe service or image mismatch")
            if name!="gamma":
                require(not row.get("ports"),"unexpected port")
        row=cfg["services"]["e17-target"]
        require(row["user"]=="1000:1000" and row["read_only"]
                and set(row["networks"])=={"backend"},"target confinement")
        require(len(row["volumes"])==1 and row["volumes"][0]["type"]=="volume"
                and row["volumes"][0]["source"]=="e17-audit"
                and row["volumes"][0]["target"]=="/audit","target mount not confined")
        require(cfg["networks"]["backend"]["internal"] is True,"backend not internal")
        docker("volume","create","--label","com.docker.compose.project="+PROJECT,AUDIT)
        audit_created=True
        docker("run","--rm","--network","none","--user","0:0","--cap-drop","ALL",
               "--cap-add","CHOWN","--security-opt","no-new-privileges",
               "--mount",f"type=volume,source={AUDIT},target=/audit","--entrypoint","python",
               target["reference"],"-c",
               'import os; assert not os.listdir("/audit"); os.chmod("/audit",0o700); os.chown("/audit",1000,1000)')
        run("up","-d","--no-build","--pull","always","--wait","--wait-timeout","300",*SERVICES)
        for name in SERVICES:
            cid=run("ps","-q",name).decode().strip()
            require(re.fullmatch(r"[a-f0-9]{12,64}",cid),"missing service")
            identity=json.loads(docker("inspect","--type","container",cid))[0]
            require(identity["Image"]==bom["images"][name]["engine_image_id"]
                    and identity["Config"]["Image"]==bom["images"][name]["reference"]
                    and identity["State"]["Health"]["Status"]=="healthy","service not pinned or healthy")
        run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops",
            data=(bundle/"sql/poc-seed.sql").read_bytes())
        boundary=json.loads(run("exec","-T","worker","python","-",
                                data=(bundle/"poc-temporal-boundary-smoke.py").read_bytes()))
        require(boundary["result"]=="PASS" and boundary["core_status"]=="BLOCKED"
                and boundary["business_stages_passed"]==0,"boundary gate failed")
        report=run("--profile","e17","run","--rm","--no-deps","--use-aliases","-T","e17-target")
        parsed=json.loads(report)
        require(parsed["result"]=="PASS" and parsed["activity_executor"]=="V3_PRODUCT_WORKER"
                and parsed["verification"]["status"]=="RECOVERED"
                and parsed["production_authorized"] is False,"actual E17 gate failed")
        (ROOT/"temporal-e17-product.json").write_bytes(report)
        readback=(KIT/"poc-temporal-e17-worker-readback.py").read_text()
        worker=run("exec","-T","worker","python","-c",readback,boundary["run_id"],data=report)
        (ROOT/"temporal-e17-product-worker.json").write_bytes(worker)
        history_probe=(KIT/"release-lab/e17-history-evidence.py").read_bytes()
        from e17_history_reader import read_history
        history=read_history(docker,run,bom,PROJECT,history_probe,report)
        require(json.loads(history)["action_receipt_sha256"]==parsed["action_receipt_sha256"],
                "history receipt digest mismatch")
        (ROOT/"e17-history-before.json").write_bytes(history)
        run("restart","temporal")
        run("up","-d","--no-build","--no-recreate","--wait","--wait-timeout","300",*SERVICES)
        replay=run("exec","-T","worker","python","-c",readback,boundary["run_id"],data=report)
        require(json.loads(replay)==json.loads(worker),"history receipt changed")
        (ROOT/"temporal-e17-product-worker-replay.json").write_bytes(replay)
        history_replay=read_history(docker,run,bom,PROJECT,history_probe,report)
        require(history_replay==history,"Temporal event projection changed after restart")
        (ROOT/"e17-history-after.json").write_bytes(history_replay)
        recreated=run("--profile","e17","run","--rm","--no-deps","--use-aliases","-T","e17-target",
                      "audit-recreated",data=report)
        require(json.loads(recreated)["result"]=="PASS","recreated target gate failed")
        (ROOT/"temporal-e17-recreated-target.json").write_bytes(recreated)
        def snapshot():
            return [run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-Atc",
                        "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops."+table+" t")
                    for table in ("runs","run_events","evidence","gates","twin_nodes","twin_edges","command_receipts","execution_receipts")]
        before=snapshot()
        projection=call([sys.executable,str(KIT/"poc-e17-gamma-readback.py"),
                         "http://127.0.0.1:18080",str(ROOT),"product-container"])
        require(json.loads(projection)["result"]=="PASS" and before==snapshot(),"GAMMA readback mutated state")
        (ROOT/"temporal-e17-product-gamma.json").write_bytes(projection)
        # The tracked probe from the exact integration checkout is executed before teardown.
        probe=ROOT/"a-e17-probe.py"
        tracked=KIT.parent/"vertical/tests/gamma_oci_e17_readback.py"
        require(probe.read_bytes()==tracked.read_bytes(),"integrated A probe changed during staging")
        browser_env={"PATH":"/usr/bin:/bin","HOME":str(ROOT/"browser-home"),
                     "V3_ROOT":str(ROOT),"PLAYWRIGHT_BROWSERS_PATH":str(ROOT/"chromium"),
                     "PYTHONDONTWRITEBYTECODE":"1","NO_PROXY":"127.0.0.1,localhost"}
        (ROOT/"browser-home").mkdir(mode=0o700,exist_ok=False)
        # No Docker socket, credentials, or inherited environment in browser process.
        args=[str(ROOT/"browser-venv/bin/python"),str(probe),str(ROOT/"e17-browser"),
              parsed["workflow_id"],parsed["verification"]["comparison_run_id"],
              parsed["action_receipt_sha256"],parsed["verification"]["status"],
              "--verify-report",str(ROOT/"temporal-e17-product.json"),
              "--worker-replay",str(ROOT/"temporal-e17-product-worker-replay.json")]
        result=subprocess.run(args,env=browser_env,cwd=ROOT,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,timeout=240)
        require(result.returncode==0,"A Chromium gate exit="+str(result.returncode))
        browser=json.loads((ROOT/"e17-browser/e17-browser.json").read_text())
        require(browser["result"]=="PASS" and browser["production_authorized"] is False
                and browser["original_run_id"]==parsed["workflow_id"]
                and browser["comparison_run_id"]==parsed["verification"]["comparison_run_id"]
                and browser["receipt_sha256"]==parsed["action_receipt_sha256"]
                and all(browser[k]=="PASS" for k in ("late_response","duplicate_pair","reset"))
                and before==snapshot(),"browser proof or PostgreSQL snapshot mismatch")
        print("E17 pinned target activity, GAMMA and Chromium readback PASS; collector and full business stages NOT_RUN")
        if os.getenv("V3_DATACENTER_OCI_CHECK")=="1":
            # Extend the disposable world before terminal restore gates.
            # Do not publish modeled incidents or claim a measured recovery.
            manifest=json.loads((bundle/"manifest.json").read_text())
            require(manifest["source_sha"]==os.environ["GITHUB_SHA"],"foreign bundle source")
            seeds=("poc-seed-expanded.sql","poc-seed-datacenter.sql")
            hashes={}
            for name in seeds:
                raw=(bundle/"sql"/name).read_bytes()
                h=hashlib.sha256(raw).hexdigest()
                require(h==manifest["files"]["sql/"+name],"invalid seed hash")
                hashes[name]=h
            def datacenter_counts():
                tables=("incidents","runs","evidence","execution_receipts")
                return {t:run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-Atc","select count(*) from aiops."+t).decode().strip() for t in tables}
            before_counts=datacenter_counts()
            def seed():
                for name in seeds:
                    run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops",data=(bundle/"sql"/name).read_bytes())
            def catalogue():
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open("http://127.0.0.1:18080/api/v1/enterprise-datacenter-catalog",timeout=15) as response:
                    require(response.status==200,"Datacenter catalogue unavailable")
                    raw=response.read(65537)
                    require(len(raw)<=65536,"oversize Datacenter catalogue")
                d=json.loads(raw)
                require(d["version"]=="ENTERPRISE_DATACENTER_V3" and d["inventory_authority"] is False
                        and len(d["items"])==14 and len({x["scenario_id"] for x in d["items"]})==14
                        and all(x["measurement_performed"] is False and x["action_authorized"] is False
                                and x["production_authorized"] is False and x["operational_decision"]=="DENY"
                                and x["worker_submission"] is None for x in d["items"]),"invalid modeled catalogue")
                return d
            seed()
            first=catalogue()
            seed()
            require(catalogue()==first,"non-idempotent CMDB seed")
            run("restart","postgres","twin","gamma")
            run("up","-d","--no-build","--no-recreate","--wait","--wait-timeout","300",*SERVICES)
            require(catalogue()==first and datacenter_counts()==before_counts,"Datacenter readback changed")
            graph=run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-Atc",
                      "select (select count(*) from aiops.twin_nodes),(select count(*) from aiops.twin_edges)").decode().strip()
            require(graph=="57|100","unexpected modeled topology")
            receipt={"classification":"V3_OCI_DATACENTER_CATALOGUE_READBACK","source_sha":os.environ["GITHUB_SHA"],
                     "result":"PASS","seed_sha256":hashes,"nodes":57,"edges":100,"modeled_scenarios":14,
                     "catalogue":first,"readback_equal":True,"idempotent_seed":True,"business_counts_unchanged":True,
                     "incident_publication":"NOT_RUN","real_ai":"NOT_RUN","production_authorized":False}
            with (ROOT/"datacenter-oci-catalogue.json").open("x") as out:
                json.dump(receipt,out,sort_keys=True)
            # Refresh the full source baseline after the intentional CMDB seed.
            before=snapshot()
        if os.getenv("V3_PG_RESTORE_CHECK") == "1":
            change=run("exec","-T","core","python","-c",(KIT/"poc-e17-core-change.py").read_text(),data=report)
            change_receipt=json.loads(change)
            require(change_receipt["classification"]=="V3_CORE_VERIFIED_SYNTHETIC_CHANGE"
                    and change_receipt["original_run_id"]==parsed["workflow_id"]
                    and change_receipt["production_authorized"] is False,"unverified persisted change")
            (ROOT/"temporal-e17-core-change.json").write_bytes(change)
            from e17_pg_restore import prove
            prove(docker, run, ROOT, bom, PROJECT)
        if os.getenv("V3_TEMPORAL_RESTORE_CHECK") == "1":
            from e17_temporal_restore import prove as prove_temporal
            prove_temporal(docker, run, ROOT, bom, PROJECT, report, history_probe, history_replay)
        if os.getenv("V3_GUARDED_CAMPAIGN") == "1":
            if os.getenv("V3_PG_RESTORE_CHECK") == "1" or os.getenv("V3_TEMPORAL_RESTORE_CHECK") == "1":
                # Both isolated restore probes leave their original source
                # services stopped. Resume the SAME source before new writes.
                identities = {name:run("ps","-a","-q",name).decode().strip() for name in SERVICES}
                require(all(re.fullmatch(r"[a-f0-9]{12,64}",cid) for cid in identities.values()),
                        "source container missing after restore")
                run("up","-d","--no-build","--no-recreate","--pull","never","--wait","--wait-timeout","300",*SERVICES)
                for name,cid in identities.items():
                    require(run("ps","-q",name).decode().strip()==cid,"source recreated after restore")
                    info=json.loads(docker("inspect","--type","container",cid))[0]
                    require(info["Image"]==bom["images"][name]["engine_image_id"]
                            and info["State"]["Health"]["Status"]=="healthy","source not pinned and healthy")
                require(snapshot()==before,"source PostgreSQL changed during restore/resume")
                resumed_history=run("exec","-T","worker","python","-c",history_probe.decode(),data=report)
                require(resumed_history==history,"source Temporal history changed during restore/resume")
                print("E17 original source resumed unchanged after isolated restores")
            # Preserve the historical E17 and restore cardinalities: use a
            # fresh dedicated audit volume only after those checks finish.
            docker("volume","create","--label","com.docker.compose.project="+PROJECT,CAMPAIGN_AUDIT)
            campaign_created=True
            docker("run","--rm","--network","none","--user","0:0","--cap-drop","ALL",
                   "--cap-add","CHOWN","--security-opt","no-new-privileges",
                   "--mount",f"type=volume,source={CAMPAIGN_AUDIT},target=/audit","--entrypoint","python",
                   target["reference"],"-c",
                   'import os; assert not os.listdir("/audit"); os.chmod("/audit",0o700); os.chown("/audit",1000,1000)')
            campaign_override=bundle/"campaign-audit.json"
            with campaign_override.open("x") as out:
                json.dump({"volumes":{"e17-audit":{"external":True,"name":CAMPAIGN_AUDIT}}},out)
            campaign_cfg=json.loads(run("-f",str(campaign_override),"--profile","e17","config","--format","json"))
            require(campaign_cfg["services"]==cfg["services"]
                    and campaign_cfg["networks"]==cfg["networks"]
                    and campaign_cfg["volumes"]["e17-audit"]["name"]==CAMPAIGN_AUDIT,
                    "campaign changed service confinement")
            raw=run("-f",str(campaign_override),"--profile","e17","run","--rm","--no-deps",
                    "--use-aliases","-T","e17-target","guarded-campaign")
            campaign=json.loads(raw)
            require(campaign["classification"]=="V3_GUARDED_E17_TWO_EPISODE_CAMPAIGN"
                    and campaign["result"]=="PASS" and campaign["distinct_runs"]==4
                    and campaign["authority_restart"] is True
                    and campaign["old_rearm_rejected"] is True
                    and campaign["production_authorized"] is False
                    and campaign["core_business_stages_qualified"] is False,
                    "guarded campaign gate failed")
            episodes=campaign["episodes"]
            require(len(episodes)==2 and all(ep["activity_executor"]=="V3_PRODUCT_WORKER"
                    and ep["verification"]["status"]=="RECOVERED"
                    and ep["collector_generation_after"]==i+1
                    and ep["collector_binding"]["generation"]==i
                    for i,ep in enumerate(episodes)),"guarded episodes not verified")
            restore=campaign["collector_authority_restore"]
            require(restore["classification"]=="V3_E17_COLLECTOR_AUTHORITY_PHYSICAL_RESTORE"
                    and restore["result"]=="PASS" and restore["stale_generations_rejected"]==[0,1]
                    and restore["restored_generation"]==2
                    and restore["verified_runs"]==[ep["workflow_id"] for ep in episodes]
                    and restore["witness_unchanged"] is True and restore["archive_unchanged"] is True
                    and restore["dependency_readback"]==[
                        {"run_id":ep["workflow_id"],"comparison_run_id":ep["verification"]["comparison_run_id"],
                         "worker_action_sha256":ep["action_receipt_sha256"],
                         "core_evidence_twin_readback":True,"rearm_rejection":"ARCHIVED_ADMISSION"}
                        for ep in episodes]
                    and restore["old_rearm_rejected"] is True
                    and restore["production_authorized"] is False
                    and restore["atomic_multistore_recovery"] is False
                    and restore["independent_witness_failure_domain"] is False,
                    "collector authority physical restore gate failed")
            campaign["source_sha"]=os.environ["GITHUB_SHA"]
            with (ROOT/"e17-guarded-campaign.json").open("x") as out:
                json.dump(campaign,out,sort_keys=True)
            print("E17 guarded two-episode campaign PASS; full business stages NOT_RUN")
            if os.getenv("V3_PG_RESTORE_CHECK") == "1":
                from e17_pg_restore import prove
                prove(docker, run, ROOT, bom, PROJECT, business_campaign=campaign)
                print("E17 same-run Policy Gate/Audit PostgreSQL restore PASS; HITL restore NOT_RUN")

    finally:
        try:
            run("--profile","e17","down","--volumes","--remove-orphans",timeout=180)
        finally:
            try:
                try:
                    if campaign_created:
                        docker("volume","rm",CAMPAIGN_AUDIT)
                finally:
                    if audit_created:
                        docker("volume","rm",AUDIT)
            finally:
                secret.unlink()

if __name__=="__main__":
    main()
