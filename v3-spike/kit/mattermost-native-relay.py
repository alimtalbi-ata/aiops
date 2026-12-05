"""CI-only native Mattermost relay: private socket, loopback GAMMA, verified lab context."""
import http.client
import json
import os
from pathlib import Path
import re
import socketserver
import sys
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"vertical"))
from http_demo import server
from mattermost_demo import authenticate, command
from importlib import import_module
sys.path.insert(0,str(Path(__file__).resolve().parent/"multiconsole"))
binding_api=import_module("incident-binding")

def port(name):
    value=int(os.environ[name])
    if not 1024<=value<=65535 or value in (7770,7777,7790):
        raise ValueError("invalid isolated lab port")
    return value

def main():
    os.umask(0o077)
    root=Path(os.environ["MM_LAB_BINDING_DIR"])
    if not root.is_absolute() or root.resolve()!=root or root.stat().st_uid!=os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError("private binding directory required")
    binding_path=root/"binding.json"
    if binding_path.is_symlink() or binding_path.stat().st_uid!=os.getuid() or binding_path.stat().st_mode & 0o077:
        raise ValueError("private binding file required")
    binding=json.loads(binding_path.read_text())
    token=binding["token"]
    channel=binding["channel_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{26,128}",token) or not re.fullmatch(r"[a-z0-9]{26}",channel):
        raise ValueError("invalid command binding")
    selected=binding_api.load()
    e12=os.environ.get("V3_MM_E12","0")=="1"
    if e12:
        if selected or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.environ.get("GITHUB_REF_NAME")!="v3-spike/po-shared-runtime-20261204" or os.environ.get("V3_SHARED_BASE")!="1" or os.getuid()==0:
            raise ValueError("isolated E12 only")
        manifest_path=Path(os.environ["RUNNER_TEMP"])/"v3-observability/e12-cases.json"
        if not manifest_path.is_file() or manifest_path.is_symlink() or manifest_path.stat().st_uid!=os.getuid() or manifest_path.stat().st_size>65536:
            raise ValueError("private E12 manifest")
        manifest=json.loads(manifest_path.read_text())
        if manifest["classification"]!="V3_E12_CANONICAL_MODELED_CASE_PROJECTION" or manifest["source_sha"]!=os.environ["GITHUB_SHA"] or manifest["production_authorized"] is not False or manifest["operational_decision"]!="DENY":
            raise ValueError("E12 provenance")
        cases={c["run_id"]:c for c in manifest["cases"]}
        if len(cases)!=len(manifest["cases"]) or len(cases)!=16:
            raise ValueError("E12 inventory")
        origin=urlsplit(os.environ["V3_MM_E12_GAMMA"])
        if origin.scheme!="http" or origin.hostname!="127.0.0.1" or origin.port in (None,7770,7777,7790) or os.environ["V3_MM_E12_GAMMA"]!=f"http://127.0.0.1:{origin.port}":
            raise ValueError("dedicated loopback")
        def e12_read(rid):
            if not re.fullmatch(r"RUN-[A-F0-9]{16}",rid) or rid not in cases:
                raise ValueError("unknown run")
            c=cases[rid]
            conn=http.client.HTTPConnection("127.0.0.1",origin.port,timeout=20)
            try:
                conn.request("GET","/api/v1/incident-context/dynamic?run_id="+rid)
                response=conn.getresponse();raw=response.read(4194305)
                if response.status!=200 or len(raw)>4194304: raise ValueError("GAMMA context unavailable")
                actual=json.loads(raw)
            finally: conn.close()
            # Same verified canonical context contract, but scoped to four E12 references.
            if len(c["evidence"])!=4 or actual["production_authorized"] is not False:
                raise ValueError("E12 scope")
            binding_api.verify_context({"run_id":rid,"incident_id":c["incident_id"],"root":c["resource"],"evidence":c["evidence"]},actual["core"],actual["context"])
            return actual
    path=root/"gamma.sock"
    with server(core_config=(port("CORE_PORT"),os.environ["V3_LAB_TOKEN"],"RUN-CI-CONTEXT"),
                context_config=(port("TWIN_PORT"),port("EVIDENCE_PORT"),"NODE-CI-ROOT","INC-CI-CONTEXT"),
                policy_port=port("POLICY_PORT"),mattermost_config=(token,channel)) as gamma:
        worker=threading.Thread(target=gamma.serve_forever,daemon=True)
        worker.start()
        try:
            def read_context():
                route="/api/v1/incident-context/dynamic?run_id="+selected["run_id"] if selected else "/api/v1/incident-context"
                conn=http.client.HTTPConnection("127.0.0.1",gamma.server_port,timeout=20)
                try:
                    conn.request("GET",route)
                    response=conn.getresponse()
                    raw=response.read(65537)
                    if response.status!=200 or len(raw)>65536: raise ValueError("GAMMA context unavailable")
                    actual=json.loads(raw)
                finally:
                    conn.close()
                if selected:
                    binding_api.verify_context(selected,actual["core"],actual["context"])
                elif actual["core"]["run"]["run_id"]!="RUN-CI-CONTEXT" or not actual["context"]["evidence"]:
                    raise ValueError("unverified expected context")
                return actual
            if e12:
                for rid in cases: e12_read(rid)
                (root/"expected.json").write_text(json.dumps({"source_sha":manifest["source_sha"],"cases":list(cases.values())}))
            else:
                expected=read_context()
                (root/"expected.json").write_text(json.dumps({"run_id":expected["core"]["run"]["run_id"],
                    "incident_id":expected["core"]["run"]["incident_id"],"sources":expected["context"]["evidence"]}))
            class Handler(BaseHTTPRequestHandler):
                def log_message(self,*args):
                    pass
                def do_POST(self):
                    try:
                        size=int(self.headers.get("Content-Length","0"))
                        if self.path!="/api/v1/mattermost/command" or not 0<size<=4096:
                            raise ValueError("invalid request")
                        body=self.rfile.read(size)
                        text=authenticate(body,token,channel)
                        if e12:
                            match=re.fullmatch(r"incident (RUN-[A-F0-9]{16})",text)
                            if not match: raise ValueError("explicit E12 run required")
                            rid=match.group(1);actual=e12_read(rid);c=cases[rid]
                            refs="\n".join("- "+e["evidence_id"]+" | "+e["payload_hash"] for e in c["evidence"])
                            raw=json.dumps({"response_type":"ephemeral","text":
                                "**AIOPS V3 — MODELED LAB**\nIncident: "+c["incident_id"]+"\nRun: "+rid+
                                "\nScenario: "+c["scenario_id"]+"\nMetric: "+c["metric"]+
                                "\nBaseline: "+str(c["baseline"])+" "+c["unit"]+"\nFault: "+str(c["incident"])+" "+c["unit"]+
                                "\nRoot cause UNKNOWN. Operational action DENY.\n"+refs}).encode()
                        elif selected:
                            # Re-read the canonical dynamic GAMMA projection for every command.
                            actual=read_context()
                            raw=json.dumps(command(body,token,channel,actual["core"],actual["context"])).encode()
                        else:
                            conn=http.client.HTTPConnection("127.0.0.1",gamma.server_port,timeout=20)
                            try:
                                conn.request("POST",self.path,body,{"Content-Type":"application/x-www-form-urlencoded"})
                                response=conn.getresponse()
                                raw=response.read(65537)
                                if response.status!=200 or len(raw)>65536: raise ValueError("unverified backend")
                            finally:
                                conn.close()
                        status=200
                    except Exception:
                        status=403
                        raw=b'{"error":"UNVERIFIED","policy":"DENY"}'
                    self.send_response(status)
                    self.send_header("Content-Type","application/json")
                    self.send_header("Content-Length",str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
            with socketserver.UnixStreamServer(str(path),Handler) as relay:
                path.chmod(0o600)
                print("Private GAMMA relay ready",flush=True)
                relay.serve_forever()
        finally:
            gamma.shutdown()
            worker.join(5)

if __name__=="__main__":
    main()
