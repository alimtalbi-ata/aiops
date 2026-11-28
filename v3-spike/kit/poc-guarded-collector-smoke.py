"""Actual rootless source-kit integration; synthetic target, no host action."""
from contextlib import contextmanager, closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'vertical'))
from collector_lab_config import SCOPE, private_file, paths, maintenance_lock, exclusive_file
from authority_restore_guard_candidate import snapshot as authority_snapshot
from fenced_durable_collector import FencedDurableCollector
from continuous_collector import port
from rootless_preflight import source_daemon_preflight


def require(ok, message):
    if not ok:
        raise AssertionError(message)


class Target(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != '/health':
            self.send_error(404)
            return
        time.sleep(self.server.delay)
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'OK')


class RecordingCollector(FencedDurableCollector):
    def publish(self, rows, correlation):
        self.test_rows = rows
        return super().publish(rows, correlation)


def request(gamma, route, token=None, data=None):
    origin = 'http://127.0.0.1:' + str(gamma)
    headers = {'Origin': origin}
    if token is not None:
        headers['Authorization'] = 'Bearer ' + token
    body = None
    if data is not None:
        headers['Content-Type'] = 'application/json'
        body = json.dumps(data, separators=(',', ':'), allow_nan=False).encode()
    with closing(http.client.HTTPConnection('127.0.0.1', gamma, timeout=30)) as conn:
        conn.request('POST' if data is not None else 'GET', route, body=body, headers=headers)
        res = conn.getresponse()
        raw = res.read(65537)
        require(len(raw) <= 65536 and res.headers.get('Cache-Control') == 'no-store', 'unverified response')
        return res.status, json.loads(raw)



def offline_authority_backup(root, destination):
    """Only on the stopped disposable GAMMA, with the actual maintenance lock."""
    control, authority_dir, _ = paths(root)
    source = authority_dir / "authority.db"
    with maintenance_lock(control):
        private_file(source)
        exclusive_file(destination)
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                require(dst.execute("PRAGMA integrity_check").fetchone() == ("ok",),
                        "authority backup integrity")
                expected = authority_snapshot(src)
                require(authority_snapshot(dst) == expected, "authority backup mismatch")
        private_file(destination)
    return expected


