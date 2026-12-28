"""LAB co-occurrence and possible dependency paths, never causal attribution."""
import json
import unittest

from test_enterprise_comparison import (
    P, catalog, compare, graph, guides, initial_rows, observation, supported,
)

DNS = "DNS_FAILURE"
SAN = "SAN_LATENCY"
WAN = "WAN_LOSS"
AUTH = "AUTH_FAILURE"
POOL = "DB_POOL_EXHAUSTION"
CACHE = "CACHE_CONNECTION_FAILURE"
TLS = "TLS_EXPIRY"
NOISE = "LOCAL_NETWORK_LOSS"
PATHS = {
    DNS: {"PAY": "LB-PAR DNS-PAR"},
    SAN: {"PAY": "SAN-PAR SANVOL-PAR"},
    WAN: {"PAY": "LB-PAR FW-PAR NET-PAR WAN", "CRM": "QUEUE-CRM LINUX-PAR NET-PAR WAN"},
    AUTH: {"PAY": "IDENTITY", "CRM": "IDENTITY"},
    POOL: {"CRM": "DB-CRM"},
    CACHE: {"PAY": "CACHE-PAY"},
    TLS: {"PAY": "TLS-PAY"},
}
# Prefixes ~ stale, ! contradictory, + duplicate. Offsite loss is detectable
# but has no dependency path from either of the two applications.
CASES = (
    ("dns_storage", [DNS, SAN], [DNS, SAN]),
    ("shared_dependencies", [AUTH, WAN, NOISE], [AUTH, WAN]),
    ("payment_triple", [CACHE, TLS, DNS], [CACHE, TLS, DNS]),
    ("separate_applications", [SAN, POOL], [SAN, POOL]),
    ("old_storage", [DNS, "~"+SAN], [DNS]),
    ("contradictory_dns", ["!"+DNS, SAN], [SAN]),
    ("duplicate_wan", ["+"+WAN, AUTH], [WAN, AUTH]),
    ("no_supported_path", ["!"+DNS, "~"+SAN, NOISE], []),
)


def campaign():
    twin = graph()
    docs = initial_rows(1) + list(guides())
    catalog_by_name = {c[0]: c for c in catalog()}

    def samples(spec):
        c = catalog_by_name[spec.lstrip("~!+")]
        fault = observation(c, c[5])
        if spec.startswith("~"):
            return [observation(c, c[5], 1)]
        if spec.startswith("!"):
            return [fault, observation(c, c[4])]
        return [fault, fault] if spec.startswith("+") else [fault]

    anchor, = samples("CRM_TIMEOUT")
    isolated = {}
    for name in PATHS:
        check, = compare([anchor, *samples(name)], twin, docs)["checks"]
        isolated[name] = check["signal_refs"]
    for label, inputs, wanted in CASES:
        events = [event for spec in inputs for event in samples(spec)]
        for order, group in (("forward", events), ("reverse", events[::-1])):
            result = compare([anchor, *group], twin, docs)
            checks = result["checks"]
            actual = {(c["resource"], c["metric"]): c for c in checks}
            expected_alerts = {(anchor["resource"], anchor["metric"])}
            expected_alerts.update(catalog_by_name[n][1:3] for n in wanted)
            if NOISE in inputs:
                expected_alerts.add(catalog_by_name[NOISE][1:3])
            errors = []
            if set(result["alerts"] + result["legacy_alerts"]) != expected_alerts:
                errors.append("alerts")
            if len(actual) != len(checks) or set(actual) != {catalog_by_name[n][1:3] for n in wanted}:
                errors.append("checks")
            for name in wanted:
                check = actual.get(catalog_by_name[name][1:3])
                if not check:
                    continue
                if check["signal_refs"] != isolated[name] or not supported(check, result["citations"]):
                    errors.append(name + ":evidence")
                paths = {P+"APP-"+app: [P+x for x in targets.split()]
                         for app, targets in PATHS[name].items()}
                paths = {app: list(zip([app, *nodes[:-1]], nodes, ["requires"] * len(nodes)))
                         for app, nodes in paths.items()}
                observed = {app: [(e["source_id"], e["target_id"], e["relation_type"]) for e in path]
                            for app, path in check["possible_paths"].items()}
                if observed != paths:
                    errors.append(name + ":path")
            yield dict(case=label, order=order, inputs=inputs, expected=wanted, errors=errors,
                       checks=checks, citations=result["citations"], root_cause=result["root_cause"],
                       input_sha256=result["input_sha256"], operational_decision="DENY")


class CompoundTests(unittest.TestCase):
    def test_scoped_evidence_and_paths(self):
        rows = list(campaign())
        self.assertEqual(len(rows), 16)
        for row in rows:
            with self.subTest(case=row["case"], order=row["order"]):
                self.assertEqual(row["errors"], [])
                self.assertEqual(row["root_cause"], "UNKNOWN")


if __name__ == "__main__":
    print(json.dumps(list(campaign()), ensure_ascii=False, sort_keys=True))
