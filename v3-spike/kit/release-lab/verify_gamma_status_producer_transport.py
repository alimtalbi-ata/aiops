"""Verify the exact new GAMMA producer's metadata and optionally the original ZIPs."""
import argparse
import json
from pathlib import Path
from full_enterprise_producer_pins import read_json, verify_gamma_status_producer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pins",type=Path)
    parser.add_argument("run",type=Path)
    parser.add_argument("artifacts",type=Path)
    parser.add_argument("--reviewed-run",type=int,required=True)
    parser.add_argument("--zip-dir",type=Path)
    args=parser.parse_args()
    try:
        result=verify_gamma_status_producer(read_json(args.pins),read_json(args.run),
            read_json(args.artifacts),reviewed_run=args.reviewed_run,zip_dir=args.zip_dir)
        print(json.dumps(result,sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError):
        raise SystemExit("GAMMA_STATUS_PRODUCER_TRANSPORT_REJECTED") from None


if __name__=="__main__":
    main()
