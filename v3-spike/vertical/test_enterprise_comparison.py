"""LAB only. Run python test_enterprise_comparison.py > comparison.csv.
Optional --providers FILE contains analyst and critic loopback configs.
Retrieval is evaluated separately from the numerical advisory.
"""
import argparse
import csv
import json
import sys
import unittest
from unittest.mock import patch

from blind_enterprise_lab import catalog, observation
from enterprise_context import P, ROOT, digest
from enterprise_corpus import initial_rows
from gamma_lab_guides import guides
from enterprise_hybrid import retrieve
from enterprise_legacy_observation_review import differential_checks, review_legacy
from enterprise_observation_correlation import correlate_observations, review_modeled_projection
from test_enterprise_datacenter_scenarios import graph

# Private expectations for service relevance only.
EXTRA = {"DB_POOL_EXHAUSTION":"APP_DEPENDENCY", "DISK_FULL":"STORAGE",
         "DNS_HIGH_LATENCY":"DNS"}
# Expected reference and discriminating terms, never sent to retrieval.
RUBRIC = {
    "packet_loss": ("ENT-DOC-005","pertes","chemins"),
    "auth_failure_rate": ("ENT-DOC-009","échecs","témoins"),
    "connection_pool_used": ("ENT-DOC-007","attentes","pool"),
    "capacity_used": ("ENT-DOC-008","capacité","écriture"),
    "dns_failure_rate": ("LAB-GUIDE-DNS","second","résolveur"),
    "resolution_latency_ms": ("LAB-GUIDE-DNS","dns","connexion"),
    "remaining_validity_days": ("LAB-GUIDE-TLS","chaîne","certificat"),
    "connection_failure_rate": ("LAB-GUIDE-CACHE","cache","service"),
    "io_latency_ms": ("LAB-GUIDE-SAN","baie","hôte"),
}


# Expected family, reference terms and application context are independent
# of the lookup rules and the paths returned by the graph.
# These are context controls, not evidence that the remote asset is healthy.
OUTSIDE = {"FIN_DEVICE_FAILURE", "SALES_DEVICE_FAILURE", "HR_DEVICE_FAILURE",
           "HR_HTTP_ERRORS", "BACKUP_FAILURE", "OBJECT_STORAGE_ERRORS"}
