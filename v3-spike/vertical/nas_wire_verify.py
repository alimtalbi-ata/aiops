"""Historical NAS wire observation, never post-Worker Verify or an authority."""
import hashlib
import json
import re
from datetime import datetime

SOURCE = "lab-nas-wire-archive"
# Bind to the existing related storage context, not a modeled NAS asset.
ROOT = "NODE-CI-ENT-STORAGE-LYO"
KIND = "NAS_PROTOCOL_UNAVAILABLE"
FIXTURE = "4ae5beef945efd3e9456edce7a6a4d0d001afab95ae2d4bb0ff38d3efe8651f6"
RUN = r"RUN-[A-F0-9]{16}"
SHA = r"[a-f0-9]{64}"
PHASES = ("baseline", "fault", "still_down", "recovered")
PROFILES = {"ontap-nas", "flashblade", "powerscale"}
PROTOCOLS = ("nfs", "smb")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def match(pattern, value):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def stamp(value):
    require(match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", value), "invalid wire timestamp")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate(meta, samples):
    require(set(meta) == {"r", "i", "v", "p", "f"} and match(RUN, meta["r"])
            and match(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", meta["i"])
            and meta["v"] in PROFILES and meta["p"] in PROTOCOLS and meta["f"] == FIXTURE, "invalid NAS identity")
    require(len(samples) == 4, "incomplete wire phases")
    times = []
    for idx, row in enumerate(samples):
        require(set(row) == {"n", "r", "a", "m", "s", "w"} and type(row["n"]) is int and row["n"] == idx
                and type(row["r"]) is int and row["r"] == (1, 2, 3, 3)[idx]
                and match(SHA, row["m"]) and match(SHA, row["s"]), "foreign wire phase")
        times.append(stamp(row["a"]))
        wire = row["w"]
        require(type(wire) is list and len(wire) == 2 and all(type(x) is bool for x in wire), "invalid wire samples")
        target = PROTOCOLS.index(meta["p"])
        require(wire[1-target] is True and (idx != 0 or wire[target]) and (idx != 1 or not wire[target]), "invalid baseline or fault")
    require(all(a < b for a,b in zip(times,times[1:]))
            and (times[-1]-times[0]).total_seconds() <= 600, "wire observations out of order")
    return ["RECOVERED" if s["w"][PROTOCOLS.index(meta["p"])] else "NOT_RECOVERED" for s in samples[2:]]


def archive_rows(records):
    """Project trusted CI wire receipts; never accept an operator-submitted verdict."""
    require(type(records) is list and len(records) == 4, "four wire receipts required")
    a = records[0]
    meta = {"r":a["sim_run_id"], "i":a["simulator_instance"], "v":a["profile"], "p":a["protocol"], "f":FIXTURE}
    samples = []
    for idx, rec in enumerate(records):
        require(rec["schema"] == "aiops-nas-wire-lab/v1" and rec["phase"] == PHASES[idx]
                and rec["target"] == "lab-nas-share-01"
                and [rec[k] for k in ("sim_run_id","simulator_instance","profile","protocol")] == [meta[k] for k in ("r","i","v","p")]
                and all(rec[k] is False for k in ("core_written","evidence_written","canonical_verify_written",
                                                  "vendor_appliance_qualified","production_authorized")), "foreign NAS receipt")
        require(set(rec["wire"]) == set(PROTOCOLS), "wire protocol inventory")
        for p in PROTOCOLS:
            entry = rec["wire"][p]
            require(set(entry) == {"available","file_sha256"} and type(entry["available"]) is bool
                    and entry["file_sha256"] == (FIXTURE if entry["available"] else None), "invalid wire bytes")
        samples.append({"n":idx, "r":rec["revision"], "a":rec["observed_at"],
                        "m":rec["simulated_input_sha256"],"s":rec["simulated_receipt_sha256"],
                        "w":[rec["wire"][p]["available"] for p in PROTOCOLS]})
    validate(meta,samples)
    h = digest([meta,samples])
    rows = []
    for idx, part in enumerate([meta,*samples]):
        # The content hash and record key are protected by normalization and readback.
        msg = canonical(part)
        require(len(msg)<=256, "NAS archive message too large")
        t = samples[max(0,idx-1)]["a"]
        rows.append({"id":f"nas-wire-{h[:32]}-{idx}", "kind":"event", "source":SOURCE,
                     "resource":ROOT, "tenant":"synthetic-demo", "synthetic":True,
                     "severity":"critical" if idx==2 else "warning",
                     "enterprise":{"asset_id":ROOT, "occurred_at":t[:19]+"Z", "message":msg}})
    return rows, h


def read_archive(rows, root):
    require(root==ROOT and len(rows)==5, "invalid NAS archive inventory")
    records, ids, times = {}, {}, {}
    for row in rows:
        sig = row["signal"]
        require(set(sig)=={"event_id","source","sha256","enterprise"} and sig["source"]=="event:"+SOURCE
                and match(SHA,sig["sha256"]), "foreign NAS evidence")
        ent = sig["enterprise"]
        require(set(ent)=={"asset_id","occurred_at","message"} and ent["asset_id"]==ROOT
                and 0<len(ent["message"])<=256, "foreign NAS target")
        part=json.loads(ent["message"])
        require(type(part) is dict and canonical(part)==ent["message"], "noncanonical NAS evidence")
        idx=part["n"]+1 if type(part.get("n")) is int and 0<=part["n"]<4 else 0
        require(idx not in records, "duplicate NAS phase")
        records[idx], ids[idx], times[idx] = part, sig["event_id"], ent["occurred_at"]
    require(set(records)==set(range(5)), "incomplete NAS archive")
    meta,*samples=[records[i] for i in range(5)]
    verdicts=validate(meta,samples)
    h=digest([meta,samples])
    for idx in records:
        require(ids[idx]==f"nas-wire-{h[:32]}-{idx}"
                and times[idx]==samples[max(0,idx-1)]["a"][:19]+"Z", "NAS archive changed")
    return {"incident_type":KIND, "measurement_classification":"HISTORICAL_NAS_WIRE_LAB",
            "relationship":"RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE",
            "receipt_sha256":h, "sim_run_id":meta["r"], "profile":meta["v"], "protocol":meta["p"],
            "timeline":[{"phase":PHASES[s["n"]],"revision":s["r"],"observed_at":s["a"],
                         "nfs_available":s["w"][0],"smb_available":s["w"][1]} for s in samples],
            "component_verdict":verdicts[-1], "prior_verification":verdicts[0], "fixture_sha256":meta["f"]}
