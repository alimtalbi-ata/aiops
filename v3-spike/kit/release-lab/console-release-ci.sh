#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
case "${V3_CONSOLE_PROFILE:-technical}" in
 full-enterprise)
   case "${V3_NAMED_E17_SCHEMA:-0}:$GITHUB_REF_NAME" in
     0:archive/v3-enterprise-integrated-prep-20261208|1:archive/v3-e17-named-signed-product-20261209|1:archive/v3-e17-named-signed-product-read-20261210|1:archive/v3-oci-named-gamma-status-producer-20261211|1:v3-spike/po-enterprise-convergence-20261211|1:fix/enterprise-verify-regression-20261219|1:fix/enterprise-consensus-verdict-20261219|1:v3-spike/enterprise-grafana-gamma-convergence-20261220|1:integration/v3-enterprise-keep-learn-20261223) ;;
     *) exit 2 ;;
   esac ;;
 *) test "$GITHUB_REF_NAME" = archive/v3-e32-central-native-confirmation-20261208 ;;
esac
# Keep existing branch and disposable-runner guards. The named schema is
# an explicit full-Enterprise producer opt-in, never a transferred PASS.
schema_args=()
case "${V3_NAMED_E17_SCHEMA:-0}" in
  0) ;;
  1) test "${V3_CONSOLE_PROFILE:-technical}" = full-enterprise
     schema_args+=(--named-e17-schema) ;;
  *) exit 2 ;;
esac
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
source_sha="$GITHUB_SHA"
test "$(git -C "$RUNNER_TEMP/console-source" rev-parse HEAD)" = "$source_sha"
root="$V3_ROOT/console-release"
install -m 0700 -d "$root" "$root/base-bom" "$root/addon-bom" "$root/combined" "$root/proof" "$root/proof/auth"
export V3_DB_PASSWORD="$(openssl rand -hex 24)"
export V3_LAB_TOKEN="$(openssl rand -hex 32)"
export V3_GRAFANA_PASSWORD="$(openssl rand -hex 32)"
for value in "$V3_DB_PASSWORD" "$V3_LAB_TOKEN" "$V3_GRAFANA_PASSWORD"; do echo "::add-mask::$value"; done
# Exact original runtime configuration bytes, not a transfer of runtime PASS.
for f in multiconsole/alert-prometheus.yml multiconsole/alert-rules.yml multiconsole/alertmanager.yml observability/grafana-datasource.yml observability/grafana-provider.yml observability/grafana-dashboard.json; do
  cmp "v3-spike/kit/$f" "$RUNNER_TEMP/console-source/v3-spike/kit/$f"
done
test -z "$(docker ps -aq --filter name='^/v3-console-release-registry$')"
docker run -d --name v3-console-release-registry -p 127.0.0.1:15080:5000 registry:2 >/dev/null
keydir="$(mktemp -d "$RUNNER_TEMP/console-sign.XXXXXX")"
cleanup() { rm -f "$keydir/private.pem"; rmdir "$keydir"; docker rm -f v3-console-release-registry >/dev/null 2>&1 || true; }
trap cleanup EXIT
for i in $(seq 1 30); do if curl -fsS --max-time 2 http://127.0.0.1:15080/v2/ >/dev/null; then break; fi; sleep 1; done
curl -fsS --max-time 5 http://127.0.0.1:15080/v2/ >/dev/null
repo="$PWD"
if [[ -n "${V3_INCREMENTAL_BASELINE_ROOT:-}" ]]; then
  test "${V3_CONSOLE_PROFILE:-technical}" = full-enterprise
  python3 - "$root/proof/build-impact.json" <<'PY'
import json,pathlib,subprocess,sys
sys.path.insert(0,"v3-spike/kit/release-lab")
from oci_core_build_impact import enterprise_preview
base="8fd050c67ed059822dc1efcad6e01b79d519ace1"
target=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
subprocess.check_call(["git","cat-file","-e",base+"^{commit}"])
paths=subprocess.check_output(["git","diff","--no-renames","--name-only","-z",base,target]).decode().split("\\0")
report=enterprise_preview([p for p in paths if p])
report.update(baseline_source_sha=base,target_source_sha=target,build_skipping_enabled=False)
with pathlib.Path(sys.argv[1]).open("x") as f:
    json.dump(report,f,sort_keys=True)
