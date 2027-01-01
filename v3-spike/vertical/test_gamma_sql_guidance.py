"""LAB regression on hypotheses and their supporting logs."""
import csv
import sys
import unittest

from enterprise_context import P, digest
from enterprise_correlation import preview
from ingestion_demo import ingest
from test_enterprise_correlation import row, T
from test_enterprise_datacenter_scenarios import graph


def log(key, asset, message, at=T):
    event = row(key, P+asset, at)
    event["kind"] = "log"
    event["enterprise"]["message"] = message
    return event


def campaign():
    twin = graph()
    timeout = log("t", "DB-PAY", "ERROR: canceling statement due to statement timeout",
                  "2026-01-01T09:00:02Z")
    lock = log("a", "DB-PAY", "LOCK_WAIT_HIGH")
    io = log("b", "STORAGE-PAR", "IO_WAIT_HIGH")
    free = log("c", "DB-PAY", "LOCK_WAIT_NORMAL")
    fast = log("d", "STORAGE-PAR", "IO_WAIT_NORMAL")
    for label, inputs, family, asset, terms in (
        ("locks", [lock,fast], "SQL_LOCK_CONTENTION", P+"DB-PAY", ("blocking sessions","timestamps")),
        ("storage", [free,io], "STORAGE_IO_DELAY", P+"STORAGE-PAR", ("mapping","host","array")),
        ("missing_io", [lock], "UNKNOWN", None, ("lock","I/O")),
        ("missing_lock", [io], "UNKNOWN", None, ("lock","I/O")),
        ("competing", [lock,io], "UNKNOWN", None, ("lock","I/O")),
        ("alone", [], "UNKNOWN", None, ("lock","I/O")),
    ):
        events = [timeout,*inputs]
        registry = {e["event_id"]: e["sha256"] for i in ingest(events)["incidents"]
                    for e in i["evidence"]}
        result = preview(events, twin)
        review, = result["sql_reviews"]
        evidence = review["evidence"]
        ok = (review["family"] == family and review["candidate_resource"] == asset
              and review["timeout_id"] == timeout["id"]
              and len(evidence) == len(registry)
              and {e["event_id"]:e["sha256"] for e in evidence} == registry
              and all(term in review["next_check"] for term in terms)
              and review["causality_established"] is False
              and review["production_authorized"] is False
              and review["operational_decision"] == "DENY")
        yield dict(case=label, input_sha256=digest(events), expected=family, actual=review["family"],
                   expected_asset=asset, actual_asset=review["candidate_resource"],
                   next_check=review["next_check"], evidence_ids=" ".join(sorted(registry)), match=ok)


class SQLGuidance(unittest.TestCase):
    def test_paired(self):
        rows = list(campaign())
        self.assertEqual(len(rows), 6)
        self.assertEqual([r for r in rows if not r["match"]], [])


if __name__ == "__main__":
    rows = list(campaign())
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    sys.exit(int(not all(r["match"] for r in rows)))
