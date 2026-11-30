"""Independent DNS measurement verdict; no mutation or execution authority."""
import math
import re

def verify_dns(before, after, *, original_run, comparison_run, target_id):
    for rid in (original_run, comparison_run):
        if not isinstance(rid,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",rid):
            raise ValueError("invalid run")
    if original_run == comparison_run:
        raise ValueError("comparison must be distinct")
    if not isinstance(target_id,str) or not re.fullmatch(r"[a-f0-9]{32}",target_id):
        raise ValueError("invalid target")
    def statuses(probe):
        if not isinstance(probe,dict) or type(probe.get("queries")) is not int or probe["queries"] != 5:
            raise ValueError("invalid query count")
        samples=probe.get("samples")
        if not isinstance(samples,list) or len(samples)!=5:
            raise ValueError("invalid samples")
        out=[]
        for sample in samples:
            if not isinstance(sample,dict) or sample.get("status") not in ("SERVFAIL","NOERROR_EXPECTED_A","TIMEOUT","INVALID_RESPONSE"):
                raise ValueError("invalid sample")
            latency=sample.get("latency_ms")
            if type(latency) not in (int,float) or not math.isfinite(latency) or latency<0:
                raise ValueError("invalid latency")
            out.append(sample["status"])
        successes=out.count("NOERROR_EXPECTED_A")
        if any(type(probe.get(k)) is not int or probe[k]!=v for k,v in (("successes",successes),("failures",5-successes))):
            raise ValueError("inconsistent counts")
        rate=probe.get("failure_rate_pct")
        if type(rate) not in (int,float) or rate!=20*(5-successes):
            raise ValueError("inconsistent rate")
        return out
    a,b=statuses(before),statuses(after)
    if a != ["SERVFAIL"]*5:
        raise ValueError("missing measured DNS degradation")
    return {"classification":"DNS_COMPONENT_VERIFICATION","original_run_id":original_run,
            "comparison_run_id":comparison_run,"target_id":target_id,
            "status":"RECOVERED" if b==["NOERROR_EXPECTED_A"]*5 else "NOT_RECOVERED",
            "before_failure_pct":100,"after_failure_pct":20*(5-b.count("NOERROR_EXPECTED_A")),
            "production_authorized":False,"operational_decision":"DENY",
            "provenance_attested":False,"causality_established":False}
