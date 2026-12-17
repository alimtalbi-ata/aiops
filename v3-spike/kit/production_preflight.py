"""Operator preflight for an explicitly selected production deployment.

This is a non-mutating readiness check. It never starts containers, contacts
services, authorizes a Worker action or prints the deployment secret.
Usage: python production_preflight.py /secure/path/profile.json
"""
import json
import os
from pathlib import Path
import sys
from production_profile import ProductionProfileError, validate_production_profile

def inspect_profile(path):
    path=Path(path)
    if not path.is_file() or path.is_symlink():
        raise ProductionProfileError("regular configuration file required")
    if os.name=="posix" and path.stat().st_mode & 0o077:
        raise ProductionProfileError("configuration permissions must exclude group and other")
    if path.stat().st_size>16384:
        raise ProductionProfileError("configuration exceeds maximum size")
    try:
        config=json.loads(path.read_text(encoding="utf-8"))
    except (OSError,UnicodeError,ValueError) as exc:
        raise ProductionProfileError("unreadable configuration") from exc
    return validate_production_profile(config)

def main(argv):
    if len(argv)!=2:
        print("usage: production_preflight.py PROFILE_JSON",file=sys.stderr)
        return 2
    try:
        result=inspect_profile(argv[1])
    except (ProductionProfileError,OSError) as exc:
        # Never echo the supplied secret or the full malformed configuration.
        print("production preflight failed: "+str(exc),file=sys.stderr)
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0

if __name__=="__main__":
    raise SystemExit(main(sys.argv))