def offline_authority_replace(root, source, expected):
    control, authority_dir, _ = paths(root)
    authority = authority_dir / "authority.db"
    with maintenance_lock(control):
        private_file(source)
        private_file(authority)
        require(all(not Path(str(p) + suffix).exists() for p in (authority, source)
                    for suffix in ("-wal", "-shm", "-journal")), "authority sidecars present")
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
            require(authority_snapshot(db) == expected, "restore source digest mismatch")
        os.replace(source, authority)
        fd = os.open(authority_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        private_file(authority)
        with closing(sqlite3.connect(authority.as_uri() + "?mode=ro", uri=True)) as db:
            require(authority_snapshot(db) == expected, "restored authority mismatch")


def witness_archive_identity(root):
    control, _, witness_dir = paths(root)
    witness = witness_dir / "witness.db"
    private_file(witness)
    archive = control / "admission-archive"
    files = sorted(archive.iterdir())
    for file in files:
        private_file(file)
    with closing(sqlite3.connect(witness.as_uri() + "?mode=ro", uri=True)) as db:
        state = db.execute("SELECT state,digest,lease FROM guard WHERE id=1").fetchone()
    return state, hashlib.sha256(witness.read_bytes()).hexdigest(), {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def main():
    root = Path(os.environ.get('V3_ROOT', ''))
    require(os.getenv('GITHUB_ACTIONS') == 'true' and os.getuid() != 0
            and root == Path('/tmp/aiops-v3-rootless-ci') and root.resolve() == root,
            'disposable CI LAB required')
    source_daemon_preflight(root)
    env = dict(os.environ)
    env.pop('V3_DB_PASSWORD', None)
    env.pop('V3_LAB_TOKEN', None)
    project = 'aiops-v3-poc-' + hashlib.sha256(str(root).encode()).hexdigest()[:12]
    compose = ['docker', 'compose', '--project-name', project, '--env-file',
               str(root / 'poc.env'), '-f', str(HERE / 'compose.poc-source.yml')]

    def sql(query):
        return subprocess.check_output(compose + ['exec', '-T', 'postgres', 'psql',
            '-v', 'ON_ERROR_STOP=1', '-U', 'aiops', '-d', 'aiops', '-Atc', query],
            env=env, text=True, timeout=30).strip()

    def counts():
        return tuple(map(int, sql('select (select count(*) from aiops.incidents),'
            '(select count(*) from aiops.runs),(select count(*) from aiops.evidence),'
            '(select count(*) from aiops.execution_receipts)').split('|')))

    # Reuse the identical bounded 17-table + schema projection from the OCI
    # restore checker, rather than maintaining a second table allowlist.
    sys.path.insert(0, str(HERE / 'release-lab'))
    from e17_pg_restore import snapshot as postgres_snapshot, TABLES

    def snapshot():
        def query(statement):
            return subprocess.check_output(compose + ['exec', '-T', 'postgres', 'psql',
                '-X', '-qAt', '-v', 'ON_ERROR_STOP=1', '-U', 'aiops', '-d', 'aiops'],
                input=("SET TIME ZONE 'UTC';\n" + statement).encode(), env=env, timeout=30)
        return postgres_snapshot(query)

    launcher = [sys.executable, str(HERE / 'poc-gamma.py')]
    subprocess.run(launcher + ['--provision-collector'], env=env, check=True, timeout=60)
    token_file = root / 'collector-control' / 'collector.token'
    private_file(token_file)
    token = token_file.read_text().strip()
    journal = root / 'guarded-collector-journal'
    journal.mkdir(mode=0o700)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        gamma = port(sock.getsockname()[1])
    env['V3_GUARDED_GAMMA_PORT'] = str(gamma)

    @contextmanager
    def gamma_server(label):
        log = root / ('guarded-gamma-' + label + '.log')
        with log.open('x') as out:
            process = subprocess.Popen(launcher + ['--guarded-collector'], env=env,
                                       stdout=out, stderr=subprocess.STDOUT)
            try:
                for _ in range(60):
                    require(process.poll() is None, 'GAMMA exited before readiness')
                    if 'POC GAMMA: http://127.0.0.1:' + str(gamma) in log.read_text():
                        break
                    time.sleep(.5)
                else:
                    raise AssertionError('GAMMA readiness timeout')
                yield
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=10)
                        raise AssertionError('GAMMA failed bounded shutdown')

    restore_root = root / "collector-http-restore-qa"
    restore_root.mkdir(mode=0o700, exist_ok=False)
    stale = restore_root / "pre-admission.db"
    current = restore_root / "committed.db"
    stale_digest = offline_authority_backup(root, stale)
    observations = []
    before = counts()
    original = snapshot()
    require(len(original['tables']) == len(TABLES) == 17, 'incomplete PostgreSQL projection')
    with ThreadingHTTPServer(('127.0.0.1', 0), Target) as target:
        target.delay = .01
        thread = threading.Thread(target=target.serve_forever)
        thread.start()
        try:
            with gamma_server('initial'):
                with RecordingCollector(target.server_port, gamma, journal, scope=SCOPE,
                                        token=token, generation=0, initialize=True) as collector:
                    for _ in range(2):
                        observations.append(collector.observe())
                        time.sleep(1.1)
                    require(collector.state == 'ARMED', 'commissioning failed')
                    require(snapshot() == original, 'nominal windows wrote to PG')
                    target.delay = .12
                    for _ in range(2):
                        observations.append(collector.observe())
                        time.sleep(1.1)
                    require(collector.state == 'LATCHED' and observations[-1].get('published') is True,
                            'measured protected publication failed')
                    run_id = collector.run_id
                    rows = collector.test_rows
                    reference = collector.reconcile_reference()
                    require(reference['run_id'] == run_id, 'receipt mismatch')
                    expected = (before[0]+1, before[1]+1, before[2]+3, before[3])
                    require(counts() == expected, 'unexpected PG publication delta')
                    committed = snapshot()
                    for route in ('/api/v1/ingest/admit', '/api/v1/ingest/create',
                                  '/api/v1/ingest/persist', '/api/v1/enterprise-clock/advance'):
                        require(request(gamma, route, token, rows)[0] == 403, 'legacy bypass accepted')
                    require(request(gamma, '/api/v1/collector/admit', token,
                                    {'generation': 0, 'rows': rows})[0] == 403, 'replay accepted')
                    require(snapshot() == committed, 'refused request mutated PG')
            with gamma_server('restart'):
                with FencedDurableCollector(target.server_port, gamma, journal, scope=SCOPE,
                                            token=token, generation=0) as collector:
                    require(collector.state == 'LATCHED' and collector.run_id == run_id,
                            'collector restart lost state')
                    require(collector.reconcile_reference() == reference, 'restart receipt changed')
                    for delay in (.01, .01, .12, .12):
                        target.delay = delay
                        observations.append(collector.observe())
                        require(collector.state == 'LATCHED' and not observations[-1].get('published'),
                                'unexpected restart publication or local rearm')
                    status, result = request(gamma, '/api/v1/incident-context/dynamic?run_id=' + run_id)
                    require(status == 200 and result['context']['policy'] == 'DENY'
                            and len(result['context']['evidence']) == 3
                            and result['production_authorized'] is False, 'GAMMA readback mismatch')
                    require(snapshot() == committed and counts() == expected, 'restart mutated PG')
            current_digest = offline_authority_backup(root, current)
            require(current_digest != stale_digest, "authority did not change after admission")
            protected = witness_archive_identity(root)
            require(protected[0] == ("READY", current_digest, None)
                    and len(protected[2]) == 1, "committed witness/archive mismatch")
            try:
                offline_authority_replace(root, stale, stale_digest)
                require(witness_archive_identity(root) == protected, "stale restore changed witness/archive")
                # The actual launcher must fail before binding its HTTP server.
                stale_log = restore_root / "stale-launch.log"
                with stale_log.open("x") as out:
                    proc = subprocess.Popen(launcher + ["--guarded-collector"], env=env,
                                            stdout=out, stderr=subprocess.STDOUT)
                    try:
                        rc = proc.wait(timeout=20)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                            proc.wait(timeout=10)
                diagnostic = stale_log.read_text()
                require(rc != 0 and "unsafe LAB collector configuration" in diagnostic
                        and "POC GAMMA:" not in diagnostic, "stale activation not rejected")
                require(snapshot() == committed and witness_archive_identity(root) == protected,
                        "stale activation mutated persistent state")
            finally:
                offline_authority_replace(root, current, current_digest)
            with gamma_server("restored"):
                with FencedDurableCollector(target.server_port, gamma, journal, scope=SCOPE,
                                            token=token, generation=0) as collector:
                    require(collector.state == "LATCHED" and collector.run_id == run_id,
                            "restored collector journal mismatch")
                    require(collector.reconcile_reference() == reference,
                            "restored HTTP receipt mismatch")
                    # Replay the exact admission, then a different generation, and
                    # read the original receipt again. No publication is allowed.
                    statuses = []
                    for generation in (0, 1):
                        status, denial = request(gamma, "/api/v1/collector/admit", token,
                                                 {"generation": generation, "rows": rows})
                        require(status == 403 and denial == {"state":"UNKNOWN_BLOCKED","policy":"DENY"},
                                "restored admission replay accepted")
                        statuses.append(status)
                        require(snapshot() == committed and counts() == expected,
                                "restored admission changed PG")
                    require(collector.reconcile_reference() == reference,
                            "receipt changed after rejected replay")
            final_copy = restore_root / "verified.db"
            require(offline_authority_backup(root, final_copy) == current_digest,
                    "restored HTTP replay changed authority")
            require(witness_archive_identity(root) == protected and snapshot() == committed,
                    "restored HTTP replay changed witness/archive/PG")
            restore_proof = {"classification":"V3_COLLECTOR_HTTP_AUTHORITY_RESTORE",
                             "result":"PASS", "run_id":run_id,
                             "stale_activation_refused":True,
                             "authority_snapshot_sha256":current_digest,
                             "stale_snapshot_sha256":stale_digest,
                             "receipt_exact":True, "replay_http_statuses":statuses,
                             "pg_unchanged":True, "authority_unchanged":True,
                             "pg_tables":len(committed["tables"]),
                             "pg_rows":sum(row["rows"] for row in committed["tables"].values()),
                             "pg_schema_sha256":committed["schema_sha256"],
                             "pg_snapshot_sha256":hashlib.sha256(json.dumps(
                                 committed,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
                             "witness_unchanged":True, "archive_unchanged":True,
                             "independent_witness_failure_domain":False,
                             "atomic_multistore_recovery":False,
                             "production_authorized":False}
        finally:
            target.shutdown()
            thread.join(5)
            require(not thread.is_alive(), 'target thread leaked')
    report = {'classification': 'SYNTHETIC_GUARDED_COLLECTOR_SOURCE_LAB', 'result': 'PASS',
              'run_id': run_id, 'receipt': reference, 'pg_before': before, 'pg_after': expected,
              'nominal_no_write': True, 'legacy_and_replay_denied': True,
              'restart_receipt_exact': True, 'pg_snapshot_unchanged_after_commit': True,
              'observations': observations, 'rearm': 'NOT_RUN', 'physical_dr': 'NOT_RUN',
              'collector_http_authority_restore': restore_proof,
              'production_authorized': False}
    with (root / 'guarded-collector-report.json').open('x') as out:
        json.dump(report, out, sort_keys=True)
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
