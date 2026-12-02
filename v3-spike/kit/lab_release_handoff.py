"""Prepare the product topology decision from verified LAB release receipts.

This is a non-authorizing handoff, not a product BOM or a deploy command.
The existing product preflight and independent release gates remain unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile
from lab_product_gap_audit import audit,require,digest,MAX_MEMBER
from product_preflight import REQUIRED

BASE_SERVICES=frozenset(("postgres","core","twin","evidence","policy","temporal-postgres","temporal","worker","gamma"))
LAB_TARGETS=frozenset(("e17-target","capacity-client"))
FILES=("cold-no-checkout.json","lab-release-status.json","capacity-oci-campaign.json","capacity-oci-real-ai-readback.json")

def read_cold(path):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=64*1024**2,"invalid cold archive")
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        require(len(names)==len(set(names)) and len(names)<=256,"ambiguous cold archive")
        out={}
        for name in FILES:
            item=z.getinfo(name)
            require(not item.is_dir() and 0<item.file_size<=MAX_MEMBER,"invalid cold receipt")
            out[name]=z.read(item)
    return out

def handoff(gap,cold_archive,run_id):
    require(gap["classification"]=="V3_LAB_PRODUCT_GAP_AUDIT" and gap["result"]=="HOLD_PRODUCT"
        and gap["lab_receipt_consistency"]=="PASS" and gap["production_authorized"] is False
        and gap["product_registry_provenance"]=="NOT_ESTABLISHED","unverified LAB gap")
    raw=read_cold(cold_archive)
    cold,status,campaign,replay=(json.loads(raw[n]) for n in FILES)
    source=gap["source_sha"]
    for row,kind in ((cold,"V3_E17_NO_CHECKOUT_RUNTIME"),(status,"V3_LAB_RELEASE_STATUS"),
        (campaign,"V3_OCI_CAPACITY_BOUNDED_CAMPAIGN"),(replay,"V3_CAPACITY_POST_RESTART_READBACK")):
        require(row["classification"]==kind and row["source_sha"]==source
            and row["production_authorized"] is False,"wrong cold receipt scope")
    require(status["ci_run_id"]==str(run_id) and status["cold_receipt_sha256"]==digest(raw[FILES[0]]).removeprefix("sha256:")
        and status["capacity_campaign_sha256"]==digest(raw[FILES[2]]).removeprefix("sha256:")
        and all(row["bom_sha256"]==gap["bom_sha256"] for row in (cold,status,campaign))
        and status["archive_sha256"]==cold["archive_sha256"] and status["sbom_index_sha256"]==cold["sbom_index_sha256"],
        "cold/status/campaign link mismatch")
    require(cold["result"]==campaign["result"]==replay["result"]=="PASS"
        and cold["checkout_present"] is False and cold["product_build"] is False
        and cold["atomic_multistore_recovery"] is False
        and all(cold[k]=="PASS" for k in ("application_pg_restore","business_policy_audit_restore","temporal_history_restore","verified_change_restore"))
        and cold["hitl_restore"]=="PASS_ISOLATED_SQLITE" and status["hitl_topology"]=="EMBEDDED_IN_GAMMA"
        and status["lab_installation"]=="PASS" and status["capacity_autonomy_from_oci"]=="PASS_BOUNDED_LAB"
        and status["product_bom"]=="NOT_QUALIFIED" and status["vulnerability_scan"]=="NOT_RUN",
        "unexpected qualification scope")
    require(campaign["l4_ready"] is False and campaign["product_build"] is False and campaign["checkout_required"] is False
        and campaign["model_artifacts_fetched_separately"] is True and campaign["services_preserved"]==9
        and campaign["recovered"]==campaign["learned"]==campaign["negative_escalated"]==campaign["recurrences"]==3
        and replay["recovered"]==replay["learned"]==replay["negative_escalated"]==3
        and replay["inference_performed"] is False and replay["workflow_submissions"]==0,
        "bounded campaign or replay mismatch")
    require(set(gap["lab_images"])==BASE_SERVICES|LAB_TARGETS and REQUIRED-BASE_SERVICES=={"hitl"},"topology mismatch")
    return {"classification":"V3_PRODUCT_TOPOLOGY_HANDOFF_V1","source_sha":source,"ci_run_id":str(run_id),
        "result":"HOLD_PRODUCT","cold_archive_sha256":digest(cold_archive.read_bytes()),
        "lab_bom_sha256":gap["bom_sha256"],"proposed_runtime_services":sorted(BASE_SERVICES),
        "lab_only_targets":sorted(LAB_TARGETS),"logical_capabilities":{"hitl":{"owner":"gamma","persistence":"ISOLATED_SQLITE",
            "qualification":"BOUNDED_LAB","product_contract_change_required":True}},
        "legacy_required_service_gap":["hitl"],"new_required_dependency_candidates":sorted(BASE_SERVICES-REQUIRED),
        "model_artifacts":"SEPARATELY_FETCHED_NOT_PRODUCT_BOM","product_registry_provenance":"NOT_ESTABLISHED",
        "product_contract":"UNCHANGED","vulnerability_scan":"NOT_RUN","production_authorized":False,
        "blocking_decisions":["Approve versioned logical HITL ownership and dependency/migration contract",
            "Resolve durable registry and verify actual manifest/config identities",
            "Bind license and source provenance, external secret references and actual health checks",
            "Qualify normalized product compose, clean install, restoration and independent vulnerability scan"],
        "bounded_campaign":{"recovered":3,"learned":3,"negative_escalated":3,"recurrences":3,"replay_new_inferences":0,"replay_new_submissions":0}}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("bom_archive",type=Path);parser.add_argument("cold_archive",type=Path)
    parser.add_argument("source_sha");parser.add_argument("run_id")
    a=parser.parse_args()
    print(json.dumps(handoff(audit(a.bom_archive,a.source_sha),a.cold_archive,a.run_id),indent=2,sort_keys=True))
if __name__=="__main__":main()
