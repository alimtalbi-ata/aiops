"""D: recompute source campaign KPIs and compare against the earlier OCI delivery."""
from datetime import datetime
import json
from pathlib import Path
import statistics
import sys
import zipfile
from audit import require, sha, validate
from audit_journey import BASE, check_restore
from check_learn_handoff import exercise, verify_current
sys.path.insert(0, str(BASE.parent))
from audit_client_autonomy import read_archive, audit, self_test


def main(folder):
    pins = json.loads((BASE / "capacity-kpi-pins.json").read_text())
    source, = [p for p in pins if p["id"] == 17092180376]
    installed = [p for p in pins if p["id"] != source["id"]]
    result = validate(folder, installed)
    files, = [s["files"] for s in result["sets"] if "files" in s]
    with zipfile.ZipFile(folder / "17089601905.zip") as z:
        def read(name):
            path, = [n for n in z.namelist() if n.endswith("/full-receiver-proof/"+name+".json")]
            return json.loads(z.read(path))
        cold, ui, pg = map(read, ("receipt","gamma-ux/report","gamma-postgres-restore"))
        rows = check_restore(pg, cold, ui, read("cold-images")["postgres"]["engine_image_id"], installed[0]["head"])
    path = folder / "17092180376.zip"
    require("sha256:"+sha(path.read_bytes()) == source["digest"], "source ZIP")
    evidence = read_archive(path)
    options = dict(require_worker_history=True, require_detection=True, require_navigation=True)
    head = source["head"]
    metrics = audit(evidence, head, **options)
    metrics["mutations_rejected"] = self_test(evidence, head, **options)
    expected = evidence["capacity-client-audit.json"].copy()
    expected.pop("archive_sha256")
    require(metrics == expected, "source report mismatch")
    campaign = evidence["capacity-real-ai.json"]
    exercise(campaign)
    memory = verify_current(campaign, head)
    require(memory == evidence["capacity-memory.json"], "memory mismatch")
    timings = []
    for case in campaign["cases"]:
        phases = case["verification"]["measurements"]
        fault, after = [phases[k]["at"] for k in ("fault","after")]
        delta = datetime.fromisoformat(after)-datetime.fromisoformat(fault)
        us = (delta.days*86400+delta.seconds)*1000000+delta.microseconds
        require(us > 0, "time order")
        units = (us+5000)//10000
        timings.append(dict(family=case["incident_type"], run=case["original_run_id"],
                            fault=fault, after=after, microseconds=us,
                            display=f"{units//100},{units%100:02d}"))
    require(statistics.median(r["microseconds"] for r in timings)/1000000 ==
            metrics["median_fault_to_after_s"], "median mismatch")
    current = {name:sha((BASE.parents[1]/"vertical"/name).read_bytes())
               for name in ("operator.html","operator.css")}
    differences = sorted(k for k in current if current[k] != files[k])
    report = dict(oci_receiver=pg["receiver_sha"], oci_rows=rows, measurements=timings,
                  metrics=metrics, learn_rejected=memory["memory_rejected"], ui=current,
                  different_from_oci=differences, runtime_reexecuted=False, l4="HOLD")
    Path("kpi.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    if "--require-installed" in sys.argv:
        require(not differences, "capacity UI not installed on reviewed OCI")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
