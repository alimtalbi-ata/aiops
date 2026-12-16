"""Read the pinned originals only. Evidence consistency never grants L4."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

PINS = json.loads(Path(__file__).with_name("pins.json").read_text())
CENTRAL = "138bb53b75fbc7a50d7a7df72713743ea9f41c6f"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(root, name):
    pin = PINS[name]
    path = root / (name+".zip")
    check(sha(path.read_bytes()) == pin["sha256"], name+" ZIP digest")
    with zipfile.ZipFile(path) as z:
        check(len(set(z.namelist())) == len(z.namelist()) and z.testzip() is None, name+" CRC")
        return {k:z.read(k) for k in z.namelist() if not k.endswith("/")}


def audit(root):
    data = {k:read(root,k) for k in PINS}
    def obj(key, suffix):
        raw, = [v for k,v in data[key].items() if k.endswith(suffix)]
        return json.loads(raw)
    central_png = 0
    bound = 0
    for name in ("16689254675","16689363901","16689558276"):
        check(PINS[name]["head"] == CENTRAL, "foreign CENTRAL capture set")
        for path,raw in data[name].items():
            if path.endswith(".png"):
                check(raw.startswith(b"\x89PNG\r\n\x1a\n"), "invalid PNG")
                central_png += 1
            if path.endswith("/manifest.json"):
                m = json.loads(raw)
                check(m["source_sha"] == CENTRAL and m["production_authorized"] is False
                      and m["result"] == "PASS" and m["classification"].startswith("FIXTURE_BROWSER_"),
                      "browser scope")
                for c in m["captures"]:
                    image = data[name][path.rsplit("/",1)[0]+"/"+c["file"]]
                    check(sha(image)==c["sha256"] and len(image)==c["bytes"], "capture changed")
                    bound += 1
    check((central_png,bound)==(25,18), "CENTRAL evidence count")
    g = obj("gamma","report.json")
    check(g["source_sha"]==PINS["gamma"]["head"] and g["tamper_rejected"] is True
          and g["unknown_run_cleared"] is True and g["production_authorized"] is False
          and g["new_actions"]==g["new_model_calls"]==g["browser_requests_after_load"]==0,
          "historical scope")
    check({c["file"] for c in g["captures"]} ==
          {f"gamma-{kind}-{w}.png" for kind in ("proof","s3","redis") for w in (1440,1920)},
          "missing Learn view")
    for c in g["captures"]:
        check(sha(data["gamma"][c["file"]])==c["sha256"],"Learn capture changed")
    check(data["gamma"]["learn-index.json"]==data["ci"]["learn-index.json"], "Learn projection changed")
    cases = obj("ci","learn-index.json")["cases"]
    check({r["incident_type"] for r in cases}=={"NOVASHOP_S3_DOWN","NOVASHOP_REDIS_DOWN"}
          and len({r[k] for r in cases for k in ("source_run_id","comparison_run_id")})==4
          and all(r["historical_only"] is True and r["operational_decision"]=="DENY"
                  and r["action_authorized"] is False for r in cases), "Learn binding")
    r = obj("restart","technical-restart.json")
    cold = obj("restart","full-receiver-proof/receipt.json")
    tech = obj("restart","/containers.json")
    business = obj("restart","/business-startup.json")["services"]
    images = obj("restart","/cold-images.json")
    check(r["receiver_sha"]==PINS["restart"]["head"] and r["source_sha"]==cold["source_sha"]
          and r["receiver_daemon"]==cold["receiver_daemon"]!=cold["producer_daemon"]
          and cold["images"]==cold["restored_manifests"]==len(images)==24
          and cold["signature_verified"] is True and cold["sbom_verified"] is True
          and cold["product_build"] is False, "cold transport")
    check(len(tech)==13 and len(business)==6 and sorted(tech)==r["restarted_services"]
          and len({c["container_id"] for c in (tech|business).values()})==19
          and all(v["image_id"]==images[k]["engine_image_id"] for k,v in (tech|business).items()),
          "service images")
    check(r["before_sha256"]==r["after_sha256"] and r["postgres_before"]!=r["postgres_after"]
          and all(r[k] is False for k in ("reseeded","backup_restore_qualified","production_authorized")),
          "restart scope")
    failed = obj("evidence","e32-persisted.json")
    check(failed["source_sha"]=="63606ba994a23940bdbc22999018bbef0d156262" and
          failed["result"]=="INCOMPLETE" and len(failed["cases"])==4 and failed["reviews"]==3
          and "incomplete validated model pair" in failed["cases"][0]["error"], "baseline not reproduced")
    cache = obj("cache","e32-persisted.json")
    check(cache["source_sha"]==PINS["cache"]["head"] and cache["integrated_qualified"] is False
          and cache["worker_executions"]==cache["policy_action_admissions"]==0
          and cache["result"]=="CACHE_PAIR_OBSERVED_ONLY", "isolated cache scope")
    case, = cache["cases"]
    calls = case["record"]["assessment"]["invocations"]
    check([c["role"] for c in calls]==["ANALYST","CRITIC"] and all(c["status"]=="VALIDATED" for c in calls)
          and case["policy_preflight"]["operational_decision"]=="DENY", "pair or policy")
    check(b"Ran 8 tests" in data["b"]["escalation.log"] and data["b"]["escalation.log"].strip().endswith(b"OK"),"escalation")
    return dict(verdict="HOLD", central=CENTRAL, verified_zips=len(data),
                central_png=central_png, central_png_with_manifest=bound,
                separate_gamma_png=len(g["captures"]), separate_cache_tokens=sum(c["total_tokens"] for c in calls),
                separate_restart_services=len(tech), backup_restore_qualified=False, production_authorized=False)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,sort_keys=True))
