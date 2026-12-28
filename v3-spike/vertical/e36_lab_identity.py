"""Provision the disposable GAMMA candidate from the existing local LAB configuration."""
import hmac
import json
import re
import secrets

from e36_backend import BACKEND, REFERENCE, TARGET, docker, healthy, networks, probe
from e36_config_check import COMPARE

CORE = "v3-lab-enterprise-core-1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def running_id(name):
    cid = docker("inspect", "--format", "{{.Id}}", name)
    require(re.fullmatch(r"[a-f0-9]{64}", cid), "Invalid container identity")
    require(docker("inspect", "--format", "{{.Name}}", cid) == "/" + name,
            "Unexpected container name")
    require(docker("inspect", "--format", "{{.State.Running}}", cid) == "true",
            "LAB container is not running")
    return cid


def provision():
    reference, core, target = map(running_id, (REFERENCE, CORE, TARGET))
    require(len({reference, core, target}) == 3, "Overlapping LAB identities")
    ref_net = networks(reference)
    core_net = networks(core)
    candidate_net = networks(target)
    backend = ref_net.get(BACKEND, {}).get("NetworkID")
    require(backend and core_net.get(BACKEND, {}).get("NetworkID") == backend,
            "Core and GAMMA backend mismatch")
    require("aiops-e36-llm" in candidate_net and "v3-lab-enterprise_edge" in candidate_net,
            "Unexpected E36 network")
    members = json.loads(docker("network", "inspect", "--format", "{{json .Containers}}", backend))
    owners = [cid for cid, member in members.items()
              if member.get("Name") == "core" or
              "core" in (networks(cid).get(BACKEND, {}).get("Aliases") or [])]
    require(owners == [core], "Ambiguous Core network identity")
    require(healthy(probe(reference)), "Reference LAB catalog unavailable")

    # Same local Docker configuration source as gamma_dgx_install.py. Only the
    # internal credential is passed to the sandbox; never copy unrelated env.
    raw = json.loads(docker("inspect", "--format", "{{json .Config.Env}}", reference))
    env = dict(item.split("=", 1) for item in raw)
    require(env.get("AIOPS_V3_GAMMA_CONTAINER_LAB") == "1" and
            env.get("AIOPS_V3_GAMMA_HISTORY_LAB", "0") == "0",
            "Reference is not the expected synthetic LAB profile")
    key = env.get("AIOPS_INTERNAL_TOKEN", "")
    require(re.fullmatch(r"[a-f0-9]{64}", key), "Missing or invalid LAB identity")
    challenge = secrets.token_hex(32)
    expected = hmac.digest(key.encode(), challenge.encode(), "sha256").hex()
    for cid in (reference, core):
        proof = docker("exec", "-i", cid, "python", "-I", "-B", "-c", COMPARE, source=challenge)
        require(hmac.compare_digest(expected, proof), "LAB identity compatibility failed")
    print("E36_LAB_IDENTITY_PROVISIONED", flush=True)
    return key