SERVICE = {"CRM_TIMEOUT", "PAY_DIRECT_ERROR"}
SRE_SCOPE = {
    "CRM_TIMEOUT": ("SERVICE", "connexion", "sql", "ROOT"),
    "PAY_DIRECT_ERROR": ("SERVICE", "statuts http", "répartiteur", "ROOT"),
    "BROKER_BACKLOG": ("MESSAGING", "partition", "consommation", "ROOT"),
    "BROKER_CONSUMER_FAILURE": ("MESSAGING", "consommateurs", "rééquilibrage", "ROOT"),
    "CACHE_EVICTION": ("APP_DEPENDENCY", "évictions", "mémoire", "ROOT"),
    "COOLING_FAILURE": ("FACILITIES", "température", "climatisation", "ROOT"),
    "CPU_SATURATION": ("COMPUTE", "processus", "hyperviseur", "ROOT"),
    "DB_LOCK": ("DATABASE", "bloquantes", "verrous", "ROOT"),
    "ESXI_HOST_DOWN": ("COMPUTE", "pulsation", "virtuelles", "ROOT"),
    "FIREWALL_DENIAL": ("NETWORK", "refus", "flux", "ROOT"),
    "FIREWALL_SESSION_FULL": ("NETWORK", "sessions", "expirations", "ROOT"),
    "K8S_CAPACITY": ("KUBERNETES", "failedscheduling", "placement", "ROOT"),
    "LB_SATURATION": ("NETWORK", "connexions", "répartiteur", "ROOT"),
    "LB_UNHEALTHY": ("NETWORK", "sondes", "journaux", "ROOT"),
    "PDU_OUTLET_FAILURE": ("POWER", "puissance", "prise", "ROOT"),
    "POD_CRASH_LOOP": ("KUBERNETES", "terminaison", "journaux", "ROOT"),
    "POD_MEMORY_PRESSURE": ("KUBERNETES", "mémoire", "oomkilled", "ROOT"),
    "PSU_REDUNDANCY_LOSS": ("POWER", "alimentations", "circuits", "ROOT"),
    "REGISTRY_PULL_FAILURE": ("KUBERNETES", "image", "registre", "ROOT"),
    "SAN_CAPACITY": ("STORAGE", "allocations", "instantanés", "ROOT"),
    "SAN_CONTROLLER_DOWN": ("STORAGE", "contrôleurs", "propriétaire", "ROOT"),
    "SAN_FABRIC_FAULT": ("STORAGE", "crc", "signal", "ROOT"),
    "SAN_MULTIPATH_DEGRADED": ("STORAGE", "lun", "adaptateurs", "ROOT"),
    "SAN_REPLICATION_LAG": ("STORAGE", "répliqué", "interbaies", "ROOT"),
    "SITE_POWER_LOSS": ("POWER", "onduleurs", "pdu", "ROOT"),
    "UPS_BATTERY_DEGRADED": ("POWER", "autotest", "autonomie", "ROOT"),
    "UPS_ON_BATTERY": ("POWER", "batterie", "tension", "ROOT"),
    "DB_REPLICA_LAG": ("DATABASE", "journal", "rejeu", "HR"),
    "IO_STALL": ("STORAGE", "disque", "volume", "HR"),
    "MEMORY_PRESSURE": ("COMPUTE", "pagination", "résidente", "HR"),
    "NAS_LATENCY": ("STORAGE", "nfs", "latence", "HR"),
    "NAS_NODE_FAILURE": ("STORAGE", "pulsations", "bascule", "HR"),
    "NAS_PROTOCOL_UNAVAILABLE": ("STORAGE", "nfs", "partage", "HR"),
    "NAS_QUOTA_EXHAUSTION": ("STORAGE", "quota", "libre", "HR"),
    "NAS_SNAPSHOT_FAILURE": ("STORAGE", "snapshot", "rétention", "HR"),
    "NEUTRON_NETWORK_FAILURE": ("NETWORK", "neutron", "virtuels", "HR"),
    "NOVA_COMPUTE_DOWN": ("COMPUTE", "nova-compute", "messagerie", "HR"),
    "OBJECT_API_ERRORS": ("STORAGE", "5xx", "internes", "HR"),
    "OBJECT_AUTH_FAILURE": ("STORAGE", "403", "politique", "HR"),
    "OBJECT_CAPACITY": ("STORAGE", "redondance", "répartition", "HR"),
    "OBJECT_REDUNDANCY_LOSS": ("STORAGE", "répliques", "reconstruction", "HR"),
    "OBJECT_REPLICATION_LAG": ("STORAGE", "réplication", "destination", "HR"),
    "VPN_TUNNEL_LOSS": ("NETWORK", "tunnel", "extrémités", "HR"),
}


def supported(check, citations, scenario=None):
    if scenario in SRE_SCOPE:
        family, first, second, _ = SRE_SCOPE[scenario]
        text = check["next_check"].lower()
        return (check["family"] == family and first in text and second in text
                and any(asset == check["resource"] and ident == "LAB-CHECK-"+scenario
                        for asset, ident, _, _ in citations))
    doc, *terms = RUBRIC[check["metric"]]
    return (any(asset == check["resource"] and ident == doc for asset,ident,_,_ in citations)
            and all(t in check["next_check"].lower() for t in terms))


TARGETS = dict(WAN="NETWORK", IDENTITY="IDENTITY", **{
    "DNS-PAR":"DNS", "TLS-PAY":"TLS", "CACHE-PAY":"APP_DEPENDENCY",
    "SANVOL-PAR":"STORAGE"})
METRICS = {"packet_loss", "auth_failure_rate", "dns_failure_rate",
           "remaining_validity_days", "connection_failure_rate", "io_latency_ms"}


