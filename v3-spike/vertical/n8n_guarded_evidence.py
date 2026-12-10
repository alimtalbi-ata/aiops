"""Private, guarded publication adapter for a canonical n8n Run.

Uses the existing legacy Evidence transport inside a disposable LAB. All
writers/restores must cooperate with authority/witness; same-host SQLite
is not an independent restore-domain attestation. Not an HTTP entrypoint.
"""
from copy import deepcopy
import re
from authority_guard_operations_candidate import AdmissionIdentity,publish_once,lookup_receipt
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_preaction_binding import rows_for,validate,ALIASES
from bounded_http_transport import get_ingestion_evidence,post_legacy_evidence_json
from n8n_measured_handoff import read_admission
from evidence_retrieval import validated_reference,index_references
from ingestion_demo import ingest
from lab_enterprise_component_proxies import digest,require

SOURCE="v3-n8n-measured-observation"

def _documents(guard,admission,receipt,bundle):
    require(type(guard) is GuardedEnterpriseProxyPublisher,"deployment guard required")
    o,_,v=validate(receipt,bundle)
    require(admission["family"]==o["incident_type"],"foreign family")
    rows=rows_for(receipt,bundle)
    base=guard._batch(rows,o["resource"],o["target_id"])
    incident,=ingest(rows)["incidents"]
    rid,iid=admission["run_id"],admission["incident_id"]
    ah=digest(admission)
    identity=AdmissionIdentity(base.scope,base.token,base.generation,base.episode,
                               digest([ah,rid,iid,base.batch]))
    by_event={s["event_id"]:s for s in incident["evidence"]}
    require(len(by_event)==4 and set(by_event)=={r["id"] for r in rows},"exact signals")
    documents={}
    for phase,row in zip(("metadata",*ALIASES),rows):
        payload={"run_id":rid,"incident_id":iid,"resource":o["resource"],
                 "core_admission_sha256":ah,"observation_sha256":receipt["observation_sha256"],
                 "review_sha256":v["review_sha256"],"phase":phase,"signal":by_event[row["id"]]}
        documents[phase]={"source":SOURCE,"external_id":row["id"],
                          "claim":"Synthetic measured proxy observation / review metadata",
                          "confidence":0.0,"provenance":{"synthetic":True,"run_id":rid},"payload":payload}
    return identity,documents

def _readback(port,rid,docs):
    response=get_ingestion_evidence(port,rid)
    items=response.get("items")
    require(type(items) is list and len(items)==len(docs)==4,"exact Evidence corpus required")
    refs={}
    for row in items:
        ref=validated_reference(row)
        require(re.fullmatch(r"EVD-[A-F0-9]{16}",ref["evidence_id"]) is not None,"invalid Evidence identity")
        payload=row["payload"];phase=payload["phase"];expected=docs[phase]
        require(phase not in refs and row["source"]==SOURCE and row["external_id"]==expected["external_id"]
                and row["provenance"]==expected["provenance"] and payload==expected["payload"]
                and row["claim"]==expected["claim"] and row["confidence"]==0
                and ref["payload_hash"]==digest(payload),"Evidence mismatch")
        refs[phase]=ref
    require(set(refs)==set(docs) and len(index_references(list(refs.values())))==4,"incomplete Evidence readback")
    return refs

def _binding(admission,receipt,bundle,refs):
    o,_,v=validate(receipt,bundle)
    result={"classification":"V3_N8N_GUARDED_EVIDENCE_BINDING_ONLY",
            "run_id":admission["run_id"],"incident_id":admission["incident_id"],"family":o["incident_type"],
            "core_admission_sha256":digest(admission),"target_id":o["target_id"],
            "observation_sha256":receipt["observation_sha256"],"review_sha256":v["review_sha256"],
            "metadata":refs["metadata"],"bindings":{k:refs[k] for k in ALIASES},
            "review_state":v["state"],"persisted_evidence_count":4,"historical_only":True,
            "live_freshness_attested":False,"root_cause":"UNKNOWN","action_authorized":False,
            "policy_gate_created":False,"execution_submitted":False,"learn_eligible":False,
            "operational_decision":"DENY","production_authorized":False}
    return {**result,"binding_sha256":digest(result)}

def publish_existing_run(guard,owner,receipt,bundle,core_port,token,evidence_port,rid):
    require(type(owner) is EnterprisePreactionOwner and core_port!=evidence_port,"private owner required")
    admission=read_admission(core_port,token,rid)
    receipt,bundle=deepcopy(receipt),deepcopy(bundle)
    identity,docs=_documents(guard,admission,receipt,bundle)
    require(get_ingestion_evidence(evidence_port,rid)=={"items":[]},"Run Evidence not empty")
    owner.begin_publication(receipt,bundle)
    verified=None
    def write(scope,generation,episode,batch):
        nonlocal verified
        require((scope,generation,episode,batch)==(identity.scope,identity.generation,identity.episode,identity.batch),"claim identity")
        require(read_admission(core_port,token,rid)==admission and get_ingestion_evidence(evidence_port,rid)=={"items":[]},"Run changed")
        written={}
        for phase,doc in docs.items():
            owner.read_for_review(receipt)
            response=post_legacy_evidence_json(evidence_port,deepcopy(doc))
            ref=validated_reference(response)
            require(response.get("synthetic") is True and response.get("deduplicated") is not True
                    and ref["payload_hash"]==digest(doc["payload"]),"unverified fresh write")
            written[phase]=ref
        refs=_readback(evidence_port,rid,docs)
        require(refs==written and read_admission(core_port,token,rid)==admission,"canonical readback changed")
        owner.read_for_review(receipt)
        verified=_binding(admission,receipt,bundle,refs)
        return rid,digest(verified)
    committed=publish_once(guard.authority,guard.witness,identity,write)
    require(verified is not None and committed=={"state":"COMMITTED","run_id":rid,"receipt_sha256":digest(verified)},"guard mismatch")
    return verified

def verify_existing_run(guard,receipt,bundle,core_port,token,evidence_port,rid):
    """Historical reconstruction only. No owner, model invocation or publication."""
    admission=read_admission(core_port,token,rid)
    identity,docs=_documents(guard,admission,receipt,bundle)
    refs=_readback(evidence_port,rid,docs)
    binding=_binding(admission,receipt,bundle,refs)
    require(lookup_receipt(guard.authority,guard.witness,identity)==
            {"state":"COMMITTED","run_id":rid,"receipt_sha256":digest(binding)},"guard readback")
    require(read_admission(core_port,token,rid)==admission and _readback(evidence_port,rid,docs)==refs,"readback changed")
    return binding

# Deployment-owned, read-only configuration. Open per request because SQLite
# connections are thread-bound. Never provision or repair missing stores here.
from dataclasses import dataclass,field
from contextlib import contextmanager,closing
from pathlib import Path
from authority_restore_guard_candidate import open_existing

@dataclass(frozen=True)
class N8nEvidenceReadback:
    authority_path:Path
    witness_path:Path
    scope:tuple
    token:str=field(repr=False)
    generation:int
    graph:object=field(repr=False)
    evidence_port:int

    @contextmanager
    def open(self):
        require(type(self.evidence_port) is int and 1024<=self.evidence_port<=65535
                and self.evidence_port not in (7770,7777,7790),"isolated Evidence port")
        with closing(open_existing(self.authority_path)) as authority,closing(open_existing(self.witness_path)) as witness:
            yield GuardedEnterpriseProxyPublisher(authority,witness,self.scope,self.token,self.generation,self.graph)
