"""Recheck the downloaded source LAB archive. No runtime execution."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_client_autonomy import audit, read_archive, self_test

START = "capacity-start-proof.json"
AI = "capacity-real-ai.json"
BACK = "capacity-real-ai-readback.json"
OPTIONS = dict(require_worker_history=True, require_detection=True, require_navigation=True)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify(files):
    s = files[START]
    a = s["autonomy"]
    restart = a["post_action_stack_restart"]
    require(s["resume_replay_refused"] is s["activation_replay_refused"] is True, "replay")
    require(restart["existing_images_preserved"] is restart["credentials_preserved"] is True
            and restart["target_owner_attached"] is restart["production_authorized"] is False
            and restart["services_healthy"] == restart["containers_preserved"] == 9
            and restart["actions_submitted"] == 0, "restart")
    require(a["oci_distribution_qualified"] is False and a["readback_without_inference_or_submission"] is True,
            "scope")
    rows = {}
    for case in files[AI]["cases"]:
        family = case["incident_type"]
        run = case["original_run_id"]
        rb, = [v for v in files[BACK]["cases"] if v["run_id"] == run]
        require(rb["learned"] is True and rb["incident_type"] == family
                and all(rb[k] == case["learn"][k] for k in ("case_id", "case_sha256")), "Learn")
        m = case["verification"]["measurements"]
        phases = ("baseline", "fault", "after")
        before, fault, after = [datetime.fromisoformat(m[k]["at"]) for k in phases]
        require(before < fault < after and len({m[k]["t"] for k in phases}) == 1
                and all(m[k]["p"] == k for k in phases)
                and m["after"]["a"] == case["receipt_sha256"] == rb["receipt_sha256"], "timeline")
        require(m["baseline"]["m"] == m["after"]["m"] != m["fault"]["m"], "recovery")
        rows[family] = dict(run=run, fault_to_after_s=(after-fault).total_seconds(),
                            observations=[m[k]["m"] for k in phases])
    require(set(rows) == {"CPU_SATURATION", "DB_CONNECTION_SATURATION", "DISK_CAPACITY"}, "families")
    return rows


def main():
    pin, = [p for p in json.loads(Path("pins.json").read_text()) if p["id"] == 17068311416]
    path = Path(sys.argv[1]) / "17068311416.zip"
    import hashlib
    require("sha256:"+hashlib.sha256(path.read_bytes()).hexdigest() == pin["digest"], "digest")
    files = read_archive(path)
    expected = files.pop("capacity-client-audit.json")
    expected.pop("archive_sha256")  # Inner CI ZIP, different packaging from uploaded artifact.
    report = audit(files, pin["head"], **OPTIONS)
    report["mutations_rejected"] = self_test(files, pin["head"], **OPTIONS)
    require(report == expected and report["l4_ready"] is False, "CI mismatch")
    rows = verify(files)
    probes = [
        (START, "resume_replay_refused", False, "replay"),
        (START, "autonomy.post_action_stack_restart.existing_images_preserved", False, "restart"),
        (START, "autonomy.oci_distribution_qualified", True, "scope"),
        (AI, "cases.0.learn.case_sha256", "0"*64, "Learn"),
        (AI, "cases.0.verification.measurements.after.t", "foreign", "timeline"),
        (AI, "cases.0.verification.measurements.after.m", {}, "recovery"),
    ]
    for name, field, value, reason in probes:
        changed = deepcopy(files)
        obj = changed[name]
        *keys, key = field.split(".")
        for part in keys:
            obj = obj[int(part) if isinstance(obj, list) else part]
        obj[key] = value
        try:
            verify(changed)
        except ValueError as exc:
            require(str(exc) == reason, "unexpected rejection")
        else:
            raise ValueError("mutation accepted: "+field)
    print(json.dumps(dict(metrics=report, families=rows, extra_rejected=len(probes)), indent=2))


if __name__ == "__main__":
    main()
