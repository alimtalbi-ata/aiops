"""Summarize existing physical NovaShop receipts without claiming Enterprise ingestion.

Read-only: no network, Docker, credentials, or service mutations.
"""
import argparse
import hashlib
import json
from pathlib import Path

def summarize(redis, s3):
    if redis.get("classification") != "NOVASHOP_PHYSICAL_LAB_CAMPAIGN":
        raise ValueError("foreign Redis campaign")
    if s3.get("classification") != "NOVASHOP_S3_PHYSICAL_LAB":
        raise ValueError("foreign S3 campaign")
    for name, row in (("redis", redis), ("s3", s3)):
        if row.get("production_authorized") is not False:
            raise ValueError(name + " unsafe production authority")
        if row.get("aiops_verify_attested") is not False:
            raise ValueError(name + " unexpected Verify claim")
        if not isinstance(row.get("before"), dict) or not isinstance(row.get("during"), dict) or not isinstance(row.get("after"), dict):
            raise ValueError(name + " incomplete physical lifecycle")
    redis_before = redis["before"].get("redis")
    redis_during = redis["during"].get("redis")
    redis_after = redis["after"].get("redis")
    if not all(isinstance(x, dict) for x in (redis_before, redis_during, redis_after)):
        raise ValueError("Redis missing measured lifecycle")
    if tuple(x.get("triggered") for x in (redis_before, redis_during, redis_after)) != (False, True, False):
        raise ValueError("Redis fault/recovery transition not observed")
    if s3["during"].get("observation", {}).get("triggered") is not True:
        raise ValueError("S3 outage not observed")
    if s3["after"].get("observation", {}).get("triggered") is not False:
        raise ValueError("S3 recovery not observed")
    during_media = s3["during"].get("media")
    if not isinstance(during_media, list) or len(during_media) != 3 or any(
            not isinstance(item, dict) or item.get("status") != 503 for item in during_media):
        raise ValueError("S3 media HTTP 503 outage not observed")
    for phase in ("before", "after"):
        media = s3[phase].get("media")
        if not isinstance(media, list) or len(media) != 3 or any(not isinstance(x, dict) or x.get("status") != 200 for x in media):
            raise ValueError("S3 baseline/recovery media not healthy")
    if s3.get("persistent_objects") != "VERIFIED_SHA256":
        raise ValueError("S3 persistence not verified")
    if not isinstance(redis["during"].get("redis"), dict) or not isinstance(s3["during"].get("observation"), dict):
        raise ValueError("missing measured dependency observation")
    def digest(row):
        return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    publication = redis.get("publication")
    # A physical campaign may contain an existing publisher receipt; it is not
    # equivalent to independent Enterprise API readback or GAMMA evidence.
    return {"classification": "DEMO_PHYSICAL_RECEIPTS_INDEX",
            "redis_sha256": digest(redis), "s3_sha256": digest(s3),
            "redis_publication_reported": isinstance(publication, dict),
            "s3_publication_reported": False,
            "enterprise_readback_qualified": False,
            "gamma_readback_qualified": False,
            "production_authorized": False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("redis", type=Path)
    parser.add_argument("s3", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(json.loads(args.redis.read_text()), json.loads(args.s3.read_text())), sort_keys=True))

if __name__ == "__main__":
    main()
