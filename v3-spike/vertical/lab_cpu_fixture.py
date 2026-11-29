"""Bounded local CPU exercise; no host saturation or execution authority."""
import subprocess
import sys
import time

def cpu_campaign(restore=True):
    if type(restore) is not bool:
        raise ValueError("restore must be boolean")
    code = "import time; end=time.monotonic()+2; x=0\nwhile time.monotonic()<end: x+=1"
    def probe(process=None):
        return {"load_process_active": process is not None and process.poll() is None}
    baseline=probe()
    p=subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        incident=probe(p)
        if not incident["load_process_active"]:
            raise RuntimeError("load fixture did not start")
        if restore:
            p.terminate()
            p.wait(timeout=3)
        after=probe(p)
        return {"incident_type":"CPU_SATURATION","classification":"LAB_BOUNDED_PROCESS_PROXY",
                "baseline":baseline,"incident":incident,"after":after,
                "verdict":"RECOVERED" if not after["load_process_active"] else "NOT_RECOVERED",
                "cpu_saturation_attested":False,"production_authorized":False,"worker_executions":0}
    finally:
        if p.poll() is None:
            p.kill()
        p.wait(timeout=3)
