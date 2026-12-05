"""Read the six actual completed recovery histories, without a Worker or submission."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
from temporalio.client import Client
from temporalio.api.enums.v1 import EventType
from enterprise_proxy_product_worker_campaign import read_completed_workflow, history_digest
from lab_enterprise_component_proxies import digest, require

async def main():
    require(os.environ.get("ENTERPRISE_PROXY_REPLAY_ONLY")=="1"
            and not any(k in os.environ for k in ("V3_LAB_TOKEN","V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN","V3_ENTERPRISE_PROXY_READBACK_TOKEN","ENTERPRISE_PROXY_OWNER_INTERNAL_LAB")), "readback only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha),"source")
    p=Path("/report/enterprise-worker-report.json")
    report=json.loads(p.read_text())
    require(report["source_sha"]==sha and report["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
            and report["production_authorized"] is False and report["completed"]==len(report["cases"])==6,"campaign")
    client=await Client.connect("temporal:7233")
    result=[]
    for c in report["cases"]:
        wid=c["run_id"]
        require(re.fullmatch(r"RUN-[A-F0-9]{16}",wid) and c["result"]=="PASS","original workflow")
        actual,proof=await read_completed_workflow(wid)
        require(actual==c["action"] and proof==c["temporal_history"],"actual history differs")
        history=await client.get_workflow_handle(wid).fetch_history()
        require(history_digest(history)==proof["history_sha256"],"complete history changed")
        types=[EventType.Name(e.event_type) for e in history.events]
        rid=history.run_id
        require(re.fullmatch(r"[a-f0-9-]{36}",rid) and types.count("EVENT_TYPE_ACTIVITY_TASK_COMPLETED")==1
                and types[-1]=="EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED","native completed history")
        result.append(dict(run_id=wid,workflow_id=wid,temporal_run_id=rid,incident_id=c["comparison"]["original_incident_id"],
                           verdict=c["comparison"]["component_verdict"],history_events=len(types),
                           event_type_sha256=hashlib.sha256(json.dumps(types).encode()).hexdigest(),
                           history_sha256=proof["history_sha256"],activity_attempt=proof["activity_attempt"],
                           activity_completions=1,production_authorized=False))
    require(len({x["run_id"] for x in result})==len({x["temporal_run_id"] for x in result})==6,"unique histories")
    print(json.dumps(dict(classification="V3_MEASURED_TEMPORAL_HISTORY_READBACK",result="PASS",source_sha=sha,
                          report_sha256=digest(report),workflows=result,new_actions=0,new_workflows=0,production_authorized=False),sort_keys=True))

if __name__=="__main__": asyncio.run(main())
