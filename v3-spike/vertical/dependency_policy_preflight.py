"""Internal E32 Policy preflight loader; no HTTP route or action authority."""
from dependency_preaction import PreactionOwner
from dependency_component_archive import require

def _load_verified_preflight(ledger,owner,receipt,review_id,run_id,read_context,publication_guard):
    owner.read_for_review(receipt)
    record=ledger.read_preaction(review_id,read_context,run_id)
    if publication_guard is not None:
        from dependency_guarded_publication import GuardedReviewPublisher
        require(type(publication_guard) is GuardedReviewPublisher,"invalid publication guard")
        publication_guard.verify_committed(record,read_context)
    return {"record":record,"live":owner.read_for_review(receipt)}


def preflight(ledger,owner,receipt,review_id,run_id,read_context,*,publication_guard=None):
    from policy.lab_autonomy import evaluate_dependency_preflight
    require(type(owner) is PreactionOwner and callable(read_context),"deployment owner required")
    def load(ident):
        require(ident==review_id,"foreign review")
        return _load_verified_preflight(ledger,owner,receipt,ident,run_id,read_context,publication_guard)
    return evaluate_dependency_preflight(review_id,load)


def prepare_admission_input(ledger,owner,receipt,review_id,run_id,read_context,*,publication_guard,enabled=False):
    """Private, non-authorizing prerequisite; keep the original caller contract."""
    return guarded_readback_bundle(ledger,owner,receipt,review_id,run_id,read_context,
        publication_guard=publication_guard,enabled=enabled)["prepared"]


def guarded_readback_bundle(ledger,owner,receipt,review_id,run_id,read_context,*,publication_guard,enabled=False):
    """Rebuild the owner snapshot without a new route or a renewed deadline."""
    from policy.lab_autonomy import evaluate_dependency_preflight
    from dependency_guarded_publication import GuardedReviewPublisher
    require(enabled is True,"deployment readback opt-in required")
    require(type(owner) is PreactionOwner and callable(read_context),"deployment owner required")
    require(type(publication_guard) is GuardedReviewPublisher,"mandatory publication guard")
    snapshot={}
    def load(ident):
        require(ident==review_id,"foreign review")
        snapshot.update(_load_verified_preflight(ledger,owner,receipt,ident,run_id,read_context,publication_guard))
        return snapshot
    result=evaluate_dependency_preflight(review_id,load)
    require(result["decision"]=="PREFLIGHT_PASSED"
            and result["max_attempts"]==0 and result["action_authorized"] is False
            and result["production_authorized"] is False
            and result["operational_decision"]=="DENY","guarded preflight rejected")
    require(result["run_id"]==run_id and result["target_id"]==receipt["observation"]["target_id"],
            "foreign admission target")
    deadline=owner.admission_deadline(receipt)
    prepared={"classification":"E32_PRIVATE_ADMISSION_INPUT_ONLY",
            "review_id":review_id,"run_id":run_id,"incident_id":result["incident_id"],
            "target_id":result["target_id"],"binding_sha256":result["binding_sha256"],
            "receipt_sha256":result["receipt_sha256"],
            "observation_sha256":receipt["observation_sha256"],
            "deadline_monotonic_ns":deadline,"max_attempts":0,
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    return {"prepared":prepared,"snapshot":snapshot}
