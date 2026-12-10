"""CI-only join of the existing native n8n and GLPI adapters on signed LAB."""
from importlib import import_module
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from full_enterprise_producer_pins import NAMED_SOURCE, RETAINED_NAMED_PINS_SHA256, read_json, require

HERE = Path(__file__).resolve().parent
PROJECT = "v3-lab-glpi-ticket"
GLPI = PROJECT + "-glpi"
BRANCH = "archive/v3-glpi-retained-projection-20261210"


def secure(path, uid, mode):
    info = path.lstat()
    kind = stat.S_ISDIR if mode == 0o700 else stat.S_ISREG
    require(path.resolve() == path and kind(info.st_mode) and info.st_uid == uid
            and stat.S_IMODE(info.st_mode) == mode, "private LAB state required")


def main():
    uid = os.getuid()
    socket = Path(f"/run/user/{uid}/docker.sock")
    require(os.getenv("GITHUB_ACTIONS") == "true"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_REF_NAME") == BRANCH and os.getenv("GITHUB_RUN_ATTEMPT") == "1"
            and uid != 0 and os.getenv("DOCKER_HOST") == "unix://" + str(socket)
            and stat.S_ISSOCK(socket.lstat().st_mode) and socket.stat().st_uid == uid,
            "fresh isolated CI only")
    tmp = Path(os.environ["RUNNER_TEMP"]).resolve()
    root = tmp / "receiver"
    secure(root, uid, 0o700)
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
    pins = read_json(HERE.parents[2] / ".github/lab-pins/e17-named-ab91c2c9.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256
            and daemon != pins["producer_daemon_id"], "foreign pins or producer daemon")
    bom, archive = pins["bom_sha256"], pins["content_tar_sha256"]
    base = root / ("base-" + PROJECT)
    business = root / ("business-" + GLPI)
    for state, project in ((base, PROJECT), (business, GLPI)):
        secure(state, uid, 0o700)
        binding = state / "binding.json"
        secure(binding, uid, 0o600)
        expected = {"project": project, "daemon": daemon, "source_sha": NAMED_SOURCE, "bom_sha256": bom}
        if project == GLPI:
            expected.update(base_project=PROJECT, port=18081)
        require(read_json(binding) == expected, "foreign project binding")
    cli = ["bash", str(HERE / "aiops")]
    base_status = json.loads(invoke([*cli, "status", str(root), PROJECT]))
    glpi_status = json.loads(invoke([*cli, "glpi", "status", str(root), PROJECT, "--authorized-lab"]))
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
    print("SYNTHETIC_N8N_INTAKE", flush=True)
    n = import_module("full-enterprise-n8n-intake")
    g = import_module("full-enterprise-glpi-intake")
    intake = n.run_once(n8n, {**env, "V3_N8N_INTAKE_TOKEN": tokens[0]},
                        root / "receiver-inbox" / "bundle", gateway, NAMED_SOURCE,
                        daemon, bom, archive, out / "n8n-failure.json")
    receipt = out / "n8n-installed-intake.json"
    with receipt.open("x") as f:
        json.dump(intake, f, sort_keys=True)
    rid = intake["canonical"]["run_id"]
    print("NATIVE_GLPI_TICKET_AND_READBACK", flush=True)
    ticket = g.run_retained_once(glpi, {**env, "GLPI_LAB_PORT": "18081"}, receipt,
                                 {"container_id": glpi_id, "image_id": row["Image"]},
                                 daemon, bom, archive, rid)
    require(ticket["run_id"] == rid and ticket["action_authorized"] is False
            and docker("info", "--format", "{{.ID}}").decode().strip() == daemon,
            "ticket or receiver changed")
    with (out / "glpi-installed-ticket.json").open("x") as f:
        json.dump(ticket, f, sort_keys=True)
    print(json.dumps({"result": "PASS", "run_id": rid, "ticket_id": ticket["ticket_id"],
                      "native_rest_readback": True, "production_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except Exception as error:
        raise SystemExit("V3_SIGNED_GLPI_TICKET_REJECTED: " + type(error).__name__) from None
