"""Process-lifetime fence for a single synthetic lab target.

Preparation only: no action, network, Temporal registration or capability.
The target owner must keep ONE instance for its full lifetime, outside the
restorable HITL database. A restarted target must generate a new identity.
This is not a durable execution receipt or a defense against rollback of
the target process itself.
"""
import hashlib
import hmac
import json
import re
import threading
import uuid
from datetime import datetime, timezone


class LabTargetFence:
    def __init__(self, *, run_id, incident_id, resource, context_sha256):
        for value, pattern in (
            (run_id, r"RUN-[A-F0-9]{16}"),
            (incident_id, r"INC-CI-INGEST-[a-f0-9]{32}"),
            (resource, r"NODE-CI-[A-Z0-9-]{1,80}"),
            (context_sha256, r"[a-f0-9]{64}"),
        ):
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise ValueError("invalid synthetic target binding")
        self._target_id = uuid.uuid4().hex
        self._binding = {
            "run_id": run_id, "incident_id": incident_id,
            "workflow_id": run_id, "context_sha256": context_sha256,
            "lab_action": {"action": "RESET_LAB_HTTP_DELAY",
                           "resource": resource, "target_id": self._target_id},
        }
        self._lock = threading.Lock()
        self._claimed = False

    def scope(self):
        return dict(self._binding["lab_action"])

    def claim(self, reservation):
        """Accept only a server-verified reservation; claim never executes.

        Hash checks detect inconsistent payloads, not forged authorization.
        A claim with no verified result is permanently ambiguous for this
        target incarnation, including after a HITL database restore.
        """
        if not isinstance(reservation, dict):
            raise ValueError("invalid reservation")
        record = json.loads(json.dumps(reservation))
        disposition = record.pop("disposition", None)
        digest = record.pop("reservation_sha256", None)
        binding = record.get("binding")
        if not isinstance(binding, dict):
            raise ValueError("invalid reservation binding")
        expected = {
            "classification": "SYNTHETIC_LAB_RESERVATION",
            "binding": self._binding | {
                "receipt_id": binding.get("receipt_id"),
                "receipt_sha256": binding.get("receipt_sha256"),
            },
            "operational_decision": "DENY",
            "executed_on_host": False, "production_authorized": False,
            "action_authorized": False,
        }
        canonical = lambda obj: json.dumps(obj, sort_keys=True, separators=(",", ":"))
        if (canonical(record) != canonical(expected)
            or not isinstance(digest, str)
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
            or not hmac.compare_digest(hashlib.sha256(canonical(record).encode()).hexdigest(), digest)
            or not isinstance(binding.get("receipt_id"), str)
            or not re.fullmatch(r"HITL-[a-f0-9]{32}", binding["receipt_id"])
            or not isinstance(binding.get("receipt_sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", binding["receipt_sha256"])
            or disposition not in ("RESERVED_NO_EXECUTION", "ALREADY_RESERVED_BLOCKED")):
            raise ValueError("invalid reservation for target incarnation")
        with self._lock:
            if self._claimed or disposition == "ALREADY_RESERVED_BLOCKED":
                self._claimed = True
                status = "UNKNOWN_BLOCKED"
            else:
                self._claimed = True
                status = "CLAIMED_NO_EXECUTION"
        return {"status": status, "target_id": self._target_id,
                "action_authorized": False, "executed_on_host": False,
                "operational_decision": "DENY", "production_authorized": False}

    def claim_autonomous(self, admission_id, admission_sha256, review_id, plan_sha256, consume_verified):
        """Target-owner-only admission; shares the HITL process-lifetime fence.

        consume_verified is a trusted service adapter, not caller JSON. It must
        authenticate the Policy service and consume the grant for this workflow.
        No direct action here. A failed or ambiguous consumption permanently
        blocks this incarnation, including a subsequent HITL claim.
        """
        for value,pattern in ((admission_id,r"LAB-[a-f0-9]{32}"),
                              (admission_sha256,r"[a-f0-9]{64}"),
                              (review_id,r"AI-[a-f0-9]{32}"),
                              (plan_sha256,r"[a-f0-9]{64}")):
            if not isinstance(value,str) or not re.fullmatch(pattern,value):
                raise ValueError("invalid autonomous admission identity")
        if not callable(consume_verified) or self._binding["lab_action"]["resource"]!="NODE-CI-ROOT":
            raise ValueError("fixed E17 target and trusted Policy adapter required")
        with self._lock:
            if self._claimed:
                return {"status":"UNKNOWN_BLOCKED","target_id":self._target_id,
                        "action_authorized":False,"executed_on_host":False,
                        "operational_decision":"DENY","production_authorized":False}
            # Burn the target's attempt before calling the external authority.
            # A timeout may mean the grant was consumed; never repeat.
            self._claimed=True
            proof=consume_verified(admission_id,admission_sha256,self._binding["workflow_id"])
            expected_binding=self._binding | {"review_id":review_id,"plan_sha256":plan_sha256,
                "rule":"E17_LAB_RESET_V1","max_attempts":1}
            expected={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":admission_id,
                      "admission_sha256":admission_sha256,"binding":expected_binding,
                      "consumed_at":proof["consumed_at"],"execution_status":"NOT_EXECUTED",
                      "production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
            stamp=datetime.fromisoformat(proof["consumed_at"])
            canonical=lambda obj:json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)
            if (stamp.utcoffset()!=timezone.utc.utcoffset(None)
                    or not 0<=(datetime.now(timezone.utc)-stamp).total_seconds()<=60
                    or canonical(proof)!=canonical(expected)):
                raise ValueError("Policy consumption differs from target binding")
            return {"status":"CLAIMED_NO_EXECUTION","target_id":self._target_id,
                    "action_authorized":False,"executed_on_host":False,
                    "operational_decision":"DENY","production_authorized":False}
