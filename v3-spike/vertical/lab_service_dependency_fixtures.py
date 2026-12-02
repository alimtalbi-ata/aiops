"""Measured disposable cache and broker proxies; no vendor or Worker authority."""
import queue
import socket
import socketserver
import threading
import time
import uuid

N = 5
KINDS = {"CACHE_CONNECTION_FAILURE": "MEASURED_LOOPBACK_CACHE_PROXY",
         "BROKER_CONSUMER_FAILURE": "MEASURED_INPROCESS_QUEUE_PROXY"}

class CacheHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(.5)
        with self.request.makefile('rb') as reader:
            if reader.readline(32) != b'GET fixture\n':
                return
        with self.server.state_lock:
            reply = b'UNAVAILABLE\n' if self.server.failed else b'VALUE fixture\n'
        self.request.sendall(reply)

class DependencyFixture:
    def __init__(self, kind):
        if kind not in KINDS:
            raise ValueError('unknown component')
        self.kind, self.target_id = kind, uuid.uuid4().hex
        self.state, self.attempts = 'NEW', 0
        self.server = self.thread = None
        self.messages = queue.Queue(maxsize=N)
        self.deliveries = queue.Queue(maxsize=N)
        self.consumer_paused = threading.Event()
        self.stop = threading.Event()

    def __enter__(self):
        if self.state != 'NEW':
            raise ValueError('fixture cannot reopen')
        if self.kind == 'CACHE_CONNECTION_FAILURE':
            self.server = socketserver.TCPServer(('127.0.0.1', 0), CacheHandler)
            self.server.failed = False
            self.server.state_lock = threading.Lock()
            self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
            self.thread.start()
        else:
            self.thread = threading.Thread(target=self._consume, daemon=True)
            self.thread.start()
        self.state = 'BASELINE'
        return self

    def __exit__(self, *_):
        self.state = 'CLOSED'
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(2)
        elif self.thread is not None:
            self.stop.set()
            self.thread.join(2)

    def _consume(self):
        while not self.stop.is_set():
            try:
                token = self.messages.get(timeout=.02)
            except queue.Empty:
                continue
            if not self.consumer_paused.is_set():
                self.deliveries.put_nowait(token)

    def inject(self):
        if self.state != 'BASELINE':
            raise ValueError('invalid injection')
        if self.server is not None:
            with self.server.state_lock:
                self.server.failed = True
        else:
            self.consumer_paused.set()
        self.state = 'FAULT'

    def restore(self, *, target_id):
        if self.state != 'FAULT' or self.attempts or target_id != self.target_id:
            raise ValueError('invalid or repeated restoration')
        self.attempts = 1
        if self.server is not None:
            with self.server.state_lock:
                self.server.failed = False
        else:
            self.consumer_paused.clear()
        self.state = 'RESTORED'

    def probe(self):
        if self.state not in ('BASELINE', 'FAULT', 'RESTORED'):
            raise ValueError('inactive target')
        samples = []
        for _ in range(N):
            start = time.monotonic_ns()
            if self.server is not None:
                try:
                    with socket.create_connection(self.server.server_address, timeout=.5) as conn:
                        conn.settimeout(.5)
                        conn.sendall(b'GET fixture\n')
                        with conn.makefile('rb') as reader:
                            reply = reader.readline(32)
                    status = {b'VALUE fixture\n':'SUCCESS', b'UNAVAILABLE\n':'UNAVAILABLE'}.get(reply, 'INVALID_RESPONSE')
                except OSError:
                    status = 'UNAVAILABLE'
            else:
                # Observe receipt from a separate local consumer, not its state.
                token = uuid.uuid4().hex
                self.messages.put_nowait(token)
                try:
                    delivered = self.deliveries.get(timeout=.1)
                    status = 'SUCCESS' if delivered == token else 'INVALID_RESPONSE'
                except queue.Empty:
                    status = 'UNAVAILABLE'
            samples.append({'status':status, 'elapsed_ns':time.monotonic_ns()-start})
        successes = sum(s['status']=='SUCCESS' for s in samples)
        return {'samples':samples, 'successes':successes, 'failures':N-successes}


def verify_component(kind, baseline, fault, after):
    """Independent verdict from samples, never a controller-supplied outcome."""
    if kind not in KINDS:
        raise ValueError('unknown component')
    counts = []
    for probe in (baseline, fault, after):
        if type(probe) is not dict or set(probe) != {'samples','successes','failures'} or type(probe['samples']) is not list or len(probe['samples']) != N:
            raise ValueError('invalid probe')
        for s in probe['samples']:
            if type(s) is not dict or set(s) != {'status','elapsed_ns'} or s['status'] not in ('SUCCESS','UNAVAILABLE','INVALID_RESPONSE') or type(s['elapsed_ns']) is not int or s['elapsed_ns'] <= 0:
                raise ValueError('invalid sample')
        count = sum(s['status']=='SUCCESS' for s in probe['samples'])
        if type(probe['successes']) is not int or type(probe['failures']) is not int or (probe['successes'],probe['failures']) != (count,N-count):
            raise ValueError('inconsistent counts')
        counts.append(count)
    if counts[:2] != [N,0] or any(s['status']!='UNAVAILABLE' for s in fault['samples']):
        raise ValueError('missing baseline or measured fault')
    return 'RECOVERED' if counts[2] == N else 'NOT_RECOVERED'


def campaign(kind, *, restore=True):
    if type(restore) is not bool:
        raise ValueError('restore must be boolean')
    with DependencyFixture(kind) as f:
        baseline = f.probe()
        f.inject()
        fault = f.probe()
        if restore:
            f.restore(target_id=f.target_id)
        after = f.probe()
        return {'incident_type':kind, 'classification':KINDS[kind], 'target_id':f.target_id,
                'baseline':baseline, 'incident':fault, 'after':after,
                'verdict':verify_component(kind,baseline,fault,after), 'controller_restorations':f.attempts,
                'worker_executions':0, 'policy_admissions':0, 'production_authorized':False,
                'operational_decision':'DENY', 'vendor_connection':False}

if __name__ == '__main__':
    import json
    print(json.dumps({'episodes':[campaign(k,restore=r) for k in KINDS for r in (True,False)]},sort_keys=True))
