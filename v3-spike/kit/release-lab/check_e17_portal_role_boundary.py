"""Audit the candidate's existing shared role gate, not a human identity provider."""
from argparse import ArgumentParser
import ast
from hashlib import sha256
import hmac
import json
from pathlib import Path

PINS = {
    "app/portal/portal_command_auth.py": "f3e0552a5b60a0aab0311890e79f01fbc76a8cf4cbd1f34336980488eae07bd0",
    "v3-spike/kit/gamma.Dockerfile": "f95f9aeadb430d9fc6d973b6e04dda007975b1999a380c4b27bc7b5369a26f96",
    "v3-spike/kit/release-lab/compose.template.yml": "37092d57ad4c32a58028695573ed908b0bc1156bbdd911eea99bb0fba27bd493",
}


class HTTPException(Exception):
    """Stand-in for FastAPI's error envelope; no HTTP server."""
    def __init__(self,status,reason,**kwargs):
        self.status=status
        self.reason=reason


def require(ok, label):
    if not ok:
        raise ValueError(label)


def audit(root):
    raw = {p:(root/p).read_bytes() for p in PINS}
    require({p:sha256(data).hexdigest() for p,data in raw.items()}==PINS, "foreign source snapshot")
    source, dockerfile, compose = [x.decode() for x in raw.values()]
    module=ast.parse(source)
    parts=[n for n in module.body if isinstance(n,ast.FunctionDef)
           and n.name in ("_valid_token","require_demo_operator")]
    require(len(parts)==2,"role gate shape")
    namespace={"hmac":hmac,"HTTPException":HTTPException,"NO_STORE":{}}
    exec(compile(ast.Module(body=parts,type_ignores=[]),"<pinned role guard>","exec"),namespace)
    gate=namespace["require_demo_operator"]
    operator,viewer,internal="a"*40,"b"*40,"c"*40
    env={"AIOPS_PORTAL_OPERATOR_TOKEN":operator,"AIOPS_PORTAL_READ_TOKEN":viewer,"AIOPS_INTERNAL_TOKEN":internal}
    require(gate("Bearer "+operator,env=env) is None,"operator result is not the expected role-only result")
    for value,settings,status in [(None,env,401),("Bearer "+viewer,env,401),("Bearer "+internal,env,401),
              ("Bearer "+operator,env|{"AIOPS_PORTAL_READ_TOKEN":operator},503),
              ("Bearer "+operator,env|{"AIOPS_INTERNAL_TOKEN":operator},503),("Bearer "+operator,{},503)]:
        try:
            gate(value,env=settings)
        except HTTPException as e:
            require(e.status==status,"unexpected gate status")
        else:
            raise ValueError("role guard unexpectedly accepted input")
    gamma=compose.split("\n  gamma:\n",1)[1].split("\nvolumes:",1)[0]
    require("AIOPS_PORTAL_OPERATOR_TOKEN" not in gamma and "AIOPS_PORTAL_READ_TOKEN" not in gamma
            and "AIOPS_INTERNAL_TOKEN: ${V3_LAB_TOKEN:?required}" in gamma
            and all("app/portal" not in x for x in dockerfile.splitlines() if x.startswith("COPY ")),
            "GAMMA packaging differs")
    return {"source_sha":"b812ad4b412b55571aadc262c4fdd3e6d490e252","denial_cases":6,
            "shared_operator_role_check":True,"operator_subject_returned":False,
            "packaged_gamma_has_portal_role_gate":False,"auth_runtime_qualified":False,
            "production_authorized":False}


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    print(json.dumps(audit(p.parse_args().source),sort_keys=True))
