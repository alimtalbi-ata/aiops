"""Read-only export of optional E32 Owner windows after native receiver checks."""
from calendar import timegm
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

PHASES=("baseline","incident","after")
IDENTITY=("source_sha","run_id","incident_id","target_id")
KIND="E32_LAB_VERIFY_MEASUREMENT_WINDOWS_ONLY"
NS=10**9


def check(ok):
    if not ok:
        raise ValueError("unverified E32 probe windows")


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def instant(value):
    check(type(value) is str)
    m=re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.(\d{9})Z",value,flags=re.ASCII)
    check(m is not None)
    return timegm(datetime.strptime(m[1],"%Y-%m-%dT%H:%M:%S").timetuple())*NS+int(m[2])


def export(owner, joined, source):
    check(type(owner) is dict and type(joined) is dict)
    side=owner.get("measurement_window_readback")
    if side is None:
        return None  # old compatible Owner images make no timestamp assertion
    check(type(side) is dict and set(side)=={"result","projection"})
    if side["result"] in ("NOT_AVAILABLE","NOT_MEASURED"):
        check(side["projection"] is None)
        return None
    check(side["result"]=="PASS" and owner.get("source_sha")==source==joined.get("source_sha")
          and owner.get("classification")=="V3_E32_INDEPENDENT_CACHE_OWNER_ONLY"
          and owner.get("production_authorized") is False
          and joined.get("classification")=="E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY"
          and joined.get("production_authorized") is False)
    p=side["projection"]
    check(type(p) is dict and set(p)=={"classification",*IDENTITY,"verify_record_sha256",
          "windows","continuous_series","production_authorized","projection_sha256"})
    check(p["classification"]==KIND and p["continuous_series"] is False
          and p["production_authorized"] is False
          and p["projection_sha256"]==digest({k:v for k,v in p.items() if k!="projection_sha256"})
          and all(p[k]==joined[k] for k in IDENTITY))
    for k,pattern in zip(IDENTITY,(r"[a-f0-9]{40}",r"RUN-[A-F0-9]{16}",
            r"INC-CI-INGEST-[a-f0-9]{32}",r"[a-f0-9]{32}")):
        check(type(p[k]) is str and re.fullmatch(pattern,p[k]) is not None)
    entry=owner["owner_verify"]
    check(entry["status"]=="MEASURED")
    envelope=entry["verification"]
    record=envelope["record"]
    check(digest(record)==envelope["record_sha256"]==p["verify_record_sha256"]
          ==joined["verify_record_sha256"] and record["production_authorized"] is False)
    verified=record["verification"]
    check(all(verified[k]==p[k] for k in IDENTITY if k!="source_sha")
          and verified["component_verdict"]==joined["component_verdict"]
          and verified["operational_decision"]=="DENY")
    samples=verified["measurements"]
    check(type(p["windows"]) is list and len(p["windows"])==3
          and set(samples)==set(joined["probe_successes"])==set(PHASES))
    prior=0
    used=set()
    for k,row in zip(PHASES,p["windows"]):
        check(type(row) is dict and set(row)=={"phase","started_at_utc","ended_at_utc",
                "attempts","successes","probe_sha256"} and row["phase"]==k)
        data=samples[k]
        pin=digest(data)
        check(pin not in used and row["probe_sha256"]==pin
              and type(row["attempts"]) is int and row["attempts"]==len(data["samples"])==5
              and type(row["successes"]) is int and 0<=row["successes"]<=5
              and row["successes"]==data["successes"]==joined["probe_successes"][k])
        used.add(pin)
        start,end=instant(row["started_at_utc"]),instant(row["ended_at_utc"])
        check(prior<=start<end and end-start<=60*NS+NS//10)
        prior=end
    return p


def read(path):
    def pairs(xs):
        result={}
        for k,v in xs:
            check(k not in result)
            result[k]=v
        return result
    with Path(path).open("rb") as f:
        data=f.read(262145)
    check(0<len(data)<=262144)
    return json.loads(data,object_pairs_hook=pairs)


def main(argv):
    owner,joined,source,dest=argv
    value=export(read(owner),read(joined),source)
    if value is None:
        print("E32_WINDOW_EXPORT_NOT_AVAILABLE")
        return
    with Path(dest).open("x",encoding="utf-8") as f:
        json.dump(value,f,sort_keys=True,allow_nan=False)
        f.write("\n")
    print("E32_WINDOW_EXPORT_PASS")


if __name__=="__main__":
    try:
        main(sys.argv[1:])
    except (ValueError,TypeError,KeyError,AttributeError,OSError,OverflowError,RecursionError):
        sys.exit("E32_WINDOW_EXPORT_REJECTED")
