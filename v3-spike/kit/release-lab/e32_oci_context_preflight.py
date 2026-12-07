"""Read-only inventory of E32 changed bytes in the actual OCI build contexts."""
import ast
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys

KIT = "v3-spike/kit/"
COMPOSE = KIT + "compose.poc-source.yml"
GAMMA = KIT + "compose.gamma-ci.yml"
APPLIANCES = KIT + "release-lab/enterprise-console-appliances.sh"
PRODUCER = KIT + "release-lab/console-release-ci.sh"
WORKFLOW = ".github/workflows/v3-console-release.yml"
STAGE = KIT + "release-lab/stage-e17-target.py"
DOCKERFILES = {
    "policy":("app/policy/Dockerfile","app"),
    "worker":("app/worker/Dockerfile","app"),
    "gamma":(KIT+"gamma.Dockerfile",""),
    "capacity-client":(KIT+"capacity-client-lab.Dockerfile",""),
    "enterprise-owner":(KIT+"enterprise-proxy-client-lab.Dockerfile",""),
    "enterprise-browser":(KIT+"Dockerfile.enterprise-proxy-browser",""),
}
APK_ARCHIVES = {
    "capacity-client":"app/policy v3-spike/vertical v3-spike/qa",
    "enterprise-owner":"app/policy v3-spike/vertical v3-spike/qa",
    "enterprise-browser":"app/requirements.txt app/shared app/worker app/policy v3-spike/vertical v3-spike/qa",
}
INHERITS_WORKER = ("e17-target","capacity-client","enterprise-owner")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def in_selection(path, sources):
    return any(path == item or path.startswith(item+"/") for item in sources)


def docker_copy(text, context):
    prefix = PurePosixPath(context)
    paths = []
    for line in text.splitlines():
        if line.startswith("COPY "):
            args = shlex.split(line)
            require(len(args)>2 and all(re.fullmatch(r"[a-zA-Z0-9_./-]+",p)
                    and not p.startswith(("-","/")) and ".." not in p.split("/")
                    for p in args[1:-1]), "unreviewed COPY format")
            paths.extend((prefix/x).as_posix() for x in args[1:-1])
    require(bool(paths), "no Docker COPY")
    return paths


def split_services(compose):
    starts = list(re.finditer(r"^  ([a-z-]+):\s*$",compose,re.M))
    return {m.group(1):compose[m.end():starts[i+1].start() if i+1<len(starts) else len(compose)]
            for i,m in enumerate(starts)}


def stage_selection(text):
    tree = ast.parse(text)
    constants = {n.targets[0].id:ast.literal_eval(n.value) for n in tree.body
                 if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)
                 and n.targets[0].id in ("KIT","VERTICAL","POLICY")}
    require(set(constants)=={"KIT","VERTICAL","POLICY"}, "E17 stage allowlist changed")
    return {KIT+f for f in constants["KIT"]} | {
        "v3-spike/vertical/"+m+".py" for m in constants["VERTICAL"]} | {
        "app/policy/"+m+".py" for m in constants["POLICY"]}


