"""CI-only join of the existing native n8n and GLPI adapters on signed LAB."""
from importlib import import_module
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import argparse

from full_enterprise_producer_pins import read_json, require
from gamma_v2_glpi_readiness_ci import run as run_glpi
from gamma_v2_observability_ci import PROJECT
from cold_gamma_v2_receiver import COLD, RECEIVER_BRANCH
from e17_lab_status import status
from glpi_lab_lifecycle import operate
from types import SimpleNamespace
from gamma_v2_base_identity import base_identity
from verify_gamma_status_v2_transport import IDENTITY

HERE = Path(__file__).resolve().parent
GLPI = PROJECT + "-glpi"
BRANCH = RECEIVER_BRANCH


def secure(path, uid, mode):
    info = path.lstat()
    kind = stat.S_ISDIR if mode == 0o700 else stat.S_ISREG
    require(path.resolve() == path and kind(info.st_mode) and info.st_uid == uid
            and stat.S_IMODE(info.st_mode) == mode, "private LAB state required")


def qualify_candidate(root,out,pin_path,daemon,bom,archive,rid,*,identity=IDENTITY):
    cold=root/"full-receiver-proof"/"receipt.json"
    documents=(cold, root/"gamma-v2-observability-receipt.json",
               root/"gamma-v2-n8n-readiness-receipt.json",root/"gamma-v2-glpi-readiness-receipt.json",
               out/"n8n-installed-intake.json",out/"glpi-installed-ticket.json")
    rows=[read_json(x) for x in documents]
    require(all(v["receiver_daemon"]==daemon and v["source_sha"]==identity[0]
                and v["production_authorized"] is False for v in rows),"cross-installation proof refused")
    c,o,n,g,i,t=rows
    require(c["archive_sha256"]==i["archive_sha256"]==t["archive_sha256"]==archive
            and c["bom_sha256"]==i["bom_sha256"]==t["bom_sha256"]==bom
            and c["images"]==c["restored_manifests"]==24 and c["signature_verified"] and c["sbom_verified"]
            and o["base_containers_preserved"]==9 and n["previous_containers_preserved"]==13
            and g["previous_containers_preserved"]==15 and g["glpi_containers_preserved"]==2
            and i["canonical"]["run_id"]==t["run_id"]==rid
            and i["canonical"]["incident_id"]==t["incident_id"]
            and t["intake_receipt_sha256"]=="sha256:"+hashlib.sha256(documents[-2].read_bytes()).hexdigest()
            and i["executions"]==1 and i["execution_receipts"]==0 and t["native_rest_readback"] is True,
            "incoherent V2 candidate receipts")
    from gamma_v2_observability_ci import snapshot, PORTS
    from gamma_v2_n8n_readiness_ci import ROLES as N8N
    from assemble import SERVICES
    files=read_json(root/"full-receiver-proof"/"cold-images.json")
    active=snapshot(files,set(SERVICES)|set(PORTS)|N8N,daemon)
    require(len(active)==15,"incomplete common runtime")
    require(pin_path.is_file(),"missing reviewed pin")
    report={"classification":"V3_COMMON_SIGNED_CANDIDATE_INTAKE_ONLY","source_sha":identity[0],
            "receiver_sha":os.getenv("GITHUB_SHA"),"receiver_daemon":daemon,
            "producer_run":identity[1],"archive_sha256":archive,"bom_sha256":bom,
            "reviewed_pins_sha256":hashlib.sha256(pin_path.read_bytes()).hexdigest(),
            "run_id":rid,"incident_id":t["incident_id"],"ticket_id":t["ticket_id"],
            "restored_images":24,"readiness_services":17,"n8n_workflow_executions":1,
            "worker_execution_receipts":0,"ticket_count_verified":1,
            "receipts":{x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in documents},
            "root_cause":"UNKNOWN","action_authorized":False,"production_authorized":False,
            "functional_scope":"ONE_SYNTHETIC_INTAKE_AND_NATIVE_TICKET_ONLY",
            "operator_approval_qualified":False,"remediation_qualified":False,"l4_qualified":False}
    with (out/"common-candidate-receipt.json").open("x") as f:
        json.dump(report,f,sort_keys=True,indent=2)
    print(json.dumps(report,sort_keys=True))


