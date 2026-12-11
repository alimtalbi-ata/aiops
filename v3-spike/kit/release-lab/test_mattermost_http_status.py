"""Exercise the basic status probe via real loopback HTTP; Docker is controlled."""
import ast
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import threading
import unittest

from runtime_payload import json_unique, require


class MattermostStatus(unittest.TestCase):
    def test_only_the_exact_loopback_native_ping_is_accepted(self):
        path=Path(__file__).with_name("glpi_lab_lifecycle.py")
        tree=ast.parse(path.read_text())
        fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef)
                and x.name=="mattermost_http_probe")
        scope={"re":re,"require":require,"HTTPConnection":HTTPConnection,"json_unique":json_unique}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),scope)
        probe=scope[fn.name]
        visits=[]
        class HTTP(BaseHTTPRequestHandler):
            def log_message(self,*_): pass
            def do_GET(self):
                visits.append((self.path,self.headers.get("Authorization")))
                self.send_response(self.server.code)
                self.send_header("Content-Type","application/json")
                self.send_header("Location","/do-not-follow")
                self.end_headers(); self.wfile.write(self.server.body)
        listener=HTTPServer(("127.0.0.1",0),HTTP)
        task=threading.Thread(target=listener.serve_forever)
        task.start()
        self.addCleanup(task.join)
        self.addCleanup(listener.server_close)
        self.addCleanup(listener.shutdown)
        port=listener.server_port
        cid="a"*64
        row={"id":cid,"state":"running"}
        bound="127.0.0.1:"+str(port)
        def run(before=bound, after=bound):
            bindings=iter((before,after))
            def docker(*a):
                self.assertEqual(a,("port",cid,"8065/tcp"))
                return next(bindings)
            return probe(docker,row,port)
        listener.code=200;listener.body=b'{"status":"OK"}'
        self.assertEqual(run(),200)
        for supplied,after in (("0.0.0.0:"+str(port),bound),(bound,"127.0.0.1:42")):
            with self.assertRaises(ValueError): run(supplied,after)
        for code,body in ((302,b'{"status":"OK"}'),(200,b'{"status":"FAILED"}'),
                          (200,b'{"status":"OK","status":"OK"}')):
            listener.code=code;listener.body=body
            with self.assertRaises(ValueError): run()
        self.assertEqual(visits,[("/api/v4/system/ping",None)]*5)
