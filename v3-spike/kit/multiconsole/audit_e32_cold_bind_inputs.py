"""Offline regression for the E32 receiver's signed bind input normalization."""
import argparse
import ast
import hashlib
import json
import stat
import tempfile
import zipfile
from pathlib import Path

import yaml


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compile_segment(source):
    tree = ast.parse(source)
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    index = next(i for i, n in enumerate(main.body)
                 if isinstance(n, ast.Assign) and len(n.targets) == 1
                 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "bind_inputs")
    assignment, loop = main.body[index:index + 2]
    require(isinstance(loop, ast.For) and isinstance(loop.iter, ast.Name)
            and loop.iter.id == "bind_inputs", "receiver bind segment changed")
    return ast.literal_eval(assignment.value), compile(ast.Module([assignment, loop], []), "receiver-bind", "exec")


def audit(source, proof_zip):
    names, code = compile_segment(source)
    with zipfile.ZipFile(proof_zip) as bundle_zip:
        require(len(bundle_zip.namelist()) == len(set(bundle_zip.namelist())), "duplicate archive entry")
        signed = json.loads(bundle_zip.read("bundle/console-distribution-manifest.json"))["files"]
        raw = {name: bundle_zip.read("bundle/" + name) for name in names}
        roles = {}
        for yaml_name in ("compose.yml", "compose.consoles.yml"):
            compose = yaml.safe_load(bundle_zip.read("bundle/" + yaml_name))
            for role, service in compose["services"].items():
                for bind in service.get("volumes", []):
                    if isinstance(bind, str) and bind.startswith("./"):
                        source, _, mode = bind.split(":", 2)
                        require(mode == "ro", "writable compose bind")
                        roles.setdefault(role, set()).add(source[2:])
                    elif isinstance(bind, dict) and bind.get("type") == "bind":
                        require(bind.get("read_only") is True
                                and bind["source"].startswith("./"), "unsupported compose bind")
                        roles.setdefault(role, set()).add(bind["source"][2:])
        require(len(names) == len(set(names))
                and set(names) == set().union(*roles.values()), "not exactly the signed compose binds")
        require(all(sha(data) == signed[name] for name, data in raw.items()), "original signed bind hash")
    for mode in ("original", "altered", "unlisted"):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            expected = dict(signed)
            for name, data in raw.items():
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o600)
            unrelated = folder / "private.txt"
            unrelated.write_text("test-only")
            unrelated.chmod(0o600)
            selected = folder / names[0]
            if mode == "altered":
                selected.write_bytes(selected.read_bytes() + b"\n")
            if mode == "unlisted":
                del expected[names[0]]
            env = dict(bundle=folder, actual=expected, require=require,
                       digest=lambda p: "sha256:" + sha(p.read_bytes()))
            try:
                exec(code, env)
            except ValueError as exc:
                require(mode != "original" and str(exc) == "signed bind input"
                        and stat.S_IMODE(selected.stat().st_mode) == 0o600,
                        "unexpected denial or chmod")
            else:
                require(mode == "original", "incorrect signed bind accepted")
                require(all(stat.S_IMODE((folder / n).stat().st_mode) == 0o644
                            and (folder / n).read_bytes() == raw[n] for n in names),
                        "changed signed bytes or wrong mode")
            require(stat.S_IMODE(unrelated.stat().st_mode) == 0o600, "changed unrelated permissions")
    return {"read_only_signed_binds": len(names), "services": sorted(roles),
            "cases": ["original", "altered refused", "unlisted refused"],
            "scope": "offline signed metadata input, no Docker or runtime"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receiver", type=Path)
    parser.add_argument("signed_metadata_zip", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.receiver.read_text(), args.signed_metadata_zip), sort_keys=True))
