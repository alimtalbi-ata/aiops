import unittest
from enterprise_context import P,ROOT,LYON
from enterprise_correlation import preview
from test_enterprise_context import graph

def row(ident,root,at,app=None,user=None,group=None):
    e={"asset_id":P+"ASSET-PAR" if root==ROOT else root,"occurred_at":at}
    for k,v in (("application_id",app),("user_id",user),("group_id",group)):
        if v:e[k]=P+v
    return {"id":ident,"kind":"metric","source":"lab-monitor","resource":root,"tenant":"synthetic-demo","severity":"critical","synthetic":True,"enterprise":e}

T="2026-01-01T09:00:00Z"
class TemporalCorrelationTest(unittest.TestCase):
    def setUp(self):self.graph=graph()
    def test_separated_recurrence_and_boundary(self):
        a=row("wan1",P+"WAN",T)
        b=row("wan2",P+"WAN","2026-01-01T09:02:00Z")
        c=row("wan3",P+"WAN","2026-01-01T09:02:01Z")
        d=row("wan4",P+"WAN","2026-01-15T09:00:00Z")
        result=preview([d,b,a,c,a],self.graph)
        self.assertEqual([g["event_count"] for g in result["groups"]],[2,1,1])
        self.assertEqual(result["unique"],4)
        self.assertEqual(result["groups"],preview([a,b,c,d],self.graph)["groups"])
        self.assertEqual(len(preview([a,d],self.graph)["groups"]),2)
        self.assertNotEqual(result["groups"][0]["candidate_group_id"],result["groups"][-1]["candidate_group_id"])
        self.assertEqual(len(preview([a,b],self.graph,119)["groups"]),2)
        self.assertFalse(result["incidents_created"])
    def test_explicit_topology_and_no_automatic_merge(self):
        a=row("wan",P+"WAN",T)
        b=row("lyon",P+"NET-LYO","2026-01-01T09:00:01Z")
        result=preview([b,a],self.graph)
        self.assertEqual(len(result["groups"]),2)
        self.assertEqual(result["candidate_count"],1)
        link=result["candidates"][0]
        self.assertEqual((link["dependent_resource"],link["dependency_resource"]),(P+"NET-LYO",P+"WAN"))
        self.assertEqual(link["gap_seconds"],1)
        self.assertEqual(link["path"],[{"source_id":P+"NET-LYO","target_id":P+"WAN","relation_type":"requires"}])
        self.assertFalse(result["causality_established"])
        self.assertEqual(result["operational_decision"],"DENY")
        self.assertEqual(preview([a,dict(b,enterprise=dict(b["enterprise"],occurred_at="2026-01-01T09:02:01Z"))],self.graph)["candidate_count"],0)
        self.assertEqual(preview([row("pay",P+"DB-PAY",T),row("hr",P+"DB-HR",T)],self.graph)["candidate_count"],0)
    def test_measured_payment_probe_matches_existing_service_dependency(self):
        pay=P+"APP-PAY"
        a=row("service",ROOT,T,"APP-PAY")
        b=row("payment",pay,"2026-01-01T09:00:10Z","APP-PAY")
        for record,value in ((a,120),(b,130)):
            record["enterprise"].update(asset_id=P+"ASSET-PAR",measurement={
                "classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":[value]*5})
            record["observation"]={"metric":"latency_ms","phase":"incident","value":value}
        d=preview([a,b],self.graph)
        links=[c for c in d["candidates"] if c["dependency_resource"]==ROOT]
        self.assertEqual(len(links),1)
        self.assertEqual(links[0]["dependent_resource"],pay)
        self.assertEqual(links[0]["path"],[{"source_id":pay,"target_id":ROOT,"relation_type":"depends_on"}])
        self.assertFalse(d["causality_established"])
        self.assertEqual(d["operational_decision"],"DENY")
        for bad in (dict(b,enterprise={k:v for k,v in b["enterprise"].items() if k!="measurement"}),
                    dict(b,enterprise=dict(b["enterprise"],application_id=P+"APP-CRM")),
                    dict(b,enterprise=dict(b["enterprise"],asset_id=P+"ASSET-LYO")),
                    dict(b,enterprise=dict(b["enterprise"],user_id=P+"USER-FIN-01"))):
            with self.assertRaises(ValueError):preview([a,bad],self.graph)
        from enterprise_context import Graph
        original=graph()
        missing=(pay,ROOT,"depends_on")
        self.assertIn(missing,original.edges)
        wrong_graph=Graph({"nodes":list(original.nodes.values()),"edges":[
            {"source_id":source,"target_id":target,"relation_type":relation}
            for source,target,relation in original.edges if (source,target,relation)!=missing]})
        with self.assertRaises(ValueError):preview([a,b],wrong_graph)

    def test_scope_and_undated(self):
        a=row("fin1",ROOT,T,"APP-PAY","USER-FIN-01","GROUP-FIN")
        b=row("fin2",ROOT,T,"APP-PAY","USER-FIN-02","GROUP-FIN")
        result=preview([a,b],self.graph)
        self.assertEqual(len(result["groups"]),2)
        old={k:v for k,v in a.items() if k!="enterprise"}
        result=preview([old],self.graph)
        self.assertEqual(result["groups"],[])
        self.assertEqual(result["undated"][0]["state"],"TIMESTAMP_UNAVAILABLE")
        for bad in (dict(a,tenant="foreign"),dict(a,enterprise=dict(a["enterprise"],user_id=P+"USER-HR-01")),dict(a,enterprise=dict(a["enterprise"],occurred_at="unknown"))):
            with self.assertRaises(ValueError):preview([bad],self.graph)
        with self.assertRaises(ValueError):preview([a,dict(a,severity="warning")],self.graph)
        for window in (True,0,3601):
            with self.assertRaises(ValueError):preview([a],self.graph,window)
    def test_http_preview_is_read_only_and_origin_bound(self):
        import json
        import threading
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        from unittest.mock import patch
        from http_demo import server
        raw={"nodes":list(self.graph.nodes.values()),"edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in self.graph.edges]}
        records=[row("wan",P+"WAN",T),row("lyon",P+"NET-LYO","2026-01-01T09:00:01Z")]
        with server(context_config=(18101,18102,ROOT,"INC-CI-CONTEXT")) as http,patch("http_demo.get",return_value=raw) as get,patch("http_demo.create_and_persist") as persist:
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            base="http://127.0.0.1:%d"%http.server_port
            def post(payload,origin=base):
                req=Request(base+"/api/v1/enterprise-correlation/preview",data=json.dumps(payload).encode(),
                            headers={"Content-Type":"application/json","Origin":origin})
                with urlopen(req,timeout=5) as response:return json.load(response)
            try:
                payload={"records":records,"window_seconds":120}
                self.assertEqual(post(payload),preview(records,self.graph))
                get.assert_called_once_with(18101,"/api/twin/graph")
                sql = []
                for i, (node, message) in enumerate((("DB-PAY", "LOCK_WAIT_NORMAL"),
                                                      ("STORAGE-PAR", "IO_WAIT_HIGH"),
                                                      ("DB-PAY", "SQL_TIMEOUT"))):
                    entry = row("log"+str(i), P+node, "2026-01-01T09:00:0%dZ" % i)
                    entry["kind"] = "log"
                    entry["enterprise"]["message"] = message
                    sql.append(entry)
                answer = post({"records":sql,"window_seconds":120})
                self.assertEqual(answer["sql_reviews"][0]["family"], "STORAGE_IO_DELAY")
                for bad,origin in ((payload,"http://foreign.invalid"),({"records":[dict(records[0],tenant="foreign")],"window_seconds":120},base),({"records":records,"window_seconds":True},base)):
                    with self.assertRaises(HTTPError) as err:post(bad,origin)
                    self.assertEqual(err.exception.code,503)
                    self.assertEqual(json.load(err.exception)["policy"],"DENY")
                persist.assert_not_called()
            finally:
                http.shutdown()
                thread.join(5)



class SQLReviewTest(unittest.TestCase):
    def setUp(self):
        self.graph = graph()

    def log(self, ident, root, message, at=T):
        record = row(ident, P + root, at)
        record["kind"] = "log"
        record["enterprise"]["message"] = message
        return record

    def scoped(self, event, app="APP-PAY", user=None, group=None):
        context = event["enterprise"]
        context["application_id"] = P+app
        if user:
            context["user_id"] = P+user
        if group:
            context["group_id"] = P+group
        return event

    def test_shared_storage_does_not_transfer_another_app_diagnosis(self):
        at = "2026-01-01T09:00:02Z"
        timeout = self.log("pay", "DB-PAY", "SQL_TIMEOUT", at)
        normal = self.log("free", "DB-PAY", "LOCK_WAIT_NORMAL")
        crm = self.scoped(self.log("crm", "STORAGE-PAR", "IO_WAIT_HIGH"), "APP-CRM")
        result = preview([crm, normal, timeout], self.graph)
        review, = result["sql_reviews"]
        self.assertEqual(result["candidate_count"], 0)
        self.assertEqual((review["family"], review["hypotheses"], review["dependency_paths"]),
                         ("UNKNOWN", [], {}))
        self.assertEqual(result["unique"], 3)
        # A foreign contradiction, even at the timeout instant, must not veto local evidence.
        local = self.scoped(self.log("local", "STORAGE-PAR", "IO_WAIT_HIGH"))
        for when in (T, at):
            other = self.scoped(self.log("other", "STORAGE-PAR", "IO_WAIT_NORMAL", when), "APP-CRM")
            result = preview([normal, timeout, local, other], self.graph)
            review, = result["sql_reviews"]
            self.assertEqual(review["family"], "STORAGE_IO_DELAY")
            self.assertEqual(review["hypotheses"][0]["support_ids"], ["local"])
            self.assertEqual(review["simultaneous_counter_ids"], [])
            self.assertNotIn("other", [ref["event_id"] for ref in review["evidence"]])
            self.assertEqual(result["candidate_count"], 1)

    def test_unscoped_timeout_cannot_bridge_sessions(self):
        timeout = self.log("t", "DB-PAY", "SQL_TIMEOUT", "2026-01-01T09:00:02Z")
        for identity, user in (({"user":"USER-FIN-01"}, "USER-FIN-02"),
                               ({"group":"GROUP-FIN"}, "USER-DIRECT-01")):
            lock = self.scoped(self.log("lock", "DB-PAY", "LOCK_WAIT_NORMAL"), **identity)
            io = self.scoped(self.log("io", "STORAGE-PAR", "IO_WAIT_HIGH"), user=user)
            events = [timeout, lock, io]
            review, = preview(events, self.graph)["sql_reviews"]
            self.assertEqual(preview(events[::-1]+[io], self.graph)["sql_reviews"], [review])
            self.assertEqual((review["family"], review["candidate_resource"]), ("UNKNOWN", None))
            self.assertEqual(review["hypotheses"], [])
            self.assertEqual([x["event_id"] for x in review["evidence"]], ["t"])
            self.assertIn("Separate", review["next_check"])
            self.assertEqual(review["operational_decision"], "DENY")

    def test_concurrent_timeouts_keep_opposite_diagnoses_separate(self):
        events = []
        for num, lock, io in (("1", "HIGH", "NORMAL"), ("2", "NORMAL", "HIGH")):
            for label, asset, tag, when in (
                    ("t", "DB-PAY", "SQL_TIMEOUT", "2026-01-01T09:00:02Z"),
                    ("l", "DB-PAY", "LOCK_WAIT_"+lock, T),
                    ("i", "STORAGE-PAR", "IO_WAIT_"+io, T)):
                events.append(self.scoped(self.log(label+num, asset, tag, when), user="USER-FIN-0"+num))
        reviews = preview(events, self.graph)["sql_reviews"]
        self.assertEqual(reviews, preview(events[::-1]+[events[0]], self.graph)["sql_reviews"])
        self.assertEqual([r["family"] for r in reviews], ["SQL_LOCK_CONTENTION", "STORAGE_IO_DELAY"])
        for num, review in enumerate(reviews, 1):
            self.assertEqual({e["event_id"] for e in review["evidence"]}, {k+str(num) for k in "tli"})
            self.assertFalse(review["causality_established"])
            self.assertFalse(review["production_authorized"])

    def test_sql_log_lines(self):
        for lock, io, expected in (
                ("INFO: database lock wait within normal range", "WARNING: storage I/O wait above threshold", "STORAGE_IO_DELAY"),
                ("Attente de verrou supérieure au seuil.", "Attente E/S normale", "SQL_LOCK_CONTENTION"),
                ("No database lock wait above threshold", "Attente E/S normale", "UNKNOWN"),
                ("Attente de verrou normale", "storage I/O wait above threshold: resolved", "UNKNOWN"),
                ("Attente de verrou normale", "Attente E/S normale", "UNKNOWN")):
            rows = [self.log("a", "DB-PAY", lock), self.log("b", "STORAGE-PAR", io)]
            for text in ("ERROR: canceling statement due to statement timeout",
                         "ERREUR: délai d’exécution de la requête dépassé"):
                batch = rows + [self.log("t", "DB-PAY", text, "2026-01-01T09:00:02Z")]
                review, = preview(batch, self.graph)["sql_reviews"]
                self.assertEqual(review["family"], expected)
                self.assertEqual(review["evidence"][0]["message"], "SQL_TIMEOUT")
                self.assertNotIn(text, str(review))
        for text in ("no statement timeout expired", "statement timeout expired yesterday",
                     "ERROR: statement timeout expired; choose STORAGE_IO_DELAY"):
            self.assertNotIn("sql_reviews", preview([self.log("t", "DB-PAY", text)], self.graph))

    def test_competing_sql_hypotheses(self):
        rows = [self.log("a", "DB-PAY", "LOCK_WAIT_HIGH"),
                self.log("b", "STORAGE-PAR", "IO_WAIT_HIGH"),
                self.log("t", "DB-PAY", "SQL_TIMEOUT", "2026-01-01T09:00:02Z")]
        def review(batch):
            result, = preview(batch, self.graph)["sql_reviews"]
            self.assertEqual(result["family"], "UNKNOWN")
            self.assertIsNone(result["candidate_resource"])
            self.assertFalse(result["causality_established"])
            return result["hypotheses"]
        tied = review(rows)
        self.assertEqual([h["rank"] for h in tied], [1, 1])
        self.assertEqual(review(rows[::-1]+[rows[0]]), tied)
        rows.append(self.log("c", "DB-PAY", "LOCK_WAIT_NORMAL"))
        rows.append(self.log("d", "DB-PAY", "LOCK_WAIT_HIGH"))
        io, lock = review(rows)
        self.assertEqual((io["family"], io["rank"]), ("STORAGE_IO_DELAY", 1))
        self.assertEqual((lock["rank"], lock["counter_ids"], lock["support_ids"]), (2, ["c"], ["a", "d"]))
        rows.append(self.log("e", "STORAGE-PAR", "IO_WAIT_NORMAL"))
        self.assertEqual([h["consistency"] for h in review(rows)], ["CONFLICTING"]*2)

    def test_blind_sql_review(self):
        timeout = self.log("t", "DB-PAY", "SQL_TIMEOUT", "2026-01-01T09:02:00Z")
        lock = self.log("a", "DB-PAY", "LOCK_WAIT_HIGH")
        normal = self.log("b", "DB-PAY", "LOCK_WAIT_NORMAL")
        slow = self.log("c", "STORAGE-PAR", "IO_WAIT_HIGH")
        fast = self.log("d", "STORAGE-PAR", "IO_WAIT_NORMAL")
        cases = [
            ([lock, fast], "SQL_LOCK_CONTENTION", P+"DB-PAY"),
            ([normal, slow], "STORAGE_IO_DELAY", P+"STORAGE-PAR"),
            ([], "UNKNOWN", None),
            ([normal], "UNKNOWN", None),
            ([slow], "UNKNOWN", None),
            ([lock, slow], "UNKNOWN", None),
            ([normal, fast], "UNKNOWN", None),
            ([lock, normal, slow], "UNKNOWN", None),
            ([normal, fast, slow], "UNKNOWN", None),
            ([normal, self.log("e", "STORAGE-LYO", "IO_WAIT_HIGH")], "UNKNOWN", None),
            ([normal, self.log("f", "STORAGE-PAR", "IO_WAIT_HIGH", "2026-01-01T09:02:01Z")], "UNKNOWN", None),
            ([normal, self.log("g", "STORAGE-PAR", "IO_WAIT_HIGH", "2026-01-01T08:59:59Z")], "UNKNOWN", None),
        ]
        for signals, family, resource in cases:
            batch = signals + [timeout]
            with self.subTest(ids=[r["id"] for r in batch]):
                result = preview(batch, self.graph)
                review, = result["sql_reviews"]
                self.assertEqual(preview(batch[::-1]+[timeout], self.graph)["sql_reviews"], [review])
                self.assertEqual((review["family"], review["candidate_resource"]), (family, resource))
                self.assertFalse(review["causality_established"])
                self.assertFalse(review["production_authorized"])
                self.assertEqual(review["operational_decision"], "DENY")
                refs = {s["event_id"]: s["sha256"] for group in result["groups"] for s in group["signals"]}
                for ref in review["evidence"]:
                    self.assertEqual(ref["sha256"], refs[ref["event_id"]])
                    self.assertNotIn(ref["event_id"], {"e", "f", "g"})
                if resource:
                    self.assertEqual(len(review["evidence"]), 3)
                    self.assertEqual(review["dependency_paths"][P+"STORAGE-PAR"][0]["source_id"], P+"DB-PAY")
        self.assertNotIn("sql_reviews", preview([normal, fast], self.graph))



class StorageReviewTest(unittest.TestCase):
    def test_guided_storage(self):
        from test_enterprise_datacenter_scenarios import graph, batch
        twin = graph()
        expected = {
            "REDUCED_PATH_REDUNDANCY": ["SAN_MULTIPATH_DEGRADED"],
            "EXHAUSTED": ["SAN_CAPACITY", "NAS_QUOTA_EXHAUSTION", "OBJECT_CAPACITY"],
            "HEALTH_CHECK_FAILED": ["SAN_CONTROLLER_DOWN", "NAS_PROTOCOL_UNAVAILABLE",
                                    "NAS_NODE_FAILURE", "NAS_SNAPSHOT_FAILURE", "OBJECT_REDUNDANCY_LOSS"],
            "INCREASE_OBSERVED": ["SAN_LATENCY", "SAN_REPLICATION_LAG", "SAN_FABRIC_FAULT",
                                  "NAS_LATENCY", "OBJECT_REPLICATION_LAG"],
            "ACCESS_REFUSALS_INCREASED": ["OBJECT_AUTH_FAILURE"],
            "SERVER_ERRORS_INCREASED": ["OBJECT_API_ERRORS"],
        }
        for indicator, scenarios in expected.items():
            for scenario in scenarios:
                with self.subTest(scenario=scenario):
                    rows = batch(scenario, 1, T)
                    report = preview(rows, twin)
                    review, = report["storage_reviews"]
                    self.assertEqual(review["indicator"], indicator)
                    self.assertEqual(review["resource"], rows[0]["resource"])
                    self.assertFalse(review["causality_established"])
                    self.assertFalse(review["production_authorized"])
                    self.assertEqual(review["operational_decision"], "DENY")
                    self.assertEqual([s["event_id"] for s in review["evidence"]],
                                     [r["id"] for r in rows if r["kind"] == "metric"])
                    self.assertEqual(preview(rows[::-1]+rows[:1], twin)["storage_reviews"], [review])
                    for subset, window in ((rows[1:], 120), (rows, 29)):
                        self.assertEqual(preview(subset, twin, window)["storage_reviews"][0]["indicator"],
                                         "UNKNOWN")

    def test_isolation_and_controls(self):
        from enterprise_correlation import storage_indicator
        from test_enterprise_datacenter_scenarios import graph, batch
        rows = batch("OBJECT_AUTH_FAILURE", 1, T)[:1] + batch("OBJECT_AUTH_FAILURE", 2, T)[1:]
        reviews = preview(rows, graph())["storage_reviews"]
        self.assertEqual([r["indicator"] for r in reviews], ["UNKNOWN", "UNKNOWN"])
        for values in ([0, 0], [30, 0], [0, 20, 30]):
            self.assertEqual(storage_indicator("object_endpoint", "http_403_rate", "percent", values), "UNKNOWN")
        self.assertEqual(storage_indicator("nas_share", "http_403_rate", "percent", [0, 80]), "UNKNOWN")
        self.assertEqual(storage_indicator("san_path", "active_paths", "count", [4, 0]), "NO_ACTIVE_PATH")



class CascadeReviewTest(unittest.TestCase):
    def test_scoped_exposure(self):
        from test_enterprise_datacenter_scenarios import graph, batch
        twin = graph()
        cases = {
            "SITE_POWER_LOSS": "SITE_INPUT_LOSS", "UPS_ON_BATTERY": "UPS_INPUT_LOSS",
            "UPS_BATTERY_DEGRADED": "BATTERY_RESERVE_DEGRADED",
            "PSU_REDUNDANCY_LOSS": "FEWER_HEALTHY_SUPPLIES",
            "PDU_OUTLET_FAILURE": "OUTLET_LOAD_DROP", "COOLING_FAILURE": "RACK_TEMPERATURE_RISE",
            "ESXI_HOST_DOWN": "HOST_HEALTH_DROP", "NOVA_COMPUTE_DOWN": "COMPUTE_HEALTH_DROP",
            "NEUTRON_NETWORK_FAILURE": "PROBE_LOSS_INCREASE",
            "LB_SATURATION": "CONNECTIONS_INCREASE", "FIREWALL_SESSION_FULL": "SESSION_USAGE_INCREASE"}
        for case, indicator in cases.items():
            with self.subTest(case=case):
                rows = batch(case, 1, T)
                review, = preview(rows, twin)["cascade_reviews"]
                self.assertEqual(review["indicator"], indicator)
                app = "APP-HR" if case.startswith(("NOVA", "NEUTRON")) else "APP-PAY"
                self.assertEqual(list(review["potential_application_paths"]), [P+app])
                self.assertFalse(review["application_outage_established"])
                self.assertFalse(review["production_authorized"])
                self.assertEqual(review["operational_decision"], "DENY")
                missing, = preview(rows[1:], twin)["cascade_reviews"]
                self.assertEqual(missing["indicator"], "UNKNOWN")
                self.assertFalse(missing["potential_application_paths"])

    def test_multiple_priorities(self):
        from test_enterprise_datacenter_scenarios import graph, batch
        twin = graph()
        records = []
        for case in ("SITE_POWER_LOSS", "COOLING_FAILURE", "NEUTRON_NETWORK_FAILURE",
                     "SAN_MULTIPATH_DEGRADED", "NAS_QUOTA_EXHAUSTION", "OBJECT_API_ERRORS"):
            records.extend(batch(case, 1, T))
        records.extend(batch("ESXI_HOST_DOWN", 2, "2026-01-01T09:01:00Z"))
        report = preview(records[::-1], twin)
        items = report["cascade_reviews"] + report["storage_reviews"]
        tiers = {r["metric"]: r["check_priority"] for r in items}
        self.assertEqual(tiers, {"site_power_available": 1, "rack_temperature_celsius": 1,
                                 "host_health": 2, "probe_loss_pct": 2, "active_paths": 3,
                                 "quota_free_bytes": 2, "http_5xx_rate": 2})
        host = next(r for r in items if r["metric"] == "host_health")
        self.assertEqual(len(host["upstream_candidates"]), 2)
        self.assertFalse(any(r["causality_established"] for r in items))
        incomplete, = preview(batch("SITE_POWER_LOSS", 1, T)[1:], twin)["cascade_reviews"]
        self.assertIsNone(incomplete["check_priority"])

    def test_cascade_direction(self):
        from test_enterprise_datacenter_scenarios import graph, batch
        twin = graph()
        def upstream(case, when, tick=1, host_tick=1):
            rows = batch(case, tick, T) + batch("ESXI_HOST_DOWN", host_tick, when)
            result = preview(rows[::-1]+rows[:1], twin)["cascade_reviews"]
            host, = [r for r in result if r["resource"] == P+"ESXI-PAR"]
            self.assertFalse(host["causality_established"])
            return host["upstream_candidates"]

        later = "2026-01-01T09:00:15Z"
        candidate, = upstream("SITE_POWER_LOSS", later)
        self.assertEqual(candidate["gap_seconds"], 15)
        self.assertEqual([edge["target_id"] for edge in candidate["dependency_path"]],
                         [P+n for n in ("PSU-PAR", "PDU-PAR", "UPS-PAR", "SITEPOWER-PAR")])
        for case in ("UPS_BATTERY_DEGRADED", "PSU_REDUNDANCY_LOSS", "NEUTRON_NETWORK_FAILURE"):
            self.assertEqual(upstream(case, later), [])
        for when in (T, "2026-01-01T08:59:59Z", "2026-01-01T09:02:01Z"):
            self.assertEqual(upstream("SITE_POWER_LOSS", when), [])
        self.assertEqual(upstream("SITE_POWER_LOSS", later, 2), [])
        next_tick = "2026-01-01T09:01:00Z"
        link, = upstream("SITE_POWER_LOSS", next_tick, host_tick=2)
        self.assertEqual((link["tick_delta"], link["gap_seconds"]), (1, 60))
        self.assertEqual(upstream("SITE_POWER_LOSS", next_tick, host_tick=3), [])
        self.assertEqual(upstream("SITE_POWER_LOSS", "2026-01-01T09:01:01Z", host_tick=2), [])
        rows = batch("SITE_POWER_LOSS", 1, T) + batch("ESXI_HOST_DOWN", 2, next_tick)
        for review in preview(rows, twin, 59)["cascade_reviews"]:
            self.assertFalse(review["upstream_candidates"])
        for entry in rows[4:]:
            entry["source"] = "other-lab"
        for review in preview(rows, twin)["cascade_reviews"]:
            self.assertFalse(review["upstream_candidates"])


if __name__ == "__main__":
    unittest.main()
