"""Loopback-only synthetic HTTP adapter for the existing vertical demo."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from vertical_demo import execute
from correlation_demo import correlate
from core_read import read_run
from lab_context import context, dynamic_context, get
from enterprise_context import Graph, normalize, ENTERPRISE_ROOTS
from policy_demo import simulation_decision
from copilot_context import answer
import os
from hitl_demo import ApprovalGate, DurableApprovalGate
from ingestion_demo import ingest
from ingestion_store import persist
from core_ingest import create_and_persist
from mattermost_demo import command, authenticate
from glpi_demo import preview as glpi_preview

EVENT = {"id": "synthetic-001", "source": "synthetic-monitor",
         "severity": "critical", "resource": "demo-node-01",
         "tenant": "synthetic-demo"}

def enterprise_projection(graph, details, run, clock, search_query=None):
    result=graph.project(details,run)
    if clock is None:
        return result
    # Scope comes from the verified graph projection, never a caller's search filter.
    scope={v for row in result["timeline"] for k,v in row.items()
           if k in ("asset_id","application_id","group_id","user_id")}
    if not scope:
        scope={n["node_id"] for nodes in result["potential_exposure"].values() for n in nodes}
    scope.add(result["root"])
    query=" ".join(str(row.get("message",""))+" "+str(row.get("observation",{}).get("metric","")) for row in result["timeline"])[:512]
    history=clock.historical_documents(run["run_id"],scope,query if search_query is None else search_query)
    result["document_history"]={k:v for k,v in history.items() if k not in ("citations","lifecycle_citations","hybrid_retrieval","case_retrieval")}
    if history["state"]=="HISTORICAL_LOGICAL_VERSION":
        result["document_references"]=history["citations"]
        result["lifecycle_references"]=history["lifecycle_citations"]
        result["hybrid_retrieval"]=history["hybrid_retrieval"]
        result["case_retrieval"]=history["case_retrieval"]
    elif history["state"]=="PRE_E7_UNAVAILABLE":
        result["document_references"]=[]
    return result

NOC_WIDGET = "/copilot/copilot.js"
NOC_WIDGET_SHA256 = "4bc0fa65638cc5fee4919ccce33cb92efda0c8f236710e2ed56915e384853685"
NOC_BOARDS = {
    "/noc/gamma-redis.json": "64d0792c86afcdceac9faf2d3a5b131d678a44d17f3bced03ed2eb93d0abc7a2",
    "/noc/gamma-s3-2.json": "4321e9e4a58ae7c47d8619b4e705158b58b4960fad433bebd0ba66fe97e9c272",
    "/noc/gamma-s3-3.json": "8d25fe1b21f09799e18b40aff429ee75bc38a90243f358fdfce2ef99bce9842c",
    "/noc/gamma-s3-4.json": "812f0ccb78278654b665e3e99a617db170ad71fbd27bccc9470dc5ea0abfc875",
    "/noc/gamma-guided.json": "aec5d1ed49a8112dde9efb546bf8bc28c1ecfd3e2741f5b769e891b66b391da5",
    "/noc/gamma-vcenter.json": "7ae50de9228ff75ee010d0a35b60e1145ed6fe7ebb23f5fa60f627ad6273e28a",
    "/noc/gamma-archive.json": "a8263c15e7d0802dd78cbfc22894bd5033619768fb800c4660763c49b55edbd7",
    "/noc/gamma-core-noc.json": "fc73336f1bd60e29814f4e17d280633ecaef35413b3930539f25ad5da3771917",
    "/noc/gamma-shop-noc.json": "c18fad6d9a7e330a3235bb3b1df7532101569c694a7f968f5548288d71f1e926",
}

DEMO_SHOTS = {
    "/demo-shots/journal-2.png": "1f0bf30b1aa1d1b75143a9c7accf7156e2eabbfff8af8103223caf79e3abebaf",
    "/demo-shots/journal-3.png": "7a6747b46deeae1956748fac5abda60b45a38cbcaa5ffd3b178aca245a225f00",
    "/demo-shots/journal-4.png": "74eb42746dcf8bea4d345a8511078f63d9bd36f8a7ff06a289f860e620de293d",
    "/demo-shots/gamma-redis.png": "168dc8fb3a7387e3303c741623e5fb1c971477797129c2f2920b6c63130d21fa",
    "/demo-shots/gamma-s3-2.png": "69b48cf5623310150f69c1dc4b3935826fac017dadc105e10c8c685489d87c06",
    "/demo-shots/gamma-s3-3.png": "2c4e9a6db14109a48b1f29693cbf0bbbe5e6c09875b29497395e14f63a50bc7c",
    "/demo-shots/gamma-s3-4.png": "6d1fea60eab640231addd6e02f139c218726d6c71e6e1ecb669ad503b156c51c",
    "/demo-shots/decision-3.png": "19b3886cb337a7e864c2329353b4eaae47345c4775a2840d86388ea484956649",
    "/demo-shots/decision-4.png": "5e555cf25bfaf1c59645069c0bc61d22ac317f8d0ca8f2d02f4ee85669a4857c",
    "/demo-shots/review-3.png": "f1bf01b754cbb95de8e07430d7025d6dc8b22e57f04709955e50bf23c8076bb3",
    "/demo-shots/review-4.png": "5229500a057a2e9e71fed493efc2e57d8ca02629bbc1a841953144f360668ce9",
    "/demo-shots/relay-glpi.png": "1b4f437a30e72e9669dbfd3d3cb28e0cbe51e289376f72124d3f483da4515243",
    "/demo-shots/relay-mattermost.png": "f6baf5ddbbfd064e05af214cf54ccc6ed3186cf846aad831764a1db2acf8618f",
    "/demo-shots/relay-return.png": "7e576be593ced39d11e4a4eca192a6da69e4fd05bb6b7f73e306d8ca74a8ff82",
    "/demo-shots/mattermost.png": "437df2d7078234ee6cf2e16451447890bb452394fb3eacb57b1b0e082a0e2b46",
    "/demo-shots/glpi-s3-2.png": "f75f17e0b4f82ca65a6d870b95f2e93caef486b6326439cbfb509f6573b3a5c4",
    "/demo-shots/glpi-s3-3.png": "eb729bdca6b120785716041a1c2c9cc7694acfd376393ab4ab470ac676214598",
    "/demo-shots/glpi-s3-4.png": "1f30548c87170bf8de09d6c3102db6d34702bdcbc0f427db362346f76a7b05db",
    "/demo-shots/grafana-guided.png": "b0b117da8589ba25d163c3bdc60283ace1fd2305a586579dcdef5f1dc5c3f2d4",
    "/demo-shots/grafana-vcenter.png": "7c60b5aff91fefd0105b7ecfe6d2ba7b9313c1916b63355268bcf9887e21a9b7",
    "/demo-shots/gamma-core-noc-0.png": "2ff01b6a068ae937cb234862f157e049143d73aaec4bb39c90acc9e5025dc508",
    "/demo-shots/gamma-shop-noc-0.png": "8bccd827bb01e5ac6684ad69bc688fbf8fc2d4984546fb197c45b2a85da9675a",
    "/demo-shots/grafana-noc.png": "fbba129d200c901edbc89ea874d8a1cbb3534f7701edb1d261193d7f685a1b07",
    "/demo-shots/n8n.png": "2c1e77c2fa2207af3542927a55b456fde1d9300b59f71eae29c8009a20fd1a74",
    "/demo-shots/glpi.png": "3921ca16bbf1196e69b2218d6b46ee0a10a4b88ec9cb7c384701a696d6a53b68",
    "/demo-shots/keep-gamma-desktop.png": "c3f108d5394fbbab6391226ec6c340624cfd5f08b9bb8a938a39d4b60feb19b1",
    "/demo-shots/keep-named-hd.png": "0cce134d2c492a22ab5c5c6c63b6f5e0c1061ea10b5961b2b670e4170566d9ad",
    "/demo-shots/enterprise-dossier-not-recovered-1920x1080.png": "a69f23d9d094e4c630f73f09cfba42bc2380c193b2a074e9d88b13959b95866d",
    "/demo-shots/enterprise-dossier-recovered-1920x1080.png": "005305ddac686f4966436ccde1c65f38e5f096c82dcd344e842885e542693627",
    "/demo-shots/enterprise-proxy-1920x1080.png": "aec6f6988de82c5f1793a331d3279f51b01dcb5bb9752d9f361d9b338bbe4837",
    "/demo-shots/gamma-live-run-1920x1080.png": "a39ba7c3cb2e3423fe9f38e7ce503f271dc97a2dc8442cac6ff7acf868e007d8",
    "/demo-shots/grafana-novashop-1920x1080.png": "2b594196b1f6b1ecf07c89a77cc475abd7a4089d10f5525fa0e5e6f8b7646d59",
    "/demo-shots/grafana-s3-1920x1080.png": "02366d1572c7dbf585b96032baba24dd06fd31861cbe4b491aa0c76758587f4a",
    "/demo-shots/guided-1920-latency-1.png": "962218a477c0d86dfd6c74995d995ee349604231bb659b2e9711b58f3b5c946a",
    "/demo-shots/guided-1920-payment-1.png": "bb4f4fb2e8f9afb122aa127f403d1b71770954fe35437ba6a440446b5fe5dfe3",
    "/demo-shots/guided-1920-payment-2.png": "9afa83dcfbb081439fd19e148449b4d10768f3c6c7b8f433f687f5377c8fa471",
    "/demo-shots/guided-1920-payment-3.png": "3bc868bd02bab55ee5e634938f60e7cfb8038b68f5b8ffa979b75ebcc18252ec",
    "/demo-shots/guided-1920-payment-4.png": "c56fa54446126156dc989db20b803b4817b670dfee920b48a39b421f8e4661bd",
    "/demo-shots/guided-1920-twin-1.png": "34abaa3f85956cf24b2460e21dd0f1c94d965dec636bdb04cf5fef4f40cbcad9",
    "/demo-shots/novashop-1920x1080.png": "ec9f977b6302a6add0aecf73caa50f10805f3affdb7224e2e01372d8664d096e",
}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        from e17_operator_http import dispatch as dispatch_e17_operator
        if dispatch_e17_operator(self, getattr(self.server, 'e17_operator', None)):
            return
        collector_guard = getattr(self.server, 'collector_guard', None)
        if collector_guard is not None:
            from collector_http_boundary import dispatch
            if dispatch(self, **collector_guard):
                return
        if self.path == '/api/v1/mattermost/command':
            try:
                if self.headers.get('Content-Type','').split(';')[0] != 'application/x-www-form-urlencoded':
                    raise ValueError('form required')
                length=int(self.headers.get('Content-Length','0'))
                if not 0 < length <= 4096:
                    raise ValueError('invalid length')
                token,channel=self.server.mattermost_config
                body=self.rfile.read(length)
                authenticate(body,token,channel)
                core=read_run(*self.server.core_config)
                twin,evidence,node,expected=self.server.context_config
                run=core['run']
                if run['incident_id']!=expected or run['mode']!='DEMO':
                    raise ValueError('binding mismatch')
                details=context(twin,evidence,run['run_id'],node)
                self.reply(200,json.dumps(command(body,token,channel,core,details)).encode())
            except Exception:
                self.reply(403,b'{"error":"CHATOPS_UNVERIFIED","policy":"DENY"}')
            return
        if self.path not in ("/api/v1/hitl/dynamic/request","/api/v1/hitl/dynamic/decide","/api/v1/hitl/request","/api/v1/hitl/decide","/api/v1/ingest","/api/v1/ingest/persist","/api/v1/ingest/create","/api/v1/ingest/admit","/api/v1/glpi/preview","/api/v1/enterprise-clock/advance","/api/v1/enterprise-clock/capture","/api/v1/enterprise-clock/capture-technical","/api/v1/enterprise-clock/capture-scenarios","/api/v1/enterprise-search","/api/v1/enterprise-parametric/configure","/api/v1/enterprise-parametric/ai-review","/api/v1/enterprise-correlation/preview","/api/v1/enterprise-correlation/historical","/api/v1/enterprise-correlation/assessment","/api/v1/enterprise-correlation/rag-context","/api/v1/ai-telemetry","/api/v1/ai-decision","/api/v1/enterprise-correlation/ai-review","/api/v1/dependency/ai-review","/api/v1/dependency/ai-readback","/api/v1/dependency/preaction-readback","/api/v1/enterprise-proxy/ai-readback","/api/v1/enterprise-proxy/history"):
            self.reply(404,b'{"error":"NOT_FOUND"}')
            return
        try:
            if self.headers.get("Origin") != "http://127.0.0.1:%d" % self.server.server_port:
                raise ValueError("Origin mismatch")
            if self.headers.get("Content-Type") != "application/json":
                raise ValueError("JSON required")
            length=int(self.headers.get("Content-Length","0"))
            if not 0 < length <= 4096:
                raise ValueError("Invalid length")
            data=json.loads(self.rfile.read(length))
            if self.path=="/api/v1/enterprise-proxy/history":
                if (self.headers.get("Host")!="127.0.0.1:%d"%self.server.server_port
                    or self.headers.get("Transfer-Encoding") is not None
                    or type(data) is not dict or set(data)!={"run_id"}
                    or not isinstance(data["run_id"],str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",data["run_id"])
                    or self.server.enterprise_proxy_history is None):
                    raise ValueError("verified historical LAB scope required")
                result=self.server.enterprise_proxy_history.snapshot(data["run_id"])
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/enterprise-proxy/ai-readback":
                from ai_invocation_ledger import InvocationLedger
                if (self.headers.get("Host")!="127.0.0.1:%d"%self.server.server_port
                    or self.headers.get("Transfer-Encoding") is not None
                    or type(data) is not dict or set(data) not in ({"run_id"},{"run_id","review_id"})
                    or self.server.enterprise_clock is None
                    or self.server.core_config is None or self.server.context_config is None):
                    raise ValueError("verified LAB readback scope required")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                def load(rid):
                    return dynamic_context(port,token,rid,twin,evidence,node,include_signals=True,multiasset=True)
                result=InvocationLedger.enterprise_proxy_snapshot(self.server.enterprise_clock,load,
                    data["run_id"],data.get("review_id"))
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/dependency/preaction-readback":
                from ai_invocation_ledger import InvocationLedger
                if (self.headers.get("Host")!="127.0.0.1:%d"%self.server.server_port
                    or self.headers.get("Transfer-Encoding") is not None
                    or type(data) is not dict or set(data) not in ({"run_id"},{"run_id","review_id"})
                    or self.server.enterprise_clock is None
                    or self.server.core_config is None or self.server.context_config is None):
                    raise ValueError("verified LAB readback scope required")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                def load(rid):
                    return dynamic_context(port,token,rid,twin,evidence,node,include_signals=True,multiasset=True)
                result=InvocationLedger.preaction_snapshot(self.server.enterprise_clock,load,
                    data["run_id"],data.get("review_id"))
                self.reply(200,json.dumps(result).encode())
                return
            if self.path in ("/api/v1/dependency/ai-review","/api/v1/dependency/ai-readback"):
                execute_review=self.path.endswith("/ai-review")
                if (self.headers.get("Host")!="127.0.0.1:%d"%self.server.server_port
                    or self.headers.get("Transfer-Encoding") is not None
                    or not isinstance(data,dict) or (set(data)!={"run_id"} if execute_review else set(data) not in ({"run_id"},{"run_id","review_id"}))
                    or not isinstance(data["run_id"],str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",data["run_id"])
                    or self.server.ai_runtime is None):
                    raise ValueError("explicit verified dependency review required")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                def load(rid):
                    return dynamic_context(port,token,rid,twin,evidence,node,include_signals=True,multiasset=True)
                runtime=self.server.ai_runtime
                if execute_review:
                    result=runtime.execute_dependency(load,data["run_id"])
                elif "review_id" in data:
                    result=runtime.ledger.read_dependency(data["review_id"],load,data["run_id"])
                else:
                    result=runtime.ledger.find_dependency(load,data["run_id"],*runtime.providers)
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/ai-decision":
                from gamma_ai_telemetry import decision_snapshot
                if not isinstance(data,dict) or set(data)!={"review_id","run_ids"} or self.server.enterprise_clock is None:raise ValueError("invalid decision request")
                self.reply(200,json.dumps(decision_snapshot(self.server.enterprise_clock,data["review_id"],data["run_ids"])).encode())
                return
            if self.path=="/api/v1/ai-telemetry":
                from gamma_ai_telemetry import snapshot
                if not isinstance(data,dict) or set(data)!={"run_ids"} or self.server.enterprise_clock is None:raise ValueError("invalid telemetry request")
                self.reply(200,json.dumps(snapshot(self.server.enterprise_clock,data["run_ids"])).encode())
                return
            if self.path in ("/api/v1/enterprise-correlation/historical","/api/v1/enterprise-correlation/assessment","/api/v1/enterprise-correlation/rag-context","/api/v1/enterprise-correlation/ai-review"):
                from enterprise_historical_correlation import historical_preview
                if not isinstance(data,dict) or set(data)!={"run_ids","window_seconds"}:
                    raise ValueError("invalid historical correlation request")
                if self.path.endswith("/ai-review") and self.server.ai_runtime is None:
                    raise ValueError("AI runtime disabled")
                def load_history():
                    port,token,_=self.server.core_config
                    twin,evidence,node,_=self.server.context_config
                    graph=Graph(get(twin,"/api/twin/graph"))
                    def load(rid):
                        return dynamic_context(port,token,rid,twin,evidence,node,include_signals=True,multiasset=True)
                    return historical_preview(data["run_ids"],data["window_seconds"],graph,load)
                if self.path.endswith("/ai-review"):
                    result=self.server.ai_runtime.execute(load_history)
                    self.reply(200,json.dumps(result).encode())
                    return
                result=load_history()
                if self.path.endswith("/assessment"):
                    from historical_analyst_critic import assess
                    result=assess(result)
                elif self.path.endswith("/rag-context"):
                    from historical_rag_context import build
                    if self.server.enterprise_clock is None:raise ValueError("clock not configured")
                    result=build(result,self.server.enterprise_clock)
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/enterprise-correlation/preview":
                from enterprise_correlation import preview
                if not isinstance(data,dict) or set(data)!={"records","window_seconds"}:
                    raise ValueError("invalid correlation preview")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=preview(data["records"],graph,data["window_seconds"])
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/enterprise-parametric/ai-review":
                if (self.headers.get("Host")!="127.0.0.1:%d"%self.server.server_port
                    or self.headers.get("Transfer-Encoding") is not None
                    or not isinstance(data,dict) or set(data)!={"through_tick","lookback_ticks"}
                    or type(data["through_tick"]) is not int or not 1<=data["through_tick"]<=120
                    or type(data["lookback_ticks"]) is not int or not 1<=data["lookback_ticks"]<=8
                    or self.server.ai_runtime is None or self.server.enterprise_clock is None):
                    raise ValueError("explicit bounded modeled advisory required")
                def load_projection():
                    twin,_,_,_=self.server.context_config
                    graph=Graph(get(twin,"/api/twin/graph"))
                    return self.server.enterprise_clock.parametric_correlation(graph,**data)
                self.reply(200,json.dumps(self.server.ai_runtime.execute_modeled(load_projection)).encode())
                return
            if self.path=="/api/v1/enterprise-parametric/configure":
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.configure_parametric(data,graph)
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/enterprise-search":
                if (not isinstance(data,dict) or set(data)!={"run_id","query"} or not isinstance(data["query"],str)
                    or not 1<=len(data["query"])<=512 or self.server.enterprise_clock is None):
                    raise ValueError("invalid historical search")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                core,details=dynamic_context(port,token,data["run_id"],twin,evidence,node,include_signals=True,multiasset=True)
                result=enterprise_projection(Graph(get(twin,"/api/twin/graph")),details,core["run"],self.server.enterprise_clock,data["query"])
                if "hybrid_retrieval" not in result:
                    raise ValueError("historical corpus unavailable")
                self.reply(200,json.dumps({"run_id":result["run_id"],"incident_id":result["incident_id"],**result["hybrid_retrieval"],"case_retrieval":result["case_retrieval"]}).encode())
                return
            if self.path=="/api/v1/ingest":
                self.reply(200,json.dumps(ingest(data)).encode())
                return
            if self.path in ("/api/v1/enterprise-clock/advance","/api/v1/enterprise-clock/capture","/api/v1/enterprise-clock/capture-technical","/api/v1/enterprise-clock/capture-scenarios"):
                if not isinstance(data,dict) or set(data)!={"expected_tick"} or self.server.enterprise_clock is None:
                    raise ValueError("clock not configured or invalid command")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                def publish(rows):
                    graph=Graph(get(twin,"/api/twin/graph"))
                    roots={row["resource"] for row in rows}
                    if len(roots)!=1 or not roots<=ENTERPRISE_ROOTS:
                        raise ValueError("unbound model resource")
                    for row in rows:
                        graph.validate_signal(row["resource"],normalize(row["enterprise"],row["kind"]))
                    return create_and_persist(rows,port,token,evidence)
                if self.path.endswith("/capture-scenarios"):
                    result=self.server.enterprise_clock.capture_scenarios(data["expected_tick"],publish)
                elif self.path.endswith("/capture-technical"):
                    if self.server.technical_collector is None:
                        raise ValueError("technical collector not configured")
                    result=self.server.enterprise_clock.capture_technical(data["expected_tick"],self.server.technical_collector,publish)
                elif self.path.endswith("/capture"):
                    if self.server.enterprise_collector is None:
                        raise ValueError("collector not configured")
                    result=self.server.enterprise_clock.capture(data["expected_tick"],self.server.enterprise_collector,publish)
                else:
                    result=self.server.enterprise_clock.advance(data["expected_tick"],publish)
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/ingest/admit":
                from incident_admission import admit
                port,token,_=self.server.core_config
                twin,evidence,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                admission=admit(data,graph)
                # The existing explicit manual create route is intentionally unchanged.
                # Admission creates a DEMO run only; no execution command is issued.
                result={"admission":admission,"publication":None,"production_authorized":False}
                if admission["admitted"]:
                    result["publication"]=create_and_persist(data,port,token,evidence)
                self.reply(200,json.dumps(result).encode())
                return
            if self.path=="/api/v1/ingest/create":
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                # Explicit modeled catalogue selection, using the existing canonical
                # generators and the same graph/ingestion checks as raw signals.
                if type(data) is dict:
                    from enterprise_clock import model
                    import enterprise_catalog_v2 as v2
                    import enterprise_datacenter_scenarios as v3
                    if set(data)!={"campaign","scenario_id","tick"} or type(data["campaign"]) is not str or type(data["scenario_id"]) is not str:
                        raise ValueError("invalid modeled scenario selection")
                    library={v2.VERSION:v2,v3.VERSION:v3}.get(data["campaign"])
                    if library is None or data["scenario_id"] not in library.BY_ID:
                        raise ValueError("unknown modeled scenario")
                    step=model(data["tick"])
                    data=library.batch(data["scenario_id"],step["tick"],step["simulated_at"])
                if isinstance(data,list) and any(isinstance(row,dict) and "enterprise" in row for row in data):
                    graph=Graph(get(twin,"/api/twin/graph"))
                    roots={row["resource"] for row in data}
                    if len(roots)!=1 or not roots<=ENTERPRISE_ROOTS:
                        raise ValueError("one verified enterprise resource per incident required")
                    for row in data:
                        if "enterprise" not in row:
                            raise ValueError("mixed or unbound enterprise signal")
                        graph.validate_signal(row["resource"],normalize(row["enterprise"],row["kind"]))
                self.reply(200,json.dumps(create_and_persist(data,port,token,evidence)).encode())
                return
            if self.path in ("/api/v1/hitl/dynamic/request","/api/v1/hitl/dynamic/decide"):
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                core,details=dynamic_context(port,token,data["run_id"],twin,evidence,node,multiasset=True)
                run=core["run"]
                policy=simulation_decision(self.server.policy_port,len(details["evidence"]))
                if policy["policy_decision"]!="SIMULATE" or policy["simulation_only"] is not True:
                    raise ValueError("simulation decision required")
                args=(run["incident_id"],run["run_id"],details["evidence"])
                if self.path.endswith("/request"):
                    result=self.server.approval_gate.request(*args)
                else:
                    result=self.server.approval_gate.decide(data["request_id"],*args,data.get("approved"))
                result.update(run_id=run["run_id"],incident_id=run["incident_id"],production_authorized=False)
                self.reply(200,json.dumps(result).encode())
                return
            core=read_run(*self.server.core_config)
            twin,evidence,node,expected=self.server.context_config
            run=core["run"]
            if run["incident_id"]!=expected:
                raise ValueError("Incident mismatch")
            if self.path=="/api/v1/ingest/persist":
                if run["mode"]!="DEMO":
                    raise ValueError("DEMO required")
                self.reply(200,json.dumps(persist(data,evidence,run["run_id"])).encode())
                return
            details=context(twin,evidence,run["run_id"],node)
            if self.path=="/api/v1/glpi/preview":
                if run["mode"]!="DEMO":
                    raise ValueError("DEMO required")
                self.reply(200,json.dumps(glpi_preview(data["ticket"],data["followup"],core,details)).encode())
                return
            args=(expected,run["run_id"],details["evidence"])
            if self.path.endswith("/request"):
                result=self.server.approval_gate.request(*args)
            else:
                result=self.server.approval_gate.decide(data["request_id"],*args,data.get("approved"))
            self.reply(200,json.dumps(result).encode())
        except Exception as exc:
            if isinstance(self,ContainerLabHandler):
                # The explicit disposable profile logs only the exception class
                # and a code location, never the request, message, token or body.
                import traceback
                last=traceback.extract_tb(exc.__traceback__)[-1]
                print("GAMMA_REQUEST_UNVERIFIED",type(exc).__name__,Path(last.filename).name,last.lineno,flush=True)
            self.reply(503,b'{"error":"REQUEST_UNVERIFIED","policy":"DENY"}')

    def do_GET(self):
        from enterprise_status_portal import dispatch as enterprise_dispatch, with_link as enterprise_link
        if enterprise_dispatch(self):
            return
        from e32_archive_portal import dispatch as archive_dispatch, with_link
        page = getattr(self.server, "e32_archive_html", None)
        if archive_dispatch(self, page):
            return
        from n8n_gamma_referral import dispatch as n8n_referral_dispatch
        if n8n_referral_dispatch(self):
            return
        from e17_operator_http import dispatch_read
        if dispatch_read(self, getattr(self.server, 'e17_operator', None)):
            return
        if self.path == "/":
            operator = with_link(Path(__file__).with_name("operator.html").read_bytes(), page)
            if getattr(self.server, "enterprise_status_enabled", False):
                operator = enterprise_link(operator)
            if isinstance(self, HistoricalLabHandler):
                # This profile has no guided publication capability; never load
                # its launch controls or enlarge the historical GET allowlist.
                operator = operator.replace(b'<script src="/operator-guide.js"></script>', b'', 1)
            elif (Path(__file__).parent / "copilot" / "copilot.js").is_file():
                tag = b'<script src="/operator-guide.js"></script>'
                operator = operator.replace(tag, tag + b'<script src="/copilot/copilot.js"></script>', 1)
            self.reply(200, operator, "text/html; charset=utf-8")
        elif self.path == NOC_WIDGET and not isinstance(self, HistoricalLabHandler):
            try:
                from hashlib import sha256
                script = (Path(__file__).parent / "copilot" / "copilot.js").read_bytes()
                if sha256(script).hexdigest() != NOC_WIDGET_SHA256:
                    raise OSError("Unverified widget")
            except OSError:
                self.reply(404, b'{"error":"COPILOT_UNAVAILABLE"}')
            else:
                self.reply(200, script, "text/javascript; charset=utf-8")
        elif (self.path in DEMO_SHOTS or self.path in NOC_BOARDS) and not isinstance(self, HistoricalLabHandler):
            from hashlib import sha256
            try:
                image = (Path(__file__).parent / self.path[1:]).read_bytes()
            except OSError:
                image = b""
            if sha256(image).hexdigest() != (DEMO_SHOTS.get(self.path) or NOC_BOARDS.get(self.path)):
                self.reply(404, b'{"error":"CAPTURE_UNAVAILABLE"}')
            else:
                self.reply(200, image, "image/png" if self.path in DEMO_SHOTS else "application/json")
        elif self.path == "/operator-guide.js":
            try:
                guide = Path(__file__).with_name("operator-guide.js").read_bytes()
            except OSError:
                self.reply(503, b'{"error":"GUIDE_UNAVAILABLE","policy":"DENY"}')
            else:
                self.reply(200, guide, "text/javascript; charset=utf-8")
        elif self.path in ("/api/v1/demo", "/api/v1/demo?simulate=1"):
            result = execute(EVENT, approved=self.path.endswith("?simulate=1"))
            self.reply(200, json.dumps(result).encode())
        elif self.path == "/api/v1/incidents":
            second = {**EVENT, "id": "synthetic-002", "source": "synthetic-log",
                      "severity": "warning"}
            self.reply(200, json.dumps(correlate([EVENT, second])).encode())
        elif self.path.startswith("/api/v1/ai-stored-review?"):
            try:
                from core_read import read_catalog
                from gamma_ai_telemetry import latest_for_incident
                match=re.fullmatch(r"/api/v1/ai-stored-review\?run_id=(RUN-[A-F0-9]{16})&incident_id=(INC-CI-INGEST-[a-f0-9]{32})",self.path)
                if (not match or self.server.ai_runtime is None
                        or self.headers.get("Origin") not in (None,"http://127.0.0.1:%d"%self.server.server_port)):
                    raise ValueError("unavailable review")
                port,token,_=self.server.core_config
                result=latest_for_incident(self.server.enterprise_clock,read_catalog(port,token),*match.groups())
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"policy":"DENY","error":"REVIEW_UNVERIFIED"}')
        elif self.path == "/api/v1/incident-catalog":
            try:
                # The browser receives only the bounded projection, not the internal token.
                if self.headers.get("Origin") not in (None, "http://127.0.0.1:%d" % self.server.server_port):
                    raise ValueError("foreign origin")
                from core_read import read_catalog
                port,token,_=self.server.core_config
                self.reply(200,json.dumps(read_catalog(port,token)).encode())
            except Exception:
                self.reply(503,b'{"error":"CATALOG_UNVERIFIED","policy":"DENY","production_authorized":false}')
        elif self.path == "/api/v1/core-run":
            config = self.server.core_config
            if config is None:
                self.reply(503, b'{"error":"CORE_NOT_CONFIGURED","policy":"DENY"}')
                return
            try:
                result = read_run(*config)
                self.reply(200, json.dumps(result).encode())
            except Exception:
                self.reply(503, b'{"error":"CORE_UNVERIFIED","policy":"DENY"}')
        elif self.path.startswith("/api/v1/autonomous-progress?run_id="):
            try:
                from autonomous_dispatch import progress_for_run
                if self.headers.get("Origin") not in (None,"http://127.0.0.1:%d"%self.server.server_port):
                    raise ValueError("foreign origin")
                rid=self.path.split("=",1)[1]
                if not re.fullmatch(r"RUN-[A-F0-9]{16}",rid) or self.server.enterprise_clock is None:
                    raise ValueError("verified local journal required")
                port,token,_=self.server.core_config
                core=read_run(port,token,rid)
                if core["run"]["run_id"]!=rid or core["run"]["mode"]!="DEMO" or core["production_authorized"] is not False:
                    raise ValueError("foreign run")
                result=progress_for_run(self.server.enterprise_clock,rid)
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"DISPATCH_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path.startswith("/api/v1/component-verification?run_id="):
            try:
                from recovery_verify import verify_component_archive
                if self.headers.get("Origin") not in (None,"http://127.0.0.1:%d"%self.server.server_port):
                    raise ValueError("foreign origin")
                rid=self.path.split("=",1)[1]
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                def load(run_id):
                    return dynamic_context(port,token,run_id,twin,evidence,node,include_signals=True,multiasset=True)
                self.reply(200,json.dumps(verify_component_archive(load,rid)).encode())
            except Exception:
                self.reply(503,b'{"error":"COMPONENT_VERIFY_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path.startswith("/api/v1/resolution-memory?run_id="):
            try:
                from autonomous_resolution_memory import catalog_for_run
                if self.headers.get("Origin") not in (None,"http://127.0.0.1:%d"%self.server.server_port):
                    raise ValueError("foreign origin")
                rid=self.path.split("=",1)[1]
                if not re.fullmatch(r"RUN-[A-F0-9]{16}",rid) or self.server.enterprise_clock is None:
                    raise ValueError("verified local memory required")
                port,token,_=self.server.core_config
                core=read_run(port,token,rid)
                if core["run"]["run_id"]!=rid or core["run"]["mode"]!="DEMO" or core["production_authorized"] is not False:
                    raise ValueError("foreign run")
                result=catalog_for_run(self.server.enterprise_clock,rid)
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"MEMORY_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path=="/api/v1/ai-runtime/status":
            try:
                runtime=self.server.ai_runtime
                routing=runtime.routing_status() if runtime is not None else {
                    "enabled":False,"breaker":None,"policy":None}
                self.reply(200,json.dumps({"classification":"SYNTHETIC_GAMMA_AI_RUNTIME_STATUS_E27",
                    "enabled":runtime is not None,"production_authorized":False,
                    "operational_decision":"DENY","dgx_routing":routing}).encode())
            except Exception:
                self.reply(503,b'{"error":"RUNTIME_STATUS_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path=="/api/v1/enterprise-discovery":
            try:
                if self.headers.get("Origin") not in (None,"http://127.0.0.1:%d"%self.server.server_port):
                    raise ValueError("foreign origin")
                from enterprise_catalog_contract import catalog_projection
                from enterprise_scenario_crosswalk import scenario_crosswalk
                result=catalog_projection()
                result["scenario_links"]=scenario_crosswalk()
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"DISCOVERY_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path=="/api/v1/enterprise-inventory":
            try:
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                roots=sorted(ENTERPRISE_ROOTS & graph.nodes.keys())
                self.reply(200,json.dumps({"classification":"SYNTHETIC_ENTERPRISE_INVENTORY",
                    "nodes":sorted(graph.nodes.values(),key=lambda n:n["node_id"]),
                    "edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in sorted(graph.edges)],
                    "incident_roots":roots,"production_authorized":False,"operational_decision":"DENY"}).encode())
            except Exception:
                self.reply(503,b'{"error":"INVENTORY_UNVERIFIED","policy":"DENY"}')
        elif self.path.startswith("/api/v1/enterprise-impact?root="):
            try:
                root=self.path.split("=",1)[1]
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                scope=graph.scope(root)
                self.reply(200,json.dumps({"classification":"SYNTHETIC_TOPOLOGICAL_IMPACT",
                    "root":root,"exposure_semantics":"INDIVIDUAL_ACCESS_ONLY" if graph.nodes[root]["type"]=="endpoint" else "TOPOLOGICAL_POTENTIAL_ONLY",
                    "potential_exposure":{k:[graph.nodes[n] for n in sorted(v)] for k,v in scope.items()},
                    "observed_outage_established":False,"production_authorized":False,"operational_decision":"DENY"}).encode())
            except Exception:
                self.reply(503,b'{"error":"IMPACT_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-datacenter-catalog":
            try:
                if self.headers.get("Origin") not in (None,"http://127.0.0.1:%d"%self.server.server_port):
                    raise ValueError("foreign origin")
                from enterprise_datacenter_scenarios import describe
                twin,_,_,_=self.server.context_config
                self.reply(200,json.dumps(describe(Graph(get(twin,"/api/twin/graph")))).encode())
            except Exception:
                self.reply(503,b'{"error":"DATACENTER_CMDB_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path=="/api/v1/enterprise-expanded-catalog":
            try:
                from enterprise_catalog_v2 import describe
                twin,_,_,_=self.server.context_config
                self.reply(200,json.dumps(describe(Graph(get(twin,"/api/twin/graph")))).encode())
            except Exception:
                self.reply(503,b'{"error":"EXPANDED_CMDB_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path=="/api/v1/enterprise-scenarios":
            try:
                from enterprise_scenarios import describe,VERSION
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                rows=describe()
                for row in rows: graph.scope(row["resource"])
                self.reply(200,json.dumps({"classification":"SYNTHETIC_SCENARIO_CATALOG","campaign":VERSION,"scenarios":rows,"production_authorized":False,"operational_decision":"DENY"}).encode())
            except Exception:
                self.reply(503,b'{"error":"SCENARIOS_UNVERIFIED","policy":"DENY"}')
        elif self.path.split("?",1)[0]=="/api/v1/enterprise-parametric/ai-review":
            try:
                origin="http://127.0.0.1:%d"%self.server.server_port
                if (self.headers.get("Host")!=origin.removeprefix("http://") or self.headers.get("Origin",origin)!=origin
                    or self.headers.get("Content-Length","0")!="0" or self.headers.get("Transfer-Encoding") is not None):
                    raise ValueError("foreign modeled review read")
                match=re.fullmatch(r"/api/v1/enterprise-parametric/ai-review\?review_id=(MAI-[a-f0-9]{32})",self.path)
                if match is None or self.server.ai_runtime is None:raise ValueError("modeled runtime unavailable")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                def load_projection(**window):
                    return self.server.enterprise_clock.parametric_correlation(graph,**window)
                result=self.server.ai_runtime.ledger.read_modeled(match.group(1),load_projection)
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"MODELED_REVIEW_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path.split("?",1)[0] in ("/api/v1/enterprise-parametric/correlation","/api/v1/enterprise-parametric/legacy-review"):
            # Historical modeled observations only, never caller-supplied events or plans.
            try:
                origin="http://127.0.0.1:%d" % self.server.server_port
                if self.headers.get("Host")!=origin.removeprefix("http://") or self.headers.get("Origin",origin)!=origin:
                    raise ValueError("foreign correlation origin")
                if self.headers.get("Content-Length","0")!="0" or self.headers.get("Transfer-Encoding") is not None:
                    raise ValueError("read-only request must not carry a body")
                match=re.fullmatch(r"/api/v1/enterprise-parametric/(correlation|legacy-review)\?through_tick=([1-9][0-9]{0,2})&lookback_ticks=([1-8])",self.path)
                if match is None or self.server.enterprise_clock is None:
                    raise ValueError("bounded historical observation window required")
                route=match.group(1)
                through,lookback=map(int,match.groups()[1:])
                if through>120:
                    raise ValueError("invalid tick")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.parametric_correlation(graph,through_tick=through,lookback_ticks=lookback,legacy_review=route=="legacy-review")
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"PARAMETRIC_CORRELATION_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path=="/api/v1/enterprise-parametric/observations":
            try:
                origin="http://127.0.0.1:%d" % self.server.server_port
                if self.headers.get("Host")!=origin.removeprefix("http://") or self.headers.get("Origin",origin)!=origin:
                    raise ValueError("foreign observation origin")
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                rows=self.server.enterprise_clock.parametric_observations()
                self.reply(200,json.dumps({"classification":"SYNTHETIC_PARAMETRIC_OBSERVATIONS",
                    "records":rows,"observed_outage_established":False,"observed_recovery_established":False,
                    "production_authorized":False,"operational_decision":"DENY"}).encode())
            except Exception:
                self.reply(503,b'{"error":"PARAMETRIC_OBSERVATIONS_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path=="/api/v1/enterprise-parametric":
            try:
                from enterprise_parametric import validate_graph
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                result=self.server.enterprise_clock.parametric_timeline()
                validate_graph(result["records"],Graph(get(twin,"/api/twin/graph")))
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"PARAMETRIC_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-triage":
            try:
                from enterprise_triage import validate_graph
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.triage_timeline()
                validate_graph(result["records"],graph)
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"TRIAGE_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-episodes":
            try:
                from enterprise_episodes import validate_graph
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.episode_timeline()
                validate_graph(result["records"],graph)
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"EPISODES_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-case-knowledge":
            try:
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.case_catalog()
                if any(not set(d["scope"])<=graph.nodes.keys() for d in result["documents"]):
                    raise ValueError("unbound case scope")
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"CASE_KNOWLEDGE_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-knowledge":
            try:
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.knowledge_catalog()
                if any(not set(d["scope"])<=graph.nodes.keys() for d in result["documents"]):
                    raise ValueError("unbound knowledge scope")
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"KNOWLEDGE_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-corpus":
            try:
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.document_catalog()
                if any(not set(d["scope"])<=graph.nodes.keys() for d in result["documents"]):
                    raise ValueError("unbound document scope")
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"CORPUS_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-activity":
            try:
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                twin,_,_,_=self.server.context_config
                graph=Graph(get(twin,"/api/twin/graph"))
                result=self.server.enterprise_clock.activity()
                for record in result["records"]:
                    graph.validate_signal(record["resource"],normalize(record["scope"],"metric"))
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"ACTIVITY_UNVERIFIED","policy":"DENY"}')
        elif self.path=="/api/v1/enterprise-clock":
            try:
                if self.server.enterprise_clock is None:
                    raise ValueError("clock not configured")
                self.reply(200,json.dumps(self.server.enterprise_clock.status()).encode())
            except Exception:
                self.reply(503,b'{"error":"CLOCK_UNVERIFIED","policy":"DENY"}')
        elif self.path.startswith("/api/v1/novashop-context?run_id="):
            try:
                origin="http://127.0.0.1:%d"%self.server.server_port
                rid=self.path.split("=",1)[1]
                if (self.headers.get("Host")!=origin.removeprefix("http://")
                    or self.headers.get("Origin",origin)!=origin
                    or not re.fullmatch(r"RUN-[A-F0-9]{16}",rid)):
                    raise ValueError("verified local Run required")
                from novashop_context import read_context
                port,token,_=self.server.core_config
                twin,evidence,_,_=self.server.context_config
                result=read_context(port,token,rid,twin,evidence)
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"NOVASHOP_CONTEXT_UNVERIFIED","operational_decision":"DENY","production_authorized":false}')
        elif self.path.startswith("/api/v1/enterprise-context?run_id="):
            try:
                run_id=self.path.split("=",1)[1]
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                core,details=dynamic_context(port,token,run_id,twin,evidence,node,include_signals=True,multiasset=True)
                graph=Graph(get(twin,"/api/twin/graph"))
                result=enterprise_projection(graph,details,core["run"],self.server.enterprise_clock)
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"ENTERPRISE_CONTEXT_UNVERIFIED","policy":"DENY"}')
        elif self.path.startswith("/api/v1/dns/recovery?"):
            try:
                from urllib.parse import parse_qs,urlsplit
                from dns_measurement import compare_persisted
                origin="http://127.0.0.1:%d" % self.server.server_port
                if self.headers.get("Host")!=origin.removeprefix("http://") or self.headers.get("Origin",origin)!=origin:
                    raise ValueError("foreign origin")
                params=parse_qs(urlsplit(self.path).query,strict_parsing=True,max_num_fields=2)
                if set(params)!={"original_run_id","comparison_run_id"} or any(len(v)!=1 for v in params.values()):
                    raise ValueError("two selected Run IDs required")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                def load(rid):
                    return dynamic_context(port,token,rid,twin,evidence,node,include_signals=True,multiasset=True)
                result=compare_persisted(load,Graph(get(twin,"/api/twin/graph")),
                    original_run_id=params["original_run_id"][0],comparison_run_id=params["comparison_run_id"][0])
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"DNS_COMPARISON_UNVERIFIED","policy":"DENY","production_authorized":false}')
        elif self.path.startswith("/api/v1/e17/recovery?"):
            try:
                from urllib.parse import parse_qs,urlsplit
                from e17_readback import dynamic_recovery
                # Existing loopback-only demo, never a tenant-authorized portal.
                origin="http://127.0.0.1:%d" % self.server.server_port
                if self.headers.get("Host")!=origin.removeprefix("http://") or self.headers.get("Origin",origin)!=origin:
                    raise ValueError("foreign origin")
                params=parse_qs(urlsplit(self.path).query,strict_parsing=True,max_num_fields=2)
                if set(params)!={"original_run_id","comparison_run_id"} or any(len(v)!=1 for v in params.values()):
                    raise ValueError("two selected run IDs required")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                result=dynamic_recovery(port,token,twin,evidence,node,
                    params["original_run_id"][0],params["comparison_run_id"][0])
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"E17_RECOVERY_UNVERIFIED","policy":"DENY","production_authorized":false}')
        elif self.path.startswith("/api/v1/incident-context/dynamic?run_id="):
            try:
                run_id=self.path.split("=",1)[1]
                simulate=run_id.endswith("&decision=simulate")
                if simulate:
                    run_id=run_id.removesuffix("&decision=simulate")
                port,token,_=self.server.core_config
                twin,evidence,node,_=self.server.context_config
                historical=self.server.enterprise_proxy_history
                owned=historical.original_context(run_id) if historical is not None else None
                if owned is not None:
                    if simulate:
                        raise ValueError("historical proxy dossier is read-only")
                    core,details=owned
                    result={"core":core,"context":details,"copilot":answer(core,details),
                            "binding":"VERIFIED_DYNAMIC_LAB_NODE","production_authorized":False,
                            "historical_proxy_only":True}
                    self.reply(200,json.dumps(result).encode())
                    return
                core,details=dynamic_context(port,token,run_id,twin,evidence,node,include_signals=True,multiasset=True)
                scoped=any("enterprise" in row["signal"] for row in details.get("verified_signals",[]))
                enterprise=enterprise_projection(Graph(get(twin,"/api/twin/graph")),details,core["run"],self.server.enterprise_clock) if scoped else None
                details.pop("verified_signals",None)
                result={"core":core,"context":details,"copilot":answer(core,details),
                    "binding":"VERIFIED_DYNAMIC_LAB_NODE","production_authorized":False}
                if enterprise is not None:
                    result["enterprise_context"]=enterprise
                    result["copilot"]["enterprise_document_retrieval"]={
                        "run_id":run_id,"topology_sha256":enterprise["topology_sha256"],
                        "citations":enterprise["document_references"],"document_history":enterprise.get("document_history"),"lifecycle_citations":enterprise.get("lifecycle_references",[]),"hybrid_retrieval":enterprise.get("hybrid_retrieval"),"case_retrieval":enterprise.get("case_retrieval"),"production_authorized":False,
                        "llm_inference_performed":False,"operational_decision":"DENY"}
                    result["copilot"]["enterprise_scope"]={
                        "root":enterprise["root"],"exposure_semantics":enterprise["exposure_semantics"],
                        "potential_application_ids":[x["node_id"] for x in enterprise["potential_exposure"]["applications"]],
                        "potential_user_ids":[x["node_id"] for x in enterprise["potential_exposure"]["users"]],
                        "reported_user_ids":enterprise["reported_user_ids"],
                        "observed_outage_established":False}
                    if enterprise["root"] in ENTERPRISE_ROOTS:
                        scope=result["copilot"]["enterprise_scope"]
                        result["copilot"]["answer"]=(f"Incident {enterprise['incident_id']}: "
                            f"{len(scope['potential_application_ids'])} potentially exposed applications or user-access contexts; "
                            f"{len(scope['potential_user_ids'])} potentially exposed users; "
                            f"{len(details['evidence'])} verified evidence records. "
                            "Root cause UNKNOWN. Operational action DENY.")
                if simulate:
                    result["simulation"]=simulation_decision(self.server.policy_port,len(details["evidence"]))
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503,b'{"error":"CONTEXT_UNVERIFIED","policy":"DENY"}')
        elif self.path in ("/api/v1/incident-context", "/api/v1/incident-context?decision=simulate"):
            try:
                core = read_run(*self.server.core_config)
                twin_port, evidence_port, node_id, expected_incident = self.server.context_config
                run = core["run"]
                if run["incident_id"] != expected_incident:
                    raise ValueError("incident binding mismatch")
                details = context(twin_port, evidence_port, run["run_id"], node_id)
                result={"core":core,"context":details,
                    "binding":"EXPLICIT_SYNTHETIC_LAB_CONFIG","production_authorized":False}
                result["copilot"]=answer(core,details)
                if self.path.endswith("?decision=simulate"):
                    result["simulation"]=simulation_decision(self.server.policy_port,len(details["evidence"]))
                self.reply(200,json.dumps(result).encode())
            except Exception:
                self.reply(503, b'{"error":"CONTEXT_UNVERIFIED","policy":"DENY"}')
        else:
            self.reply(404, b'{"error":"NOT_FOUND"}')

class ContainerLabHandler(Handler):
    def trusted_origin(self):
        origin="http://127.0.0.1:18080"
        return self.headers.get("Host")=="127.0.0.1:18080" and self.headers.get("Origin",origin)==origin

    def do_GET(self):
        if not self.trusted_origin():
            self.reply(403,b'{"policy":"DENY"}')
        else:
            super().do_GET()

    def do_POST(self):
        if not self.trusted_origin():
            self.reply(403,b'{"policy":"DENY"}')
        else:
            super().do_POST()

class HistoricalLabHandler(Handler):
    """Fixed read-only HTTP surface for the deployment-owned historical LAB."""
    def trusted_origin(self):
        host="127.0.0.1:%d" % self.server.server_port
        return self.headers.get("Host")==host and self.headers.get("Origin","http://"+host)=="http://"+host

    def do_GET(self):
        if not self.trusted_origin() or (self.path not in ("/","/api/v1/incident-catalog") and not re.fullmatch(
                r"/api/v1/(?:incident-context/dynamic|resolution-memory)\?run_id=RUN-[A-F0-9]{16}",self.path)):
            self.reply(403,b'{"policy":"DENY","production_authorized":false}')
            return
        super().do_GET()

    def do_POST(self):
        if not self.trusted_origin() or self.path!="/api/v1/enterprise-proxy/history":
            self.reply(403,b'{"policy":"DENY","production_authorized":false}')
            return
        super().do_POST()


def server(port=0, core_config=None, context_config=None, policy_port=None, mattermost_config=None, enterprise_clock=None, enterprise_collector=None, technical_collector=None, ai_providers=None, *, container_lab=False, collector_guard=None, e17_operator=None, enterprise_proxy_history=None, historical_container_lab=False, e32_archive_html=None, enterprise_status_enabled=False, n8n_evidence_readback=None):
    if n8n_evidence_readback is not None:
        from n8n_guarded_evidence import N8nEvidenceReadback
        if (type(n8n_evidence_readback) is not N8nEvidenceReadback or core_config is None
            or enterprise_clock is None or historical_container_lab or enterprise_proxy_history is not None
            or n8n_evidence_readback.evidence_port==core_config[0]):
            raise ValueError("explicit synthetic guarded readback required")
    if type(enterprise_status_enabled) is not bool or (enterprise_status_enabled and (not container_lab or historical_container_lab or enterprise_proxy_history is not None)):
        raise ValueError("enterprise status requires explicit synthetic container profile")
    if e32_archive_html is not None:
        from e32_archive_portal import checked
        if not container_lab or historical_container_lab or enterprise_proxy_history is not None:
            raise ValueError("archive requires explicit synthetic container profile")
        checked(e32_archive_html)
    if historical_container_lab and enterprise_proxy_history is None:
        raise ValueError("explicit historical catalogue required")
    if enterprise_proxy_history is not None:
        from enterprise_proxy_gamma_history import EnterpriseProxyHistoryCatalog
        if (type(enterprise_proxy_history) is not EnterpriseProxyHistoryCatalog or container_lab
                or core_config is None or context_config is None
                or not getattr(enterprise_clock,"_historical_read_only",False)
                or any(x is not None for x in (policy_port,mattermost_config,enterprise_collector,
                        technical_collector,ai_providers,collector_guard,e17_operator))):
            raise ValueError("explicit read-only historical LAB required")
        if historical_container_lab:
            if (os.getenv("AIOPS_V3_GAMMA_CONTAINER_LAB")!="1"
                    or os.getenv("AIOPS_V3_GAMMA_HISTORY_LAB")!="1"
                    or os.getuid()!=1000 or port!=18080
                    or any(k in os.environ for k in ("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN",
                        "V3_ENTERPRISE_PROXY_READBACK_TOKEN","ENTERPRISE_PROXY_OWNER_INTERNAL_LAB"))):
                raise ValueError("explicit nonroot historical container LAB required")
    if e17_operator is not None:
        from e17_scoped_submission import ScopedSubmission
        if (type(e17_operator) is not ScopedSubmission or container_lab or collector_guard is not None
                or os.environ.get('GITHUB_ACTIONS') != 'true' or os.getuid()!=1000
                or port!=0 or enterprise_clock is not e17_operator.gate.clock
                or not isinstance(e17_operator.gate, DurableApprovalGate)):
            raise ValueError('explicit disposable E17 operator episode required')
    # Explicit, loopback-only LAB activation. No automatic provisioning or
    # trust in request-supplied scope, database paths, or publisher callbacks.
    guarded_config = None
    if collector_guard is not None:
        from collector_admission_fence import scope_key
        from collector_admission_archive import AdmissionArchive
        from continuous_collector import ROOT, port as lab_port
        if (container_lab or type(collector_guard) is not dict
                or set(collector_guard) != {'scope', 'authority', 'witness', 'restore_permitted', 'admission_archive'}
                or type(collector_guard['admission_archive']) is not AdmissionArchive
                or not all(callable(collector_guard[k]) for k in ('authority', 'witness', 'restore_permitted'))
                or core_config is None or context_config is None):
            raise ValueError('explicit isolated collector configuration required')
        scope = collector_guard['scope']
        scope_key(scope)
        core_port, core_token, _ = core_config
        twin_port, evidence_port, node_id, _ = context_config
        if scope[1] != ROOT or node_id != ROOT:
            raise ValueError('collector root mismatch')
        ports = [lab_port(p) for p in (core_port, twin_port, evidence_port)]
        if len(set(ports)) != len(ports) or (port != 0 and (lab_port(port) in ports)):
            raise ValueError('distinct isolated service ports required')
        if (not isinstance(core_token, str) or not 32 <= len(core_token) <= 256
                or any(not 33 <= ord(c) <= 126 for c in core_token)):
            raise ValueError('invalid Core credential')
        guarded_config = dict(collector_guard,
            graph_reader=lambda: Graph(get(twin_port, '/api/twin/graph')),
            publish_records=lambda rows: create_and_persist(rows, core_port, core_token, evidence_port),
            read_context=lambda run_id: dynamic_context(core_port, core_token, run_id,
                twin_port, evidence_port, node_id, include_signals=True))
    if container_lab:
        if os.environ.get("AIOPS_V3_GAMMA_CONTAINER_LAB")!="1" or os.getuid()==0 or port!=18080 or enterprise_clock is None:
            raise ValueError("explicit nonroot synthetic container profile required")
        http=ThreadingHTTPServer(("0.0.0.0",port),ContainerLabHandler)
    elif enterprise_proxy_history is not None:
        http=ThreadingHTTPServer(("0.0.0.0" if historical_container_lab else "127.0.0.1",port),HistoricalLabHandler)
    else:
        http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if guarded_config is not None and (http.server_port in ports or http.server_port in (7770, 7777, 7790)):
        http.server_close()
        raise ValueError('unverified collector listener port')
    http.n8n_evidence_readback = n8n_evidence_readback
    http.enterprise_status_enabled = enterprise_status_enabled
    http.e32_archive_html = e32_archive_html
    http.enterprise_proxy_history = enterprise_proxy_history
    http.e17_operator = e17_operator
    http.collector_guard = guarded_config
    http.core_config = core_config
    http.context_config = context_config
    http.policy_port = policy_port
    http.mattermost_config = mattermost_config
    http.approval_gate = DurableApprovalGate(enterprise_clock) if enterprise_clock is not None else ApprovalGate()
    http.enterprise_clock = enterprise_clock
    http.enterprise_collector = enterprise_collector
    http.technical_collector = technical_collector
    http.ai_runtime = None
    if ai_providers is not None:
        try:
            from ai_runtime import AdvisoryRuntime
            if core_config is None or context_config is None:raise ValueError("verified service configuration required")
            forbidden=(http.server_port,core_config[0],context_config[0],context_config[1],policy_port)
            http.ai_runtime=AdvisoryRuntime(enterprise_clock,ai_providers,forbidden)
        except Exception:
            http.server_close()
            raise
    return http

if __name__ == "__main__":
    config = None
    if os.environ.get("V3_LAB_CORE_PORT"):
        config = (int(os.environ["V3_LAB_CORE_PORT"]),
                  os.environ["V3_LAB_CORE_TOKEN"], os.environ["V3_LAB_RUN_ID"])
    with server(core_config=config) as http:
        print("Synthetic demo: http://127.0.0.1:%d" % http.server_port, flush=True)
        http.serve_forever()