def analyze(read, changed, tree_paths, source_sha, base_sha):
    require(all(re.fullmatch(r"[a-f0-9]{40}",s) for s in (source_sha,base_sha)), "exact SHAs required")
    require(source_sha!=base_sha and changed and all(s in ("A","M") and p in tree_paths
            and p.endswith(".py") and in_selection(p,("app/policy","app/worker","v3-spike/qa","v3-spike/vertical"))
            for s,p in changed), "not an E32 addition/modification-only source delta")
    require(not any(PurePosixPath(p).name.endswith(".dockerignore") or PurePosixPath(p).name==".gitattributes"
                    for p in tree_paths), "revisit filtered context or archive attributes")
    compose = split_services(read(COMPOSE))
    gamma = split_services(read(GAMMA))
    for role,block,context,docker in (("policy",compose,"../../app","policy/Dockerfile"),
                                        ("worker",compose,"../../app","worker/Dockerfile"),
                                        ("gamma",gamma,"../..",KIT+"gamma.Dockerfile")):
        require("context: "+context+"\n" in block[role] and "dockerfile: "+docker+"\n" in block[role],
                "unexpected Compose build context")
    producer = read(PRODUCER)
    workflow = read(WORKFLOW)
    ref = re.search(r'^test "\$GITHUB_REF_NAME" = (qa/[a-z0-9-]+)$',producer,re.M)
    require(ref is not None and ("branches: ['"+ref.group(1)+"']") in workflow
            and 'release-lab/console-release-ci.sh' in workflow
            and 'compose.poc-source.yml -f v3-spike/kit/compose.gamma-ci.yml' in producer
            and "build core twin evidence policy worker gamma" in producer
            and "enterprise-console-appliances.sh" in producer,
            "actual producer or branch binding needs review")
    builds = read(APPLIANCES)
    require('stage-e17-target.py" v3-spike "$state/e17-context" "$worker"' in builds,
            "E17 staging no longer used")
    candidates = {}
    changed_names = {p for _,p in changed}
    covered = set()
    for role,(dockerfile,context) in DOCKERFILES.items():
        docker = read(dockerfile)
        sources = docker_copy(docker,context)
        if role in APK_ARCHIVES:
            archive = APK_ARCHIVES[role].split()+[dockerfile]
            recipe = 'git archive --format=tar "$GITHUB_SHA" -- '+APK_ARCHIVES[role]+' "$kit/'+PurePosixPath(dockerfile).name+'" |'
            require(recipe in builds and f'/aiops-v3/{role}:ci' in builds, "unknown appliance archive")
            require(all(in_selection(p,archive) for p in sources), "COPY absent from Git archive")
        if role in INHERITS_WORKER:
            require("FROM ${WORKER_BASE}" in docker, "unexpected appliance parent")
        selected = sorted(p for p in changed_names if in_selection(p,sources))
        covered.update(selected)
        candidates[role] = {"direct_changed":selected,"inherits_worker":role in INHERITS_WORKER,
                            "copy_sources":sources}
    staged = sorted(changed_names & stage_selection(read(STAGE)))
    require(not staged,"E32 delta leaked into explicit E17 allowlist")
    candidates["e17-target"]={"direct_changed":staged,"inherits_worker":True,
                              "copy_sources":["reviewed minimal stage only"]}
    require(covered==changed_names,"changed source not covered by any exact context")
    require(all(candidates.get(role,{}).get("direct_changed") for role in DOCKERFILES),
            "expected E32 context deltas absent")
    return {"classification":"E32_OCI_SOURCE_CONTEXT_PREFLIGHT_ONLY","source_sha":source_sha,"base_sha":base_sha,
            "changed_files":len(changed_names),"test_files":sum(PurePosixPath(p).name.startswith("test_") for p in changed_names),
            "direct_roles":sorted(r for r,x in candidates.items() if x["direct_changed"]),
            "roles":candidates,"existing_producer_branch":ref.group(1),
            "producer_branch_rebinding_required":True,"docker_built":False,
            "runtime_qualified":False,"production_authorized":False}


def run_git(root, *args):
    return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.DEVNULL).decode()


def main(argv):
    require(len(argv)==3, "OCI source preflight requires REPO BASE_SHA CANDIDATE_SHA")
    root, base, candidate = argv
    require(all(re.fullmatch(r"[a-f0-9]{40}",v) for v in (base,candidate)), "exact SHAs required")
    root = Path(root)
    require(run_git(root,"rev-parse",candidate+"^{commit}").strip()==candidate, "candidate commit mismatch")
    require(run_git(root,"merge-base",base,candidate).strip()==base, "base is not an ancestor")
    delta = [tuple(line.split("\t")) for line in run_git(root,"diff","--name-status","--no-renames",base,candidate).splitlines()]
    tree = set(run_git(root,"ls-tree","-r","--name-only",candidate).splitlines())
    print(json.dumps(analyze(lambda p:run_git(root,"show",candidate+":"+p),delta,tree,candidate,base),
                     sort_keys=True,indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
