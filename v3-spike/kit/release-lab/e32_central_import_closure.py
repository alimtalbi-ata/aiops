"""Read-only static import closure for the exact qualified E32 runtime contexts.

This is an inventory, not an installer, runtime qualification or proof that
all dynamic dependencies are present. No code from the inspected trees runs.
"""
import ast
import json
from pathlib import Path
import subprocess
import sys

CENTRAL="d4c0baefad5bb91e816786cbaa1a5f03fece263c"
PRODUCER="d07a13e9d71990e5db9a064f3936f2c718828897"
RECEIVER="a5a6a9eb95f2a758513012caea685d3fd11a7ea4"
KIT="v3-spike/kit/"
QA="v3-spike/qa/"
VERT="v3-spike/vertical/"
CORE_FILES=tuple("app/core/"+name+".py" for name in (
    "main","v3_e32_reconcile","v3_e32_select","v3_e32_run_source","v3_e32_native_reconcile"))
ROLES={
    "enterprise-owner":{
        "tree":PRODUCER,"roots":("app","v3-spike/vertical","v3-spike/qa"),
        "included":("app/shared/","app/worker/","app/policy/",VERT,QA)+CORE_FILES,
        "entrypoints":tuple(QA+x+".py" for x in ("dependency_cache_native_job",
            "dependency_cache_policy_driver","dependency_product_worker_campaign",
            "dependency_cache_canonical_readback","dependency_cache_receipt_join"))},
    "core":{"tree":PRODUCER,"roots":("app",),"included":("app/core/","app/shared/"),
            "entrypoints":("app/core/main.py",)},
    "receiver-host":{"tree":RECEIVER,"roots":(KIT+"release-lab",),
            "included":(KIT+"release-lab/",),
            "entrypoints":tuple(KIT+"release-lab/"+x+".py" for x in (
                "e32_native_receiver_reconcile","e32_cache_receiver_stage",
                "e32_cache_producer_pins","console-cold-receiver"))},
}

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.DEVNULL)

def inventory(root,sha):
    if git(root,"rev-parse","HEAD").decode().strip()!=sha:
        raise ValueError("unexpected inspected checkout")
    rows={}
    for entry in git(root,"ls-tree","-r","-z",sha).split(b"\0"):
        if not entry: continue
        meta,path=entry.split(b"\t",1)
        mode,kind,blob=meta.decode().split()
        if kind=="blob": rows[path.decode()]={"mode":mode,"blob":blob}
    return rows

def analyze(role,root,tree,base):
    spec=ROLES[role]
    def included(path):
        return any(path.startswith(x) if x.endswith("/") else path==x for x in spec["included"])
    def resolve(name):
        # Resolve against inspected source tree in explicit PYTHONPATH order.
        # Non-included matches are reported, not silently added to a context.
        for prefix in spec["roots"]:
            stem=prefix+"/"+name.replace(".","/")
            for p in (stem+"/__init__.py",stem+".py"):
                if p in tree: return p
        return None
    def package(path):
        for prefix in spec["roots"]:
            if path.startswith(prefix+"/"):
                return path[len(prefix)+1:].split("/")[:-1]
        raise ValueError("module outside known roots")
    pending=list(spec["entrypoints"]); seen=set(); edges=set()
    external=set(); dynamic=set(); outside=set()
    for p in pending:
        if p not in tree or not included(p): raise ValueError("entrypoint missing or excluded: "+p)
    while pending:
        path=pending.pop()
        if path in seen: continue
        seen.add(path)
        doc=ast.parse(git(root,"show",spec["tree"]+":"+path).decode("utf-8"),filename=path)
        def add(name,line,required=True):
            if not name: return
            found=resolve(name)
            # Imports of package attributes are ambiguous: only follow a
            # matching concrete module; do not label ordinary symbols missing.
            if found:
                edges.add((path,found))
                if included(found): pending.append(found)
                else: outside.add((path,line,name,found))
                # Package initializers may execute as part of dotted imports.
                bits=name.split(".")
                for i in range(1,len(bits)):
                    parent=resolve(".".join(bits[:i]))
                    if parent and parent.endswith("/__init__.py"):
                        edges.add((path,parent))
                        if included(parent): pending.append(parent)
                        else: outside.add((path,line,name,parent))
            elif required:
                external.add((path,line,name))
        for node in ast.walk(doc):
            if isinstance(node,ast.Import):
                for a in node.names: add(a.name,node.lineno)
            elif isinstance(node,ast.ImportFrom):
                name=node.module or ""
                if node.level:
                    pkg=package(path)
                    trim=node.level-1
                    if trim>len(pkg): raise ValueError("relative import outside package")
                    name=".".join((pkg[:len(pkg)-trim] if trim else pkg)+([name] if name else []))
                # A namespace package may have no __init__.py.
                add(name,node.lineno,not any(resolve(name+"."+a.name) for a in node.names if a.name!="*"))
                for a in node.names:
                    if a.name!="*": add((name+"." if name else "")+a.name,node.lineno,False)
            elif isinstance(node,ast.Call):
                fun=node.func
                label=fun.id if isinstance(fun,ast.Name) else fun.attr if isinstance(fun,ast.Attribute) else ""
                if label in ("__import__","import_module","run_module","run_path","exec","eval"):
                    dynamic.add((path,node.lineno,label))
    rows=[]
    for path in sorted(seen):
        old=base.get(path); new=tree[path]
        rows.append({"path":path,"central":old,"qualified_tree":new,
                     "status":"MISSING" if old is None else "IDENTICAL" if old==new else "CHANGED"})
    return {"inspected_sha":spec["tree"],"entrypoints":spec["entrypoints"],
            "context_prefixes":spec["included"],"files":rows,
            "counts":{k:sum(r["status"]==k for r in rows) for k in ("MISSING","IDENTICAL","CHANGED")},
            "local_import_edges":[list(e) for e in sorted(edges)],
            "outside_context":[list(e) for e in sorted(outside)],
            "external_or_unresolved_imports":[list(e) for e in sorted(external)],
            "dynamic_sites_requiring_review":[list(e) for e in sorted(dynamic)]}

def main(argv):
    if len(argv)!=4: raise SystemExit("usage: audit CENTRAL_CHECKOUT PRODUCER_CHECKOUT RECEIVER_CHECKOUT OUTPUT")
    c,p,r,out=map(Path,argv)
    base=inventory(c,CENTRAL)
    sources={PRODUCER:(p,inventory(p,PRODUCER)),RECEIVER:(r,inventory(r,RECEIVER))}
    result={"classification":"E32_STATIC_IMPORT_CLOSURE_INVENTORY_ONLY",
            "central_sha":CENTRAL,"producer_sha":PRODUCER,"receiver_sha":RECEIVER,
            "runtime_qualified":False,"production_authorized":False,
            "limitations":["AST includes conditional and test-helper imports, not execution traces",
                "dynamic imports, non-Python assets, namespace packages and package shadowing require review",
                "context prefixes transcribed from exact Dockerfiles; not a new packaging certification",
                "do not auto-copy files or transfer qualification"],
            "roles":{role:analyze(role,*sources[spec["tree"]],base) for role,spec in ROLES.items()}}
    with out.open("x") as f: json.dump(result,f,sort_keys=True,indent=2); f.write("\n")
    print(json.dumps({role:data["counts"] for role,data in result["roles"].items()},sort_keys=True))

if __name__=="__main__":
    main(sys.argv[1:])
