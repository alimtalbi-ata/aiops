"""Read-only import gate for the exact signed E32 readback package.

Run over stdin inside the role digest from the verified BOM, only after the
stock cold receiver has accepted the signatures and image identities. Use
python -I -B - ROLE; network none, no mounts, read-only, no credentials. This
gate does not start a server, load models, read the database or submit work.
"""
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys

SOURCE = "8641caade2ed06182c8043b8dc81659a5c88421f"
FILES = (
{
  "enterprise-owner": {
    "dependency_owner_http": [
      "/lab/vertical/dependency_owner_http.py",
      "6dd074206aece516350c7a2199228f47fb89f26a2ef5a1fe25157043136a8c11"
    ],
    "dependency_policy_preflight": [
      "/lab/vertical/dependency_policy_preflight.py",
      "b65e8a6d18bbac61cde17bf4939a3235e4ef25247da45d374342aab237f5e670"
    ],
    "dependency_product_worker_campaign": [
      "/lab/qa/dependency_product_worker_campaign.py",
      "ee71b3f49fed5a0ac7f20663078ff6b83f43c36e306cc9a0240af6092bd2bc7c"
    ]
  },
  "evidence": {
    "evidence.main": [
      "/app/evidence/main.py",
      "71f07628ebb32c31a482cf44ee5da857df0b9a6c9146953b0fc327ca4debb938"
    ]
  },
  "policy": {
    "policy.e32_readback_probe": [
      "/app/policy/e32_readback_probe.py",
      "e9ebbac8093ef6f6e4d3ff96f5e96abf9dd3f77919ef5f13cdff877d4f25c080"
    ],
    "policy.lab_authority": [
      "/app/policy/lab_authority.py",
      "d5cfb1614c7d3704c9191e40d1c2a882344e1f2b4ef6740243806488a0687182"
    ]
  }
}
)
FUNCTIONS = {
    "enterprise-owner": ("dependency_product_worker_campaign", "parse_recipe_args"),
    "policy": ("policy.e32_readback_probe", "read_ready"),
    "evidence": ("evidence.main", "read_e32_cache_evidence"),
}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def verify_bytes(root, role):
    require(role in FILES, "unsupported exact role")
    root = root.resolve()
    if role == "enterprise-owner":
        marker = root / "lab/source-sha"
        require(not marker.is_symlink() and marker.resolve().is_relative_to(root)
                and marker.read_bytes() == (SOURCE+"\n").encode(), "foreign owner marker")
    verified = {}
    for module, (target, sha) in FILES[role].items():
        p = root / target[1:]
        require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root)
                and hashlib.sha256(p.read_bytes()).hexdigest() == sha,
                "unexpected bytes: " + module)
        verified[module] = sha
    return verified

def main():
    require(sys.flags.isolated == 1 and sys.dont_write_bytecode and len(sys.argv)==2
            and not any(os.getenv(k) for k in ("AIOPS_V3_E32_POLICY_READBACK",
                "AIOPS_INTERNAL_TOKEN", "V3_LAB_TOKEN", "V3_DEPENDENCY_POLICY_READBACK_TOKEN")),
            "use isolated, credential-free import")
    role = sys.argv[1]
    result = verify_bytes(Path("/"),role)
    sys.path[:0] = ["/lab/qa","/lab/vertical","/app"] if role=="enterprise-owner" else ["/app"]
    for name in result:
        module = importlib.import_module(name)
        require(Path(module.__file__).resolve().as_posix() == FILES[role][name][0],
                "unexpected module origin")
    mod,func = FUNCTIONS[role]
    require(callable(getattr(sys.modules[mod],func,None)),"missing readback entrypoint")
    if role=="enterprise-owner":
        _,ports,read_only = sys.modules[mod].parse_recipe_args(
            ["/tmp/proof.json","18114","18115","--cache-readback-only"])
        require(ports==(18114,18115) and read_only is True,"missing explicit read-only owner mode")
    print(json.dumps({"result":"PASS","classification":"E32_SIGNED_ROLE_IMPORT_ONLY",
                      "source_sha":SOURCE,"role":role,"modules":result,
                      "business_campaign_executed":False,"production_authorized":False},sort_keys=True))

if __name__=="__main__":
    main()