PY
  python3 - "$V3_INCREMENTAL_BASELINE_ROOT" "$root/proof/baseline-stage.json" <<'PY'
import importlib,json,pathlib,sys
from types import SimpleNamespace
sys.path.insert(0,"v3-spike/kit/release-lab")
root=pathlib.Path(sys.argv[1])
pins=json.loads(pathlib.Path(".github/lab-pins/gamma-status-v2-8fd050c6.json").read_text())
assert pins["source_sha"]=="8fd050c67ed059822dc1efcad6e01b79d519ace1"
assert pins["bom_sha256"]=="sha256:b0600fc708693072c022d3fa85e7fc2ad1708e3b21c92fd28046b8d095a5db03"
args=SimpleNamespace(key_sha=pins["public_der_sha256"],producer_daemon=pins["producer_daemon_id"],
                     bom_sha=pins["bom_sha256"],archive_sha=pins["content_tar_sha256"])
report=importlib.import_module("full-enterprise-cold-oci").stage_admitted_incremental(
    root,args,root/"full-receiver-content",source=pins["source_sha"],
    port=15080,named_e17=True,expanded_keep=False)
with pathlib.Path(sys.argv[2]).open("x") as f:
    json.dump(report,f,sort_keys=True)
PY
fi
(
 cd "$RUNNER_TEMP/console-source"
 mkdir -p "$V3_ROOT/data/postgres" "$V3_ROOT/data/temporal-postgres"
 python3 - "$V3_ROOT/build.json" <<'PY'
import json,sys
with open(sys.argv[1],"x") as f:
    services={s:{"image":"127.0.0.1:15080/aiops-v3/"+s+":ci"} for s in ("core","twin","evidence","policy","worker","gamma")}
    from pathlib import Path
    services["gamma"]["build"]={"context":str(Path.cwd()),"dockerfile":"v3-spike/kit/gamma-enterprise.Dockerfile"}
    json.dump({"services":services},f)
PY
 compose=(docker compose --project-name v3-console-build -f v3-spike/kit/compose.poc-source.yml -f v3-spike/kit/compose.gamma-ci.yml --profile orchestration)
 "${compose[@]}" -f "$V3_ROOT/build.json" build core twin evidence policy worker gamma
 "${compose[@]}" pull postgres temporal
 if [[ -n "${V3_INCREMENTAL_BASELINE_ROOT:-}" ]]; then
   # Mutable upstream tags must still be resolved; report identity, never
   # silently replace them with a historical image.
   python3 - "$V3_INCREMENTAL_BASELINE_ROOT/full-receiver-content/image-bom.json" "$root/proof/base-vendor-identity.json" <<'PY'
import json,subprocess,sys
from pathlib import Path
bom=json.loads(Path(sys.argv[1]).read_text())
rows={}
for role,ref in (("postgres","postgres:16-alpine"),("temporal-postgres","postgres:16-alpine"),("temporal","temporalio/auto-setup:1.29.7")):
    info,=json.loads(subprocess.check_output(["docker","image","inspect",ref],text=True))
    old=bom["images"][role]
    rows[role]={"upstream_reference":ref,"baseline_manifest_digest":old["manifest_digest"],
                "resolved_repo_digests":info.get("RepoDigests",[]),
                "engine_identity_matches":info["Id"]==old["engine_image_id"],
                "platform_matches":(info["Os"],info["Architecture"])==("linux","amd64"),
                "upstream_pull_performed":True}
with Path(sys.argv[2]).open("x") as f:
    json.dump({"images":rows,"production_authorized":False},f,sort_keys=True)
PY
 fi
 docker tag postgres:16-alpine 127.0.0.1:15080/aiops-v3/postgres:ci
 docker tag postgres:16-alpine 127.0.0.1:15080/aiops-v3/temporal-postgres:ci
 docker tag temporalio/auto-setup:1.29.7 127.0.0.1:15080/aiops-v3/temporal:ci
 python3 v3-spike/kit/poc-image-bom.py create-gamma "$root/base-bom" "$source_sha"
 # Check the immutable GAMMA image recorded in the BOM, not a mutable tag.
 # This reads a file only: no service startup, network, volume or host action.
 python3 - "$root/base-bom/image-bom.json" "$source_sha" > "$root/proof/gamma-operator-image.json" <<'PY'
import hashlib,json,pathlib,re,subprocess,sys
bom=json.loads(pathlib.Path(sys.argv[1]).read_text())
source=sys.argv[2]
assert bom["source_sha"]==source and bom["production_authorized"] is False
gamma=bom["images"]["gamma"]
ref=gamma["reference"]
assert re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/gamma@sha256:[a-f0-9]{64}",ref)
assert ref.split("@")[1]==gamma["manifest_digest"]
engine=subprocess.check_output(["docker","image","inspect","--format","{{.Id}}",ref],text=True).strip()
assert engine==gamma["engine_image_id"]
expected=hashlib.sha256(pathlib.Path("v3-spike/vertical/operator.html").read_bytes()).hexdigest()
actual=subprocess.check_output(["docker","run","--rm","--pull=never","--network","none","--read-only","--entrypoint","python",ref,"-c",
    "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path('/lab/vertical/operator.html').read_bytes()).hexdigest())"],text=True).strip()
assert actual==expected,"GAMMA operator HTML differs from exact candidate source"
print(json.dumps({"classification":"GAMMA_OPERATOR_IMAGE_SOURCE_READBACK","result":"PASS","source_sha":source,
    "image_reference":ref,"manifest_digest":gamma["manifest_digest"],"engine_image_id":engine,
    "operator_html_sha256":actual,"network":"none","service_started":False,"production_authorized":False},sort_keys=True))
PY
 python3 v3-spike/kit/release-lab/assemble.py "$root/base-bom/image-bom.json" "$root/base" --validate-v2 "${schema_args[@]}"
)
kit=v3-spike/kit/release-lab
python3 "$kit/assemble-console-addon.py" "$root/base" "$root/bundle" --source "$source_sha" "${schema_args[@]}"
python3 - "$root/vendor-refs.txt" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1])
m=json.loads((p.parent/"bundle"/"console-addon.json").read_text())
p.write_text("".join(k+" "+v+"\n" for k,v in sorted(m["images"].items())))
PY
while read -r name ref; do
  [[ "$name" =~ ^(temporal-ui|prometheus|grafana|alertmanager)$ ]]
  [[ "$ref" =~ @sha256:[a-f0-9]{64}$ ]]
  if [[ -n "${V3_INCREMENTAL_BASELINE_ROOT:-}" ]]; then
    pinned="$(python3 - "$V3_INCREMENTAL_BASELINE_ROOT/full-receiver-content/image-bom.json" "$name" "$ref" <<'PY'
