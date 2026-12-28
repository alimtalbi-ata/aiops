"""Compare LAB configuration without exporting tokens or persisting fingerprints."""
import hmac
import json
import secrets
from e36_backend import TARGET, REFERENCE, BACKEND, docker, networks, probe

COMPARE = """
import hmac, os, sys
key = os.environ.get("AIOPS_INTERNAL_TOKEN", "")
if not key:
    raise SystemExit(2)
sys.stdout.buffer.write(hmac.digest(key.encode(), sys.stdin.buffer.read(), "sha256").hex().encode())
"""


def same_config(left, right):
    challenge = secrets.token_hex(32)
    def proof(cid):
        value = docker("exec", "-i", cid, "python", "-I", "-B", "-c", COMPARE, source=challenge)
        if len(value) != 64 or len(bytes.fromhex(value)) != 32:
            raise ValueError("configuration check unavailable")
        return value
    return hmac.compare_digest(proof(left), proof(right))


def main():
    ids = []
    for name in (REFERENCE, TARGET):
        cid = docker("inspect", "--format", "{{.Id}}", name)
        ids.append(cid)
        labels = docker("inspect", "--format",
            '{{index .Config.Labels "com.docker.compose.project"}} / {{index .Config.Labels "com.docker.compose.service"}}', cid)
        print(name, "compose", labels, "backend", BACKEND in networks(cid))
    print("GAMMA_TOKEN_CONFIG", "MATCH" if same_config(*ids) else "DIFFERENT")
    backend = networks(ids[0])[BACKEND]["NetworkID"]
    members = json.loads(docker("network", "inspect", "--format", "{{json .Containers}}", backend))
    owners = []
    for cid, member in members.items():
        link = networks(cid).get(BACKEND, {})
        if "core" in (link.get("Aliases") or []) or member["Name"] == "core":
            owners.append(member["Name"])
    print("CORE_ALIAS_OWNERS", owners)
    result = probe(ids[0])
    if result.get("relay") != 200:
        raise SystemExit("REFERENCE_RELAY_UNAVAILABLE")


if __name__ == "__main__":
    main()
