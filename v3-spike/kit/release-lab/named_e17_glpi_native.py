"""Fresh private GLPI companion for the live, reconciled named E17 episode.

Reuse the native GLPI 12 bootstrap, legacy REST client and ticket POST from
the existing enterprise receiver. No archive input, deployment API, retry
of ticket creation, customer GLPI, or claim of entity ACL qualification.
"""
import importlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
import yaml

from named_e17_glpi_projection import project, digest, require

HERE=Path(__file__).resolve().parent
KIT=HERE.parent
ROOT=Path("/tmp/aiops-v3-rootless-ci")
PROJECT="v3-full-glpi-ci"
BRANCH="archive/v3-e17-glpi-native-live-20261209"
GLPI="glpi/glpi@sha256:6bebc8758e2b8dbc1d9d197378ac8b89c2f312ca064f3b28df9d2b3842865900"


def write_once(path,value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:
        json.dump(value,f,sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def submit_verified(draft, source_sha, journal, result_path, client, create_ticket,
                    check_live, check_identity, images):
    """Single native POST; an immutable UNKNOWN fence prevents automatic replay."""
    require(draft["classification"]=="V3_E17_GLPI_DRAFT_ONLY"
            and draft["source_sha"]==source_sha
            and draft["draft_sha256"]==digest(draft["draft"])
            and draft["ticket_id"] is None and draft["native_rest_created"] is False
            and draft["action_authorized"] is False and draft["production_authorized"] is False,
            "foreign draft")
    require(not journal.exists() and not result_path.exists(),"prior attempt; no replay")
    check_live()
    check_identity()
    fields={**draft["draft"],"entities_id":0,"status":1}
    write_once(journal,{"classification":"V3_E17_GLPI_NATIVE_ATTEMPT","source_sha":source_sha,
        "run_id":draft["run_id"],"draft_sha256":draft["draft_sha256"],"state":"UNKNOWN",
        "automatic_retry":False,"production_authorized":False})
    tid=create_ticket(client,fields)
    require(type(tid) is int and tid>0,"invalid ticket identity")
    ticket,followups=client.read_ticket(tid)
    require(ticket["id"]==tid and ticket["name"]==fields["name"]
            and int(ticket["status"])==1 and int(ticket["entities_id"])==0
            and followups==[] and all(line in ticket["content"] for line in fields["content"].splitlines()),
            "native GLPI readback differs")
    check_live()
    check_identity()
    receipt={"classification":"V3_E17_GLPI_NATIVE_TICKET_READBACK","result":"PASS",
        "source_sha":source_sha,"run_id":draft["run_id"],"incident_id":draft["incident_id"],
        "draft_sha256":draft["draft_sha256"],"core_readback_sha256":draft["core_readback_sha256"],
        "ticket_id":tid,"ticket_status":1,"entity_id":0,"native_ticket_sha256":digest([ticket,followups]),
        "verified_fields_sha256":digest(fields),"followup_count":0,
        "glpi_image":images["glpi"]["reference"],"glpi_db_image":images["glpi-db"]["reference"],
        "native_rest_created":True,"native_rest_readback":True,"automatic_retry":False,
        "entity_mapping_qualified":False,"action_authorized":False,"production_authorized":False}
    write_once(result_path,receipt)
    return receipt


def run_once(core,report,source_sha,live_sql,*,signed_images=None,support_sha=None):
    from named_e17_signed_companion import source_allowed,admit_images,signed_asset
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and source_allowed(source_sha,signed_images is not None)
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock"
            and ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid()
            and ROOT.stat().st_mode&0o777==0o700,"isolated CI only")
    sys.path.insert(0,str(KIT.parent/"vertical"))
    intake=importlib.import_module("full-enterprise-glpi-intake")
    business=importlib.import_module("full-enterprise-business-startup")
    execute=business.execute
    require(b"name=rootless" in execute("info","--format","{{json .SecurityOptions}}")
            and execute("info","--format","{{.DockerRootDir}}").decode().strip()==str(ROOT/"docker-data"),
            "wrong Docker daemon")
    draft=project(core,report,source_sha)
    rid=draft["run_id"]
    # Re-read the canonical live database, not a caller-supplied archived
    # verdict. The caller is the private installed runtime harness.
    def check_live():
        query=f"""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_object('run',(SELECT json_build_array(status,version) FROM aiops.runs WHERE run_id='{rid}'),
 'events',(SELECT json_agg(payload) FROM aiops.run_events WHERE run_id='{rid}' AND event_type='E17_OUTCOME_RECONCILED'));
COMMIT;"""
        require(json.loads(live_sql(query))=={"run":["RESOLVED",4],"events":core["native"]["events"]},
                "live Core changed")
    check_live()
    journal=ROOT/"named-glpi-native-attempt.json"
    result_path=ROOT/"named-glpi-native-ticket.json"
    require(not journal.exists() and not result_path.exists(),"prior attempt; no replay")
    # Use the established disposable GLPI project name required by bootstrap.
    for kind in ("container","network","volume"):
        require(not execute(kind,"ls","-aq" if kind=="container" else "-q",
                    "--filter","label=com.docker.compose.project="+PROJECT).strip(),"existing GLPI project")
    require(not execute("ps","-aq","--filter","name=^/"+PROJECT+"-glpi-1$").strip(),"existing GLPI")
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","GLPI_","AIOPS_GLPI_","V3_"))}
    for key in ("GLPI_LAB_DB_PASSWORD","GLPI_LAB_ROOT_PASSWORD","AIOPS_GLPI_APP_TOKEN","AIOPS_GLPI_USER_TOKEN"):
        env[key]=secrets.token_hex(24)
        print("::add-mask::"+env[key],flush=True)
    if signed_images is None:
        env.update(GLPI_LAB_IMAGE=GLPI,GLPI_LAB_PORT=business.available_port(),AIOPS_GLPI_DISPOSABLE=PROJECT)
        execute("pull","--platform","linux/amd64",GLPI)
        execute("pull","--platform","linux/amd64","mariadb:10.11")
        def image(ref):
            row,=json.loads(execute("image","inspect",ref))
            require(row["Os"]=="linux" and row["Architecture"]=="amd64","foreign image platform")
            return row
        db=image("mariadb:10.11")
        refs=[x for x in db["RepoDigests"] if re.fullmatch(r"mariadb@sha256:[a-f0-9]{64}",x)]
        require(len(refs)==1,"unambiguous MariaDB digest required")
        images={"glpi":{"reference":GLPI,"engine_image_id":image(GLPI)["Id"]},
                "glpi-db":{"reference":refs[0],"engine_image_id":db["Id"]}}
        config=yaml.safe_load((KIT/"glpi-native.compose.yml").read_text())
        browser_pin=None
    else:
        admitted=admit_images(execute,signed_images,("glpi","glpi-db","enterprise-browser"),source_sha)
        images={k:admitted[k] for k in ("glpi","glpi-db")}
        browser_pin=admitted["enterprise-browser"]
        env.update(GLPI_LAB_IMAGE=images["glpi"]["reference"],GLPI_LAB_PORT=business.available_port(),AIOPS_GLPI_DISPOSABLE=PROJECT)
        config=yaml.safe_load(signed_asset(ROOT/"receiver-inbox/bundle",support_sha,"compose.glpi.yml",source_sha))
        require(set(config["services"])=={"db","glpi"} and all(
            config["services"][name]["image"]==images[role]["reference"]
            for name,role in (("db","glpi-db"),("glpi","glpi"))),"foreign signed GLPI compose")
    for name,role in (("db","glpi-db"),("glpi","glpi")):
        config["services"][name].update(image=images[role]["reference"],pull_policy="never",platform="linux/amd64")
    cfg=ROOT/"named-glpi-companion.json"
    write_once(cfg,config)
    command=["compose","--project-name",PROJECT,"--project-directory",str(ROOT),"-f",str(cfg)]
    def invoke(*args,timeout=300):
        return execute(*command,*args,env=env,timeout=timeout)
    resolved=json.loads(invoke("config","--format","json"))
    business.validate_config("glpi",resolved,images,ROOT,ROOT/"not-used")
    ports=resolved["services"]["glpi"].get("ports",[])
    require(set(resolved["services"]["db"]["networks"])=={"backend"}
            and set(resolved["services"]["glpi"]["networks"])=={"backend","edge"}
            and not resolved["services"]["db"].get("ports")
            and len(ports)==1 and ports[0].get("host_ip")=="127.0.0.1"
            and ports[0].get("target")==80 and str(ports[0].get("published"))==env["GLPI_LAB_PORT"]
            and ports[0].get("protocol","tcp")=="tcp","private GLPI topology")
    def identity(name,role):
        cid=invoke("ps","-q",name).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{64}",cid),"missing GLPI companion")
        row,=json.loads(execute("inspect","--type","container",cid))
        require(row["Id"]==cid and row["State"]["Running"] is True
                and row["Image"]==images[role]["engine_image_id"]
                and row["Config"]["Image"]==images[role]["reference"]
                and row["Config"]["Labels"]["com.docker.compose.project"]==PROJECT
                and not row["HostConfig"]["Privileged"]
                and not any(m["Type"]=="bind" for m in row["Mounts"])
                and set(row["NetworkSettings"]["Networks"])=={PROJECT+"_"+n for n in resolved["services"][name]["networks"]},"foreign companion")
        bindings_map=row["HostConfig"].get("PortBindings") or {}
        require(set(bindings_map)==({"80/tcp"} if name=="glpi" else set()),"unexpected port bindings")
        for bindings in bindings_map.values():
            require(name=="glpi" and all(x["HostIp"]=="127.0.0.1" and x["HostPort"]==env["GLPI_LAB_PORT"]
                                        for x in bindings),"public or foreign port")
        return cid
    try:
        invoke("up","-d","--no-build","--pull","never","--wait","--wait-timeout","300","db","glpi",timeout=420)
        cid=identity("glpi","glpi")
        dbid=identity("db","glpi-db")
        # The config file alone can appear during the initial schema install.
        # Wait for the native HTTP listener as well as both installation files.
        # This is read-only readiness; the credential bootstrap still runs once.
        import http.client
        for i in range(90):
            conn=None
            try:
                invoke("exec","-T","glpi","test","-s","/var/glpi/config/config_db.php",timeout=10)
                invoke("exec","-T","glpi","test","-s","/var/glpi/config/glpicrypt.key",timeout=10)
                conn=http.client.HTTPConnection("127.0.0.1",int(env["GLPI_LAB_PORT"]),timeout=3)
                conn.request("GET","/")
                with conn.getresponse() as response:
                    require(response.status in (200,301,302,303,307,308),"GLPI HTTP not ready")
                break
            except (RuntimeError,ValueError,OSError,http.client.HTTPException):
                if i==89: raise RuntimeError("GLPI installation readiness failed") from None
                time.sleep(2)
            finally:
                if conn is not None: conn.close()
        keys=("AIOPS_GLPI_DISPOSABLE","AIOPS_GLPI_APP_TOKEN","AIOPS_GLPI_USER_TOKEN")
        flags=[x for k in keys for x in ("-e",k)]
        # Keep the same proven bootstrap and do not expose credentials in argv.
        import subprocess
        # Never publish PHP exception text: it can include fixture credentials.
        # Export only a bounded allowlisted failure classification.
        proc=subprocess.run(["docker",*command,"exec","-T","-u","www-data",*flags,"glpi","php",
                             "-d","display_errors=stderr","-d","log_errors=0"],
                    input=(HERE/"full-enterprise-glpi-bootstrap.php").read_bytes(),
                    env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,check=False)
        if proc.returncode:
            diagnostic=proc.stderr+b"\n"+proc.stdout
            signatures=(
                (b"Disposable CI database required","CI_GUARD"),
                (b"Invalid fixture token","TOKEN_GUARD"),
                (b"Unexpected GLPI version","VERSION_GUARD"),
                (b"Default fixture user not installed","FIXTURE_USER"),
                (b"Fixture user update failed","FIXTURE_USER_UPDATE"),
                (b"Unknown column","DATABASE_SCHEMA_COLUMN"),
                (b"doesn't exist","DATABASE_SCHEMA_OBJECT"),
                (b"Access denied for user","DATABASE_ACCESS_DENIED"),
                (b"Connection refused","DATABASE_CONNECTION_REFUSED"),
                (b"Duplicate entry","DATABASE_DUPLICATE"),
                (b"cannot be null","DATABASE_NULL_CONSTRAINT"),
                (b"doesn't have a default value","DATABASE_REQUIRED_FIELD"),
                (b"mysqli_sql_exception","DATABASE_ERROR"),
                (b"Failed opening required","AUTOLOAD_ERROR"),
                (b"Class ","PHP_CLASS_ERROR"),
                (b"Permission denied","PERMISSION_ERROR"),
                (b"Parse error","PHP_PARSE_ERROR"),
            )
            reason=next((code for marker,code in signatures if marker in diagnostic),
                        "UNCLASSIFIED_BOOTSTRAP_ERROR")
            print(json.dumps({"classification":"V3_E17_GLPI_BOOTSTRAP_FAILURE",
                "source_sha":source_sha,"run_id":rid,"exit_code":proc.returncode,
                "reason":reason,"production_authorized":False}),flush=True)
            raise RuntimeError("GLPI bootstrap failed: "+reason)
        require(json.loads(proc.stdout)=={"api_ready":True,"tickets_created":0},"bootstrap receipt")
        invoke("restart","glpi",timeout=120)
        require(identity("glpi","glpi")==cid and identity("db","glpi-db")==dbid,"companion changed")
        for i in range(60):
            client=intake.LabGLPI(int(env["GLPI_LAB_PORT"]),env["AIOPS_GLPI_APP_TOKEN"],env["AIOPS_GLPI_USER_TOKEN"])
            try:
                client.__enter__()
                break
            except (OSError,ValueError,KeyError):
                if i==59: raise RuntimeError("GLPI REST readiness failed") from None
                time.sleep(2)
        try:
            def check_companion():
                require(identity("glpi","glpi")==cid and identity("db","glpi-db")==dbid,"companion changed")
            receipt=submit_verified(draft,source_sha,journal,result_path,client,intake.create_ticket,
                                    check_live,check_companion,images)
            from named_e17_glpi_capture import capture
            try:
                proof=capture(execute,ROOT,source_sha,draft,receipt,cid,images,client,check_live,check_companion,browser_pin=browser_pin)
            except Exception as exc:
                allowed={"ValueError","RuntimeError","KeyError","TypeError","OSError","TimeoutError"}
                write_once(ROOT/"named-glpi-capture.json",{"classification":"V3_E17_GLPI_NATIVE_CAPTURE",
                    "result":"FAIL","source_sha":source_sha,"run_id":rid,"incident_id":draft["incident_id"],
                    "ticket_id":receipt["ticket_id"],"error_type":type(exc).__name__ if type(exc).__name__ in allowed else "OTHER",
                    "production_authorized":False})
                raise
            write_once(ROOT/"named-glpi-capture.json",proof)
            return receipt
        finally:
            client.__exit__(None,None,None)
    finally:
        # Only the fresh CI companion, never the canonical AIOPS project.
        invoke("down","--volumes",timeout=120)
