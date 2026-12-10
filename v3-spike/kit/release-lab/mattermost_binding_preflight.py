"""Read-only local binding checks for the existing real Mattermost callback."""
import argparse
import json
import os
from pathlib import Path
import stat
from runtime_payload import read_regular, json_unique, require

def inspect(root):
    uid = os.getuid()
    st = root.lstat()
    require(uid != 0 and root.resolve() == root and stat.S_ISDIR(st.st_mode)
            and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o700,
            "private LAB binding directory required")
    require({p.name for p in root.iterdir()} == {"binding.json", "gamma.sock"},
            "unexpected binding inventory")
    binding = root / "binding.json"
    st = binding.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid == uid
            and stat.S_IMODE(st.st_mode) == 0o600, "private binding file required")
    doc = json_unique(read_regular(binding, 8192))
    require(isinstance(doc, dict) and all(isinstance(doc.get(k), str)
            and 0 < len(doc[k]) <= 512 and doc[k].strip() == doc[k]
            for k in ("token", "channel_id")), "invalid binding contract")
    st = (root / "gamma.sock").lstat()
    require(stat.S_ISSOCK(st.st_mode) and st.st_uid == uid
            and not st.st_mode & 0o007, "private Unix socket required")
    return {"classification": "V3_MATTERMOST_BINDING_PREFLIGHT_ONLY",
            "binding_shape_valid": True, "local_socket_present": True,
            "relay_authenticated": False, "runtime_qualified": False,
            "production_authorized": False}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binding", type=Path)
    try:
        print(json.dumps(inspect(p.parse_args().binding.absolute()), sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit("V3_MATTERMOST_BINDING_REJECTED: " + type(error).__name__) from None
