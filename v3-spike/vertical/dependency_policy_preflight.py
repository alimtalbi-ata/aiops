"""Internal E32 Policy preflight loader; no HTTP route or action authority."""
from dependency_preaction import PreactionOwner
from dependency_component_archive import require

def preflight(ledger,owner,receipt,review_id,run_id,read_context,*,publication_guard=None):
    from policy.lab_autonomy import evaluate_dependency_preflight
    require(type(owner) is PreactionOwner and callable(read_context),"deployment owner required")
    def load(ident):
        require(ident==review_id,"foreign review")
        owner.read_for_review(receipt)
        record=ledger.read_preaction(ident,read_context,run_id)
        if publication_guard is not None:
            from dependency_guarded_publication import GuardedReviewPublisher
            require(type(publication_guard) is GuardedReviewPublisher,"invalid publication guard")
            publication_guard.verify_committed(record,read_context)
        # Re-measure after all persistent reads; no historical deadline renewal.
        live=owner.read_for_review(receipt)
        return {"record":record,"live":live}
    return evaluate_dependency_preflight(review_id,load)
