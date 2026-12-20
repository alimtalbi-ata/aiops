"""Read-only, bounded Storage Demo -> existing Enterprise synthetic ingestion schema.

Generates an offline candidate batch; never POSTs, opens sockets or grants action authority.
"""
import argparse
import hashlib
import json
from gamma_storage_catalog import view
from multivendor_catalog import catalog

def records(scenario_id, tick=1):
    if type(tick) is not int or not 1 <= tick <= 10000:
        raise ValueError("invalid bounded tick")
    approved = view(catalog())["scenarios"]
    match = [row for row in approved if row["id"] == scenario_id]
    if len(match) != 1:
        raise ValueError("unknown or unqualified Storage scenario")
    scenario = match[0]
    # Correlation and Core incident identity include resource: isolate fault campaigns.
    resource = "demo-storage-" + scenario_id.removeprefix("storage.").replace(".", "-") + f"-tick-{tick}"
    prefix = hashlib.sha256(f"{scenario_id}:{tick}".encode()).hexdigest()[:20]
    return [
        {"id":f"storage-{prefix}-{i}", "synthetic":True, "tenant":"synthetic-demo",
         "kind":kind, "source":"demo-storage-model-v1", "resource":resource,
         "severity":"warning" if i == 0 else "critical"}
        for i,kind in enumerate(("metric","metric","log","event"))
    ]

def preview(scenario_id,tick=1):
    batch=records(scenario_id,tick)
    return {"schema":"aiops.demo.storage-ingestion-preview.v1",
            "classification":"MODEL_GENERATED",
            "scenario_id":scenario_id,"tick":tick,"records":batch,
            "records_sha256":hashlib.sha256(json.dumps(batch,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
            "enterprise_publication_performed":False,"enterprise_readback_qualified":False,
            "enterprise_verify_qualified":False,"production_authorized":False}

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--scenario",required=True)
    parser.add_argument("--tick",type=int,default=1)
    args=parser.parse_args()
    print(json.dumps(preview(args.scenario,args.tick),sort_keys=True))