import json,sys
row=json.load(open(sys.argv[1]))["images"][sys.argv[2]]
if row["manifest_digest"]==sys.argv[3].split("@")[1]:
    print(row["reference"])
PY
)"
    if [[ -n "$pinned" ]]; then
      ref="$pinned"
      printf 'OCI admitted baseline hit: %s\n' "$name"
    fi
  fi
  timeout 300s docker pull --platform linux/amd64 "$ref"
  docker tag "$ref" "127.0.0.1:15080/aiops-v3/$name:ci"
done < "$root/vendor-refs.txt"
python3 v3-spike/kit/poc-image-bom.py create-console-addon "$root/addon-bom" "$source_sha"
python3 "$kit/console-release-bind.py" "$root/base-bom/image-bom.json" "$root/addon-bom/image-bom.json" "$root/bundle" "$root/combined" --source "$source_sha"
bom="$root/combined/image-bom.json"
profile="${V3_CONSOLE_PROFILE:-technical}"
case "$profile" in
 technical) signature_suffix=console ;;
 enterprise|full-enterprise)
   bash "$kit/enterprise-console-appliances.sh" "$root/base-bom" "$root/appliances"
   # Include the exact source-owned business support before the manifest is signed.
   install -m 0600 "$kit/enterprise_oci_campaign.sh" "$root/bundle/enterprise_oci_campaign.sh"
   install -m 0600 v3-spike/kit/compose.enterprise-proxy-lab.yml "$root/bundle/compose.enterprise-proxy-lab.yml"
   install -m 0600 v3-spike/kit/compose.gamma-history-lab.yml "$root/bundle/compose.gamma-history-lab.yml"
   python3 - "$root" "$kit" <<'PY'
