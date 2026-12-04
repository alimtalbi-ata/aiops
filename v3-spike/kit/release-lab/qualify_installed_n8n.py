"""Native n8n admission of the installed receiver's fixed synthetic fixture."""
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
import socket

from installed_n8n_socket import installed_handoff
from verify_installed_n8n_binding import verify_binding

HANDOFF = Path(__file__).resolve().parents[1] / "multiconsole/n8n-bound-handoff.py"
HANDOFF_SHA256 = "db30f5e0ca2a985baec471746dc84ee98791f6252f6acc8fac710dd7397ea180"
WORKFLOW_ID = "V3N8NINSTW000001"
CREDENTIAL_ID = "V3N8NINSTC000001"
CREDENTIAL_NAME = "V3 disposable installed intake"


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def stage_overlay(technical, private, image):
    raw = HANDOFF.read_bytes()
    require(sha256(raw).hexdigest() == HANDOFF_SHA256, "n8n callback source identity")
    asset = technical / "n8n-companion/installed-callback.py"
    with asset.open("xb") as file:
        file.write(raw)
    asset.chmod(0o644)
    original = (technical / "compose.n8n.yml").read_text()
    head, sep, remainder = original.partition("  n8n-intake:\n")
    _, tail_sep, tail = remainder.partition("  n8n:\n")
    require(sep and tail_sep and str(private) == "/tmp/aiops-v3-rootless-ci/installed-n8n-private",
            "installed callback topology")
    overlay = technical / "compose.n8n-installed.yml"
    with overlay.open("x") as f:
        f.write(head + sep + f'''    profiles: [n8n-lab]
    image: {image}
    platform: linux/amd64
    pull_policy: never
    user: "0:0"
    read_only: true
    command: ["python", "-B", "/lab/handoff.py", "callback"]
    environment:
      AIOPS_V3_BOUND_N8N_LAB: "1"
      V3_N8N_INTAKE_TOKEN: ${{V3_N8N_INTAKE_TOKEN:?required}}
    volumes:
      - ./n8n-companion/installed-callback.py:/lab/handoff.py:ro
      - {private}:/binding:ro
    networks: [n8n_integration]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
''' + tail_sep + tail)
    return overlay


def workflow_payload(technical, route, event, token):
    workflow = json.loads((technical / "n8n-companion/incident-to-run.json").read_bytes())
    require(workflow["active"] is False
            and [n["type"] for n in workflow["nodes"]] ==
                ["n8n-nodes-base.manualTrigger", "n8n-nodes-base.httpRequest"], "manual n8n workflow required")
    workflow.update(id=WORKFLOW_ID, name="AIOPS V3 LAB / Installed canonical admission")
    node = workflow["nodes"][1]
    node["credentials"] = {"httpHeaderAuth":{"id":CREDENTIAL_ID,"name":CREDENTIAL_NAME}}
    node["parameters"].update(url="http://n8n-intake:8188"+route, jsonBody="={{ "+json.dumps(event)+" }}",
                              options={"timeout":90000})
    credential = {"id":CREDENTIAL_ID,"name":CREDENTIAL_NAME,"type":"httpHeaderAuth",
                  "data":{"name":"Authorization","value":"Bearer "+token}}
    return workflow, credential


class LocalConnection(HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


def denied_replay(path, route, event, token):
    connection = LocalConnection(path)
    try:
        connection.request("POST",route,json.dumps(event),
                           {"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        response = connection.getresponse()
        return response.status == 409 and json.loads(response.read(4096)) == {
            "state":"ALREADY_ATTEMPTED","production_authorized":False}
    finally:
        connection.close()


def qualify(technical, private, env, cmd, run, docker, admit, callback_id, receiver_sha, daemon):
    token = env["V3_N8N_INTAKE_TOKEN"]
    require(token != env["V3_LAB_TOKEN"], "n8n credential separation")
    api = runpy.run_path(str(technical / "n8n-companion/installed-callback.py"))
    route, event = api["ROUTE"], api["EVENT"]
    workflow, credential = workflow_payload(technical,route,event,token)
    gamma_receipt = None

    def publish():
        nonlocal gamma_receipt
        gamma_receipt = admit()
        return {"classification":"V3_INSTALLED_N8N_CANONICAL_ADMISSION","result":"PASS",
                "receiver_sha":receiver_sha,"receiver_daemon":daemon,
                "run_id":gamma_receipt["run_id"],"incident_id":gamma_receipt["incident_id"],
                "evidence":[{"evidence_id":eid,"payload_hash":digest} for eid,digest in gamma_receipt["evidence"].items()],
                "execution_submitted":False,"production_authorized":False}

    with installed_handoff(private,token,api["handler"],publish) as sock:
        for key, obj in (("credentials",credential),("workflow",workflow)):
            run(cmd,env,"run","--rm","--no-deps","-T","--entrypoint","sh","n8n","-c",
                'umask 077; f=$(mktemp); trap \'rm -f "$f"\' EXIT; cat > "$f"; n8n "import:$1" --input="$f"',
                "sh",key,stdin=json.dumps([obj]).encode(),timeout=120)
        run(cmd,env,"run","--rm","--no-deps","-T","n8n","execute",
            "--id="+WORKFLOW_ID,"--rawOutput",timeout=120)
        prefix = "V3_BOUND_N8N_RECEIPT "
        lines = [line for line in docker("logs",callback_id).splitlines() if line.startswith(prefix)]
        require(len(lines)==1 and gamma_receipt is not None, "native n8n callback receipt missing")
        receipt = json.loads(lines[0][len(prefix):])
        require(denied_replay(sock,route,event,token), "n8n replay was not refused")
        receipt.update(native_cli_exit_success=True,replay_denied=True)
    evidence = verify_binding(gamma_receipt,receipt,receiver_sha=receiver_sha,receiver_daemon=daemon)
    return receipt,evidence
