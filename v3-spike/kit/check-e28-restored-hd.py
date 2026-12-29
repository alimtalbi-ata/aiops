"""Read-only E28 Chromium from disposable restored autonomy journals."""
from contextlib import ExitStack, closing, contextmanager
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from enterprise_clock import EnterpriseClock
from enterprise_context import digest
from http_demo import server
from rca_preview import measured_recovery_comparison

QA = Path(__file__).resolve().parents[1] / "qa"


def restore(source, root, mutate=None):
    """Use a new private destination for every inspection and mutation."""
    root.mkdir(mode=0o700)
    clock = EnterpriseClock(root)
    with closing(source.connect()) as original, closing(clock.connect()) as copy, copy:
        original.backup(copy)
        if mutate is not None:
            mutate(copy)
        assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    return EnterpriseClock.open_historical(root)


def change_learn(db, run, field, value):
    [(old_id, text)] = db.execute(
        "SELECT case_id,payload FROM measured_resolution_memory WHERE source_run_id=?", (run,)
    ).fetchall()
    case = json.loads(text)
    case[field] = value
    case["case_id"] = "LEARN-" + digest({
        name: item for name, item in case.items() if name not in ("case_id", "learned_at")
    })
    db.execute("UPDATE measured_resolution_memory SET case_id=?,payload=?,payload_hash=? WHERE case_id=?",
               (case["case_id"], json.dumps(case), digest(case), old_id))


def change_verdict(db, run, measurements):
    [(text,)] = db.execute("SELECT payload FROM autonomous_verification WHERE run_id=?", (run,)).fetchall()
    receipt = json.loads(text)
    receipt.update(status="NOT_RECOVERED", measurements=measurements)
    [(text,)] = db.execute("SELECT payload FROM autonomous_dispatch WHERE run_id=?", (run,)).fetchall()
    dispatch = json.loads(text)
    dispatch.update(state="NOT_RECOVERED", verification_sha256=digest(receipt))
    db.execute("UPDATE autonomous_verification SET payload=? WHERE run_id=?", (json.dumps(receipt), run))
    db.execute("UPDATE autonomous_dispatch SET payload=?,payload_hash=? WHERE run_id=?",
               (json.dumps(dispatch), digest(dispatch), run))


def fixtures(positive_clock, negative_clock, positive, negative, dest):
    p, n = positive["verification"], negative["verification"]
    run = p["original_run_id"]
    assert p["status"] == "RECOVERED" and n["status"] == "NOT_RECOVERED"
    assert n["measurements"]["within_baseline_tolerance"] is False
    assert len({report[key] for report in (p, n) for key in ("original_run_id", "comparison_run_id")}) == 4
    # Keep the trigger of the positive source Run. Copying another Run's
    # baseline/incident would fail Verify itself before checking Learn binding.
    trigger = p["measurements"]
    verdict_measurements = measured_recovery_comparison(
        trigger["baseline_ms"], trigger["incident_ms"], trigger["incident_ms"]
    )
    assert verdict_measurements["within_baseline_tolerance"] is False
    assert all(verdict_measurements[key] == trigger[key] for key in ("baseline_ms", "incident_ms"))
    return [
        restore(positive_clock, dest / "positive"),
        restore(negative_clock, dest / "negative"),
        restore(negative_clock, dest / "partial", lambda db: db.execute(
            "DELETE FROM autonomous_verification WHERE run_id=?", (n["original_run_id"],)
        )),
        restore(positive_clock, dest / "pair", lambda db: change_learn(
            db, run, "comparison_run_id", n["comparison_run_id"]
        )),
        restore(positive_clock, dest / "verdict", lambda db: change_verdict(db, run, verdict_measurements)),
        restore(positive_clock, dest / "measurement", lambda db: change_learn(
            db, run, "measurements", {**p["measurements"], "recovery_ms": p["measurements"]["recovery_ms"] + 1}
        )),
    ]


@contextmanager
def gamma(clock, token, run):
    before = clock.path.read_bytes()
    with server(core_config=(18110, token, run), context_config=(18111, 18112, "NODE-CI-ROOT", ""),
                enterprise_clock=clock) as http:
        assert http.server_port not in (7770, 7777, 7790)
        thread = Thread(target=http.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}"
        finally:
            http.shutdown()
            thread.join(5)
    assert clock.path.read_bytes() == before


def main():
    if (os.getuid() != 1000 or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE") != "E17_DISPOSABLE_LAB_V1"
            or not re.fullmatch(r"[a-f0-9]{40}", os.environ.get("E28_SOURCE_SHA", ""))):
        raise SystemExit("disposable E28 browser only")
    positive, negative = json.load(sys.stdin)
    root = Path("/verify-audit")
    pos_clock = EnterpriseClock.open_historical(root / "autonomous" / "temporal-e17")
    neg_clock = EnterpriseClock.open_historical(root / "autonomous-negative" / "temporal-e17")
    smoke = runpy.run_path(str(Path(__file__).with_name("poc-e17-product-worker-smoke.py")))

    class ReadOnlyRelay(smoke["Relay"]):
        def do_POST(self):
            self.reply(405, b'{"policy":"DENY"}')

    with TemporaryDirectory() as work, ExitStack() as stack:
        dest = Path(work)
        journal_paths = (pos_clock.path, neg_clock.path)
        before = [path.read_bytes() for path in journal_paths]
        clocks = fixtures(pos_clock, neg_clock, positive, negative, dest)
        run = positive["verification"]["original_run_id"]
        sys.path.insert(0, str(QA))
        from check_fixture_set import check_fixture_set
        check_fixture_set([dest / name for name in ("positive", "pair", "verdict", "measurement")], run)

        for port in (18110, 18111, 18112):
            stack.enter_context(smoke["serve"](("127.0.0.1", port), ReadOnlyRelay))
        origins = [stack.enter_context(gamma(clock, smoke["TOKEN"], run)) for clock in clocks]
        reports = [dest / "positive.json", dest / "negative.json"]
        for path, report in zip(reports, (positive, negative), strict=True):
            path.write_text(json.dumps(report))
        cmd = [sys.executable, str(QA / "check_autonomous_verify_hd.py"), *origins[:3], *map(str, reports)]
        for origin in origins[3:]:
            cmd.extend(("--conflicting-origin", origin))
        browser_env = {name: os.environ[name] for name in
                       ("HOME", "PATH", "PLAYWRIGHT_BROWSERS_PATH", "PYTHONDONTWRITEBYTECODE")
                       if name in os.environ}
        # Keep browser checkpoints in the job log and reserve stdout for the JSON receipt.
        subprocess.run(cmd, check=True, timeout=165, env=browser_env, stdout=sys.stderr)
        assert [path.read_bytes() for path in journal_paths] == before
    print(json.dumps({"result":"PASS","source_sha":os.environ["E28_SOURCE_SHA"],"viewport":[1920,1080],
                      "cases":6,"distinct_conflicts":3,"operational_decision":"DENY",
                      "production_authorized":False},sort_keys=True))


if __name__ == "__main__":
    main()