def compare(rows, twin, docs, providers=None, *, rules=None):
    projection = correlate_observations(rows, twin, through_tick=2)
    legacy = review_legacy(rows, twin, through_tick=2)
    reports = differential_checks(legacy, projection, twin, lab_rules=rules)
    report, = [r for r in reports if r["sample_sha256"] == [digest(rows[0])]]
    if (report["root_cause"] != "UNKNOWN" or report["causality_established"]
            or report["production_authorized"] or report["action_authorized"]
            or report["operational_decision"] != "DENY"):
        raise ValueError("invalid LAB report")
    alerts = sorted((a["resource"], a["metric"]) for a in
                    projection["detection_review"]["assessments"]
                    if a["disposition"] == "UNCORROBORATED_ALERT")
    checks = report["checks"]
    hits = []
    for c in checks:
        eligible = [d for d in docs if c["resource"] in d["scope"]
                    and d.get("metric", c["metric"]) == c["metric"]]
        result = retrieve(eligible, {c["resource"]}, c["family"]+" "+c["metric"].replace("_", " "), 2)
        hits.extend((c["resource"], d["id"], d["version"], d["sha256"]) for d in result["citations"])
    advisory = None
    if providers is not None:
        advisory = review_modeled_projection(projection, providers["analyst"], providers["critic"])
        if (advisory["projection_sha256"] != projection["projection_sha256"]
                or advisory["operational_decision"] != "DENY"
                or advisory["action_authorized"] or advisory["production_authorized"]
                or advisory["causality_established"] or advisory["root_cause"] != "UNKNOWN"):
            raise ValueError("invalid advisory")
    context = {}
    if rules is not None and (rows[1]["metric"] in {"request_timeout_rate", "http_error_rate",
                                                       "device_error_count", "failed_backup_jobs", "request_error_rate"}):
        key = (rows[1]["resource"], rows[1]["metric"])
        candidates = legacy["assessments"] + projection["detection_review"]["assessments"]
        item, = [a for a in candidates if (a["resource"], a["metric"]) == key]
        context["review"] = dict(resource=key[0], metric=key[1], state=item["disposition"],
                                 latest_tick=item["latest_tick"], samples=sorted({digest(r) for r in rows[1:]
                                 if (r["resource"], r["metric"]) == key}), anchor=digest(rows[0]))
    return dict(**context, input_sha256=digest(rows), projection_sha256=projection["projection_sha256"],
                legacy_alerts=[(a["resource"],a["metric"]) for a in legacy["assessments"]
                               if a["disposition"]=="UNCORROBORATED_MODELED_ALERT"],
                alerts=alerts, checks=checks, citations=hits,
                ai_reason=advisory["reason"] if advisory else "NOT_CONFIGURED",
                advisory=advisory, rag_generation="NOT_RUN", root_cause=report["root_cause"])


