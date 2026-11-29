import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock
from e17_operator_http import dispatch, dispatch_read, PREFIX

RUN = 'RUN-'+'A'*16
KEY = 'k'*32
APP = {'run_id':RUN,'receipt_id':'HITL-'+'a'*32,'receipt_sha256':'b'*64}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,data):
        self.send_response(status)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        if not dispatch_read(self,self.server.scoped): self.reply(404,b'{}')
    def do_POST(self):
        if not dispatch(self,self.server.scoped): self.reply(404,b'{}')

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.http = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.service = Mock()
        self.service.request.return_value = {'request_id':KEY,'decision':'HUMAN_APPROVAL','operational_decision':'DENY'}
        self.service.decide.return_value = {'decision':'SIMULATE_ONLY','operational_decision':'DENY','production_authorized':False,'executed_on_host':False,'receipt_id':APP['receipt_id'],'receipt_sha256':APP['receipt_sha256']}
        self.service.submit.return_value = {'classification':'SYNTHETIC_E17_SUBMISSION_JOURNAL','run_id':RUN,'state':'SUBMITTED','disposition':'ATTEMPTED','operational_decision':'DENY','production_authorized':False,'verification':'UNKNOWN','automatic_retry':False}
        self.http.scoped = self.service
        self.thread = threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
    def close(self):
        self.http.shutdown(); self.http.server_close(); self.thread.join()
    def post(self,path,data,headers=None):
        host='127.0.0.1:%d'%self.http.server_port
        h={'Origin':'http://'+host,'Content-Type':'application/json'}
        h.update(headers or {})
        c=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=3)
        try:
            c.request('POST',path,body=data if isinstance(data,str) else json.dumps(data),headers=h)
            r=c.getresponse(); return r.status,json.loads(r.read())
        finally: c.close()
    def test_availability_read_only(self):
        path=PREFIX+'availability?run_id='+RUN
        valid={'run_id':RUN,'incident_id':'INC-CI-INGEST-'+'a'*32,'state':'AVAILABLE',
               'operational_decision':'DENY','production_authorized':False}
        self.service.availability.return_value=valid
        def read(headers=None):
            c=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=3)
            try:
                c.request('GET',path,headers=headers or {})
                r=c.getresponse();return r.status,json.loads(r.read())
            finally: c.close()
        self.assertEqual(read(),(200,valid))
        self.assertEqual(read({'Origin':'http://example.test'})[0],409)
        self.service.availability.assert_called_once_with(RUN)
        self.service.availability.return_value={**valid,'production_authorized':True}
        self.assertEqual(read()[0],409)
        self.http.scoped=None
        self.assertEqual(read()[0],404)
        self.service.request.assert_not_called()
        self.service.decide.assert_not_called()
        self.service.submit.assert_not_called()

    def test_explicit_commands(self):
        self.assertEqual(self.post(PREFIX+'request',{'run_id':RUN})[0],200)
        self.assertEqual(self.post(PREFIX+'decide',{'run_id':RUN,'request_id':KEY,'approved':True})[0],200)
        self.service.submit.assert_not_called()
        status,body=self.post(PREFIX+'submit',APP)
        self.assertEqual((status,body['state'],body['verification']),(200,'SUBMITTED','UNKNOWN'))
        self.service.submit.assert_called_once_with(RUN,{'receipt_id':APP['receipt_id'],'receipt_sha256':APP['receipt_sha256']})
    def test_disabled_default(self):
        self.http.scoped=None
        self.assertEqual(self.post(PREFIX+'submit',APP)[0],404)
        self.service.submit.assert_not_called()
    def test_invalid_requests(self):
        for path,body,headers in [(PREFIX+'submit',{**APP,'command':'other'},{}),
              (PREFIX+'submit',{**APP,'target_id':'c'*32},{}),
              (PREFIX+'submit',{**APP,'receipt_id':'bad'},{}),
              (PREFIX+'submit',{**APP,'receipt_sha256':'bad'},{}),
              (PREFIX+'submit',APP,{'Origin':'http://example.test'}),
              (PREFIX+'submit',APP,{'Host':'example.test'}),
              (PREFIX+'submit',APP,{'Content-Type':'text/plain'}),
              (PREFIX+'request','{"run_id":"'+RUN+'","run_id":"'+RUN+'"}',{}),
              (PREFIX+'decide',{'run_id':RUN,'request_id':KEY,'approved':1},{}),
              (PREFIX+'request',{'run_id':'bad'},{}),
              (PREFIX+'submit?x=1',APP,{})]:
            with self.subTest(path=path,body=body,headers=headers):
                self.assertIn(self.post(path,body,headers)[0],(404,409))
        self.service.request.assert_not_called();self.service.decide.assert_not_called();self.service.submit.assert_not_called()
    def test_response_projection(self):
        self.service.submit.return_value['internal_detail']='secret'
        self.assertNotIn('secret',str(self.post(PREFIX+'submit',APP)))
        for field,value in [('run_id','RUN-'+'B'*16),('verification','RECOVERED'),('automatic_retry',True),('production_authorized',True)]:
            with self.subTest(field=field):
                old=self.service.submit.return_value[field]
                self.service.submit.return_value[field]=value
                self.assertEqual(self.post(PREFIX+'submit',APP)[0],409)
                self.service.submit.return_value[field]=old
    def test_ambiguous_service_error(self):
        self.service.submit.side_effect=TimeoutError('secret')
        status,body=self.post(PREFIX+'submit',APP)
        self.assertEqual((status,body['state']),(409,'UNKNOWN'))
        self.assertNotIn('secret',str(body));self.service.submit.assert_called_once()

if __name__=='__main__': unittest.main()
