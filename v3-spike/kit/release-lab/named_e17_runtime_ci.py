"""Single disposable rootless CI installation and real E17 named episode.

Reuses the assembled kit, pinned images, existing IdP provisioner, owner
launcher, native grant schema and independent Verify. Never touches a live LAB.
The explicit synthetic grant is a CI fixture written separately from the owner.
No browser capture, Learn qualification or product distribution signature.
"""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from assemble import SERVICES, main as assemble
from named_e17_compose import main as render
from runtime_payload import sha, require, safe_root
from e17_lab_idp_material import generate
from named_e17_native_readback import collect as collect_native, verify_reconciliation
from named_e17_console_capture import capture as capture_consoles
from named_e17_glpi_projection import project as project_glpi

ROOT=Path("/tmp/aiops-v3-rootless-ci")
PROJECT="v3-e17-named-installed-ci"
IDP="quay.io/keycloak/keycloak@sha256:b12c63c23040beff917078db3d32acfefae21383dc96362cd4b47dd7a9e3ec43"
HERE=Path(__file__).resolve().parent
NETWORK=PROJECT+"_backend"


def main():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock",
            "dedicated rootless runner required")
    safe_root(ROOT)
    require(ROOT.stat().st_uid==os.getuid() and not ROOT.stat().st_mode&0o077,"private CI root required")
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_"))}
    def call(args,data=None,timeout=600,diagnostic=False):
        p=subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,cwd=ROOT,timeout=timeout)
        if p.returncode:
            if diagnostic:
                # Only this credential-free Chromium invocation opts in.
                err=p.stderr.lower()
                labels=((b"permission denied","PERMISSION"),(b"operation not permitted","PERMISSION"),
                        (b"no such file","FILE_NOT_FOUND"),(b"modulenotfounderror","IMPORT"),
                        (b"executable doesn","BROWSER_EXECUTABLE"),(b"no sandbox","BROWSER_SANDBOX"),
                        (b"invalid mount","MOUNT"),(b"network","NETWORK"))
                category=next((label for marker,label in labels if marker in err),"UNKNOWN")
                safe=re.search(rb"e17 private browser witness failed: ([a-z]{3,30})",err)
                if safe:
                    category="PRIVATE_BROWSER_"+safe.group(1).decode().upper()
                print(json.dumps({"classification":"E17_CAPTURE_PROCESS_FAILURE","category":category,"exit_code":p.returncode,"production_authorized":False}),flush=True)
            raise RuntimeError("fixed CI command failed: "+str(args[0])+" / "+str(args[1])+" / "+str(p.returncode))
        return p.stdout
    def docker(*args,**kw):
        return call(["docker",*args],**kw)
    require(b"name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}").decode().strip()==str(ROOT/"docker-data"),
            "wrong Docker daemon")
    for kind in ("container","volume","network"):
        require(not docker(kind,"ls","-aq" if kind=="container" else "-q","--filter","label=com.docker.compose.project="+PROJECT).strip(),"existing project")
    require(not docker("ps","-aq","--filter","name=^/e17-idp-installed-ci$").strip(),"existing IdP")
    mode=os.getenv("E17_SIGNED_COLD","0")
    require(mode in ("0","1"),"explicit signed-cold mode")
    cold_mode=mode=="1"
    read_mode=os.getenv("E17_SIGNED_READ_ONLY","0")
    require(read_mode in ("0","1") and (read_mode=="0" or cold_mode),"explicit installed read mode")
    read_only=read_mode=="1"
    browser_mode=os.getenv("E17_SIGNED_READ_BROWSER","0")
    require(browser_mode in ("0","1") and (browser_mode=="0" or read_only),"explicit private browser mode")
    browser_only=browser_mode=="1"
    browser_row=None
    console_mode=os.getenv("E17_SIGNED_CONSOLES","0")
    require(console_mode in ("0","1") and (console_mode=="0" or cold_mode),"explicit signed console mode")
    require(not read_only or console_mode=="0","no companion replay during read-only witness")
    signed_console_images=None
    if cold_mode:
        from named_e17_current_gate import select_runtime_tuple
        NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER = select_runtime_tuple(
            os.getenv("E17_SIGNED_PROFILE", "historical"), os.getenv("GITHUB_REF_NAME"))
        require(os.getenv("GITHUB_REF_NAME")==NAMED_RECEIVER
                and all(os.getenv(k,"0")=="0" for k in ("E17_NATIVE_OBSERVABILITY",
                    "E17_NATIVE_MEASURED","E17_NATIVE_GLPI","E17_NATIVE_N8N_HANDOFF")),
                "dedicated signed receiver; no companion replay")
        restored=ROOT/"full-receiver-proof"
        received=ROOT/"named-receiver-profile"
        cold=json.loads((restored/"receipt.json").read_text())
        sealed=json.loads((received/"receipt.json").read_text())
        daemon=docker("info","--format","{{.ID}}").decode().strip()
        require(cold["classification"]=="V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY"
                and cold["result"]=="PASS" and cold["source_sha"]==NAMED_SOURCE
                and cold["producer_run"]==NAMED_RUN and cold["receiver_daemon"]==daemon
                and cold["producer_daemon"]!=daemon and cold["images"]==cold["restored_manifests"]==24
                and cold["application_containers_started"]==0 and cold["product_build"] is False
                and cold["signature_verified"] is cold["support_verified"] is cold["sbom_verified"] is True
                and cold["production_authorized"] is False,"signed cold transport required")
        require(sealed["classification"]=="V3_E17_SIGNED_NAMED_RENDER_ONLY"
                and sealed["result"]=="PASS" and sealed["source_sha"]==NAMED_SOURCE
                and sealed["bom_sha256"]==cold["bom_sha256"]
                and sealed["production_authorized"] is False,"sealed profile required")
        bundle=received/"base"
        profile=received/"profile"
        bom_path=bundle/"image-bom.json"
        target_path=ROOT/"receiver-inbox/bundle/named-e17-target-bom.json"
        context=ROOT/"receiver-inbox/bundle/named-e17-context-report.json"
        require(sha((bundle/"manifest.json").read_bytes())==sealed["base_manifest_sha256"]
                and sha(target_path.read_bytes())==sealed["target_bom_sha256"]
                and sha(context.read_bytes())==sealed["target_context_sha256"]
                and sha((profile/"compose.named.json").read_bytes())==sealed["profile_sha256"],
                "sealed profile bytes changed")
        base_manifest=json.loads((bundle/"manifest.json").read_text())
        require(all(sha((bundle/name).read_bytes())=="sha256:"+digest
                    for name,digest in base_manifest["files"].items()),"base bytes changed")
        expected_source=NAMED_SOURCE
    else:
        bom_path=ROOT/"bom/image-bom.json"
        target_path=ROOT/"target-bom/image-bom.json"
        context=ROOT/"e17-context-report.json"
        bundle=ROOT/"named-bundle"
        profile=ROOT/"named-profile"
        expected_source=os.environ["GITHUB_SHA"]
    bom=json.loads(bom_path.read_text())
    target_bom=json.loads(target_path.read_text())
    require(bom["source_sha"]==target_bom["source_sha"]==expected_source,"foreign build")
    images={**bom["images"],**target_bom["images"]}
    target=images["e17-target"]["reference"]
    if cold_mode:
        inventory=json.loads((restored/"cold-images.json").read_text())
        selected=dict(images)
        if browser_only:
            from oci_transport import read_bom, digest
            raw=(ROOT/"receiver-inbox/bundle/full-enterprise-bom.json").read_bytes()
            require(digest(raw)==cold["bom_sha256"],"foreign browser BOM")
            full=read_bom(raw)
            require(full["source_sha"]==expected_source,"foreign browser source")
            browser_row=full["images"]["enterprise-browser"]
            selected["enterprise-browser"]=browser_row
        if console_mode=="1":
            from oci_transport import read_bom, digest
            raw=(ROOT/"receiver-inbox/bundle/full-enterprise-bom.json").read_bytes()
            require(digest(raw)==cold["bom_sha256"],"foreign full BOM")
            full=read_bom(raw)
            require(full["source_sha"]==expected_source,"foreign companion source")
            roles=("temporal-ui","enterprise-browser","prometheus","grafana","glpi","glpi-db","n8n")
            selected.update({name:full["images"][name] for name in roles})
            signed_console_images={name:{k:full["images"][name][k] for k in ("reference","engine_image_id")}
                                   for name in roles}
        for name,row in selected.items():
            require(inventory[name]=={k:row[k] for k in ("reference","config_digest","engine_image_id")},
                    "restored image differs from signed BOM")
            observed,=json.loads(docker("image","inspect",row["reference"]))
            require(observed["Id"]==row["engine_image_id"] and row["reference"] in observed["RepoDigests"],
                    "missing exact restored image")
    else:
        assemble(bom_path,bundle,named_e17_schema=True)
        render(bundle,target_path,context,profile,sha((bundle/"manifest.json").read_bytes()),
               sha(target_path.read_bytes()),sha(context.read_bytes()))
    material=ROOT/"named-idp-material"
    generate(material)
    account=json.loads((material/"operator/login.json").read_text())
    if browser_only:
        nss=ROOT/"private-browser-nss"
        nss.mkdir(mode=0o755)
        nss.chmod(0o755)
        db_path="sql:"+str(nss)
        call(["certutil","-N","-d",db_path,"--empty-password"],timeout=15)
        call(["certutil","-A","-d",db_path,"-n","E17 LAB CA","-t","C,,",
              "-i",str(material/"operator/ca.pem")],timeout=15)
        for f in nss.iterdir():
            require(f.is_file() and not f.is_symlink(),"unexpected NSS file")
            f.chmod(0o644)
    password=secrets.token_hex(24)
    token=secrets.token_hex(32)
    activity=secrets.token_hex(32)
    secret=ROOT/"named-runtime.env"
    def credentials(jwks):
        fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as f:
            f.write("V3_DB_PASSWORD="+password+"\nV3_LAB_TOKEN="+token+"\nV3_E17_ACTIVITY_TOKEN="+activity+
                "\nV3_E17_LAB_TENANT=ACME\nV3_E17_TLS_DIR="+str(material/"operator")+
                "\nV3_E17_JWKS_JSON='"+json.dumps(jwks,separators=(",",":"))+"'"+
                "\nV3_E17_TENANT_GROUP_MAP_JSON='{\"e17-tenant\":\"ACME\"}'"+
                "\nV3_E17_ROLE_GROUP_MAP_JSON='{\"e17-n2\":\"N2\"}'\n")
    credentials({})
    compose=["docker","compose","--project-name",PROJECT,"--project-directory",str(bundle),
             "--env-file",str(secret),"-f",str(profile/"compose.named.json")]
    def run(*args,**kw):
        return call([*compose,*args],**kw)
    def sql(statement):
        return run("exec","-T","postgres","psql","-X","-qAt","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops",data=statement.encode()).decode().strip()
    def client(mode,*args):
        mounts=["--mount",f"type=bind,source={material/'operator/ca.pem'},target=/probe/ca.pem,readonly"]
        if mode!="jwks":
            mounts+=["--mount",f"type=bind,source={material/'operator/login.json'},target=/probe/login.json,readonly"]
        return json.loads(docker("run","--rm","-i","--network",NETWORK,"--read-only","--cap-drop","ALL",
            "--security-opt","no-new-privileges",*mounts,"--entrypoint","python",target,"-I","-B","-",mode,*args,
            data=(HERE/"e17_installed_operator_probe.py").read_bytes(),timeout=180))
    def browser_client(mode,rid,iid):
        launch='set -eu; mkdir -m 700 -p "$HOME/.pki/nssdb"; cp /trust/* "$HOME/.pki/nssdb/"; exec python -I -B - "$@"'
        raw=docker("run","--rm","-i","--network",NETWORK,"--pull","never",
                   "--user","1000:1000","--read-only","--cap-drop","ALL",
                   "--security-opt","no-new-privileges","--tmpfs","/tmp:rw,nosuid,nodev,mode=1777,size=192m",
                   "-e","HOME=/tmp/e17-browser-home",
                   "--mount",f"type=bind,source={nss},target=/trust,readonly",
                   "--mount",f"type=bind,source={material/'operator/login.json'},target=/probe/login.json,readonly",
                   "--entrypoint","/bin/sh",browser_row["reference"],"-c",launch,"e17-browser",mode,rid,iid,
                   data=(HERE/"e17_private_dossier_browser.py").read_bytes(),timeout=90,diagnostic=True)
        require(0<len(raw)<=12_000_000,"oversized browser witness")
        return json.loads(raw)
    def emit(name,value):
        (ROOT/name).write_text(json.dumps(value,sort_keys=True,indent=2)+"\n")
    def check_identity(name):
        cid=run("ps","-a","-q",name).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{12,64}",cid),"missing container")
        row=json.loads(docker("inspect","--type","container",cid))[0]
        require(row["Config"]["Image"]==images[name]["reference"] and row["Image"]==images[name]["engine_image_id"]
                and not row["HostConfig"]["PortBindings"] and row["Config"]["Labels"]["com.docker.compose.project"]==PROJECT,
                "unpinned or exposed container")
        return row
    from contextlib import ExitStack
    observers=ExitStack()
    observe=None
    measured_finish=None
    try:
        # Resolve all configuration without logging secrets; no host ports.
        cfg=json.loads(run("config","--format","json"))
        require(set(cfg["services"])==set(images) and cfg["networks"]["backend"]["internal"]
                and all(not row.get("ports") and row["image"]==images[name]["reference"] for name,row in cfg["services"].items()),
                "private pinned topology mismatch")
        docker("pull","--platform","linux/amd64",IDP)
        run("up","-d","--no-build","--pull","never","--wait","--wait-timeout","300",*SERVICES)
        for name in SERVICES:
            require(check_identity(name)["State"]["Health"]["Status"]=="healthy","base service not healthy")
        require(docker("network","inspect",NETWORK,"--format","{{.Internal}}").strip()==b"true","nonprivate backend")
        run("exec","-T","postgres","psql","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops",data=(bundle/"sql/poc-seed.sql").read_bytes())
        require(sql("SELECT count(*) FROM aiops.e17_lab_ownership; SELECT count(*) FROM aiops.e17_lab_decision_grants;")=="0\n0","nonempty named schema")
        if read_only:
            require(sql("SELECT count(*) FROM aiops.e17_lab_read_grants;")=="0","nonempty read schema")
        emit("named-base-ready.json",{"source_sha":bom["source_sha"],"services":list(SERVICES),"migrations":3 if read_only else 2,"production_authorized":False})
        docker("run","-d","--name","e17-idp-installed-ci","--network",NETWORK,"--network-alias","e17-idp.lab.test",
            "--sysctl","net.ipv4.ip_unprivileged_port_start=443","--cap-drop","ALL","--security-opt","no-new-privileges",
            *[arg for name,dest in (("e17-realm.json","/opt/keycloak/data/import/e17-realm.json"),("tls.crt","/run/e17-tls/tls.crt"),("tls.key","/run/e17-tls/tls.key"))
              for arg in ("--mount",f"type=bind,source={material/'idp'/name},target={dest},readonly")],
            IDP,"start-dev","--import-realm","--hostname=https://e17-idp.lab.test","--http-enabled=false","--https-port=443",
            "--https-certificate-file=/run/e17-tls/tls.crt","--https-certificate-key-file=/run/e17-tls/tls.key")
        require(not docker("port","e17-idp-installed-ci").strip(),"IdP port published")
        credentials(client("jwks"))
        # create does not support --no-deps; up --no-start creates only the
        # selected owner without starting or recreating its running dependencies.
        run("up","--no-start","--no-deps","--no-build","--pull","never","e17-target")
        row=check_identity("e17-target")
        require(row["State"]["Status"]=="created","owner must not start before audit initialization")
        mounts=[m for m in row["Mounts"] if m["Destination"]=="/audit"]
        require(len(mounts)==1 and mounts[0]["Type"]=="volume" and mounts[0]["Name"]==PROJECT+"_e17-audit","wrong audit volume")
        docker("run","--rm","--network","none","--user","0:0","--cap-drop","ALL","--cap-add","CHOWN",
            "--security-opt","no-new-privileges","--mount",f"type=volume,source={mounts[0]['Name']},target=/audit",
            "--entrypoint","python",target,"-c",'import os; assert not os.listdir("/audit"); os.chmod("/audit",0o700); os.chown("/audit",1000,1000)')
        for name in SERVICES:
            require(check_identity(name)["State"]["Health"]["Status"]=="healthy","base service changed during owner create")
        obs_mode=os.getenv("E17_NATIVE_OBSERVABILITY","0")
        measured_mode=os.getenv("E17_NATIVE_MEASURED","0")
        require(obs_mode in ("0","1") and measured_mode in ("0","1")
                and (measured_mode=="0" or obs_mode=="1"),"explicit native observability mode")
        if signed_console_images is not None:
            from named_e17_observability import observe_episode
            statement=json.loads((restored/"signature.json").read_text())["statement"]
            observe=observers.enter_context(observe_episode(docker,ROOT,expected_source,sql,emit,measured=True,
                signed_images={k:signed_console_images[k] for k in ("prometheus","grafana","enterprise-browser")},
                support_sha=statement["support_manifest_sha256"]))
        elif obs_mode=="1":
            from named_e17_observability import observe_episode
            observe=observers.enter_context(observe_episode(docker,ROOT,bom["source_sha"],sql,emit,measured=measured_mode=="1"))
        run("start","e17-target")
        for _ in range(90):
            row=check_identity("e17-target")
            require(row["State"]["Running"],"owner exited before ready")
            try:
                episode=json.loads(run("exec","-T","e17-target","cat","/audit/named-episode.json",timeout=5))
                break
            except (RuntimeError,ValueError):
                time.sleep(1)
        else:
            raise RuntimeError("owner readiness timeout")
        rid,iid=episode["run_id"],episode["incident_id"]
        action=episode["lab_action"]
        digest=episode["context_sha256"]
        require(episode["classification"]=="V3_E17_NAMED_EPISODE_READY" and episode["tenant_id"]=="ACME"
            and episode["production_authorized"] is False
            and re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid)
            and action["action"]=="RESET_LAB_HTTP_DELAY" and re.fullmatch(r"NODE-CI-[A-Z0-9-]{1,80}",action["resource"])
            and re.fullmatch(r"[a-f0-9]{32}",action["target_id"]) and re.fullmatch(r"[a-f0-9]{64}",digest)
            and re.fullmatch(r"[a-f0-9-]{36}",account["subject"]),"invalid owner episode")
        emit("named-episode-proof.json",episode)
        if read_only:
            def observe_read(mode,expected):
                if browser_only:
                    import base64
                    from e17_private_dossier_browser import checked_png
                    record=browser_client(mode,rid,iid)
                    capture=record.pop("capture")
                    require(record=={"classification":"E17_PRIVATE_PLAYWRIGHT_READ_WITNESS","mode":mode,
                         "run_id":rid,"incident_id":iid,"anonymous_http":401,"authenticated_http":expected,
                         "scripted_login":True,"browser_verified":True,"authenticated_human_approval":False,
                         "command_attempts":0,"production_authorized":False},"unbound browser witness")
                    if expected==200:
                        png=base64.b64decode(capture["png_base64"],validate=True)
                        require(checked_png(png)==capture,"browser capture integrity")
                        (ROOT/"e17-private-dossier-1920x1080.png").write_bytes(png)
                        record["capture"]={k:capture[k] for k in ("size","sha256")}
                    else:
                        require(capture is None,"refused page must not be captured")
                    return record
                record=client(mode,rid,iid)
                require(record=={"classification":"E17_INSTALLED_READ_HTTP_OBSERVATION",
                        "run_id":rid,"incident_id":iid,"anonymous_http":401,"authenticated_http":expected,
                        "scripted_login":True,"browser_verified":False,"command_attempts":0,
                        "production_authorized":False},"unbound read witness")
                return record
            emit("named-read-only-phase.json",{"phase":"WITHOUT_READ_GRANT","production_authorized":False})
            denied=observe_read("read-empty",403)
            ins=f"""INSERT INTO aiops.e17_lab_read_grants
(run_id,incident_id,tenant_id,issuer,audience,subject,context_sha256,permission,expires_at)
SELECT run_id,incident_id,tenant_id,'https://e17-idp.lab.test/realms/e17','aiops-e17-lab',
'{account["subject"]}','{digest}','e17:read',extract(epoch from clock_timestamp())::bigint+180
FROM aiops.e17_lab_ownership WHERE run_id='{rid}' AND incident_id='{iid}' AND tenant_id='ACME' RETURNING run_id;"""
            require(sql(ins)==rid,"explicit synthetic read grant failed")
            emit("named-read-only-phase.json",{"phase":"WITH_READ_GRANT","production_authorized":False})
            allowed=observe_read("read-granted",200)
            revoke=f"""UPDATE aiops.e17_lab_read_grants SET revoked=true
WHERE run_id='{rid}' AND incident_id='{iid}' AND subject='{account["subject"]}' AND NOT revoked RETURNING run_id;"""
            require(sql(revoke)==rid,"read grant revocation failed")
            emit("named-read-only-phase.json",{"phase":"AFTER_REVOCATION","production_authorized":False})
            revoked=observe_read("read-empty",403)
            require(sql("SELECT count(*) FROM aiops.e17_lab_decision_grants;")=="0","unexpected decision grant")
            emit("named-signed-read-only.json",{"classification":"V3_E17_SIGNED_INSTALLED_READ_ONLY",
                 "result":"PASS","source_sha":expected_source,"run_id":rid,"incident_id":iid,
                 "producer_run":cold["producer_run"],"bom_sha256":cold["bom_sha256"],
                 "read_migration_applied":True,"scripted_login":True,"browser_verified":browser_only,
                 "browser_image":browser_row["reference"] if browser_only else None,
                 "authenticated_human_approval":False,"decision_grants":0,"command_attempts":0,
                 "witnesses":{"before":denied,"with_grant":allowed,"revoked":revoked},
                 "production_authorized":False})
            return
        denial=client("deny",rid)
        emit("named-denial-proof.json",denial)
        # Explicit qualification fixture: no grant writer in the deployed owner.
        # All interpolated values above are validated against bounded alphabets.
        require(sql("SELECT count(*) FROM aiops.e17_lab_decision_grants;")=="0","unexpected grant")
        insert=f"""INSERT INTO aiops.e17_lab_decision_grants
(run_id,incident_id,tenant_id,issuer,audience,subject,resource,target_id,action,context_sha256,permission,expires_at)
SELECT run_id,incident_id,tenant_id,'https://e17-idp.lab.test/realms/e17','aiops-e17-lab','{account["subject"]}',
'{action["resource"]}','{action["target_id"]}','RESET_LAB_HTTP_DELAY','{digest}','e17:decide',
extract(epoch from clock_timestamp())::bigint+300
FROM aiops.e17_lab_ownership WHERE run_id='{rid}' AND incident_id='{iid}' AND tenant_id='ACME' RETURNING run_id;"""
        require(sql(insert)==rid,"explicit synthetic grant failed")
        submitted=client("execute",rid)
        emit("named-submission-proof.json",submitted)
        for _ in range(120):
            row=check_identity("e17-target")
            if not row["State"]["Running"]:
                require(row["State"]["ExitCode"]==0,"owner terminal failure")
                break
            time.sleep(1)
        else:
            raise RuntimeError("owner terminal timeout")
        raw=run("cp","e17-target:/audit/named-verification.json",str(ROOT/"named-verification.json"))
        report=json.loads((ROOT/"named-verification.json").read_text())
        require(report["run_id"]==rid and report["production_authorized"] is False
                and report["verification"]["verification"]["status"]=="RECOVERED"
                and report["verification"]["worker"]["action_receipt"]["binding"]["receipt_id"]==submitted["approval"]["receipt_id"],
                "named installed Verify failed")
        native,temporal=collect_native(run,sql,emit,episode,report,bom["source_sha"])
        run("cp","e17-target:/audit/named-core-reconciliation.json",str(ROOT/"named-owner-reconciliation.json"))
        receipt=json.loads((ROOT/"named-owner-reconciliation.json").read_text())
        core_readback=verify_reconciliation(sql,emit,receipt,episode,report,bom["source_sha"],native,temporal)
        emit("named-installed-result.json",{"classification":"V3_E17_NAMED_INSTALLED_LAB",
             "source_sha":bom["source_sha"],"result":"PASS","run_id":rid,"target":target,
             "idp":IDP,"verification":report["verification"]["verification"]["status"],
             "production_authorized":False,"learn_qualified":False,"browser_qualified":False})
        # GLPI draft is derived from the just-validated live readback, not imported evidence.
        emit("named-glpi-draft.json",project_glpi(core_readback,report,bom["source_sha"]))
        if cold_mode:
            # One fresh functional episode after restore. Existing companion
            # captures are evidence of a separate qualified build, not replayed.
            from named_e17_postgres_console import capture as capture_postgres
            capture_postgres(run,ROOT,bom["source_sha"],episode,report,native,
                             check_identity("postgres")["Image"],emit)
            # Keep only verified synthetic identifiers before any downstream console failure.
            incident_fields={}
            if signed_console_images is not None and os.getenv("E17_SIGNED_PROFILE") in ("current", "converged", "recovery"):
                from named_e17_incident_proof import project
                incident_fields["incident_845"]=project(sql,native,report["verification"]["verification"],
                                                       core_readback,temporal,denial,submitted)
            emit("named-signed-cold-functional.json",{
                **incident_fields,
                "classification":"V3_E17_SIGNED_COLD_FUNCTIONAL_LAB",
                "source_sha":expected_source,"receiver_sha":os.environ["GITHUB_SHA"],
                "producer_run":NAMED_RUN,"receiver_daemon":daemon,
                "bom_sha256":cold["bom_sha256"],"profile_sha256":sealed["profile_sha256"],
                "run_id":rid,"result":"PASS","verification":"RECOVERED",
                "product_build":False,"application_images_from_signed_archive":len(images),
                "external_idp_reference":IDP,"external_idp_in_signed_bom":False,
                "companion_consoles_replayed":False,"production_authorized":False})
            recovery_mode=os.getenv("E17_NAMED_RECOVERY","0")
            require(recovery_mode in ("0","1"),"explicit named recovery mode")
            if recovery_mode=="1":
                from e17_pg_restore import prove as prove_pg
                require(os.getenv("E17_SIGNED_PROFILE")=="recovery" and not read_only,
                        "dedicated recovery profile required")
                prove_pg(docker,run,ROOT,bom,PROJECT,named_context={
                    "cold":cold,"episode":episode,"report":report,
                    "native":native,"core_readback":core_readback})
                if os.getenv("E17_NAMED_TEMPORAL_RECOVERY","0")=="1":
                    from e17_temporal_restore import prove as prove_temporal
                    prove_temporal(docker,run,ROOT,bom,PROJECT,b"",
                        (Path(__file__).resolve().parent/"e17_native_temporal_probe.py").read_bytes(),
                        json.dumps(temporal,sort_keys=True).encode(),
                        named_context={"cold":cold,"episode":episode,"report":report})
                return
            if signed_console_images is not None:
                ui_images={k:signed_console_images[k] for k in ("temporal-ui","enterprise-browser")}
                from named_e17_console_capture import deferrable_navigation_failure
                ui_failure=False
                try:
                    capture_consoles(docker,ROOT,NETWORK,emit,episode,report,expected_source,
                                     gamma=check_identity("gamma"),signed_images=ui_images)
                    captures=json.loads((ROOT/"named-console-capture.json").read_text())
                    require(captures["result"]=="PASS" and captures["run_id"]==rid
                            and captures["signed_console_images"]==ui_images,
                            "signed console capture mismatch")
                    emit("named-signed-console-result.json",{
                        "classification":"V3_E17_SIGNED_GAMMA_TEMPORAL_CONSOLES",
                        "source_sha":expected_source,"receiver_sha":os.environ["GITHUB_SHA"],
                        "producer_run":NAMED_RUN,"receiver_daemon":daemon,
                        "bom_sha256":cold["bom_sha256"],"run_id":rid,
                        "images":ui_images,"captures":captures["captures"],
                        "result":"PASS","production_authorized":False})
                except ValueError as exc:
                    try:
                        captures=json.loads((ROOT/"named-console-capture.json").read_text())
                    except (OSError,ValueError):
                        raise exc from None
                    if not deferrable_navigation_failure(captures,source=expected_source,
                            run_id=rid,signed_images=ui_images,failure=exc):
                        raise
                    ui_failure=True
                    emit("named-signed-console-deferred.json",{
                        "classification":"V3_E17_SIGNED_CONSOLE_NAVIGATION_DEFERRED",
                        "source_sha":expected_source,"receiver_sha":os.environ["GITHUB_SHA"],
                        "run_id":rid,"phase":captures["phase"],"result":"FAIL",
                        "production_authorized":False})
                measured_finish=observe(episode)
                require(callable(measured_finish),"missing signed measured companion")
                measured_finish(core_readback,report)
                emit("named-signed-observability-result.json",{
                    "classification":"V3_E17_SIGNED_OBSERVABILITY_CONSOLES",
                    "source_sha":expected_source,"receiver_sha":os.environ["GITHUB_SHA"],
                    "producer_run":NAMED_RUN,"receiver_daemon":daemon,"bom_sha256":cold["bom_sha256"],
                    "run_id":rid,"images":{k:signed_console_images[k] for k in ("prometheus","grafana","enterprise-browser")},
                    "result":"PASS","production_authorized":False})
                from named_e17_glpi_native import run_once as create_glpi
                glpi=create_glpi(core_readback,report,expected_source,sql,
                    signed_images={k:signed_console_images[k] for k in ("glpi","glpi-db","enterprise-browser")},
                    support_sha=statement["support_manifest_sha256"])
                require(glpi["run_id"]==rid and glpi["native_rest_created"] is True,"signed GLPI ticket mismatch")
                from named_e17_n8n_handoff import run_once as handoff
                handoff(docker,ROOT,expected_source,episode,core_readback,report,sql,emit,
                    signed_images={k:signed_console_images[k] for k in ("n8n","enterprise-browser")})
                n8n=json.loads((ROOT/"named-n8n-handoff.json").read_text())
                require(n8n["result"]=="PASS" and n8n["receipt"]["run_id"]==rid
                        and n8n["native_cli_executions"]==n8n["gateway_reads"]==1,"signed n8n handoff mismatch")
                emit("named-signed-business-consoles.json",{
                    "classification":"V3_E17_SIGNED_GLPI_N8N_CONSOLES","source_sha":expected_source,
                    "receiver_sha":os.environ["GITHUB_SHA"],"producer_run":NAMED_RUN,
                    "receiver_daemon":daemon,"bom_sha256":cold["bom_sha256"],"run_id":rid,
                    "images":{k:signed_console_images[k] for k in ("glpi","glpi-db","n8n","enterprise-browser")},
                    "ticket_id":glpi["ticket_id"],"native_n8n_reads":1,"result":"PASS","production_authorized":False})
                require(not ui_failure,"signed console navigation failed; independent companion receipts retained")
            return
        # The installed verdict is retained even if a separate read-only capture fails.
        try:
            capture_consoles(docker,ROOT,NETWORK,emit,episode,report,bom["source_sha"],
                             gamma=check_identity("gamma"))
        except Exception:
            if not (ROOT/"named-console-capture.json").exists():
                emit("named-console-capture.json",{"classification":"V3_E17_NATIVE_CONSOLE_CAPTURE",
                    "result":"FAIL","phase":"PROCESS_OR_ENVELOPE","source_sha":bom["source_sha"],
                    "run_id":rid,"production_authorized":False})
            raise
        # Explicit successor-only opt-in, after live native reconciliation.
        glpi_mode=os.getenv("E17_NATIVE_GLPI","0")
        require(glpi_mode in ("0","1"),"explicit native GLPI mode")
        if glpi_mode=="1":
            from named_e17_glpi_native import run_once as create_glpi
            create_glpi(core_readback,report,bom["source_sha"],sql)
        if observe is not None:
            measured_finish=observe(episode)
        # Qualify the terminal measurements immediately after the historical
        # five-target readback. The independent n8n canvas must not prevent
        # these native Grafana receipts from being collected.
        if measured_finish is not None:
            measured_finish(core_readback,report)
        n8n_mode=os.getenv("E17_NATIVE_N8N_HANDOFF","0")
        require(n8n_mode in ("0","1"),"explicit native n8n handoff mode")
        if n8n_mode=="1":
            from named_e17_n8n_handoff import run_once as handoff
            handoff(docker,ROOT,bom["source_sha"],episode,core_readback,report,sql,emit)
        from named_e17_postgres_console import capture as capture_postgres
        capture_postgres(run,ROOT,bom["source_sha"],episode,report,native,
                         check_identity("postgres")["Image"],emit)
    except Exception:
        # Capture only allowlisted phase/type/source coordinates before teardown.
        phases={"PREFLIGHT","KIT_IMPORTS","AUDIT_INIT","RELAYS","MEASURED_OWNED_INGESTION",
                "PRIVATE_TLS","WAIT_SUBMISSION","TEMPORAL_READBACK","VERIFY","RECONCILE"}
        allowed_types={"ValueError","RuntimeError","AssertionError","TimeoutError","PermissionError",
                       "FileNotFoundError","OSError","ModuleNotFoundError","ImportError","KeyError",
                       "TypeError","OperationalError","IdentityUnavailable","IdentityRejected",
                       "HTTPError","URLError","ConnectionError","SSLError","ApplicationError"}
        diagnostic={"classification":"E17_INSTALLED_FAILURE_DIAGNOSTIC","production_authorized":False,
                    "owner_state":"UNAVAILABLE","exit_code":None,"events":[]}
        try:
            row=check_identity("e17-target")
            diagnostic["owner_state"]=row["State"]["Status"]
            diagnostic["exit_code"]=row["State"]["ExitCode"]
            raw=run("logs","--no-color","--tail","100","e17-target",timeout=10)
            for line in raw.decode("utf-8",errors="replace").splitlines():
                try:
                    record=json.loads(line.split("|",1)[-1].strip())
                except ValueError:
                    continue
                if type(record) is not dict or record.get("phase") not in phases:
                    continue
                kind=record.get("classification")
                if kind not in ("E17_OWNER_PHASE","E17_OWNER_FAILURE"):
                    continue
                event={"classification":kind,"phase":record["phase"]}
                if kind=="E17_OWNER_FAILURE":
                    event["error_type"]=record.get("error_type") if record.get("error_type") in allowed_types else "OTHER"
                    event["frames"]=[{"file":f["file"],"line":f["line"]}
                        for f in record.get("frames",[]) if type(f) is dict
                        and isinstance(f.get("file"),str) and re.fullmatch(r"[A-Za-z0-9_-]+[.]py",f["file"])
                        and type(f.get("line")) is int and 1<=f["line"]<=20000][:8]
                diagnostic["events"].append(event)
        except Exception:
            pass
        emit("named-failure-diagnostic.json",diagnostic)
        print(json.dumps(diagnostic,sort_keys=True),flush=True)
        raise
    finally:
        try:
            observers.close()
        finally:
            try:
                docker("rm","-f","e17-idp-installed-ci")
            except RuntimeError:
                pass
            run("down","--volumes","--remove-orphans",timeout=180)


if __name__=="__main__":
    main()