def campaign(providers=None, *, scope=None):
    twin = graph()
    topology = digest([twin.nodes, sorted(twin.edges)])
    cases = sorted(catalog())
    timeout, = [c for c in cases if c[1:3] == (ROOT, "request_timeout_rate")]
    symptom = observation(timeout, timeout[5])
    noise, = [c for c in cases if c[1:3] == (P+"NET-LYO", "packet_loss")]
    remote = observation(noise, noise[5])
    docs = initial_rows(1) + list(guides())
    rules = None
    if scope is not None:
        from gamma_lab_guides import scoped_guidance
        if scope not in ("ROOT", "HR") or providers is not None:
            raise ValueError("offline SRE controls only")
        rules, references = scoped_guidance()
        docs.extend(references)
        if scope == "HR":
            anchor_case, = [c for c in cases if c[0] == "HR_HTTP_ERRORS"]
            symptom = observation(anchor_case, anchor_case[5])
            cases = [c for c in cases if c[0] in SRE_SCOPE and SRE_SCOPE[c[0]][3] == "HR"]
    for c in cases:
        fault, normal = observation(c,c[5]), observation(c,c[4])
        family = TARGETS.get(c[1][len(P):]) if c[2] in METRICS else None
        variants = [("fault",[fault]), ("normal",[normal]), ("conflict",[normal,fault]),
                    ("stale",[observation(c,c[5],1)]), ("duplicate",[fault,fault])]
        if family:
            variants.append(("offsite_noise",[remote,fault]))
        for variant, context in variants:
            # Keep the service symptom constant, including for its own series
            # by substituting the other application metric in that case.
            anchor = symptom
            if c == timeout:
                anchor = dict(symptom, metric="http_error_rate", value=41)
            out = compare([anchor,*context], twin, docs, providers, rules=rules)
            wanted = variant in ("fault","duplicate","offsite_noise")
            actual = [(x["resource"],x["metric"],x["family"]) for x in out["checks"]]
            family_expected = family or EXTRA.get(c[0])
            extra = scope is not None and c[0] in SRE_SCOPE
            if extra:
                category, _, _, application = SRE_SCOPE[c[0]]
                family_expected = category if application == scope else None
            expected = [(c[1],c[2],family_expected)] if wanted and family_expected else []
            scored = bool(family_expected or c == noise or extra or (scope == "ROOT" and c[0] in OUTSIDE))
            detected = set(out["alerts"] + out["legacy_alerts"])
            expected_alerts = {(anchor["resource"],anchor["metric"])}
            if wanted:
                expected_alerts.add(c[1:3])
            if variant == "offsite_noise":
                expected_alerts.add(noise[1:3])
            yield dict(guidance_match=(bool(actual) and actual == expected and
                       all(supported(x,out["citations"],c[0]) for x in out["checks"])) if expected else None,
                       expected_alerts=sorted(expected_alerts), detection_match=detected==expected_alerts,
                       scenario=c[0],variant=variant,topology_sha256=topology,
                       expected_checks=expected if scored else None,
                       check_match=actual == expected if scored else None, **out)


class ComparisonTests(unittest.TestCase):
    def test_paired(self):
        rows = list(campaign())
        self.assertTrue(all(r["detection_match"] for r in rows))
        self.assertEqual(len({r["scenario"] for r in rows}),59)
        self.assertEqual(sum(bool(r["expected_checks"]) for r in rows),24)
        self.assertEqual(sum(r["guidance_match"] is True for r in rows),24)
        self.assertFalse([r["scenario"] for r in rows if r["check_match"] is False])
        self.assertTrue(all(r["advisory"] is None for r in rows))
        for r in rows:
            if r["variant"] == "offsite_noise":
                self.assertEqual((len(r["alerts"]),len(r["checks"])),(2,1))
        self.assertTrue(any(r["citations"] for r in rows))

    def test_provider_failure_is_not_abstention(self):
        providers = {role: dict(model=role, endpoint=f"http://127.0.0.1:{port}/v1/chat/completions")
                     for role,port in (("analyst",8101),("critic",8102))}
        with patch("dual_model_advisory.build_opener", side_effect=OSError):
            result = next(campaign(providers))
        self.assertEqual(result["ai_reason"], "MODEL_REVIEW_INCOMPLETE")
        self.assertEqual(result["advisory"]["invocations"][0]["status"], "UNAVAILABLE_OR_INVALID")

    def test_unrelated_guidance(self):
        check = dict(resource=P+"DNS-PAR", metric="dns_failure_rate", next_check="Contrôler le disque")
        refs = [(check["resource"], "LAB-GUIDE-DNS", 1, "fixture")]
        self.assertFalse(supported(check, refs))
        check["next_check"] = "Comparer avec un second résolveur"
        self.assertFalse(supported(check, []))

    def test_future_document(self):
        self.assertFalse(retrieve([dict(tenant="synthetic-demo",scope=["x"],
                                       valid_from_tick=3)],{"x"},"dns",2)["citations"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--providers", type=argparse.FileType("r"))
    config = parser.parse_args().providers
    results = list(campaign(json.load(config) if config else None))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(results[0]))
    writer.writeheader()
    for result in results:
        writer.writerow({k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v
                         for k,v in result.items()})
    sys.exit(int(any(not r["detection_match"] or r["guidance_match"] is False or r["check_match"] is False for r in results)))
