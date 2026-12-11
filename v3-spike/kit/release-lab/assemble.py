"""Assemble the reusable disposable LAB kit from the actual verified OCI BOM."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

NAMED_SQL=("010_e17_lab_ownership.sql","011_e17_lab_decision_grants.sql",
           "012_e17_lab_read_grants.sql")
SERVICES=("postgres","core","twin","evidence","policy","temporal-postgres","temporal","worker","gamma")
HERE=Path(__file__).resolve().parent
KIT=HERE.parent
REPO=KIT.parents[1]
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def main(bom_path,out,validate_v2=False,*,named_e17_schema=False):
    require(type(named_e17_schema) is bool,"explicit named schema profile required")
    require(not out.exists() and out.parent.is_dir(),"new bundle directory required")
    bom=json.loads(bom_path.read_text())
    require(bom["classification"]=="DISPOSABLE_POC_IMAGE_BOM" and bom["production_authorized"] is False
            and re.fullmatch(r"[a-f0-9]{40}",bom["source_sha"]) and set(bom["images"])==set(SERVICES),"invalid lab BOM")
    compose=(HERE/"compose.template.yml").read_text()
    for service in SERVICES:
        row=bom["images"][service]
        require(row["os"]=="linux" and row["architecture"]=="amd64"
                and all(re.fullmatch(r"sha256:[a-f0-9]{64}",row[k]) for k in ("manifest_digest","config_digest","engine_image_id"))
                and row["reference"]=="127.0.0.1:15080/aiops-v3/"+service+"@"+row["manifest_digest"],"unverified image")
        marker="@IMAGE_"+service+"@"
        require(compose.count(marker)==1,"invalid template")
        compose=compose.replace(marker,row["reference"])
    require("@IMAGE_" not in compose and "build:" not in compose,"unresolved image")
    if named_e17_schema:
        # Set the LAB-only portal capability before writing/signing Compose.
        gamma_anchor = '      AIOPS_V3_GAMMA_CONTAINER_LAB: "1"'
        require(compose.count(gamma_anchor)==1,"missing GAMMA LAB environment anchor")
        compose=compose.replace(gamma_anchor,gamma_anchor+'\n      AIOPS_V3_GAMMA_ENTERPRISE_STATUS: "1"')
        anchor="      - ./sql/poc-execution-receipts.sql:/docker-entrypoint-initdb.d/009_poc_execution_receipts.sql:ro"
        require(compose.count(anchor)==1,"invalid SQL mount anchor")
        compose=compose.replace(anchor,anchor+"".join("\n      - ./sql/"+name+":/docker-entrypoint-initdb.d/"+name+":ro" for name in NAMED_SQL))
        for name in NAMED_SQL:
            path=REPO/"db"/"migrations"/name
            require(path.is_file() and path.resolve()==path,"missing or linked named migration")
    # Candidate-only opt-in: reuse the existing V2 validator before writing
    # any bundle files. The historical installer remains unchanged.
    if validate_v2 or named_e17_schema:
        from product_topology_compose import validate
        topology=validate(compose,bom["images"],named_e17_schema=named_e17_schema)
        require(set(topology["runtime_services"])==set(SERVICES)
                and topology["hitl_host"]=="gamma","V2 topology mismatch")
    out.mkdir(mode=0o700)
    (out/"sql").mkdir()
    (out/"compose.yml").write_text(compose)
    (out/"image-bom.json").write_text(json.dumps(bom,sort_keys=True,indent=2)+"\n")
    for name in ("001_schema.sql","004_operational_model.sql","008_event_idempotency.sql")+ (NAMED_SQL if named_e17_schema else ()):
        shutil.copyfile(REPO/"db"/"migrations"/name,out/"sql"/name)
    for name in ("poc-execution-receipts.sql","poc-seed.sql","poc-seed-expanded.sql","poc-seed-datacenter.sql"):
        shutil.copyfile(KIT/name,out/"sql"/name)
    # Public synthetic init SQL must remain readable after PostgreSQL drops privileges.
    for name in ("001_schema.sql","004_operational_model.sql","008_event_idempotency.sql","poc-execution-receipts.sql")+(NAMED_SQL if named_e17_schema else ()):
        sql=out/"sql"/name
        sql.chmod(0o644)
        require(sql.stat().st_mode & 0o777 == 0o644,"invalid init SQL mode")
    for name in ("poc-temporal-boundary-smoke.py","poc-gamma-container-smoke.py","poc-image-bom.py"):
        shutil.copyfile(KIT/name,out/name)
    shutil.copyfile(HERE/"install-ci.py",out/"install-ci.py")
    shutil.copyfile(HERE/"README.md",out/"README.md")
    files={p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    manifest={"classification":"V3_DISPOSABLE_LAB_KIT","source_sha":bom["source_sha"],
              "production_authorized":False,"files":files}
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"result":"ASSEMBLED","files":len(files),"manifest_sha256":sha(out/"manifest.json"),
                      "production_authorized":False},sort_keys=True))

if __name__=="__main__":
    flags=sys.argv[3:]
    if len(sys.argv)<3 or len(flags)!=len(set(flags)) or set(flags)-{"--validate-v2","--named-e17-schema"}:
        raise SystemExit("assemble.py BOM NEW_BUNDLE [--validate-v2] [--named-e17-schema]")
    main(Path(sys.argv[1]),Path(sys.argv[2]),validate_v2="--validate-v2" in flags,
         named_e17_schema="--named-e17-schema" in flags)
