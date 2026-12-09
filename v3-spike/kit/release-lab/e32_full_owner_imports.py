"""One fixed import-only probe for the already admitted LAB Owner image."""
from oci_transport import require

MODULES = {
    "dependency_cache_receipt_join": "qa",
    "dependency_cache_owner_bootstrap": "vertical",
    "dependency_cache_native_job": "qa",
    "dependency_cache_policy_driver": "qa",
    "dependency_cache_canonical_readback": "qa",
}
PAYLOAD = r"""
import importlib, json, os, signal, sys
from pathlib import Path
signal.alarm(40)
source, modules = sys.argv[1], json.loads(sys.argv[2])
if os.getuid() != 1000 or Path('/lab/source-sha').read_text().strip() != source:
    raise SystemExit('foreign Owner source or user')
for name, group in modules.items():
    module = importlib.import_module(name)
    if Path(module.__file__).resolve() != Path('/lab') / group / (name + '.py'):
        raise SystemExit('foreign Owner module origin')
print(json.dumps(sorted(modules)))
"""


def check_owner(docker, plan, bom):
    import json
    witness = plan["cold_preflight"]
    daemon = witness["receiver_daemon"]
    info = ("info", "--format", "{{.ID}}")
    containers = ("container", "ls", "-aq")
    volumes = ("volume", "ls", "-q")
    require(docker(*info) == daemon and not docker(*containers) and not docker(*volumes),
            "Owner probe requires the same clean receiver")
    owner = bom["images"]["enterprise-owner"]["reference"]
    probe = docker("run", "--rm", "--pull", "never", "--network", "none", "--read-only",
                   "--user", "1000:1000", "--cap-drop", "ALL",
                   "--security-opt", "no-new-privileges", "--pids-limit", "64",
                   "--entrypoint", "python", owner, "-B", "-c", PAYLOAD,
                   witness["source_sha"], json.dumps(MODULES, sort_keys=True))
    require(docker(*info) == daemon and not docker(*containers) and not docker(*volumes),
            "Owner probe left state or crossed receivers")
    require(json.loads(probe) == sorted(MODULES), "incomplete Owner probe")
    return {"classification": "V3_E32_FULL_OWNER_IMPORT_ONLY",
            "source_sha": witness["source_sha"], "producer_run": witness["producer_run"],
            "receiver_daemon": daemon, "image": owner, "modules": sorted(MODULES),
            "service_started": False, "action_authorized": False, "runtime_qualified": False}