import json,pathlib,sys
root=pathlib.Path(sys.argv[1])
sys.path.insert(0,sys.argv[2])
from oci_transport import merge_enterprise_console
merged=merge_enterprise_console((root/"appliances/enterprise-bom/image-bom.json").read_bytes(),
                                (root/"combined/image-bom.json").read_bytes())
bundle=root/"bundle"
with (bundle/"enterprise-console-bom.json").open("x") as f:
    json.dump(merged,f,sort_keys=True,indent=2);f.write("\n")
from importlib import import_module
addon=import_module("assemble-console-addon")
p=bundle/"console-distribution-manifest.json"
m=json.loads(p.read_text())
m["classification"]="V3_ENTERPRISE_CONSOLE_BUNDLE_CONTENT"
m["files"]={k:v for k,v in addon.files(bundle).items() if k!=p.name}
p.write_text(json.dumps(m,sort_keys=True,indent=2)+"\n")
PY
   bom="$root/bundle/enterprise-console-bom.json"
   signature_suffix=enterprise-console
   if [[ "$profile" == full-enterprise ]]; then
     bash "$kit/business-addon-build.sh" "$root/business-bom"
     python3 "$kit/full-enterprise-support.py" "$root/bundle" "$root/business-bom/image-bom.json" "$source_sha"
     if [[ "${V3_NAMED_E17_SCHEMA:-0}" == 1 ]]; then
       # Bind exact named-target build context and its original BOM to the
       # signed support inventory. No runtime verdict is inherited.
       python3 - "$root" "$kit" "$source_sha" <<'PY'
import hashlib,json,pathlib,runpy,sys
from importlib import import_module
root=pathlib.Path(sys.argv[1]); kit=pathlib.Path(sys.argv[2]); source=sys.argv[3]
sys.path.insert(0,str(kit))
bundle=root/"bundle"; appliances=root/"appliances"
addon=import_module("assemble-console-addon")
manifest_path=bundle/"console-distribution-manifest.json"
manifest=json.loads(manifest_path.read_text())
assert manifest["source_sha"]==source and manifest["production_authorized"] is False
assert manifest["files"]=={k:v for k,v in addon.files(bundle).items() if k!=manifest_path.name}
context=(appliances/"e17-context-report.json").read_bytes()
report=json.loads(context)
runpy.run_path(str(kit/"stage-e17-target.py"))["validate_report"](report,named_owner=True)
target=(appliances/"target-bom/image-bom.json").read_bytes()
target_doc=json.loads(target)
full=json.loads((bundle/"full-enterprise-bom.json").read_bytes())
assert target_doc["source_sha"]==full["source_sha"]==source
assert target_doc["production_authorized"] is full["production_authorized"] is False
assert target_doc["images"]=={"e17-target":full["images"]["e17-target"]}
assert report["worker_base"]==full["images"]["worker"]["reference"]
for name,data in (("named-e17-context-report.json",context),("named-e17-target-bom.json",target)):
    with (bundle/name).open("xb") as f:f.write(data)
manifest["files"]={k:v for k,v in addon.files(bundle).items() if k!=manifest_path.name}
manifest_path.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
print("Named target context and BOM sealed: PASS")
PY
     fi
     bom="$root/bundle/full-enterprise-bom.json"
     signature_suffix=full-enterprise
   fi ;;
 *) exit 2 ;;
esac
expected="sha256:$(sha256sum "$bom" | cut -d' ' -f1)"
if [[ -n "${V3_INCREMENTAL_BASELINE_ROOT:-}" ]]; then
  test "$profile" = full-enterprise
  # Only the reviewed historical gamma-v2 baseline is accepted by this pilot.
  python3 - "$kit" "$V3_INCREMENTAL_BASELINE_ROOT" "$bom" "$root" "$expected" <<'PY'
