"""Disposable loopback UDP DNS fixture; no system resolver changes.

The local controller injects/restores one fixed record. This component is not
a Policy admission or Worker action. No caller-supplied hostname, address,
port or command is accepted by the controller.
"""
import socket
import socketserver
import struct
import threading
import time
import secrets
from statistics import median

NAME=b"\x08payments\x07invalid\x00"
QUESTION=NAME+b"\x00\x01\x00\x01"
ANSWER=b"\xc0\x0c"+struct.pack("!HHIH",1,1,0,4)+socket.inet_aton("192.0.2.10")
N=5

class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        packet,sock=self.request
        if self.client_address[0]!="127.0.0.1" or len(packet)!=12+len(QUESTION):
            return
        ident,flags,qd,an,ns,ar=struct.unpack("!6H",packet[:12])
        if (flags,qd,an,ns,ar)!=(0x0100,1,0,0,0) or packet[12:]!=QUESTION:
            return
        with self.server.state_lock:
            failed=self.server.failed
            self.server.requests+=1
        response=struct.pack("!6H",ident,0x8182 if failed else 0x8180,1,0 if failed else 1,0,0)+QUESTION
        sock.sendto(response+(b"" if failed else ANSWER),self.client_address)

class DNSFixture:
    def __init__(self):
        self.server=socketserver.UDPServer(("127.0.0.1",0),Handler)
        self.server.state_lock=threading.Lock()
        self.server.failed=False
        self.server.requests=0
        self.target_id=secrets.token_hex(16)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        self.phase="NEW"
    def __enter__(self):
        if self.phase!="NEW":raise ValueError("fixture cannot be restarted")
        self.thread.start();self.phase="NOMINAL";return self
    def __exit__(self,*args):
        self.server.shutdown();self.server.server_close();self.thread.join(2)
        self.phase="CLOSED"
    def inject(self):
        with self.server.state_lock:
            if self.phase!="NOMINAL":raise ValueError("invalid injection phase")
            self.server.failed=True;self.phase="DEGRADED"
    def restore(self):
        with self.server.state_lock:
            if self.phase!="DEGRADED":raise ValueError("single restoration only")
            self.server.failed=False;self.phase="RESTORED"
    def probe(self):
        if self.phase not in ("NOMINAL","DEGRADED","RESTORED"):raise ValueError("fixture not active")
        results=[]
        for _ in range(N):
            tid=secrets.randbelow(65536)
            query=struct.pack("!6H",tid,0x0100,1,0,0,0)+QUESTION
            start=time.monotonic_ns()
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
                client.settimeout(.5)
                client.connect(self.server.server_address)
                client.send(query)
                try:raw=client.recv(512)
                except socket.timeout:raw=None
            elapsed=round((time.monotonic_ns()-start)/1e6,6)
            if raw is None:status="TIMEOUT"
            elif raw==struct.pack("!6H",tid,0x8180,1,1,0,0)+QUESTION+ANSWER:status="NOERROR_EXPECTED_A"
            elif raw==struct.pack("!6H",tid,0x8182,1,0,0,0)+QUESTION:status="SERVFAIL"
            else:status="INVALID_RESPONSE"
            results.append({"status":status,"latency_ms":elapsed})
        success=sum(r["status"]=="NOERROR_EXPECTED_A" for r in results)
        return {"queries":N,"successes":success,"failures":N-success,
                "failure_rate_pct":100*(N-success)/N,
                "median_latency_ms":median(r["latency_ms"] for r in results),"samples":results}

def campaign(*,restore=True):
    with DNSFixture() as fixture:
        nominal=fixture.probe()
        fixture.inject()
        degraded=fixture.probe()
        if restore:fixture.restore()
        after=fixture.probe()
        assert nominal["successes"]==N and all(r["status"]=="SERVFAIL" for r in degraded["samples"])
        assert fixture.server.requests==3*N
        verdict="RECOVERED" if after["successes"]==N else "NOT_RECOVERED"
        return {"classification":"MEASURED_LOOPBACK_DNS_COMPONENT","scenario_id":"DNS_FAILURE",
                "resource":"NODE-CI-ENT-DNS-PAR","target_id":fixture.target_id,
                "baseline":nominal,"incident":degraded,"after":after,"verdict":verdict,
                "controller_restorations":int(restore),"worker_executions":0,
                "policy_admissions":0,"ai_invocations":0,"production_authorized":False,
                "operational_decision":"DENY"}

if __name__=="__main__":
    import json
    a,b=campaign(),campaign(restore=False)
    assert a["verdict"]=="RECOVERED" and b["verdict"]=="NOT_RECOVERED"
    print(json.dumps({"result":"PASS","episodes":[a,b]},sort_keys=True))
