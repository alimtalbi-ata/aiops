"""Owner-scoped disposable capacity fixtures. No host saturation or Worker authority."""
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

SPECS={
    "CPU_SATURATION":("LAB_BOUNDED_PROCESS_PROXY","STOP_LAB_CPU_LOAD"),
    "DISK_CAPACITY":("LAB_LOGICAL_QUOTA","REMOVE_LAB_FIXTURE_FILES"),
    "DB_CONNECTION_SATURATION":("LAB_SIMULATED_POOL","RELEASE_LAB_CONNECTIONS"),
}

class CapacityFixture:
    """One local target, one fault, at most one explicit restore.

    This is the existing component fixture lifecycle, not an admission service.
    No externally supplied paths, process IDs, SQL, commands or host targets.
    The future trusted Worker adapter must independently bind its own receipt
    and admission to this owner; a fixture ID alone is NOT permission.
    """
    def __init__(self,kind):
        if kind not in SPECS:raise ValueError("unregistered fixture")
        self.kind=kind
        self.classification,self.action=SPECS[kind]
        self.target_id=uuid.uuid4().hex
        self.state="NEW"
        self.root=None
        self.process=None
        self.connections=[]
        self.attempts=0

    def __enter__(self):
        if self.state!="NEW":raise ValueError("fixture cannot reopen")
        self.root=tempfile.TemporaryDirectory(prefix="aiops-capacity-")
        self.path=Path(self.root.name)/("lab.db" if self.kind=="DB_CONNECTION_SATURATION" else "fixture.bin")
        self.state="BASELINE"
        return self

    def _active(self):
        if self.state not in ("BASELINE","FAULT","ATTEMPTED"):raise ValueError("inactive fixture")

    def probe(self):
        """Read current owned resource, not a cached expected outcome."""
        self._active()
        if self.kind=="CPU_SATURATION":
            return {"load_process_active":self.process is not None and self.process.poll() is None}
        if self.kind=="DISK_CAPACITY":
            used=sum(p.stat().st_size for p in Path(self.root.name).iterdir())
            return {"used_bytes":used,"free_bytes":65536-used,"quota_bytes":65536}
        count=len(self.connections)
        if count>=3:return {"active_connections":count,"query_ok":False}
        with sqlite3.connect(self.path) as conn:
            ok=conn.execute("SELECT 1").fetchone()==(1,)
        conn.close()
        return {"active_connections":count,"query_ok":ok}

    def inject(self):
        self._active()
        if self.state!="BASELINE":raise ValueError("fault already injected")
        self.state="FAULT"
        if self.kind=="CPU_SATURATION":
            code="import time; end=time.monotonic()+2; x=0\nwhile time.monotonic()<end: x+=1"
            self.process=subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if self.process.poll() is not None:raise RuntimeError("load fixture did not start")
        elif self.kind=="DISK_CAPACITY":
            self.path.write_bytes(bytes(61440))
        else:
            for _ in range(3):self.connections.append(sqlite3.connect(self.path))

    def restore(self, *, target_id, action):
        self._active()
        if self.state!="FAULT" or self.attempts or target_id!=self.target_id or action!=self.action:
            raise ValueError("wrong target, action or repeated attempt")
        # Consume attempt BEFORE mutation, never retry ambiguous failure.
        self.attempts=1
        self.state="ATTEMPTED"
        if self.kind=="CPU_SATURATION":
            if self.process.poll() is not None:raise ValueError("load already ended")
            self.process.terminate()
            self.process.wait(timeout=3)
        elif self.kind=="DISK_CAPACITY":
            self.path.unlink()
        else:
            while self.connections:self.connections.pop().close()

    def __exit__(self,*exc):
        self.state="CLOSED"
        try:
            if self.process is not None:
                if self.process.poll() is None:self.process.kill()
                self.process.wait(timeout=3)
            while self.connections:self.connections.pop().close()
        finally:
            if self.root is not None:self.root.cleanup()


def component_campaign(kind,restore=True):
    if type(restore) is not bool:raise ValueError("restore must be boolean")
    with CapacityFixture(kind) as target:
        before=target.probe()
        target.inject()
        incident=target.probe()
        if restore:target.restore(target_id=target.target_id,action=target.action)
        after=target.probe()
        if kind=="CPU_SATURATION":recovered=not after["load_process_active"]
        elif kind=="DISK_CAPACITY":recovered=after["free_bytes"]>=32768
        else:recovered=after["query_ok"]
        result={"incident_type":kind,"classification":target.classification,"baseline":before,
                "incident":incident,"after":after,"verdict":"RECOVERED" if recovered else "NOT_RECOVERED",
                "production_authorized":False,"worker_executions":0}
        if kind=="CPU_SATURATION":result["cpu_saturation_attested"]=False
        return result

def storage_campaign(restore=True):
    return component_campaign("DISK_CAPACITY",restore)

def sql_campaign(restore=True):
    return component_campaign("DB_CONNECTION_SATURATION",restore)