import importlib,json,pathlib,sys
from types import SimpleNamespace
kit,baseline,bom,root,expected=sys.argv[1:]
sys.path.insert(0,kit)
baseline=pathlib.Path(baseline)
root=pathlib.Path(root)
pins=json.loads(pathlib.Path(".github/lab-pins/gamma-status-v2-8fd050c6.json").read_text())
assert pins["source_sha"]=="8fd050c67ed059822dc1efcad6e01b79d519ace1"
assert pins["bom_sha256"]=="sha256:b0600fc708693072c022d3fa85e7fc2ad1708e3b21c92fd28046b8d095a5db03"
args=SimpleNamespace(key_sha=pins["public_der_sha256"],producer_daemon=pins["producer_daemon_id"],
                     bom_sha=pins["bom_sha256"],archive_sha=pins["content_tar_sha256"])
importlib.import_module("full-enterprise-cold-oci").admit(
    baseline,args,source=pins["source_sha"],named_e17=True,expanded_keep=False)
from oci_transport import export_incremental,verify
report=export_incremental(pathlib.Path(bom),root/"content",
                          baseline/"full-receiver-content",args.bom_sha,expected)
(root/"proof/incremental-export.json").write_text(json.dumps(report,sort_keys=True)+"\n")
from oci_update_plan import plan
old=(baseline/"full-receiver-content/image-bom.json").read_bytes()
new=pathlib.Path(bom).read_bytes()
delta=plan(old,new,args.bom_sha,expected)
(root/"proof/image-delta.json").write_text(json.dumps(delta,sort_keys=True)+"\n")
from oci_image_lineage import lineage
identities=lineage(old,new,args.bom_sha,expected)
(root/"proof/image-lineage.json").write_text(json.dumps(identities,sort_keys=True)+"\n")
(root/"proof/export.json").write_text(json.dumps(verify(root/"content",expected),sort_keys=True)+"\n")
PY
else
  python3 "$kit/oci_transport.py" export "$bom" "$root/content" > "$root/proof/export.json"
fi
python3 "$kit/oci_transport.py" verify "$root/content" "$expected" > "$root/proof/verify.json"
cmp "$root/proof/export.json" "$root/proof/verify.json"
if [[ ( "$GITHUB_REF_NAME" == v3-spike/po-enterprise-convergence-20261211 || "$GITHUB_REF_NAME" == fix/enterprise-verify-regression-20261219 || "$GITHUB_REF_NAME" == fix/enterprise-consensus-verdict-20261219 || "$GITHUB_REF_NAME" == v3-spike/enterprise-grafana-gamma-convergence-20261220 || "$GITHUB_REF_NAME" == integration/v3-enterprise-keep-learn-20261223 ) && "$profile" == full-enterprise ]]; then
  # The exact same Core package auditor used for the qualified E34 producer.
  # Project only the nine base runtime roles from the validated full BOM.
  python3 - "$repo" "$kit" "$bom" "$source_sha" "$root/proof/novashop-e34-core-package.json" <<'PY'
import json,pathlib,sys
repo,kit,bom,source,out=sys.argv[1:]
sys.path.insert(0,kit)
from oci_transport import read_bom, digest, FULL_ENTERPRISE_PROFILE, SERVICES, require
from novashop_e34_core_package import _audit_producer_core_image
raw=pathlib.Path(bom).read_bytes()
full=read_bom(raw)
require(full["classification"]==FULL_ENTERPRISE_PROFILE and full["source_sha"]==source,
        "foreign full Enterprise candidate")
roles=SERVICES-{"e17-target"}
require(len(roles)==9 and roles<=set(full["images"]),"wrong base runtime roles")
runtime={**full,"classification":"DISPOSABLE_POC_IMAGE_BOM",
         "images":{k:full["images"][k] for k in sorted(roles)}}
