"""Disposable runner only: verify replacement identity and persistent business order."""
import json
import time
from uuid import uuid4
from novashop_redis_campaign import docker, preflight, service, order, catalog_probe
from novashop_lab import collect, query

def containers():
    return set(docker("ps","--filter","label=com.docker.swarm.service.name=novashop_api","--filter","health=healthy","--format","{{.ID}}").splitlines())

def wait_healthy(n,exclude=frozenset(),timeout=150):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        ids=containers()
        try:
            now=int(time.time())
            count=query(9090,'count(probe_success{job="shop-api-health"})',now)
            row=collect("NOVASHOP_API_LOSS",expected_replicas=n)
            if len(ids)==n and not (ids&exclude) and count==n and row["value"]==n:
                catalog_probe()
                return sorted(ids),row
        except (ValueError,OSError,KeyError):
            pass
        time.sleep(2)
    raise RuntimeError("API did not converge")

def main():
    preflight()
    initial,baseline=wait_healthy(2)
    key=str(uuid4())
    first=order(key)["body"]
    # A disposable runner owns this stack; identify a single specific healthy task.
    victim=initial[0]
    if victim not in containers():
        raise ValueError("target task changed")
    docker("kill",victim)
    restored,recovery=wait_healthy(2,{victim})
    if set(restored)==set(initial):
        raise ValueError("no replacement")
    replay=order(key,first)
    # Explicit operator scale-up is not an autonomous AIOPS action.
    service_id=service("novashop_api")["ID"]
    try:
        docker("service","scale","--detach=true",service_id+"=3")
        expanded,capacity=wait_healthy(3)
        after_scale=order(key,first)
    finally:
        if service("novashop_api")["ID"]==service_id:
            docker("service","scale","--detach=true",service_id+"=2")
    final,returned=wait_healthy(2)
    print(json.dumps({"classification":"NOVASHOP_SWARM_PHYSICAL_LAB","production_authorized":False,
                      "action_owner":"SWARM_AND_CI_OPERATOR","aiops_worker_executed":False,
                      "aiops_verify_attested":False,"before":{"containers":initial,"observation":baseline,"order":first},
                      "replacement":{"removed":victim,"containers":restored,"observation":recovery,"replay":replay},
                      "scale_up":{"containers":expanded,"observation":capacity,"replay":after_scale},
                      "scale_down":{"containers":final,"observation":returned}},indent=2,sort_keys=True))

if __name__=="__main__":
    main()