def main(pins_path,digest=None):
    from common_oci_cold_receiver import BUSINESS_BRANCH, IDENTITY as COMMON
    from common_oci_business_scope import common_profile
    common_pins=(pins_path,digest) if digest is not None else None
    historical=None if common_pins else pins_path
    branch,identity=(BUSINESS_BRANCH,COMMON) if common_pins else (BRANCH,IDENTITY)
    uid = os.getuid()
    socket = Path(f"/run/user/{uid}/docker.sock")
    require(os.getenv("GITHUB_ACTIONS") == "true"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_REF_NAME") == branch and os.getenv("GITHUB_RUN_ATTEMPT") == "1"
            and uid != 0 and os.getenv("DOCKER_HOST") == "unix://" + str(socket)
            and stat.S_ISSOCK(socket.lstat().st_mode) and socket.stat().st_uid == uid,
            "fresh isolated CI only")
    tmp = Path(os.environ["RUNNER_TEMP"]).resolve()
    root = COLD.ROOT
    secure(root, uid, 0o700)
    run_glpi(historical,common_pins=common_pins)
    env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"],
           "DOCKER_HOST": "unix://" + str(socket), "XDG_RUNTIME_DIR": str(socket.parent)}
    def invoke(args, timeout=300):
        return subprocess.check_output(args, env=env, stderr=subprocess.PIPE, timeout=timeout)
    def docker(*args):
        return invoke(["docker", *args])
    require(b"name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}")
            and docker("info", "--format", "{{.DockerRootDir}}").decode().strip()
            == "/tmp/aiops-v3-rootless-ci/docker-data", "foreign daemon root")
    daemon = docker("info", "--format", "{{.ID}}").decode().strip()
    source, expected_pins=common_profile(common_pins) if common_pins else base_identity(HERE.parents[2]/".github/lab-pins/e17-named-ab91c2c9.json",v2_pins=pins_path)
    require(source==identity[0] and daemon!=expected_pins.producer_daemon,"foreign V2 daemon or pins")
    bom,archive=expected_pins.bom_sha,expected_pins.archive_sha
    base = root / ("base-" + PROJECT)
    business = root / ("business-" + GLPI)
    for state, project in ((base, PROJECT), (business, GLPI)):
        secure(state, uid, 0o700)
        binding = state / "binding.json"
        secure(binding, uid, 0o600)
        expected = {"project": project, "daemon": daemon, "source_sha": source, "bom_sha256": bom}
        if project == GLPI:
            expected.update(base_project=PROJECT, port=18081)
        require(read_json(binding) == expected, "foreign project binding")
    base_status=status(root,PROJECT,v2_pins=historical,v2_modules=True,common_pins=common_pins,
                       common_business=common_pins is not None)
    glpi_status=operate(SimpleNamespace(receiver=root,project=PROJECT,module="glpi",binding_dir=None,
                                     port=None,operation="status"),v2_pins=historical,common_pins=common_pins)
    require(base_status["base_ready"] is True and base_status["n8n_processes_running"] is True
            and glpi_status["project"] == GLPI and glpi_status["services"]["glpi"]["state"] == "running",
            "installed services not ready")
    bundle = base / "bundle"
    n8n = ["compose", "--project-name", PROJECT, "--project-directory", str(bundle)]
    for name in ("lab.env", "observability.env", "n8n.env"):
        secret = base / name
        secure(secret, uid, 0o600)
        n8n.extend(["--env-file", str(secret)])
    for name in ("compose.yml", "compose.consoles.yml", "compose.n8n.yml"):
        n8n.extend(["-f", str(bundle / name)])
    n8n.extend(["--profile", "n8n-lab"])
    raw = (base / "n8n.env").read_text()
    tokens = re.findall(r"^V3_N8N_INTAKE_TOKEN=([a-f0-9]{64})$", raw, re.MULTILINE)
    require(len(tokens) == 1, "unique private intake credential required")
    gateway = docker(*n8n, "ps", "-q", "n8n-intake").decode().strip()
    require(re.fullmatch(r"[a-f0-9]{12,64}", gateway), "gateway identity unavailable")
    glpi_env = business / "glpi.env"
    secure(glpi_env, uid, 0o600)
    glpi = ["compose", "--project-name", GLPI, "--project-directory", str(business),
            "--env-file", str(glpi_env), "-f", str(business / "compose.glpi.yml")]
    glpi_id = glpi_status["services"]["glpi"]["id"]
    row, = json.loads(docker("inspect", "--type", "container", glpi_id))
    require(row["Id"] == glpi_id and row["Config"]["Labels"]["com.docker.compose.project"] == GLPI,
            "foreign GLPI identity")

    out = tmp / "glpi-ticket-proof"
    out.mkdir(mode=0o700)
    with (out/"n8n-workflow-attempt.json").open("x") as f:
        json.dump({"state":"RESERVED","event_id":"COMOCI1" if common_pins else "V2FIRST1"},f,sort_keys=True)
    print("SYNTHETIC_N8N_INTAKE", flush=True)
    n = import_module("full-enterprise-n8n-intake")
    g = import_module("full-enterprise-glpi-intake")
    intake = n.run_once(n8n, {**env, "V3_N8N_INTAKE_TOKEN": tokens[0]},
                        root / "receiver-inbox" / "bundle", gateway, source,
                        daemon, bom, archive, out / "n8n-failure.json",event=n.COMMON_EVENT if common_pins else n.V2_EVENT)
    receipt = out / "n8n-installed-intake.json"
    with receipt.open("x") as f:
        json.dump(intake, f, sort_keys=True)
    rid = intake["canonical"]["run_id"]
    if common_pins:
        require(rid not in {"RUN-5D91B0FDCD141111", "RUN-DC377086BCF5D013"},
                "not a fresh candidate intake")
    print("NATIVE_GLPI_TICKET_AND_READBACK", flush=True)
    create=g.run_common_once if common_pins else g.run_v2_once
    ticket = create(glpi, {**env, "GLPI_LAB_PORT": "18081"}, receipt,
                                 {"container_id": glpi_id, "image_id": row["Image"]},
                                 daemon, bom, archive, rid,common_pins if common_pins else pins_path)
    require(ticket["run_id"] == rid and ticket["action_authorized"] is False
            and docker("info", "--format", "{{.ID}}").decode().strip() == daemon,
            "ticket or receiver changed")
    with (out / "glpi-installed-ticket.json").open("x") as f:
        json.dump(ticket, f, sort_keys=True)
    qualify_candidate(root,out,pins_path,daemon,bom,archive,rid,identity=identity)
    print(json.dumps({"result": "PASS", "run_id": rid, "ticket_id": ticket["ticket_id"],
                      "native_rest_readback": True, "production_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pins",type=Path)
    parser.add_argument("--common-pins-sha")
    parser.add_argument("--authorized-lab",action="store_true",required=True)
    args=parser.parse_args()
    os.umask(0o077)
    try:
        main(args.pins,args.common_pins_sha)
    except Exception as error:
        raise SystemExit("V3_SIGNED_GLPI_TICKET_REJECTED: " + type(error).__name__) from None
