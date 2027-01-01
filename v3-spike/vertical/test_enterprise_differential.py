"""Paired LAB counterfactuals. Same symptom, changed or withheld diagnostic evidence."""
import csv
import sys
import unittest

from enterprise_context import P, digest
from enterprise_correlation import preview
from measured_rca import assess
from rca_preview import preview as latency
from test_enterprise_correlation import row, T
from test_enterprise_datacenter_scenarios import graph, batch
import test_rca_preview as http_fixtures


def check_safe(result):
    if (result["operational_decision"] != "DENY" or result["production_authorized"]
            or result["causality_established"]):
        raise ValueError("unsafe assessment")


def sql(twin, timeout, context):
    result = preview([timeout, *context], twin)
    review, = result["sql_reviews"]
    check_safe(review)
    if review["timeout_id"] != timeout["id"]:
        raise ValueError("wrong symptom")
    return review["family"], review["candidate_resource"] or ""


def http(rows):
    metrics = [dict(r["signal"]["observation"], synthetic=True, evidence_id=r["evidence_id"])
               for r in rows if "observation" in r["signal"]]
    result = assess(rows, latency(metrics))
    check_safe(result)
    if not result["candidates"]:
        return "UNKNOWN", ""
    candidate, = result["candidates"]
    if sorted((r["evidence_id"], r["payload_hash"]) for r in candidate["evidence"]) != sorted(
            (r["evidence_id"], r["payload_hash"]) for r in rows):
        raise ValueError("wrong evidence")
    return candidate["family"], ""


def campaign():
    twin = graph()
    results = []

    def score(symptom, anchor, variant, expected, actual):
        results.append(dict(symptom=symptom, symptom_sha256=digest(anchor), variant=variant,
                            expected=expected[0], expected_resource=expected[1],
                            actual=actual[0], actual_resource=actual[1], match=actual == expected))

    unknown = ("UNKNOWN", "")
    db, disk = P+"DB-PAY", P+"STORAGE-PAR"

    def log(i, resource, text, at=T):
        record = row(i, resource, at)
        record["kind"] = "log"
        record["enterprise"]["message"] = text
        return record

    end = "2026-01-01T09:00:02Z"
    timeout = log("t", db, "ERROR: canceling statement due to statement timeout", end)
    for i, (family, resource) in enumerate((("SQL_LOCK_CONTENTION", db), ("STORAGE_IO_DELAY", disk))):
        high = [log("a", db, "LOCK_WAIT_HIGH"), log("b", disk, "IO_WAIT_HIGH")]
        normal = [log("c", db, "LOCK_WAIT_NORMAL"), log("d", disk, "IO_WAIT_NORMAL")]
        pair = [high[i], normal[1-i]]
        for variant, context, expected in (
                ("complete", pair, (family, resource)),
                ("offsite", pair+[log("x", P+"STORAGE-LYO", "IO_WAIT_HIGH")], (family, resource)),
                ("missing_positive", pair[1:], unknown),
                ("missing_control", pair[:1], unknown),
                ("contradiction", pair+[normal[i]], unknown),
                ("same_second_counter", pair+[log("z", resource, normal[i]["enterprise"]["message"], end)], unknown)):
            score("SQL_TIMEOUT", timeout, str(i+1)+"_"+variant, expected, sql(twin, timeout, context))

    fixture = http_fixtures.MeasuredRCATest().fixture
    for i, (probe, family) in enumerate((
            ({"work_ms": 112}, "HTTP_DELAY"),
            ({"slot_wait_ms": 102}, "RESOURCE_CONTENTION"),
            ({"connect_refused": 5, "http_503": 5}, "DEPENDENCY_UNAVAILABLE"))):
        rows = fixture(probe, incident_ms=114)
        anchor = [r for r in rows if "observation" in r["signal"]]
        for variant, inputs, expected in (
                ("complete", rows, (family, "")),
                ("reversed", rows[::-1], (family, "")),
                ("missing_probe", [r for r in rows if r["signal"]["event_id"] != "probe-incident"], unknown),
                ("missing_reference", [r for r in rows if r["signal"]["event_id"] != "probe-baseline"], unknown)):
            score("HTTP_11_TO_114_MS", anchor, str(i+1)+"_"+variant, expected, http(inputs))

    host = batch("ESXI_HOST_DOWN", 2, "2026-01-01T09:01:00Z")[:2]
    for i, (name, root) in enumerate((("SITE_POWER_LOSS", "SITEPOWER-PAR"),
                                      ("COOLING_FAILURE", "COOLING-PAR"))):
        upstream = batch(name, 1, T)[:2]
        for variant, context, expected in (
                ("complete", upstream, ("UPSTREAM_CANDIDATE", P+root)),
                ("missing_reference", upstream[1:], unknown),
                ("missing_positive", upstream[:1], unknown),
                ("simultaneous", batch(name, 2, "2026-01-01T09:01:00Z")[:2], unknown)):
            report = preview(host + context, twin)
            review, = [r for r in report["cascade_reviews"] if r["resource"] == P+"ESXI-PAR"]
            check_safe(review)
            links = review["upstream_candidates"]
            actual = unknown
            if links:
                link, = links
                actual = ("UPSTREAM_CANDIDATE", link["resource"])
            score("ESXI_HEALTH_DROP", host, str(i+1)+"_"+variant, expected, actual)
    return results


class DifferentialTest(unittest.TestCase):
    def test_same_second_only_vetoes(self):
        twin = graph()
        def signal(i, asset, message, now=False):
            entry = row(i, P+asset, "2026-01-01T09:00:02Z" if now else T)
            entry["kind"] = "log"
            entry["enterprise"]["message"] = message
            return entry

        base = [signal("1", "DB-PAY", "SQL_TIMEOUT", True),
                signal("2", "DB-PAY", "LOCK_WAIT_HIGH")]
        control = signal("3", "STORAGE-PAR", "IO_WAIT_NORMAL")
        counter = signal("4", "DB-PAY", "LOCK_WAIT_NORMAL", True)
        review, = preview(base+[control, counter], twin)["sql_reviews"]
        self.assertEqual(review["simultaneous_counter_ids"], ["4"])
        self.assertEqual(review["hypotheses"][0]["counter_ids"], ["4"])
        self.assertEqual(review["hypotheses"][0]["consistency"], "CONFLICTING")
        self.assertEqual(review["evidence"][-1]["event_id"], "4")
        control["enterprise"]["occurred_at"] = counter["enterprise"]["occurred_at"]
        self.assertEqual(sql(twin, base[0], [base[1], control]), ("UNKNOWN", ""))

    def test_same_symptoms(self):
        rows = campaign()
        self.assertEqual(len(rows), 32)
        self.assertEqual(len({r["symptom_sha256"] for r in rows}), 3)
        self.assertEqual([r for r in rows if not r["match"]], [])


if __name__ == "__main__":
    rows = campaign()
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    sys.exit(int(not all(r["match"] for r in rows)))
