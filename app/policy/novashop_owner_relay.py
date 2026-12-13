"""Internal HTTP-to-owner Unix relay. No Docker access and no generic proxy."""
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import re
import socket

SOCKET="/run/novashop-owner/owner.sock"
PREFIX="/internal/novashop-redis/"
DENY=b'{"operational_decision":"DENY","production_authorized":false}'

class OwnerConnection(http.client.HTTPConnection):
    def __init__(self):super().__init__("localhost",timeout=10)
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(12)
        super().setup()
    def log_message(self,*args):pass
    def do_GET(self):self.forward("GET")
    def do_POST(self):self.forward("POST")
    def reply(self,status,body):
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Connection","close")
        self.end_headers();self.wfile.write(body);self.close_connection=True
    def forward(self,method):
        if method=="GET" and self.path=="/health":
            self.reply(200,b'{"status":"ok","component":"novashop-private-relay"}');return
        valid=(method=="GET" and (self.path==PREFIX+"target" or re.fullmatch(PREFIX+r"(?:admission-input/NRI-[a-f0-9]{32}|receipt/LAB-[a-f0-9]{32})",self.path))
               or method=="POST" and self.path==PREFIX+"restore")
        if not valid:self.reply(404,DENY);return
        try:
            auth=self.headers.get_all("Authorization",[]);lengths=self.headers.get_all("Content-Length",[])
            if (self.headers.get("Transfer-Encoding") is not None or len(auth)!=1
                or not re.fullmatch(r"Bearer [a-f0-9]{64}",auth[0]) or len(lengths)>1):
                raise ValueError("invalid framing")
            n=int(lengths[0]) if lengths else 0
            if not 0<=n<=4096 or (method=="GET" and n):raise ValueError("invalid body")
            raw=self.rfile.read(n)
            if len(raw)!=n:raise ValueError("short body")
        except Exception:self.reply(422,DENY);return
        conn=OwnerConnection()
        try:
            conn.request(method,self.path,body=raw if method=="POST" else None,
                         headers={"Authorization":auth[0],"Content-Type":"application/json"})
            response=conn.getresponse();body=response.read(65537)
            if response.status not in (200,401,404,409,422) or len(body)>65536:raise ValueError("invalid owner response")
            json.loads(body)
            status=response.status
        except Exception:status,body=503,DENY
        finally:conn.close()
        self.reply(status,body)

if __name__=="__main__":
    ThreadingHTTPServer(("0.0.0.0",819),Handler).serve_forever()
