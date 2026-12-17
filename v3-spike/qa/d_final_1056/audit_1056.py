"""Independent D checks of original PR 1056 archives. No service access."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

HEAD = "b81f7e2ab1968eccc98b7c3960c0804ba0dafa09"
DELIVERED = "de06c87f11141df7576528c5b012bfbfbf951c96"
CHECKOUTS = {HEAD: "406510de60fbf840f520ffc7d9812cab2e62fa2c",
             DELIVERED: "2e7a999231fa663037f78a249587cafaee4c44cd"}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def audit(folder, head):
    checkout = CHECKOUTS[head]
    pins = json.loads(Path(__file__).with_name("pr1056-pins.json").read_text())
    pins = [p for p in pins if p["head"] == head]
    check(len({p["id"] for p in pins}) == len(pins) == 9 and
          len({p["run"] for p in pins}) == 4, "archive inventory")
    for p in pins:
        path = folder / f'{p["id"]}.zip'
        check(p["head"] == head and "sha256:"+hashlib.sha256(path.read_bytes()).hexdigest() == p["digest"],
              "foreign artifact")
        with zipfile.ZipFile(path) as z:
            check(len(z.namelist()) == len(set(z.namelist())) and not z.testzip(), "zip integrity")
    def archive(prefix):
        item, = [p for p in pins if p["name"].startswith(prefix)]
        return zipfile.ZipFile(folder / f'{item["id"]}.zip')
    with archive("gamma-desktop-fixture-") as z:
        for size in ("1366x768", "1440x900", "1600x1000", "1920x1080"):
            for stage in ("catalog-context", "file", "diagnostic", "decision", "verification", "learn"):
                raw = z.read(f"gamma-{size}-{stage}.png")
                check(raw.startswith(b"\x89PNG\r\n\x1a\n") and
                      [int.from_bytes(raw[i:i+4],"big") for i in (16,20)] ==
                      list(map(int, size.split("x"))), "desktop dimensions")
    def read(z, name):
        return json.loads(z.read(name+".json"))
    with archive("v3-prepared-lab-kit") as z:
        summary = read(z,"three-install-report")
        check(summary["result"] == "PASS" and summary["installations"] == 3, "install summary")
        ids, volumes = set(), set()
        for i in range(1,4):
            r = read(z,f"install-{i}/install-report")
            check(r["slot"] == i and r["source_sha"] == checkout and r["result"] == "PASS"
                  and r["manifest_sha256"] == summary["manifest_sha256"]
                  and r["elapsed_seconds"] == summary["elapsed_seconds"][i-1]
                  and r["production_authorized"] is False, "install provenance")
            ids.update(r["container_ids"].values())
            volumes.update(r["volumes"])
        check(len(ids) == 27 and len(volumes) == 9, "install isolation")
        check(read(z,"forced-failure/failure-diagnostics")["result"] == "FAIL", "missing negative")
    with archive("v3-rootless-gamma-hitl") as z:
        bom = read(z,"image-bom")
        check(bom["source_sha"] == checkout and len(bom["images"]) == 9, "BOM identity")
        for key in ("boundary","gamma","gamma-audit"):
            check(read(z,key) == read(z,key+"-replay"), "replay drift")
        check({d["decision"] for d in read(z,"gamma")["decisions"]} == {"DENY","SIMULATE_ONLY"}
              and read(z,"gamma-audit")["count"] == 2, "HITL")
    trials = []
    with archive("v3-temporal-orchestration") as z:
        for suffix, name, status in (("", "recovered", "RECOVERED"),
                                     ("-not-recovered", "not-recovered", "NOT_RECOVERED")):
            prefix = "chromium-e17/"+name+"/"
            m = read(z,prefix+"manifest")
            e = read(z,"temporal-e17"+suffix)
            b = read(z,"temporal-e17"+suffix+"-gamma-browser")
            v = e["verification"]
            run = v["original_run_id"]
            check(b["original_run_id"] == e["workflow_id"] == run and
                  b["comparison_run_id"] == v["comparison_run_id"] != run and
                  e["action_receipt_sha256"] == v["action_receipt_sha256"] == b["action_receipt_sha256"],
                  "unbound E17")
            check(all(d["production_authorized"] is False and d["result"] == "PASS" for d in (m,e,b))
                  and m["source_sha"] == checkout and e["history_events"] == 11 and e["activities_completed"] == 1
                  and b["stale_response_rejected"] is b["read_only_http"] is b["catalogue_selection_without_typed_ids"] is True,
                  "E17 scope")
            check(b["verification"] == v["status"] == status and v["operational_decision"] == "DENY"
                  and v["causality_established"] is False, "E17 verdict")
            captures = m["captures"]
            check([c["stage"] for c in captures] == ["01-catalogue","02-context","03-verify","04-mismatched-run-denied"]
                  and [c["verdict"] for c in captures] == [None,None,status,"UNKNOWN"]
                  and [c["run_id"] for c in captures] == [None,run,run,run], "capture binding")
            for c in captures:
                raw = z.read(prefix+c["stage"]+".png")
                check(len(raw) == c["bytes"] and raw.startswith(b"\x89PNG\r\n\x1a\n")
                      and hashlib.sha256(raw).hexdigest() == c["sha256"], "changed capture")
            measures = v["measurements"]
            check((measures["recovery_ms"] <= measures["baseline_ms"]*measures["baseline_tolerance_multiplier"])
                  == (status == "RECOVERED"), "tolerance")
            check(measures["operational_decision"] == "DENY" and
                  measures["production_authorized"] is False and
                  measures["within_baseline_tolerance"] == (status == "RECOVERED") and
                  measures["incident_ms"] > measures["baseline_ms"] > 0 and
                  abs(measures["incident_ms"] - measures["recovery_ms"] -
                      measures["observed_reduction_ms"]) < 0.002, "measurement drift")
            trials.append(dict(run=run, status=status, measurements=measures))
        check(len({t["run"] for t in trials}) == 2, "duplicate trial")
        pg = read(z,"poc-restore-post-e17-proof")
        check(pg["source_sha"] == checkout and pg["source_unchanged"] is True and pg["source_snapshot_match"] == "PASS"
              and pg["tables"] == 17, "PostgreSQL")
    return dict(head=head, tested_merge=checkout, trials=trials, installs_s=summary["elapsed_seconds"],
                temporal_restore=pg["temporal_restore"], collector_restore=pg["collector_authority_restore"],
                production_authorized=False, l4="HOLD")


if __name__ == "__main__":
    print(json.dumps([audit(Path(sys.argv[1]), h) for h in CHECKOUTS], indent=2, sort_keys=True))

