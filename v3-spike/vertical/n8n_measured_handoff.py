"""Bind real disposable proxy observations to an existing canonical n8n Run.

No new Core Run, Evidence publication, model call, Policy admission, Worker
submission or vendor access. The context owns the target and its monotonic
lease; the exported readback cannot be used as live action authority.
"""
from contextlib import contextmanager
from copy import deepcopy
import re
from bounded_http_transport import get_json
from enterprise_proxy_archive import ROOTS
from enterprise_proxy_preaction import EnterprisePreactionOwner
from lab_enterprise_component_proxies import EnterpriseProxy, KINDS, N, count, digest, require

FIELDS={"classification","run_id","incident_id","scenario_id","family","source","mode",
        "core_status","version","synthetic","admission","root_cause","target_node_id",
        "evidence_ids","operational_decision","action_authorized","execution_submitted",
        "tenant_acl_qualified","production_authorized"}

def read_admission(port,token,rid):
    require(type(rid) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"invalid Run")
    data=get_json(port,token,"/api/noc/runs/"+rid+"/n8n-admission")
    require(type(data) is dict and set(data)==FIELDS,"unexpected admission")
    family=data["family"]
    require(type(family) is str and family in KINDS and family in ROOTS,"unknown family")
    expected={"classification":"V3_N8N_CANONICAL_MEASURED_HANDOFF_ONLY",
              "run_id":rid,"scenario_id":"N8N-SYNTHETIC-INTAKE","source":"n8n-lab",
              "mode":"DEMO","core_status":"CREATED","version":1,"synthetic":True,
              "admission":"WAITING_FOR_MEASURED_ADAPTER","root_cause":"UNKNOWN",
              "target_node_id":None,"evidence_ids":[],"operational_decision":"DENY",
              "action_authorized":False,"execution_submitted":False,
              "tenant_acl_qualified":False,"production_authorized":False}
    require(type(data["version"]) is int and all(type(data[k]) is bool for k in
            ("synthetic","action_authorized","execution_submitted","tenant_acl_qualified","production_authorized"))
            and all(data[k]==v for k,v in expected.items()),"unverified admission")
    require(type(data["incident_id"]) is str and re.fullmatch(
            r"INC-N8N-LAB-"+family+r"-[A-Z0-9]{1,32}",data["incident_id"]),"foreign incident")
    return deepcopy(data)

@contextmanager
def open_owned_proxy(port,token,rid):
    """Keep a single disposable target alive for a trusted in-process LAB controller.

    Neither the owner nor its expired diagnostic receipt grants action authority.
    No remote target, external address, action endpoint or lease renewal.
    """
    admission=read_admission(port,token,rid)
    with EnterpriseProxy(admission["family"]) as target:
        owner=EnterprisePreactionOwner(target)
        target.inject()
        receipt=owner.observe()
        require(read_admission(port,token,rid)==admission,"canonical Run changed")
        owner._n8n_admission_sha256=digest(admission)
        yield owner,deepcopy(receipt),deepcopy(admission)

@contextmanager
def _owned_scope(port,token,rid,owned):
    if owned is None:
        with open_owned_proxy(port,token,rid) as scope:
            yield scope
        return
    owner,receipt,admission=owned
    require(type(owner) is EnterprisePreactionOwner
            and getattr(owner,"_n8n_admission_sha256",None)==digest(admission)
            and read_admission(port,token,rid)==admission,
            "foreign owned proxy scope")
    owner.read_for_review(receipt)
    yield owner,deepcopy(receipt),deepcopy(admission)