report=_audit_producer_core_image(pathlib.Path(repo),expected_source=source,verified_runtime=runtime)
require(len(report["files"])==7 and report["result"]=="PASS","incomplete E34 package audit")
report["distribution_bom_sha256"]=digest(raw)
with pathlib.Path(out).open("x") as f:json.dump(report,f,sort_keys=True)
print(json.dumps(report,sort_keys=True))
PY
fi
python3 "$kit/oci_envelope.py" pack "$root/content" "$root/content.tar" "$expected" > "$root/proof/envelope.json"
archive="sha256:$(sha256sum "$root/content.tar" | cut -d' ' -f1)"
dir="$RUNNER_TEMP/v3-syft"
mkdir "$dir"
curl --fail --location --proto '=https' --proto-redir '=https' --retry 2 --max-time 120 https://github.com/anchore/syft/releases/download/v1.38.0/syft_1.38.0_linux_amd64.tar.gz -o "$dir/syft.tar.gz"
printf '%s  %s\n' bc664debb00db1b9b4b9dae4ba1a29d99621e33b641b94b78b9048374b812a3d "$dir/syft.tar.gz" | sha256sum -c -
tar -xzf "$dir/syft.tar.gz" -C "$dir" syft
# SBOM scanner checks GITHUB_SHA against the BOM. Explicit exact source checkout
# for its subprocess, distinct producer workflow SHA recorded in bundle manifest.
GITHUB_SHA="$source_sha" python3 "$kit/sbom_contract.py" scan "$bom" "$root/proof/sbom" "$dir/syft" > "$root/proof/sbom-scan.json"
python3 "$kit/sbom_contract.py" verify "$bom" "$root/proof/sbom" > "$root/proof/sbom-verify.json"
docker compose -f "$root/bundle/compose.yml" -f "$root/bundle/compose.consoles.yml" config --format json | python3 -c 'import json,sys; c=json.load(sys.stdin);b=json.load(open(sys.argv[1]));assert set(c["services"])==set(b["images"])-{"e17-target","capacity-client","enterprise-owner","enterprise-browser"};assert c["networks"]["backend"]["internal"] and c["networks"]["observability"]["internal"];assert all(r["image"]==b["images"][k]["reference"] and "build" not in r and not r.get("privileged") and all(p.get("host_ip")=="127.0.0.1" for p in r.get("ports",[])) for k,r in c["services"].items())' "$root/$(if [[ "$profile" == full-enterprise ]]; then echo bundle/enterprise-console-bom.json; elif [[ "$profile" == enterprise ]]; then echo bundle/enterprise-console-bom.json; else echo combined/image-bom.json; fi)"
if [[ "${V3_NAMED_E17_SCHEMA:-0}" == 1 ]]; then
  # Prove the named migration bytes are present in the final sealed inventory,
  # after all console/business assembly steps, before signature creation.
  python3 - "$root/bundle" "$source_sha" "$kit" <<'PY'
import hashlib,json,pathlib,sys
bundle=pathlib.Path(sys.argv[1]); source=sys.argv[2]
sys.path.insert(0,sys.argv[3])
from assemble import NAMED_SQL
from product_topology_compose import validate
manifest=json.loads((bundle/"console-distribution-manifest.json").read_text())
assert manifest["classification"]=="V3_FULL_ENTERPRISE_BUNDLE_CONTENT"
assert manifest["source_sha"]==source and manifest["production_authorized"] is False
base=json.loads((bundle/"image-bom.json").read_text())
assert base["source_sha"]==source
validate((bundle/"compose.yml").read_text(),base["images"],named_e17_schema=True)
for name in NAMED_SQL:
    path="sql/"+name
    data=(bundle/path).read_bytes()
    assert manifest["files"][path]==hashlib.sha256(data).hexdigest()
    assert data==pathlib.Path("db/migrations",name).read_bytes()
