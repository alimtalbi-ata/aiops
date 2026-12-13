"""NovaShop fixed S3 Worker contract, separate from E17, capacity and E32.
The target owner alone consumes the admission and performs the fixed effect.
No retry and no Docker socket in the product Worker.
"""
from copy import deepcopy
from datetime import datetime,timezone
from shared.novashop_s3_contract import (
    ACTION, ACTIVITY, FIELDS, PROFILE, RESOURCE, WORKFLOW, digest, match, require,
    validate_args, validate_image, validate_run, validate_state, validate_target,
)

def execute_transport(rid,args,read_core,transport,*,expected_oci_image=None):
    args=deepcopy(args);validate_args(args)
    run=deepcopy(read_core(rid));validate_run(run,rid)
    aid=args["admission_id"]
    plan=transport("GET","/internal/novashop-s3/plan/"+aid,None)
    binding=validate_state(plan,run,args,consumed=False,expected_oci_image=expected_oci_image)
    require(read_core(rid)==run)
    # Exactly one POST. If any subsequent read fails, never retry the effect.
    receipt=transport("POST","/internal/novashop-s3/restore",{"workflow_id":rid,**args})
    used=transport("GET","/internal/novashop-s3/consumed/"+aid,None)
    require(validate_state(used,run,args,consumed=True,expected_oci_image=expected_oci_image)==binding and used["record"]==plan["record"])
    stored=transport("GET","/internal/novashop-s3/receipt/"+aid,None)
    require(type(stored) is dict and set(stored)==FIELDS|{"classification","status","binding","policy_readback_sha256","after_target",
        "consumed_at","completed_at","production_authorized","operational_decision","worker_action_verified","physical_recovery_verified","learn_eligible"}
        and stored==receipt and all(stored[k]==args[k] for k in FIELDS)
        and stored["classification"]=="NOVASHOP_S3_PRIVATE_EFFECT_RECEIPT" and stored["status"]=="SERVICE_UPDATE_ACCEPTED"
        and stored["binding"]==binding and stored["consumed_at"]==used["consumed_at"]
        and stored["operational_decision"]=="DENY" and all(stored[k] is False for k in ("production_authorized","worker_action_verified","physical_recovery_verified","learn_eligible")))
    expected={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":aid,"admission_sha256":args["admission_sha256"],
        "binding":binding,"consumed_at":used["consumed_at"],"execution_status":"NOT_EXECUTED","production_authorized":False,
        "operational_decision":"DENY","executed_on_host":False}
    require(stored["policy_readback_sha256"]==digest(expected))
    after=stored["after_target"];validate_target(after,1,expected_oci_image=expected_oci_image)
    before=binding["target"]
    require(all(after[k]==before[k] for k in ("service_id","image","volume"))
            and after["service_version"]>before["service_version"] and after["spec_sha256"]!=before["spec_sha256"])
    done=datetime.fromisoformat(stored["completed_at"]);consumed_at=datetime.fromisoformat(used["consumed_at"])
    require(done.utcoffset()==timezone.utc.utcoffset(None) and 0<=(done-consumed_at).total_seconds()<=60
            and read_core(rid)==run)
    return stored
