"""Plan and deploy one isolated LAB, with optional native Mattermost readiness."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from runtime_payload import json_unique, read_regular, require
from oci_size_report import GROUPS

MODULES = ("core", "observability", "n8n", "glpi", "mattermost")

def plan(doc):
    require(isinstance(doc, dict) and set(doc) == {"environment", "project", "modules", "ports", "mattermost_binding_dir"}, "unexpected configuration keys")
    require(doc["environment"] == "lab", "synthetic LAB only")
    project = doc["project"]
    require(isinstance(project, str) and re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project), "invalid LAB project")
    modules = doc["modules"]
    require(isinstance(modules, dict) and set(modules) == set(MODULES)
            and all(type(v) is bool for v in modules.values()) and modules["core"], "invalid module selection")
    require(not modules["n8n"] or modules["observability"], "n8n requires observability in this receiver")
    ports = doc["ports"]
    require(isinstance(ports, dict) and set(ports) == {"glpi", "mattermost"}, "unexpected port keys")
    require(all(type(v) is int and 1024 <= v <= 65535 and v != 18080 for v in ports.values())
            and len(set(ports.values())) == 2, "invalid or overlapping application ports")
    binding = doc["mattermost_binding_dir"]
    require((binding is None and not modules["mattermost"]) or
            (modules["mattermost"] and isinstance(binding, str)
             and re.fullmatch(r"/[A-Za-z0-9_./-]+", binding)
             and ".." not in Path(binding).parts), "explicit private Mattermost binding required")
    roles = set(GROUPS["core"])
    steps = [{"operation": "install", "module": "core"}]
    for name in MODULES[1:]:
        if not modules[name]:
            continue
        selected = GROUPS["observability"] if name == "observability" else {
            role for role in GROUPS["business"] if role == name or role.startswith(name + "-")}
        require(selected and not roles & selected, "invalid image role partition")
        roles |= selected
        item = {"operation": "enable", "module": name}
        if name in ports:
            item["port"] = ports[name]
        if name == "mattermost":
            item["requires_private_relay"] = True
        steps.append(item)
    return {"classification": "V3_ENTERPRISE_LAB_CONFIG_PLAN_ONLY", "project": project,
            "steps": steps, "image_roles": sorted(roles), "image_count": len(roles),
            "execution_performed": False, "production_authorized": False}

def deploy(doc, archives, receiver, *, verify_mattermost_http=False):
    result = plan(doc)
    require(not verify_mattermost_http or doc["modules"]["mattermost"],
            "enable Mattermost in the configuration before requesting its HTTP verification")
    project = result["project"]
    kit = Path(__file__).resolve().parent
    if doc["modules"]["mattermost"]:
        from mattermost_binding_preflight import inspect
        inspect(Path(doc["mattermost_binding_dir"]))
    require(archives.is_dir() and archives.resolve() == archives.absolute(), "real archive directory required")
    require(not receiver.exists() and not receiver.is_symlink(), "fresh receiver required")
    for step in result["steps"]:
        module = step["module"]
        if module == "core":
            args = ["install", str(archives.absolute()), str(receiver.absolute()), project]
        else:
            args = ["enable", module, str(receiver.absolute()), project]
            if "port" in step:
                args.append(str(step["port"]))
            if module == "mattermost":
                args.append(doc["mattermost_binding_dir"])
        print(json.dumps({"phase": module, "state": "STARTING"}), flush=True)
        subprocess.run(["bash", str(kit / "aiops"), *args, "--authorized-lab"], check=True)
        print(json.dumps({"phase": module, "state": "COMMAND_SUCCEEDED"}), flush=True)
    verification = {}
    if verify_mattermost_http:
        phase = "mattermost_http"
        print(json.dumps({"phase": phase, "state": "STARTING"}), flush=True)
        try:
            completed = subprocess.run(
                ["bash", str(kit / "aiops"), "mattermost", "status",
                 str(receiver.absolute()), project, "--verify-http", "--authorized-lab"],
                check=True, stdout=subprocess.PIPE, timeout=600)
            receipt = json_unique(completed.stdout)
            require(isinstance(receipt, dict)
                    and receipt.get("classification") == "V3_MATTERMOST_LAB_LIFECYCLE"
                    and receipt.get("operation") == "status"
                    and receipt.get("project") == project + "-mattermost"
                    and receipt.get("url") == "http://127.0.0.1:" + str(doc["ports"]["mattermost"])
                    and receipt.get("http_status") == 200 and receipt.get("http_verified") is True
                    and receipt.get("relay_authenticated") is False
                    and receipt.get("production_authorized") is False, "foreign HTTP receipt")
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            print(json.dumps({"phase": phase, "state": "FAILED",
                              "receiver_retained": True, "resume_with": "mattermost status --verify-http"}),
                  flush=True)
            raise
        verification = {"mattermost_http_verified": True}
        print(json.dumps({"phase": phase, "state": "VERIFIED", "http_status": 200}), flush=True)
    return {**result, **verification, "classification": "V3_ENTERPRISE_LAB_DEPLOY_COMMANDS_COMPLETED",
            "execution_performed": True, "functional_qualification": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("--deploy", action="store_true")
    p.add_argument("--verify-mattermost-http", action="store_true")
    p.add_argument("--archives", type=Path)
    p.add_argument("--receiver", type=Path)
    p.add_argument("--authorized-lab", action="store_true")
    try:
        args = p.parse_args()
        doc = json_unique(read_regular(args.config, 65536))
        if args.deploy:
            require(args.authorized_lab and args.archives is not None and args.receiver is not None, "explicit LAB authorization and paths required")
            result = deploy(doc, args.archives, args.receiver,
                            verify_mattermost_http=args.verify_mattermost_http)
        else:
            require(not args.authorized_lab and not args.verify_mattermost_http
                    and args.archives is None and args.receiver is None, "unexpected plan options")
            result = plan(doc)
        print(json.dumps(result, sort_keys=True, indent=2))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit("V3_ENTERPRISE_CONFIG_REJECTED: " + type(error).__name__) from None
