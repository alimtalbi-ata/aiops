"""Server-owned E32 guarded Evidence publication, not action admission.

Reuse the existing independent authority/witness protocol. Provisioning,
restore fencing and any later action admission belong to the deployment.
No HTTP route, automatic rearm or replay publication is provided.
"""
from dataclasses import dataclass, field
from copy import deepcopy
from authority_guard_operations_candidate import AdmissionIdentity, publish_once
from collector_admission_fence import scope_key
from dependency_component_archive import digest, require
from dependency_preaction_review_binding import owner_review_rows, bind_readback
from enterprise_context import Graph, normalize
from ingestion_demo import ingest

@dataclass(frozen=True)
class GuardedReviewPublisher:
    authority: object = field(repr=False)
    witness: object = field(repr=False)
    scope: tuple
    token: str = field(repr=False)
    generation: int
    graph: Graph = field(repr=False)

    def publish(self, owner, receipt, bundle, stamp, publish_records, read_context):
        # Caller is the private ledger, not an external request. Freeze all
        # input before the durable claim; preserve the exact O003 model input.
        receipt, bundle = deepcopy(receipt), deepcopy(bundle)
        rows = owner_review_rows(owner, receipt, bundle, stamp)
        body = receipt["observation"]
        scope_key(self.scope)
        require(self.scope[:2] == ("synthetic-demo", body["resource"])
                and type(self.graph) is Graph and callable(publish_records)
                and callable(read_context), "foreign guarded publication scope")
        require(len(rows) == 3 and len({row["id"] for row in rows}) == 3,
                "invalid guarded Evidence batch")
        for row in rows:
            self.graph.validate_signal(body["resource"], normalize(row["enterprise"], "event"))
        incident, = ingest(rows)["incidents"]
        batch = digest(incident)
        identity = AdmissionIdentity(self.scope, self.token, self.generation,
                                     body["target_id"], batch)
        verified = None

        def publish_verified(scope, generation, episode, claimed_batch):
            nonlocal verified
            require((scope, generation, episode, claimed_batch) ==
                    (identity.scope, identity.generation, identity.episode, identity.batch),
                    "guarded identity mismatch")
            # A failure from here on must retain BUSY/PENDING, even if the
            # transport has already written Core/Evidence. Never repeat it.
            owner.read_for_review(receipt)
            run_id = publish_records(deepcopy(rows))
            binding = bind_readback(read_context, run_id, bundle)
            require(binding["target_id"] == body["target_id"]
                    and binding["observation_sha256"] == receipt["observation_sha256"]
                    and binding["review_sha256"] == bundle["review"]["review_sha256"],
                    "guarded readback identity mismatch")
            owner.read_for_review(receipt)
            verified = binding
            return run_id, digest(binding)

        committed = publish_once(self.authority, self.witness, identity, publish_verified)
        require(verified is not None and committed == {
            "state": "COMMITTED", "run_id": verified["run_id"],
            "receipt_sha256": digest(verified)}, "guarded receipt mismatch")
        return committed["run_id"], verified
