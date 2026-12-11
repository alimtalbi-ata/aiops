"""Read-only V2 transport gate for the one already observed successful producer."""
import argparse
import hashlib
import json
from pathlib import Path
from full_enterprise_producer_pins import NAMES, _verify_for_exact_producer, check_zip, read_json, require

IDENTITY = ("8fd050c67ed059822dc1efcad6e01b79d519ace1", 48757664463,
            "archive/v3-oci-named-gamma-status-producer-v2-20261211")
PINS_SHA256 = "5c6306cdf50ca3bc16cd79bbac6dc0d993057887108a17d05c5daae52c8b44c3"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pins", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("artifacts", type=Path)
    opts = parser.add_mutually_exclusive_group()
    opts.add_argument("--support-zip", type=Path)
    opts.add_argument("--zip-dir", type=Path)
    args = parser.parse_args()
    try:
        # Hash once and parse those same bytes; never follow a run ID from inputs.
        with args.pins.open("rb") as f:
            raw = f.read(65536)
        require(hashlib.sha256(raw).hexdigest() == PINS_SHA256, "changed V2 pins")
        pins = json.loads(raw)
        run, artifacts = read_json(args.run), read_json(args.artifacts)
        require(run.get("workflow_id") == 445877760, "wrong producer workflow")
        record = _verify_for_exact_producer(pins, run, artifacts, IDENTITY, zip_dir=args.zip_dir)
        if args.support_zip is not None:
            check_zip(args.support_zip, pins["artifacts"][NAMES[0]])
            record["stage"] = "SUPPORT_ZIP_BYTES_VERIFIED_ONLY"
        print(json.dumps(record, sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("GAMMA_STATUS_V2_TRANSPORT_REJECTED") from None


if __name__ == "__main__":
    main()
