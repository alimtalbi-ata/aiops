"""Read-only validator for model/network inspection snapshots from the E17 LAB.

No Docker, network, inference, or mutation. A snapshot check is not a trusted
live attestation; the receiver must collect fresh local observations itself.
"""
import json
from pathlib import Path
import re
import sys

IMAGE = "ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99"
ROLES = {
    "analyst": ("v3-e28-a", "qwen2.5:0.5b-instruct",
                "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"),
    "critic": ("v3-e28-c", "qwen2.5:7b-instruct",
               "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e"),
}
DIGEST = re.compile(r"[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def one(value):
    require(type(value) is list and len(value) == 1, "expected one inspect object")
    return value[0]


def check(data):
    net = one(data["network_inspect"])
    name, nid = net["Name"], net["Id"]
    require(net["Internal"] is True and net["Driver"] == "bridge"
            and net["Scope"] == "local" and name.endswith("_backend")
            and DIGEST.fullmatch(nid), "model backend is not the local internal network")
    image = one(data["image_inspect"])
    require((image["Os"], image["Architecture"]) == ("linux", "amd64")
            and IMAGE in image["RepoDigests"] and image["Id"].startswith("sha256:")
            and DIGEST.fullmatch(image["Id"][7:]), "wrong pinned Ollama engine")
    require(set(data["models"]) == set(ROLES), "both distinct model roles are required")
    ids, outputs = set(), {}
    for role, (alias, model, fingerprint) in ROLES.items():
        record = data["models"][role]
        container = one(record["container_inspect"])
        cid = container["Id"]
        require(DIGEST.fullmatch(cid) and cid not in ids, "model container roles are not distinct")
        ids.add(cid)
        host = container["HostConfig"]
        networks = container["NetworkSettings"]["Networks"]
        require(container["State"]["Running"] is True and container["Image"] == image["Id"]
                and host["Privileged"] is False and not host["PortBindings"]
                and not host.get("PublishAllPorts", False)
                and "ALL" in (host["CapDrop"] or [])
                and not host.get("CapAdd")
                and any(flag in ("no-new-privileges", "no-new-privileges:true") for flag in (host["SecurityOpt"] or []))
                and not any(m["Type"] == "bind" for m in container["Mounts"]),
                "model container confinement or image mismatch")
        require(set(networks) == {name} and networks[name]["NetworkID"] == nid
                and alias in (networks[name].get("Aliases") or []), "wrong model network or alias")
        listed = record["tags"]["models"]
        require(type(listed) is list and len(listed) == 1 and listed[0]["name"] == model
                and listed[0]["digest"].removeprefix("sha256:") == fingerprint
                and record["version"]["version"] == "0.11.4",
                "wrong model fingerprint, model role, or engine version")
        outputs[role] = {"alias": alias, "model": model, "manifest_sha256": fingerprint}
    return {"classification": "E17_MODEL_FENCE_SNAPSHOT_ONLY", "result": "PASS",
            "model_roles": outputs, "engine": IMAGE, "runtime_attested": False,
            "execution_authorized": False, "production_authorized": False}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: check_e17_model_fence.py SNAPSHOT.json")
    with Path(sys.argv[1]).open("rb") as source:
        raw = source.read(1048577)
    require(0 < len(raw) <= 1048576, "oversized inspect snapshot")
    print(json.dumps(check(json.loads(raw)), sort_keys=True))
