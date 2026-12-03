"""Enterprise proxy adapter to existing authority/witness publication protocol.

This is NOT a Policy action grant. The deployment owns both stores and graph.
"""
from dataclasses import dataclass,field
from copy import deepcopy
from authority_guard_operations_candidate import AdmissionIdentity,publish_once,lookup_receipt
from collector_admission_fence import scope_key
from enterprise_context import Graph,normalize
from enterprise_historical_correlation import reconstruct
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_preaction_binding import rows_for,bind_readback,SOURCE
from enterprise_proxy_archive import ROOTS
from lab_enterprise_component_proxies import digest,require
from evidence_retrieval import index_references
from ingestion_demo import ingest


@dataclass(frozen=True)
class GuardedEnterpriseProxyPublisher:
    authority:object=field(repr=False)
    witness:object=field(repr=False)
    scope:tuple
    token:str=field(repr=False)
    generation:int
    graph:Graph=field(repr=False)

    def _batch(self,rows,resource,target):
        scope_key(self.scope)
        require(self.scope[:2]==("synthetic-demo",resource) and type(self.graph) is Graph
                and len(rows)==4 and len({r["id"] for r in rows})==4,"foreign publication scope")
        # The generic Graph validator deliberately rejects measured datacenter
        # events. Do not weaken it or relabel proxies as vendor scenarios.
        # This private adapter accepts only the exact proxy event batch,
        # already generated from the owner/bundle or reconstructed from it.
        types={ROOTS["NETWORK_PACKET_LOSS"]:"network",
               ROOTS["VCENTER_API_DOWN"]:"esxi_host",
               ROOTS["NAS_PROTOCOL_UNAVAILABLE"]:"nas_share"}
        require(resource in types and resource in self.graph.scope(resource)["assets"]
                and self.graph.nodes[resource]["type"]==types[resource],"proxy context root")
        for r in rows:
            ent=normalize(r["enterprise"],"event")
            require(r["resource"]==resource and r["tenant"]=="synthetic-demo" and r["synthetic"] is True
                    and r["kind"]=="event" and r["source"]==SOURCE
                    and set(ent)=={"asset_id","occurred_at","message"} and ent["asset_id"]==resource,
                    "proxy-only event scope")
        incident,=ingest(rows)["incidents"]
        return AdmissionIdentity(self.scope,self.token,self.generation,target,digest(incident))

    def publish(self,owner,receipt,bundle,core_port,token,evidence_port,read_context):
        from core_ingest import create_and_persist
        require(type(owner) is EnterprisePreactionOwner and callable(read_context),"deployment owner required")
        receipt,bundle=deepcopy(receipt),deepcopy(bundle)
        body=receipt["observation"]
        rows=rows_for(receipt,bundle)
        identity=self._batch(rows,body["resource"],body["target_id"])
        owner.begin_publication(receipt,bundle)
        verified=None
        def write(scope,generation,episode,batch):
            nonlocal verified
            require((scope,generation,episode,batch)==(identity.scope,identity.generation,identity.episode,identity.batch),"claim identity")
            owner.read_for_review(receipt)
            result=create_and_persist(deepcopy(rows),core_port,token,evidence_port)
            require(result["production_authorized"] is False,"publication authority")
            run=result["core"]["run"]
            binding=bind_readback(read_context,run["run_id"],receipt,bundle)
            require(binding["incident_id"]==run["incident_id"]=="INC-CI-INGEST-"+identity.batch[:32]
                    and index_references([binding["metadata"],*binding["bindings"].values()])==index_references(result["stored_evidence"]),
                    "publication binding")
            owner.read_for_review(receipt)
            verified=binding
            return run["run_id"],digest(binding)
        stored=publish_once(self.authority,self.witness,identity,write)
        require(verified is not None and stored=={"state":"COMMITTED","run_id":verified["run_id"],"receipt_sha256":digest(verified)},
                "guard receipt mismatch")
        return verified

    def verify_committed(self,record,read_context):
        """Check exact persisted batch against READY witness; never grant freshness."""
        b=record["binding"];a=record["assessment"]
        require(record["receipt_persisted"] is True and record["action_authorized"] is False
                and record["production_authorized"] is False and record["operational_decision"]=="DENY"
                and b["binding_sha256"]==digest({k:v for k,v in b.items() if k!="binding_sha256"})
                and b["review_sha256"]==a["review_sha256"] and b["target_id"]==a["target_id"],
                "unverified publication record")
        core,ctx=deepcopy(read_context(b["run_id"]))
        require(ctx["root"]==a["resource"] and ctx["run_id"]==b["run_id"]
                and core["run"]["run_id"]==b["run_id"] and core["run"]["incident_id"]==b["incident_id"]
                and core["run"]["mode"]=="DEMO" and core["production_authorized"] is False
                and ctx["classification"]=="SYNTHETIC_LAB_CONTEXT" and ctx["policy"]=="DENY"
                and ctx["production_authorized"] is False,"publication context")
        refs=index_references([b["metadata"],*b["bindings"].values()])
        items=ctx["verified_signals"]
        require(len(refs)==len(items)==4 and index_references(items)==index_references(ctx["evidence"])==refs,"publication corpus")
        rows=[reconstruct(item["signal"],ctx["root"]) for item in items]
        identity=self._batch(rows,ctx["root"],b["target_id"])
        require(b["incident_id"]=="INC-CI-INGEST-"+identity.batch[:32],"publication incident")
        stored=lookup_receipt(self.authority,self.witness,identity)
        require(stored=={"state":"COMMITTED","run_id":b["run_id"],"receipt_sha256":digest(b)},"guard readback")
        require(deepcopy(read_context(b["run_id"]))==(core,ctx),"context changed")
        return stored
