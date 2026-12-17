"""Isolated transport contract: no Docker daemon or action is used."""
import json,subprocess,unittest
from e17_history_reader import read_history

class HistoryReaderTests(unittest.TestCase):
    def exercise(self,mode):
        project="test";rid="RUN-"+"A"*16;receipt="b"*64
        report=json.dumps({"workflow_id":rid,"action_receipt_sha256":receipt}).encode()
        raw=json.dumps({"classification":"V3_E17_TEMPORAL_HISTORY_PROJECTION","workflow_id":rid,
                        "action_receipt_sha256":receipt,"activity_attempt":1,"production_authorized":False}).encode()
        bom={"images":{"temporal":{"engine_image_id":"temporal-image"},
                       "worker":{"engine_image_id":"worker-image","reference":"127.0.0.1:15080/aiops-v3/worker@sha256:"+"a"*64}}}
        calls=[];created=[];removed=[]
        def run(*args,**kw):
            self.assertEqual(args,("ps","-q","temporal"))
            return b"abcdef123456"
        def docker(*args,**kw):
            calls.append(args[0])
            if args[:2]==("network","inspect"):
                return json.dumps([{"Internal":True,"Labels":{"com.docker.compose.project":project}}]).encode()
            if args[:2]==("inspect","--type"):
                if args[-1]=="abcdef123456":
                    item={"State":{"Running":True,"Health":{"Status":"healthy"}},"Image":"temporal-image",
                          "Config":{"Labels":{"com.docker.compose.project":project}},
                          "NetworkSettings":{"Networks":{"backend":{}}}}
                else:
                    item={"Image":"worker-image","HostConfig":{"PortBindings":None},"Mounts":[],
                          "NetworkSettings":{"Networks":{"backend":{}}},"Config":{"Entrypoint":["python"]}}
                return json.dumps([item]).encode()
            if args[0]=="create":
                ident=str(len(created)+1)*64;created.append(ident);return ident.encode()
            if args[0]=="start":
                if mode in ("timeout","double","cleanup") and (len(created)==1 or mode=="double"):
                    raise subprocess.TimeoutExpired(args,60)
                return b'{}' if mode=="semantic" else raw
            if args[0]=="rm":
                removed.append(args[-1])
                if mode=="cleanup":raise ValueError("cleanup failed")
                return b""
            raise AssertionError(args)
        if mode in ("normal","timeout"):
            self.assertEqual(read_history(docker,run,bom,project,b"probe",report),raw)
        else:
            with self.assertRaises((ValueError,KeyError,subprocess.TimeoutExpired)):
                read_history(docker,run,bom,project,b"probe",report)
        self.assertEqual(len(created),2 if mode in ("timeout","double") else 1)
        self.assertEqual(removed,created)
        self.assertEqual(calls.count("start"),len(created))
    def test_normal(self):self.exercise("normal")
    def test_single_timeout(self):self.exercise("timeout")
    def test_double_timeout(self):self.exercise("double")
    def test_semantic_failure_no_retry(self):self.exercise("semantic")
    def test_cleanup_failure_no_retry(self):self.exercise("cleanup")
