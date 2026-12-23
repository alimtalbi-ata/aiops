"""Stage the two authenticated E32 LAB ZIPs without downloading or installing."""
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

from full_enterprise_producer_pins import NAMES, read_json, require, verify, verify_qualified_gamma_oci, verify_keep_producer, verify_expanded_keep_producer

COMPONENT = re.compile(r"[A-Za-z0-9._-]{1,128}")
META_LIMIT = 256 * 1024**2
OCI_LIMIT = 12 * 1024**3


def extract(source, dest, *, oci):
    limit = OCI_LIMIT if oci else META_LIMIT
    with zipfile.ZipFile(source) as archive:
        members = archive.infolist()
        require(0 < len(members) <= 5000 and sum(i.file_size for i in members) <= limit,
                "ZIP size or inventory")
        files = set()
        names = set()
        validated = []
        for member in members:
            raw = member.filename
            is_dir = member.is_dir()
            bits = tuple((raw[:-1] if is_dir else raw).split("/"))
            require(all(part not in (".", "..") and COMPONENT.fullmatch(part) for part in bits)
                    and bits not in names and raw == member.orig_filename and not member.flag_bits & 1,
                    "invalid ZIP path or duplicate member")
            typ = stat.S_IFMT(member.external_attr >> 16)
            require(typ in (0, stat.S_IFDIR if is_dir else stat.S_IFREG), "ZIP special file")
            if oci:
                require(bits == ("content.tar",) and not is_dir and len(members) == 1,
                        "unexpected OCI member")
            else:
                require(bits[0] in ("proof", "bundle") and (len(bits) > 1 or is_dir),
                        "unexpected metadata member")
            require((member.file_size == 0) if is_dir else (0 <= member.file_size <= limit),
                    "ZIP member size")
            names.add(bits)
            if not is_dir:
                files.add(bits)
            validated.append((member, bits, is_dir))
        require(all(not any(bits[:n] in files for n in range(1, len(bits))) for bits in names),
                "ZIP file reused as directory")
        if not oci:
            require({("proof", "auth", "manifest.json"), ("proof", "auth", "manifest.sig"),
                     ("proof", "auth", "public.der"), ("proof", "receipt.json"),
                     ("bundle", "full-enterprise-bom.json"),
                     ("bundle", "enterprise-console-bom.json"), ("bundle", "business-addon-bom.json"),
                     ("bundle", "console-distribution-manifest.json")} <= files,
                    "incomplete metadata ZIP")
        dest.mkdir(mode=0o700)
        for member, bits, is_dir in validated:
            target = dest.joinpath(*bits)
            if is_dir:
                target.mkdir(mode=0o700, parents=True, exist_ok=True)
            else:
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with archive.open(member) as inp, target.open("xb") as out:
                    shutil.copyfileobj(inp, out, length=1024**2)


def stage(pins, run, listing, zip_dir, root, *, named_e17=False, retained=False, qualified_gamma=False, keep=False, expanded_keep_identity=None, expanded_keep_branch="lab/keep-gamma-oci-convergence-20261223"):
    root_stat = root.stat()
    require(root.resolve() == root and stat.S_ISDIR(root_stat.st_mode)
            and root_stat.st_uid == os.getuid() and stat.S_IMODE(root_stat.st_mode) == 0o700,
            "private absolute receiver root required")
    require(not qualified_gamma or not (named_e17 or retained or keep), "exclusive receiver profile")
    require(not keep or not (named_e17 or retained), "exclusive Keep profile")
    if expanded_keep_identity is not None:
        require(not (keep or qualified_gamma or named_e17 or retained), "exclusive expanded Keep profile")
        require(type(expanded_keep_identity) is tuple and len(expanded_keep_identity)==2, "reviewed identity")
        result = verify_expanded_keep_producer(pins, run, listing, reviewed_source=expanded_keep_identity[0], reviewed_run=expanded_keep_identity[1], reviewed_branch=expanded_keep_branch, zip_dir=zip_dir)
    elif keep:
        result = verify_keep_producer(pins, run, listing, zip_dir=zip_dir)
    elif qualified_gamma:
        result = verify_qualified_gamma_oci(pins, run, listing, zip_dir=zip_dir)
    else:
        result = verify(pins, run, listing, zip_dir=zip_dir, named_e17=named_e17,
                        retained=retained)
    return _stage_verified(zip_dir, root, result)


def _stage_verified(zip_dir, root, result):
    """Private extraction tail, reached only after an exact transport admission."""
    targets = ("receiver-inbox", "receiver-archive")
    require(all(not os.path.lexists(root / name) for name in targets), "receiver already staged")
    with tempfile.TemporaryDirectory(dir=root, prefix="e32-stage.") as tmp:
        parent = Path(tmp)
        for i, target in enumerate(targets):
            extract(zip_dir / (NAMES[i] + ".zip"), parent / target, oci=i == 1)
        for target in targets:
            (parent / target).rename(root / target)
    return result


def main():
    args=sys.argv[1:]
    expanded_keep_identity = None
    expanded_keep_branch = "lab/keep-gamma-oci-convergence-20261223"
    if len(args)>=3 and args[-3] in ("--expanded-keep", "--integration-keep"):
        if args[-3] == "--integration-keep":
            expanded_keep_branch = "integration/v3-enterprise-keep-learn-20261223"
        source, run_id = args[-2:]
        if not re.fullmatch(r"[a-f0-9]{40}",source) or not re.fullmatch(r"[1-9][0-9]{0,19}",run_id):
            raise SystemExit("INVALID_REVIEWED_KEEP_IDENTITY")
        expanded_keep_identity = (source,int(run_id))
        args=args[:-3]
    keep = bool(args and args[-1] == "--keep")
    if keep:
        args = args[:-1]
    qualified_gamma = bool(args and args[-1] == "--qualified-gamma")
    if qualified_gamma:
        args = args[:-1]
    retained = bool(args and args[-1] == "--retained")
    if retained:
        args = args[:-1]
    named_e17=bool(args and args[-1]=="--named-e17")
    if named_e17: args=args[:-1]
    if len(args)!=5:
        raise SystemExit("usage: full_enterprise_receiver_stage.py PINS RUN ARTIFACTS ZIP_DIR ROOT [--expanded-keep SOURCE RUN | --integration-keep SOURCE RUN | --keep | --qualified-gamma | --named-e17 [--retained]]")
    os.umask(0o077)
    try:
        values = [read_json(Path(path)) for path in args[:3]]
        result = stage(*values,*(Path(path) for path in args[3:]),named_e17=named_e17, retained=retained, qualified_gamma=qualified_gamma, keep=keep, expanded_keep_identity=expanded_keep_identity, expanded_keep_branch=expanded_keep_branch)
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile, NotImplementedError):
        raise SystemExit("FULL_ENTERPRISE_RECEIVER_STAGING_REJECTED") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
