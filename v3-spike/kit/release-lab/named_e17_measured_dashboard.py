"""Prepare a terminal measured E17 snapshot, not historical time-series data.

Reuse the canonical GLPI projection validator to enforce the existing
Core/Verify/Worker/Temporal receipt bindings. No network or side effect.
The future disposable exporter must serve only the current verified Run.
"""
from named_e17_glpi_projection import project, digest, require

METRIC="aiops_e17_verified_median_latency_ms"
PHASES=("baseline","incident","recovery")


def prepare(core, report, source):
    validated=project(core,report,source)
    verify=report["verification"]["verification"]
    m=verify["measurements"]
    require(m["classification"]=="MEASURED_LAB_RECOVERY_COMPARISON"
            and m["production_authorized"] is False
            and m["causality_established"] is False
            and m["operational_decision"]=="DENY","foreign measured comparison")
    run=validated["run_id"]
    values={phase:m[phase+"_ms"] for phase in PHASES}
    receipt={"classification":"V3_E17_VERIFIED_LATENCY_SNAPSHOT",
             "source_sha":source,"run_id":run,"incident_id":validated["incident_id"],
             "verify_sha256":digest(verify),"core_readback_sha256":validated["core_readback_sha256"],
             "action_receipt_sha256":core["receipt"]["action_receipt_sha256"],
             "median_ms":values,"snapshot_only":True,"historical_samples":False,
             "causality_established":False,"production_authorized":False}
    lines=["# HELP "+METRIC+" Verified phase median in milliseconds; terminal LAB snapshot, not historical samples.",
           "# TYPE "+METRIC+" gauge"]
    for phase in PHASES:
        labels='run_id="'+run+'",phase="'+phase+'",source_sha="'+source+'"'
        lines.append(METRIC+"{"+labels+"} "+str(values[phase]))
    text="\n".join(lines)+"\n"
    datasource={"type":"prometheus","uid":"v3-lab-prometheus"}
    targets=[]
    for i,phase in enumerate(PHASES):
        expr=METRIC+'{run_id="'+run+'",source_sha="'+source+'",phase="'+phase+'"}'
        targets.append({"refId":chr(65+i),"expr":expr,"legendFormat":phase.upper(),
                        "instant":True,"range":False,"datasource":datasource})
    panel={"id":101,"type":"bargauge","title":"E17 measured HTTP latency — "+run,
           "description":"Verified phase medians (ms). Terminal LAB snapshot, not a live historical time series.",
           "datasource":datasource,"gridPos":{"x":0,"y":0,"w":24,"h":8},
           "targets":targets,
           "fieldConfig":{"defaults":{"unit":"ms","decimals":3,"min":0,
                                      "color":{"mode":"fixed","fixedColor":"blue"}},"overrides":[]},
           "options":{"orientation":"horizontal","displayMode":"gradient",
                      "reduceOptions":{"values":False,"calcs":["lastNotNull"],"fields":""}}}
    return receipt,text,panel
