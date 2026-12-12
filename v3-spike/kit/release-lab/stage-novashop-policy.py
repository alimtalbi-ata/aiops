"""Build the opt-in NovaShop Policy image from an exact local native Policy base.

Reuses the reviewed E17 vertical source allowlist; follows static local imports
from the NovaShop roots, including imports inside functions. No source mount,
credentials, network fetch, action or enablement. Unrelated lazy Worker paths
are not product-qualified by this Policy image.
"""
import ast
import hashlib
import json
from pathlib import Path
import runpy
import sys

ROOTS=("novashop_policy_component","novashop_context","core_read")
EXTRA=("novashop_policy_component","novashop_revalidation","novashop_preaction")
BASE="aiops-novashop-policy-base:lab"

def stage(source,out):
    source=source.resolve(strict=True)
    vertical=source/"vertical"
    reviewed=runpy.run_path(str(source/"kit/release-lab/stage-e17-target.py"))["VERTICAL"]
    allowed=set(reviewed)|set(EXTRA)
    available={p.stem for p in vertical.glob("*.py")}
    if out.exists() or out.is_symlink() or not out.parent.is_dir():
        raise ValueError("fresh Policy build context required")
    pending=set(ROOTS); files={}
    while pending:
        name=min(pending); pending.remove(name)
        rel="vertical/"+name+".py"
        if rel in files: continue
        if name not in allowed: raise ValueError("unreviewed vertical dependency: "+name)
        p=vertical/(name+".py")
        if not p.is_file() or p.resolve()!=p.absolute():
            raise ValueError("missing or linked source: "+name)
        raw=p.read_bytes()
        files[rel]=raw
        for node in ast.walk(ast.parse(raw,filename=rel)):
            names=([node.module] if isinstance(node,ast.ImportFrom) and node.level==0 else
                   [alias.name for alias in node.names] if isinstance(node,ast.Import) else [])
            for imported in names:
                if imported and imported.split(".")[0] in available:
                    dep=imported.split(".")[0]
                    if dep not in allowed: raise ValueError(rel+" imports unreviewed "+dep)
                    pending.add(dep)
    out.mkdir(mode=0o700)
    for name,raw in files.items():
        dest=out/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    dockerfile=("FROM "+BASE+"\n"
                "COPY vertical/ /opt/aiops-novashop/vertical/\n"
                "ENV PYTHONPATH=/app:/opt/aiops-novashop/vertical PYTHONDONTWRITEBYTECODE=1\n")
    (out/"Dockerfile").write_text(dockerfile)
    files["Dockerfile"]=dockerfile.encode()
    report={"classification":"NOVASHOP_NATIVE_POLICY_BUILD_CONTEXT","base":BASE,
            "roots":list(ROOTS),"files":{k:hashlib.sha256(v).hexdigest() for k,v in sorted(files.items())},
            "runtime_qualified":False,"production_authorized":False}
    print(json.dumps(report,sort_keys=True))
    return report

if __name__=="__main__":
    if len(sys.argv)!=3: raise SystemExit("stage-novashop-policy.py V3_SPIKE NEW_CONTEXT")
    stage(Path(sys.argv[1]),Path(sys.argv[2]))