print("Final named E17 migration closure: PASS")
PY
fi
support="sha256:$(sha256sum "$root/bundle/console-distribution-manifest.json" | cut -d' ' -f1)"
verifier_file="$kit/console-release-bind.py"
if [[ "$profile" == full-enterprise ]]; then verifier_file="$kit/full-enterprise-support.py"; fi
verifier="sha256:$(sha256sum "$verifier_file" | cut -d' ' -f1)"
sbom="sha256:$(sha256sum "$root/proof/sbom/index.json" | cut -d' ' -f1)"
registry=$(docker image inspect registry:2 --format '{{json .RepoDigests}}' | python3 -c 'import json,re,sys; refs=[r for r in json.load(sys.stdin) if re.fullmatch(r"(?:docker.io/library/)?registry@sha256:[a-f0-9]{64}",r)];assert len(refs)==1; print("docker.io/library/registry@"+refs[0].split("@")[1])')
daemon=$(docker info --format '{{.ID}}')
auth="$root/proof/auth"
python3 "$kit/distribution_manifest.py" "create-$signature_suffix" "$auth/manifest.json" "$source_sha" "$expected" "$archive" "$support" "$verifier" "$sbom" "$registry" "$daemon"
openssl genpkey -algorithm ED25519 -out "$keydir/private.pem"
openssl pkey -in "$keydir/private.pem" -pubout -outform DER -out "$auth/public.der"
openssl pkeyutl -sign -rawin -inkey "$keydir/private.pem" -in "$auth/manifest.json" -out "$auth/manifest.sig"
keysha="sha256:$(sha256sum "$auth/public.der" | cut -d' ' -f1)"
python3 "$kit/distribution_manifest.py" "verify-$signature_suffix" "$auth/manifest.json" "$auth/manifest.sig" "$auth/public.der" "$keysha" "$source_sha" "$daemon" > "$root/proof/signature.json"
if python3 "$kit/distribution_manifest.py" verify "$auth/manifest.json" "$auth/manifest.sig" "$auth/public.der" "$keysha" "$source_sha" "$daemon" >/dev/null 2>&1; then echo "Foreign profile accepted"; exit 1; fi
if [[ -n "${V3_INCREMENTAL_BASELINE_ROOT:-}" ]]; then
  python3 - "$kit" "$root" "$V3_INCREMENTAL_BASELINE_ROOT" "$source_sha" "$daemon" "$expected" "$keydir/private.pem" "$keysha" <<'PY'
import json,pathlib,subprocess,sys
kit,root,baseline=map(pathlib.Path,sys.argv[1:4])
source,daemon,target,key,keysha=sys.argv[4:]
sys.path.insert(0,str(kit))
from oci_delta_pack import pack_delta
from oci_delta_signature import create,verify
from distribution_manifest import sha
base="sha256:b0600fc708693072c022d3fa85e7fc2ad1708e3b21c92fd28046b8d095a5db03"
auth=root/"proof/auth"
archive=root/"content-delta.tar"
report=pack_delta(baseline/"full-receiver-content",root/"content",archive,base,target)
pins=(source,daemon,base,target,report["archive_sha256"],report["delta_sha256"],sha((auth/"manifest.json").read_bytes()))
create(auth/"delta.json",*pins)
subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",key,"-in",str(auth/"delta.json"),"-out",str(auth/"delta.sig")],check=True,timeout=15)
receipt=verify(auth/"delta.json",auth/"delta.sig",auth/"public.der",keysha,*pins)
(root/"proof/delta-signature.json").write_text(json.dumps(receipt,sort_keys=True)+"\n")
PY
fi
cp "$bom" "$root/proof/image-bom.json"
cp "$verifier_file" "$root/proof/"
python3 - "$root" "$source_sha" "$expected" "$archive" "$keysha" <<'PY'
import json,os,pathlib,sys
p=pathlib.Path(sys.argv[1]);r={"classification":"V3_FULL_ENTERPRISE_SIGNED_PRODUCER_ONLY" if (p/"bundle/full-enterprise-bom.json").exists() else ("V3_ENTERPRISE_CONSOLE_SIGNED_PRODUCER_ONLY" if (p/"bundle/enterprise-console-bom.json").exists() else "V3_TECHNICAL_CONSOLE_SIGNED_PRODUCER_ONLY"),"source_sha":sys.argv[2],"producer_checkout_sha":os.environ["GITHUB_SHA"],"result":"PASS","images":len(json.loads((p/"proof/image-bom.json").read_text())["images"]),"bom_sha256":sys.argv[3],"archive_sha256":sys.argv[4],"public_key_sha256":sys.argv[5],"foreign_signature_scope_rejected":True,"signature_scope":"EPHEMERAL_LAB","runtime_qualified":False,"cold_install_qualified":False,"vulnerability_scan":"NOT_RUN","production_authorized":False}
if os.environ.get("V3_NAMED_E17_SCHEMA","0")=="1":
    r["named_e17_schema"]=True
    r["named_migrations_sealed"]=True
    r["named_target_context_sealed"]=True
(p/"proof"/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print(json.dumps(r,sort_keys=True))
PY
