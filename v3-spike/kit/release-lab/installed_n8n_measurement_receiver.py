"""Launch the verified measurement client in the current signed-kit receiver."""
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile

from installed_n8n_evidence_admission import require
from n8n_measurement_import_preflight import LOCK_SHA256, verify_sources
from hashlib import sha256

HERE = Path(__file__).resolve().parent
LOCK = "n8n-measurement-source-lock.json"
CLIENT = "n8n_measurement_import_preflight.py"


def measure_on_receiver(run, project, core, root, execute, env):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", run) is not None, "invalid LAB Run")
    require(project == "v3-full-technical-ci", "private project required")
    cid, iid = core["container_id"], core["image_id"]
    require(re.fullmatch(r"[a-f0-9]{64}", cid) and re.fullmatch(r"sha256:[a-f0-9]{64}", iid),
            "invalid Core container or image")
    network = project + "_backend"
    row, = json.loads(execute("inspect", cid, env=env, timeout=15))
    backend = row["NetworkSettings"]["Networks"].get(network, {})
    require(row["Id"] == cid and row["Image"] == iid and row["State"]["Running"] is True
            and "core" in (backend.get("Aliases") or []), "wrong live Core")
    net, = json.loads(execute("network", "inspect", network, env=env, timeout=15))
    network_id = net["Id"]
    require(re.fullmatch(r"[a-f0-9]{64}", network_id) and network_id == backend.get("NetworkID")
            and net["Name"] == network and net["Internal"] is True and net["Driver"] == "bridge"
            and cid in net["Containers"] and net["Labels"].get("com.docker.compose.project") == project,
            "wrong private backend")
    require(re.fullmatch(r"[a-f0-9]{64}", env.get("V3_LAB_TOKEN", "")), "missing LAB credential")
    raw_lock = (HERE / LOCK).read_bytes()
    require(sha256(raw_lock).hexdigest() == LOCK_SHA256, "changed measurement lock")
    repo = HERE.parents[2]
    with tempfile.TemporaryDirectory(prefix="measurement-client-", dir=root) as work:
        mount = Path(work) / "inputs"
        modules = mount / "modules"
        modules.mkdir(parents=True, mode=0o755)
        mount.chmod(0o755)
        modules.chmod(0o755)
        (mount / LOCK).write_bytes(raw_lock)
        shutil.copyfile(HERE / CLIENT, mount / CLIENT)
        for row in json.loads(raw_lock)["modules"]:
            path = PurePosixPath(row["path"])
            require(path.parts[:-1] == ("v3-spike", "vertical") and path.suffix == ".py",
                    "unexpected locked path")
            shutil.copyfile(repo / path, modules / path.name)
        verify_sources(mount / LOCK, modules)
        for f in (mount / LOCK, mount / CLIENT, *modules.iterdir()):
            f.chmod(0o444)
        require("," not in str(mount), "invalid private mount")
        # No digest resolution, secret argv, network publication, or Docker socket.
        raw = execute("run", "--rm", "--pull", "never", "--network", network_id,
                      "--user", "1000:1000", "--cap-drop", "ALL",
                      "--security-opt", "no-new-privileges", "--read-only",
                      "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
                      "--mount", f"type=bind,src={mount},dst=/receiver,readonly",
                      "-e", "GITHUB_ACTIONS", "-e", "RUNNER_ENVIRONMENT",
                      "-e", "V3_N8N_MEASUREMENT_LAB=1", "-e", "V3_LAB_TOKEN",
                      "--entrypoint", "python", iid, "-I", "-B", "-O",
                      "/receiver/" + CLIENT, "--lock", "/receiver/" + LOCK,
                      "--modules", "/receiver/modules", "--run", run, env=env, timeout=45)
    require(type(raw) is bytes and 1 <= len(raw) <= 65536, "invalid measurement body")
    return json.loads(raw)