@contextmanager
def open_measured_handoff(port,token,rid,*,owned=None):
    with _owned_scope(port,token,rid,owned) as (owner,receipt,admission):
        kind=admission["family"]
        target=owner._target
        body=receipt["observation"]
        require(body["incident_type"]==kind and body["resource"]==ROOTS[kind]
                and body["target_id"]==target.target_id
                and body["measurement_classification"]==KINDS[kind]
                and receipt["observation_sha256"]==digest(body)
                and count(body["baseline"],"SUCCESS")==N
                and count(body["incident"],"UNAVAILABLE")==0,"measured observation mismatch")
        require(read_admission(port,token,rid)==admission,"canonical Run changed")
        fresh=owner.read_for_review(receipt)
        require(fresh["observation_sha256"]==receipt["observation_sha256"]
                and fresh["target_id"]==target.target_id and fresh["incident_type"]==kind
                and count(fresh["fresh_probe"],"UNAVAILABLE")==0,"fault remeasurement mismatch")
        require(read_admission(port,token,rid)==admission,"canonical Run changed")
        owner.admission_deadline(receipt)
        binding={"classification":"V3_N8N_LOCAL_PROXY_MEASURED_HANDOFF_ONLY",
                 "run_id":rid,"incident_id":admission["incident_id"],"family":kind,
                 "core_admission_sha256":digest(admission),"observation_sha256":receipt["observation_sha256"],
                 "related_synthetic_cmdb_root":body["resource"],"target_id":target.target_id,
                 "measurement_classification":body["measurement_classification"],
                 "baseline":deepcopy(body["baseline"]),"fault":deepcopy(body["incident"]),
                 "fault_remeasurement":deepcopy(fresh["fresh_probe"]),
                 "baseline_successes":N,"fault_successes":0,"remeasurement_successes":0,
                 "root_cause":"UNKNOWN","vendor_connection":False,"ai_inference":False,
                 "persisted_evidence":False,"action_authorized":False,"operational_decision":"DENY",
                 "execution_submitted":False,"worker_executions":0,"learn_eligible":False,
                 "tenant_acl_qualified":False,"production_authorized":False}
        # Only the trusted owner is eligible for a subsequent in-context review.
        # Binding data itself never conveys permission, and cannot renew freshness.
        yield owner,deepcopy(receipt),deepcopy(binding)

def measure_only(port,token,rid):
    with open_measured_handoff(port,token,rid) as (_,__,binding):
        result=deepcopy(binding)
    # Once the local target is closed, no live lease or remediation is represented.
    result["live_freshness_attested"]=False
    result["binding_sha256"]=digest(result)
    return result

@contextmanager
def open_review_handoff(port,token,rid,analyst_provider,critic_provider,*,timeout_seconds=60,owned=None):
    """Private owner lifetime for a single bounded diagnostic and publication."""
    from ai_runtime import provider_pair
    from enterprise_proxy_preaction_review import review
    from enterprise_proxy_preaction_binding import validate
    a,c=provider_pair({"analyst":analyst_provider,"critic":critic_provider},(port,))
    require(type(timeout_seconds) is int and 1<=timeout_seconds<=60,"bounded timeout required")
    with open_measured_handoff(port,token,rid,owned=owned) as (owner,receipt,binding):
        result=review(owner,receipt,a,c,timeout_seconds=timeout_seconds)
        _,_,checked=validate(receipt,result)
        require(digest(read_admission(port,token,rid))==binding["core_admission_sha256"],"canonical Run changed")
        owner.read_for_review(receipt)
        owner.admission_deadline(receipt)
        out={"classification":"V3_N8N_MEASURED_MODEL_REVIEW_ONLY",
             "run_id":rid,"incident_id":binding["incident_id"],"family":binding["family"],
             "core_admission_sha256":binding["core_admission_sha256"],
             "measurement_binding_sha256":digest(binding),
             "observation":receipt,"review_bundle":result,
             "state":checked["state"],"root_cause":"UNKNOWN",
             "model_transport_invocations":len(checked["invocations"]),
             "persisted_evidence":False,"durable_review_persisted":False,
             "action_authorized":False,"execution_submitted":False,
             "learn_eligible":False,"operational_decision":"DENY","production_authorized":False}
        out["live_freshness_attested"]=False
        out["receipt_sha256"]=digest(out)
        yield owner,deepcopy(receipt),deepcopy(result),deepcopy(out)

def review_only(port,token,rid,analyst_provider,critic_provider,*,timeout_seconds=60):
    """Diagnostic only; no durable reservation or automatic retry."""
    with open_review_handoff(port,token,rid,analyst_provider,critic_provider,timeout_seconds=timeout_seconds) as (_,__,___,out):
        return out
