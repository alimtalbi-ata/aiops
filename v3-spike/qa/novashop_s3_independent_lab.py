"""One disposable Swarm fault. Check independent S3/PG samples through Core and Evidence.
No model, Policy admission, Worker, Verify, or Learn. The test restores its own service.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from novashop_lab import collect
from novashop_redis_campaign import preflight, catalog_probe
from novashop_s3_admission import LiveS3Owner, require
from novashop_s3_campaign import checked_service, scale, wait_state, wait_media, probe, KEYS
from novashop_s3_evidence import EvidencePublisher
from novashop_s3_preaction import identity, prepare
from novashop_s3_review import prepare as prepare_review, RESERVE_NS
from novashop_twin_campaign import port


def main():
    require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted")
    require(os.getenv("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops")
    preflight()
    cp, ep = port("core", 810), port("evidence", 812)
    token = os.environ["V3_LAB_TOKEN"]
    dest = Path(os.environ["RUNNER_TEMP"]) / "novashop-e34" / "independent.json"
    baseline = {"target": identity(checked_service()), "s3": wait_state("NOVASHOP_S3_DOWN", False)}
    require(baseline["target"]["replicas"] == 1)
    sid = baseline["target"]["service_id"]
    healthy = wait_media(200)
    report = dict(source_sha=os.environ["GITHUB_SHA"], classification="E34_INDEPENDENT_SAMPLE_LAB",
                  result="INCOMPLETE", production_authorized=False, operational_decision="DENY",
                  action_owner="LAB_TEST_CLEANUP", baseline=baseline, before=healthy, polls=[])

    def save():
        dest.write_text(json.dumps(report, sort_keys=True, indent=2)+"\n")

    def read_fault():
        before = identity(checked_service())
        require(before["service_id"] == sid and before["replicas"] == 0)
        with ThreadPoolExecutor(max_workers=3) as pool:
            media = list(pool.map(lambda key: probe(key,503)[0], KEYS))
        s3 = collect("NOVASHOP_S3_DOWN")
        pg = collect("NOVASHOP_POSTGRES_DOWN")
        row = prepare(baseline["target"], before, s3, pg, media, identity(checked_service()), now=int(time.time()))
        report["polls"].append({key: row[key] for key in ("s3","postgres","observation_sha256")})
        return row

    save()
    started = time.monotonic_ns()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            scale(sid, 0)
            wait_state("NOVASHOP_S3_DOWN", True, timeout=40)
            wait_media(503, timeout=30)
            owner = LiveS3Owner(read_fault)
            deadline = owner.deadline()
            def connect():
                return sqlite3.connect(Path(tmp)/"publication.sqlite", timeout=2)
            pub = EvidencePublisher(owner, baseline, connect, cp, token, ep)
            snapshot = prepare_review(owner, pub)
            require(pub.read_exact() == snapshot)
            report["snapshot"] = snapshot
            for key in ("s3", "postgres"):
                first = snapshot["observations"]["FAULT"][key]
                second = snapshot["observations"]["REFRESH"][key]
                require(first["observed_at"] < second["oldest_sample_at"] <= second["observed_at"])
            require(owner.deadline() == deadline)
            now = time.monotonic_ns()
            report["remaining_ms"] = (deadline-now)//1_000_000
            report["fault_to_readback_ms"] = (now-started)//1_000_000
            require(deadline-now >= RESERVE_NS)
        finally:
            scale(sid, 1)
            save()
            report["restored"] = wait_state("NOVASHOP_S3_DOWN", False)
            after = wait_media(200)
            report["after"] = after
            require([(x["key"],x["sha256"]) for x in healthy] == [(x["key"],x["sha256"]) for x in after])
            catalog_probe()
            save()
        report["result"] = "PASS"
        save()
        from novashop_e34_gamma_live_provider import live_readback
        callback = live_readback(pub, report)
        require(callback(snapshot["run"]["run_id"]) == report)
        require(pub.read_exact() == snapshot)
        import sys
        vertical = str(Path(__file__).resolve().parents[1] / "vertical")
        if vertical not in sys.path:
            sys.path.insert(0, vertical)
        from http_demo import server as gamma_server
        gamma = gamma_server(port=0, e34_readback=callback)
        try:
            from threading import Thread
            from urllib.request import urlopen
            worker = Thread(target=gamma.serve_forever, daemon=True)
            worker.start()
            try:
                url = "http://127.0.0.1:%d/api/v1/e34/measured-run/%s" % (gamma.server_port, snapshot["run"]["run_id"])
                with urlopen(url, timeout=5) as response:
                    require(response.status == 200 and json.load(response) == report)
                if os.environ.get("E34_GAMMA_BROWSER_CAPTURE") == "1":
                    from e34_gamma_live_http_dom import collect as capture_gamma
                    capture_dir = Path(os.environ["RUNNER_TEMP"]) / "novashop-e34"
                    page_url = "http://127.0.0.1:%d/e34/measured?run=%s" % (
                        gamma.server_port, snapshot["run"]["run_id"])
                    audit = capture_gamma(page_url, url, snapshot["run"]["run_id"],
                                          capture_dir, report["source_sha"], "#run-id",
                                          s3_receipt=dest)
                    require(audit["live_service_readback"] is True
                            and audit["run_id"] == snapshot["run"]["run_id"])
            finally:
                gamma.shutdown()
                worker.join(timeout=5)
        finally:
            gamma.server_close()
        print("S3 and PostgreSQL independent samples, Core readback and operator cleanup verified",
              snapshot["run"]["run_id"], report["fault_to_readback_ms"], "ms")


if __name__ == "__main__":
    main()
