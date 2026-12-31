"""Activate verified OCI add-on configuration in an isolated LAB store, never run it."""
import argparse
import base64
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile

import demo_addon as a

SCHEMA = "aiops-v3-addon-config-store/v1"
SHA = re.compile(r"sha256:[0-9a-f]{64}")
NONE = "NONE"


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path, raw):
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".staging-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def read(path):
    a.require(path.is_file() and not path.is_symlink() and path.resolve() == path.absolute()
              and path.stat().st_size <= a.MAX, "invalid store file")
    return path.read_bytes()


def sha_name(sha):
    a.require(isinstance(sha, str) and SHA.fullmatch(sha), "invalid digest")
    return sha[7:]


def stored(folder, sha):
    raw = read(folder / sha_name(sha))
    a.require(a.digest(raw) == sha, "cached object integrity failure")
    return raw


def put(folder, raw):
    sha = a.digest(raw)
    path = folder / sha_name(sha)
    if path.exists() or path.is_symlink():
        a.require(stored(folder, sha) == raw, "cached object mismatch")
        return sha, False
    atomic_write(path, raw)
    return sha, True


@contextmanager
def locked(root, *, initialize=False):
    a.require(root.is_absolute() and root.resolve() == root, "store must be an absolute non-symlink path")
    if initialize and not root.exists():
        root.mkdir(mode=0o700)
        (root / "objects").mkdir(mode=0o700)
        (root / "indexes").mkdir(mode=0o700)
        atomic_write(root / "state.json", a.encode({"schema": SCHEMA, "active": NONE, "history": []}))
    a.require(root.is_dir() and root.stat().st_uid == os.getuid()
              and root.stat().st_mode & 0o077 == 0, "private owned LAB store required")
    a.require({p.name for p in root.iterdir() if not p.name.startswith(".staging-")} <= {"objects", "indexes", "state.json", ".lock"},
              "unexpected store entries")
    for folder in ("objects", "indexes"):
        p = root / folder
        a.require(p.is_dir() and not p.is_symlink(), "invalid store directory")
    fd = os.open(root / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        state = json.loads(read(root / "state.json"))
        a.require(set(state) == {"schema", "active", "history"} and state["schema"] == SCHEMA
                  and isinstance(state["history"], list) and len(state["history"]) <= 512,
                  "invalid store state")
        history = state["history"]
        a.require(all(isinstance(x, str) and SHA.fullmatch(x) for x in history)
                  and len(history) == len(set(history))
                  and (state["active"] in history or state["active"] == NONE and not history),
                  "invalid active history")
        yield state
    finally:
        os.close(fd)


@contextmanager
def verified_layout(root, sha):
    """Reconstruct only the referenced OCI objects, validating all before use."""
    a.require(sha != NONE, "no active configuration")
    raw = stored(root / "indexes", sha)
    index = json.loads(raw)
    with tempfile.TemporaryDirectory() as temp:
        layout = Path(temp)
        objects = layout / "blobs/sha256"
        objects.mkdir(parents=True)
        (layout / "oci-layout").write_bytes(a.encode({"imageLayoutVersion": "1.0.0"}))
        (layout / "index.json").write_bytes(raw)
        for desc in index["manifests"]:
            manifest_sha = desc["digest"]
            manifest = stored(root / "objects", manifest_sha)
            (objects / sha_name(manifest_sha)).write_bytes(manifest)
            data = json.loads(manifest)
            for ref in [data["config"], *data["layers"]]:
                ref_sha = ref["digest"]
                (objects / sha_name(ref_sha)).write_bytes(stored(root / "objects", ref_sha))
        rows = a.validate(layout)
        yield layout, rows


def snapshot(root, sha):
    if sha == NONE:
        return {}
    with verified_layout(root, sha) as (_, rows):
        return rows


def render_active(root, lock, out, expected):
    a.require(out.is_absolute() and out.resolve() == out, "output must be an absolute non-symlink path")
    a.require(root != out and root not in out.parents and out not in root.parents,
              "output and store must be separate")
    with locked(root) as state:
        a.require(state["active"] == expected, "stale active digest")
        with verified_layout(root, expected) as (layout, _):
            return {"active": expected, **a.render_novashop(layout, lock, out)}


def gamma_active(root, expected, *, resources=False):
    """Verify installed bytes against the current host without consulting loose NOC files."""
    assets, contract = a.gamma_contract()
    with locked(root) as state:
        a.require(state["active"] == expected, "stale active digest")
        with verified_layout(root, expected) as (layout, _):
            payloads = {}
            a.validate(layout, payloads=payloads)
    studio = payloads.get("gamma-studio", {})
    names = {a.gamma_module(url) for url in assets}
    a.require(studio.get("kind") == "gamma-interface" and studio.get("data") == contract
              and studio.get("requires_modules") == sorted(names)
              and {k for k in payloads if k.startswith("gamma-")} == names | {"gamma-studio"},
              "GAMMA host or module set mismatch")
    encoded = {}
    for url, sha in assets.items():
        row = payloads[a.gamma_module(url)]
        data = row["data"]
        a.require(row["kind"] == "gamma-resource" and not row["requires_modules"]
                  and data["url"] == url and data["sha256"] == sha, "NOC binding mismatch")
        raw = base64.b64decode(data["base64"], validate=True)
        a.require(a.digest(raw) == "sha256:" + sha, "installed NOC hash mismatch")
        if url.startswith("/noc/"):
            board = json.loads(raw)
            a.require(board["uid"] == Path(url).stem and board["panels"], "invalid Grafana board")
        encoded[url] = data["base64"]
    result = {"schema": "aiops.gamma.assets.v1", "active": expected, "readback": "PASS",
              "asset_count": len(encoded), "boards": sum(k.startswith("/noc/") for k in encoded),
              **contract, **a.FENCES}
    if resources:
        result["resources"] = encoded
    return result


def catalog_active(root, expected):
    """Read the exact active LAB revision under the existing store lock."""
    with locked(root) as state:
        a.require(state["active"] == expected, "stale active digest")
        with verified_layout(root, expected) as (layout, _):
            return {"active": expected, **a.operator_catalog(layout)}


def sre_active(root, expected, enterprise):
    """Compare the active Kubernetes dependencies to a read-only Enterprise checkout."""
    sources = {}
    for path in ("v3-spike/vertical/enterprise_catalog_v2.py", "v3-spike/kit/poc-seed.sql",
                 "v3-spike/kit/poc-seed-expanded.sql"):
        local = a.read_text(a.ROOT, path)
        a.require(a.read_text(enterprise, path) == local, "Enterprise source mismatch: " + path)
        sources[path] = a.digest(local.encode())
    trusted = a.modules()
    from enterprise_catalog_v2 import EDGES
    scenarios = ["scenario-k8s-capacity", "scenario-pod-crash-loop"]
    edge = [trusted[name]["data"]["definition"][1] for name in reversed(scenarios)] + ["requires"]
    a.require(edge in EDGES, "missing Kubernetes Twin edge")
    with locked(root) as state:
        a.require(state["active"] == expected != NONE, "stale active digest")
        with verified_layout(root, expected) as (layout, _):
            payloads = {}
            rows = a.validate(layout, payloads=payloads)
            required = set(scenarios) | {"seed-base", "seed-expanded"}
            for name in sorted(required):
                a.require(a.encode(payloads.get(name)) == a.encode(trusted[name]),
                          "incompatible Kubernetes module: " + name)
            return {"active": expected, "campaign": "SRE_K8S", "sources": sources,
                    "modules": {name: rows[name]["digest"] for name in sorted(required)},
                    "twin_edge": edge, "runtime_started": False, "inference_performed": False,
                    "execution_authorized": False, **a.FENCES}


def datacenter_active(root, expected):
    """Match the active OCI definitions and seed chain to the trusted LAB sources."""
    trusted = a.modules()
    from enterprise_datacenter_scenarios import SCENARIOS
    with locked(root) as state:
        a.require(state["active"] == expected != NONE, "stale active digest")
        with verified_layout(root, expected) as (layout, _):
            payloads = {}
            rows = a.validate(layout, payloads=payloads)
            cases = {}
            for ident, *_ in SCENARIOS:
                name = "scenario-" + ident.lower().replace("_", "-")
                a.require(a.encode(payloads.get(name)) == a.encode(trusted[name]),
                          "incompatible Datacenter module: " + name)
                cases[ident] = {"module": name, "digest": rows[name]["digest"]}
            seeds = {}
            for name in ("seed-base", "seed-expanded", "seed-datacenter"):
                a.require(a.encode(payloads.get(name)) == a.encode(trusted[name]),
                          "incompatible Datacenter seed: " + name)
                seeds[name] = rows[name]["digest"]
            return {"active": expected, "seeds": seeds, "cases": cases, **a.FENCES}


def receipt(before, after, prior, active, copied):
    return {**a.plan(before, after), "previous": prior, "active": active,
            "new_cached_objects": copied, "configuration_active": True,
            "runtime_started": False, "deployment_authorized": False,
            "enterprise_restart": False}


def switch(root, state, target, before, after, copied):
    prior = state["active"]
    if prior != target:
        history = state["history"]
        if target not in history:
            a.require(len(history) < 512, "history capacity reached")
            history = [*history, target]
        atomic_write(root / "state.json", a.encode({"schema": SCHEMA,
                     "active": target, "history": history}))
    return receipt(before, after, prior, target, copied)


def install(layout, root, expected, environment, *, release_check=False):
    a.require(environment == "LAB", "LAB only")
    a.require(root != layout and root not in layout.parents and layout not in root.parents,
              "layout and store must be separate")
    desired = a.validate(layout)
    index = read(layout / "index.json")
    target = a.digest(index)
    with locked(root, initialize=expected == NONE) as state:
        a.require(state["active"] == expected, "stale active digest")
        before = snapshot(root, expected)
        copied = 0
        # The source was validated; check byte identities again during transfer.
        for path in sorted((layout / "blobs/sha256").iterdir()):
            raw = read(path)
            a.require(a.digest(raw) == "sha256:" + path.name, "source changed during transfer")
            _, created = put(root / "objects", raw)
            copied += int(created)
        put(root / "indexes", index)
        after = snapshot(root, target)
        a.require(after == desired, "source changed during transfer")
        if not release_check:
            return switch(root, state, target, before, after, copied)
        # Compare against this checkout, never execute anything from the candidate.
        trusted = a.modules()
        with verified_layout(root, target) as (verified, _):
            payloads = {}
            a.validate(verified, payloads=payloads)
            a.require(set(payloads) == set(trusted), "release module set mismatch")
            for name in sorted(trusted):
                a.require(a.encode(payloads[name]) == a.encode(trusted[name]),
                          "release module mismatch: " + name)
        previous = read(root / "state.json")
        try:
            result = switch(root, state, target, before, after, copied)
            active = json.loads(read(root / "state.json"))
            a.require(active["active"] == target and target in active["history"]
                      and snapshot(root, target) == after, "activation readback failed")
        except BaseException:
            # Keep the exclusive lock until both pointer and history are restored.
            atomic_write(root / "state.json", previous)
            a.require(read(root / "state.json") == previous and snapshot(root, expected) == before,
                      "LAB rollback verification failed")
            raise
        return {**result, "release_modules_verified": len(trusted), "readback": "PASS"}


def rollback(root, target, expected, environment):
    a.require(environment == "LAB", "LAB only")
    with locked(root) as state:
        a.require(state["active"] == expected, "stale active digest")
        a.require(target in state["history"], "target was never activated")
        before, after = snapshot(root, expected), snapshot(root, target)
        return switch(root, state, target, before, after, 0)


def status(root):
    with locked(root) as state:
        rows = snapshot(root, state["active"])
        return {**state, "modules": rows, **a.FENCES, "runtime_started": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    i = sub.add_parser("install")
    i.add_argument("layout", type=Path)
    i.add_argument("store", type=Path)
    r = sub.add_parser("rollback")
    r.add_argument("store", type=Path)
    r.add_argument("target")
    for cmd in (i, r):
        cmd.add_argument("--expected", required=True)
        cmd.add_argument("--environment", required=True, choices=["LAB"])
    render = sub.add_parser("render-active")
    render.add_argument("store", type=Path)
    render.add_argument("lock", type=Path)
    render.add_argument("out", type=Path)
    render.add_argument("--expected", required=True)
    s = sub.add_parser("status")
    s.add_argument("store", type=Path)
    gamma = sub.add_parser("gamma-active")
    gamma.add_argument("store", type=Path)
    gamma.add_argument("--expected", required=True)
    gamma.add_argument("--resources", action="store_true")
    catalog = sub.add_parser("catalog-active")
    catalog.add_argument("store", type=Path)
    catalog.add_argument("--expected", required=True)
    sre = sub.add_parser("sre-active")
    sre.add_argument("store", type=Path)
    sre.add_argument("enterprise", type=Path)
    sre.add_argument("--expected", required=True)
    args = parser.parse_args()
    root = args.store.absolute()
    if args.command == "install":
        result = install(args.layout.absolute(), root, args.expected, args.environment, release_check=True)
    elif args.command == "rollback":
        result = rollback(root, args.target, args.expected, args.environment)
    elif args.command == "sre-active":
        result = sre_active(root, args.expected, args.enterprise.absolute())
    elif args.command == "gamma-active":
        result = gamma_active(root, args.expected, resources=args.resources)
    elif args.command == "catalog-active":
        result = catalog_active(root, args.expected)
    elif args.command == "render-active":
        result = render_active(root, json.loads(args.lock.read_text()), args.out.absolute(), args.expected)
    else:
        result = status(root)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
