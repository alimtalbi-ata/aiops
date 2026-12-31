"""Build/compare a thin, content-addressed OCI LAB add-on; never deploy or execute it."""
import argparse
import ast
import base64
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = "aiops-v3-enterprise-lab/v1"
ARTIFACT = "application/vnd.aiops.v3.demo.module.v1"
LAYER = ARTIFACT + "+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
EMPTY = "application/vnd.oci.empty.v1+json"
MAX = 4 * 1024 * 1024
MODULE = re.compile(r"[a-z0-9][a-z0-9-]{0,80}")
FENCES = {"environment": "LAB", "production_authorized": False, "action_authorized": False,
          "operational_decision": "DENY", "l4": "HOLD",
          "runtime_qualification_attested": False}
NOVA = "v3-spike/qa/novashop/"
NOVA_IMAGES = {
    "nginx": "nginx:1.28-alpine", "postgres": "postgres:17-alpine",
    "redis": "redis:7.4-alpine", "prometheus": "prom/prometheus:v3.5.0",
    "blackbox": "prom/blackbox-exporter:v0.27.0",
    "s3": "chrislusf/seaweedfs:4.54", "grafana": "grafana/grafana:12.1.1",
    "api": "novashop-api:lab",
}
NOVA_LAB_API_REPOSITORY = "127.0.0.1:15080/aiops-v3/nova-api"
NOVA_CONFIGS = {
    "nginx": ("nginx/default.conf",), "prometheus": ("prometheus.yml",),
    "blackbox": ("blackbox.yml",),
    "grafana": ("grafana/dashboard.json", "grafana/datasource.yml", "grafana/provider.yml"),
}
BASE_SERVICES = ["core", "twin", "evidence", "policy", "worker", "gamma", "postgres", "temporal", "temporal-postgres"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def read_text(root, name):
    path = root / name
    require(path.is_file() and path.resolve() == path.absolute()
            and path.stat().st_size <= MAX, "invalid config input")
    return path.read_text(encoding="utf-8")


QUALIFICATION = {"extended": 203, "differential": 60, "uncertainty": 150}


def qualification(name, root=ROOT):
    files = ["gamma_collect.py", "gamma_rag_bridge.py", "gamma_scenario_guides.py",
             "gamma_extended.py" if name == "extended" else "gamma_differential.py"]
    if name == "extended":
        files.extend(["test_gamma_compound.py", "gamma_rag_score.py", "enterprise_datacenter_scenarios.py",
                      "enterprise_catalog_v2.py", "enterprise_scenario_crosswalk.py"])
    return {"campaign": name, "cases": QUALIFICATION[name], "live_default": False,
            "binaries_included": False, "deploy_authorized": False,
            "sources": {f: digest(read_text(root, "v3-spike/vertical/" + f).encode()) for f in files}}


def gamma_contract(root=ROOT):
    """Read the LAB handler's literal allowlist without loading its service dependencies."""
    vertical = root / "v3-spike/vertical"
    pins = {}
    names = {"NOC_BOARDS", "DEMO_SHOTS", "NOC_WIDGET", "NOC_WIDGET_SHA256"}
    for node in ast.parse(read_text(vertical, "http_demo.py")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
            if name in names:
                pins[name] = ast.literal_eval(node.value)
    require(pins.keys() == names and pins["NOC_WIDGET"] == "/copilot/copilot.js"
            and pins["NOC_BOARDS"] and pins["DEMO_SHOTS"], "missing NOC allowlist")
    assets = {**pins["NOC_BOARDS"], **pins["DEMO_SHOTS"], pins["NOC_WIDGET"]: pins["NOC_WIDGET_SHA256"]}
    for url, sha in assets.items():
        require(re.fullmatch(r"/(?:noc/[a-z0-9-]+\.json|demo-shots/[a-z0-9-]+\.png|copilot/copilot\.js)", url)
                and re.fullmatch(r"[a-f0-9]{64}", sha), "invalid NOC asset")
    host = {f: digest(read_text(vertical, f).encode())
            for f in ("operator.html", "operator-guide.js", "operator.css")}
    return assets, {"host": host, "recording": "LOCAL_NAVIGATION_ONLY",
                    "binaries_included": False, "deploy_authorized": False}


def gamma_module(url):
    return "gamma-" + url[1:].rsplit(".", 1)[0].replace("/", "-")


def add_gamma(add, root):
    assets, contract = gamma_contract(root)
    for url, sha in sorted(assets.items()):
        path = root / "v3-spike/vertical" / url[1:]
        require(path.is_file() and path.resolve() == path.absolute()
                and path.stat().st_size <= 2 * 1024 * 1024, "invalid NOC input")
        raw = path.read_bytes()
        require(digest(raw) == "sha256:" + sha, "NOC input hash mismatch: " + url)
        add(gamma_module(url), "gamma-resource",
            {"url": url, "sha256": sha, "base64": base64.b64encode(raw).decode("ascii")})
    add("gamma-studio", "gamma-interface", contract,
        dependencies=tuple(map(gamma_module, assets)))


def modules(root=ROOT):
    """Reuse the actual GAMMA scenario and discovery sources, not a duplicate catalog."""
    sys.path.insert(0, str(root / "v3-spike/vertical"))
    try:
        from enterprise_catalog_contract import catalog_projection
        import enterprise_scenarios as legacy
        import enterprise_catalog_v2 as v2
        import enterprise_datacenter_scenarios as v3
        from novashop_lab import catalog as nova_catalog
        p = catalog_projection()
    finally:
        sys.path.pop(0)
    result = {}

    def add(name, kind, data, config=(), dependencies=()):
        require(MODULE.fullmatch(name) and name not in result, "invalid module name")
        result[name] = {"schema": ARTIFACT, "module": name, "kind": kind,
                        "requires_enterprise": BASE, "requires_services": BASE_SERVICES,
                        "requires_modules": sorted(set(dependencies)), **FENCES, "data": data,
                        "configuration": {path: read_text(root, path) for path in config}}

    add_gamma(add, root)
    for name in QUALIFICATION:
        add("qualification-" + name, "qualification", qualification(name, root))
    links = p["scenario_links_by_campaign"]
    linked = {r["incident_type"] for rows in links.values() for r in rows}
    for domain in sorted({r["domain"] for r in p["items"]}):
        rows = [r for r in p["items"] if r["domain"] == domain]
        add("discovery-" + domain.replace("_", "-"), "coverage", [
            {**r, "guided_scenario_link": r["incident_type"] in linked} for r in rows])
    add("storage-vendors", "coverage", p["storage_reference"],
        dependencies=("discovery-storage",))
    add("facilities-power", "coverage", [
        {"incident_type": row[0], "signal": row[3], "state": "GUIDED_MODEL_AVAILABLE",
         "scenario_module": "scenario-" + row[0].lower().replace("_", "-")}
        for row in sorted(v3.FACILITIES_SCENARIOS)],
        dependencies=tuple("scenario-" + row[0].lower().replace("_", "-")
                           for row in v3.FACILITIES_SCENARIOS))
    storage_rows = [r for r in v3.SCENARIOS if r[0].startswith(("SAN_", "NAS_", "OBJECT_"))]
    storage_ids = {row[0] for row in storage_rows}
    canonical_storage = {row["canonical_incident_type"] for row in p["storage_reference"]["incidents"]}
    require(storage_ids == canonical_storage, "storage guided coverage mismatch")
    add("storage-guided", "coverage", [
        {"incident_type": row[0], "signal": row[3], "state": "GUIDED_MODEL_AVAILABLE",
         "scenario_module": "scenario-" + row[0].lower().replace("_", "-")}
        for row in sorted(storage_rows)],
        dependencies=tuple("scenario-" + row[0].lower().replace("_", "-") for row in storage_rows))
    add("seed-base", "configuration", {"application": "empty disposable LAB database"},
        ("v3-spike/kit/poc-seed.sql",))
    for library, suffix in ((v2, "expanded"), (v3, "datacenter")):
        seed = "seed-" + suffix
        add(seed, "configuration", {"application": "existing LAB seed flow"},
            (f"v3-spike/kit/poc-seed-{suffix}.sql",),
            ("seed-expanded",) if suffix == "datacenter" else ("seed-base",))
        by_id = {r["scenario_id"]: r for r in links[library.VERSION]}
        for scenario_id, definition in sorted(library.BY_ID.items()):
            row = by_id[scenario_id]
            data = {"campaign": library.VERSION, "definition": definition, "link": row,
                    "submission": "/api/v1/ingest/create"}
            if library is v3 and scenario_id in v3.SCENARIO_MESSAGES:
                data["messages"] = dict(zip(("log","event"), v3.SCENARIO_MESSAGES[scenario_id]))
            add("scenario-" + scenario_id.lower().replace("_", "-"), "guided-scenario",
                data, dependencies=(seed,))
    for row in legacy.describe():
        add("legacy-" + row["scenario_id"].lower().replace("_", "-"), "campaign-scenario",
            {"campaign": legacy.VERSION, "definition": row}, dependencies=("seed-base",))
    add("novashop-stack", "configuration",
        {"installer_state": "EXISTING_SWARM_LAB_CONFIG_REQUIRES_RESOLVED_IMAGE_REFERENCES",
         "binaries_included": False, "deploy_authorized": False},
        (NOVA + "stack.yml", "v3-spike/kit/poc-seed-novashop.sql"), ("seed-base",))
    stack = result["novashop-stack"]["configuration"][NOVA + "stack.yml"]
    images = dict(re.findall(r"^  ([a-z0-9-]+):\n    image: ([^\s]+)$", stack, re.M))
    require(set(images) == set(NOVA_IMAGES) | {"s3-latency"}
            and images["s3-latency"] == images["api"], "unsupported stack image topology")
    for component, image in sorted(images.items()):
        alias = "api" if component == "s3-latency" else component
        stack = stack.replace(f"  {component}:\n    image: {image}\n",
                              f"  {component}:\n    image: @IMAGE_{alias}@\n", 1)
    result["novashop-stack"]["configuration"][NOVA + "stack.yml"] = stack
    for component in sorted(NOVA_IMAGES):
        image = images[component]
        add("novashop-service-" + component, "external-image-reference",
            {"image": image, "source": "project-image" if component == "api" else "upstream-registry",
             "resolution_required": True, "binaries_included": False, "deploy_authorized": False},
            tuple(NOVA + p for p in NOVA_CONFIGS.get(component, ())), ("novashop-stack",))
    for row in nova_catalog():
        require(row["resource"].startswith("novashop-"), "unknown NovaShop resource")
        add("scenario-" + row["scenario_id"].lower().replace("_", "-"), "instrumented-scenario",
            row, dependencies=("novashop-service-" + row["resource"][len("novashop-"):],
                               "novashop-service-prometheus", "novashop-service-blackbox"))
    return result


def blob(root, raw, media):
    require(len(raw) <= MAX, "oversize blob")
    sha = digest(raw)
    (root / "blobs/sha256" / sha[7:]).write_bytes(raw)
    return {"mediaType": media, "digest": sha, "size": len(raw)}


def build(out, source=ROOT):
    rows = modules(source)
    out.mkdir()
    (out / "blobs/sha256").mkdir(parents=True)
    (out / "oci-layout").write_bytes(encode({"imageLayoutVersion": "1.0.0"}))
    empty = blob(out, b"{}", EMPTY)
    descriptors = []
    for name, row in sorted(rows.items()):
        layer = blob(out, encode(row), LAYER)
        manifest = blob(out, encode({"schemaVersion": 2, "mediaType": MANIFEST,
                                     "artifactType": ARTIFACT, "config": empty,
                                     "layers": [layer]}), MANIFEST)
        descriptors.append({**manifest, "artifactType": ARTIFACT,
                            "annotations": {"org.opencontainers.image.ref.name": name}})
    (out / "index.json").write_bytes(encode({"schemaVersion": 2, "manifests": descriptors}))
    return validate(out)


def validate(root, *, payloads=None):
    """Validate identities, fences and dependency closure; never unpack or run config."""
    require(root.is_dir() and not root.is_symlink(), "invalid layout")
    require({p.name for p in root.iterdir()} == {"oci-layout", "index.json", "blobs"},
            "unexpected layout entry")
    require(json.loads(read_text(root, "oci-layout")) == {"imageLayoutVersion": "1.0.0"},
            "invalid OCI layout")
    index = json.loads(read_text(root, "index.json"))
    require(index["schemaVersion"] == 2 and isinstance(index["manifests"], list)
            and 0 < len(index["manifests"]) <= 512, "invalid OCI index")
    seen = set()

    def read(desc, media):
        sha = desc["digest"]
        require(desc["mediaType"] == media and re.fullmatch(r"sha256:[0-9a-f]{64}", sha),
                "invalid descriptor")
        raw = read_text(root, "blobs/sha256/" + sha[7:]).encode()
        # Generated JSON is canonical and never contains literal CRLF.
        require(len(raw) == desc["size"] and digest(raw) == sha, "blob integrity failure")
        seen.add(sha[7:])
        return json.loads(raw)

    rows = {}
    for desc in index["manifests"]:
        name = desc["annotations"]["org.opencontainers.image.ref.name"]
        require(MODULE.fullmatch(name) and name not in rows and desc["artifactType"] == ARTIFACT,
                "invalid module identity")
        manifest = read(desc, MANIFEST)
        require(manifest["artifactType"] == ARTIFACT and manifest["schemaVersion"] == 2
                and len(manifest["layers"]) == 1, "invalid module manifest")
        require(read(manifest["config"], EMPTY) == {}, "nonempty config")
        row = read(manifest["layers"][0], LAYER)
        require(row["schema"] == ARTIFACT and row["module"] == name
                and row["requires_enterprise"] == BASE
                and row["requires_services"] == BASE_SERVICES
                and all(row.get(k) is v if isinstance(v, bool) else row.get(k) == v
                        for k, v in FENCES.items()), "invalid module contract")
        deps = row["requires_modules"]
        require(isinstance(deps, list) and all(isinstance(d, str) and MODULE.fullmatch(d) for d in deps)
                and len(deps) == len(set(deps)), "invalid dependencies")
        if payloads is not None:
            payloads[name] = row
        rows[name] = {"digest": desc["digest"], "requires": row["requires_modules"],
                      "kind": row["kind"]}
    require(rows, "empty add-on")
    require({p.name for p in (root / "blobs").iterdir()} == {"sha256"}
            and {p.name for p in (root / "blobs/sha256").iterdir()} == seen,
            "unexpected blob inventory")
    for name in rows:
        closure(name, rows)
    return rows


def closure(name, rows, visiting=()):
    require(name in rows and name not in visiting, "missing or cyclic dependency")
    result = set()
    for dep in rows[name]["requires"]:
        result.add(dep)
        result.update(closure(dep, rows, (*visiting, name)))
    return result


def plan(old, new):
    """Content diff plus dependent requalification; do not restart Enterprise."""
    added = set(new) - set(old)
    removed = set(old) - set(new)
    changed = {n for n in set(new) & set(old) if new[n]["digest"] != old[n]["digest"]}
    impacted = {n for n in new if closure(n, new) & (added | changed)}
    return {"added": sorted(added), "removed": sorted(removed), "changed": sorted(changed),
            "requalify": sorted(added | changed | impacted),
            "unchanged": sorted(set(new) - added - changed),
            "enterprise_restart": False, "apply_authorized": False, **FENCES}


def render_novashop(layout, lock, out):
    """Render config from a verified add-on and externally resolved image references.

    No Docker, shell, network, apt, or deployment action is performed.
    """
    payloads = {}
    validate(layout, payloads=payloads)
    require(set(lock) == set(NOVA_IMAGES), "all eight resolved images required")
    stack = payloads["novashop-stack"]["configuration"][NOVA + "stack.yml"]
    files = {}
    for component, ref in sorted(lock.items()):
        require(isinstance(ref, str) and re.fullmatch(
            r"[a-z0-9][a-z0-9._:/-]*@sha256:[0-9a-f]{64}", ref), "digest-pinned image required")
        row = payloads["novashop-service-" + component]
        # An upstream digest lock must refer to the declared repository, not a substitute.
        expected = row["data"]["image"].rsplit(":", 1)[0]
        allowed = {expected}
        if component == "api" and expected == "novashop-api":
            allowed.add(NOVA_LAB_API_REPOSITORY)
        require(ref.split("@", 1)[0] in allowed, "image repository mismatch")
        token = "@IMAGE_" + component + "@"
        require(stack.count(token) == (2 if component == "api" else 1), "unexpected stack marker")
        stack = stack.replace(token, ref)
        for name in NOVA_CONFIGS.get(component, ()):
            files[name] = row["configuration"][NOVA + name]
    require("@IMAGE_" not in stack, "unresolved stack marker")
    files["stack.yml"] = stack
    files["poc-seed-novashop.sql"] = payloads["novashop-stack"]["configuration"]["v3-spike/kit/poc-seed-novashop.sql"]
    out.mkdir()
    for name, config in sorted(files.items()):
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(config, encoding="utf-8")
    return {"files": {name: digest(raw.encode()) for name, raw in sorted(files.items())},
            "image_lock": lock, "deployment_authorized": False, **FENCES}


def bom_plan(old, new):
    """Compare exact image manifests from the existing nine-service LAB BOM."""
    def refs(bom):
        require(bom["classification"] == "DISPOSABLE_POC_IMAGE_BOM"
                and bom["production_authorized"] is False
                and set(bom["images"]) == set(BASE_SERVICES), "unsupported Enterprise LAB BOM")
        result = {}
        for service, row in bom["images"].items():
            sha = row["manifest_digest"]
            require(re.fullmatch(r"sha256:[0-9a-f]{64}", sha)
                    and row["reference"].endswith("@" + sha)
                    and (row["os"], row["architecture"]) == ("linux", "amd64"),
                    "unresolved or incompatible image")
            result[service] = sha
        return result

    before, after = refs(old), refs(new)
    changed = sorted(name for name in after if after[name] != before[name])
    return {"changed": changed, "unchanged": sorted(set(after) - set(changed)),
            "image_updates": {name: {"from": before[name], "to": after[name]} for name in changed},
            "compatibility_requalification_required": bool(changed),
            "apply_authorized": False, **FENCES}


def operator_catalog(layout):
    """Project verified OCI metadata only; never expose scenario answers or execute."""
    rows = validate(layout)
    categories = {
        "instrumented-scenario": "instrumented",
        "guided-scenario": "guided",
        "campaign-scenario": "historical",
        "qualification": "qualification",
        "coverage": "coverage",
    }
    entries = []
    for name, row in sorted(rows.items()):
        if row["kind"] not in categories:
            continue
        entries.append({"module": name, "digest": row["digest"],
                        "category": categories[row["kind"]],
                        "requires_modules": sorted(closure(name, rows)),
                        "qualification_state": "NOT_ATTESTED",
                        "execution_authorized": False})
    return {"schema": "aiops.demo.operator-catalog.v1", "entries": entries,
            "module_count": len(rows), **FENCES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("out", type=Path)
    p = sub.add_parser("plan")
    p.add_argument("old", type=Path)
    p.add_argument("new", type=Path)
    r = sub.add_parser("render-novashop")
    r.add_argument("layout", type=Path)
    r.add_argument("lock", type=Path)
    r.add_argument("out", type=Path)
    bp = sub.add_parser("plan-bom")
    bp.add_argument("old", type=Path)
    bp.add_argument("new", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("layout", type=Path)
    c = sub.add_parser("catalog")
    c.add_argument("layout", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        result = build(args.out.absolute())
    elif args.command == "catalog":
        result = operator_catalog(args.layout.absolute())
    elif args.command == "verify":
        result = validate(args.layout.absolute())
    elif args.command == "render-novashop":
        result = render_novashop(args.layout.absolute(), json.loads(args.lock.read_text()), args.out.absolute())
    elif args.command == "plan-bom":
        result = bom_plan(json.loads(args.old.read_text()), json.loads(args.new.read_text()))
    else:
        result = plan(validate(args.old.absolute()), validate(args.new.absolute()))
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
