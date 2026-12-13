"""Read-only admission bridge for the installed vCenter LAB recipe.

Both inputs are owned by the in-process signed-kit runner. The receiver
identity must come from the currently running installation, never a ZIP or
a user parameter. This guard neither starts a receiver nor authorizes
Evidence, an action or a Mattermost callback.
"""
import re
from copy import deepcopy

FAMILY = "VCENTER_API_DOWN"
INCIDENT = "INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"
PINS = ("source_sha", "receiver_daemon", "bom_sha256", "archive_sha256")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def admit_installed_receipt(receipt, live_receiver, read_admission):
    """Match the n8n receipt to the authenticated Core read on that receiver."""
    require(type(receipt) is dict and type(live_receiver) is dict, "runner inputs")
    receipt = deepcopy(receipt)
    require(set(live_receiver) == set(PINS), "receiver identity")
    for key, pattern in zip(PINS, (
        r"[0-9a-f]{40}", r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
        r"sha256:[0-9a-f]{64}", r"sha256:[0-9a-f]{64}",
    )):
        value = live_receiver.get(key)
        require(type(value) is str and re.fullmatch(pattern, value)
                and receipt.get(key) == value, "wrong receiver or candidate")
    require(receipt.get("classification") == "V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY"
            and receipt.get("workflow_id") == "V3N8NWORKFLOW001"
            and receipt.get("result") == "PASS" and receipt.get("family") == FAMILY
            and type(receipt.get("executions")) is int and receipt["executions"] == 1
            and type(receipt.get("execution_receipts")) is int and receipt["execution_receipts"] == 0
            and all(receipt.get(k) is False for k in (
                "action_authorized", "runtime_qualified", "production_authorized")),
            "not a single installed LAB intake")
    recorded = receipt.get("canonical")
    require(type(recorded) is dict, "canonical receipt")
    run = recorded.get("run_id")
    require(type(run) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", run), "Run format")
    require(recorded == {
        "run_id": run, "incident_id": INCIDENT, "mode": "DEMO", "status": "CREATED",
        "scenario_id": "N8N-SYNTHETIC-INTAKE", "synthetic": True,
        "tenant": "synthetic-demo", "execution_receipts": 0, "nonpending_stages": 0,
        "gates": 0,
    } and recorded["synthetic"] is True and all(type(recorded[k]) is int for k in (
        "execution_receipts", "nonpending_stages", "gates")), "canonical receipt mismatch")
    gateway = receipt.get("gateway_receipt")
    require(type(gateway) is dict and gateway == {
        "classification": "V3_N8N_SYNTHETIC_INTAKE_ONLY", "incident_id": INCIDENT,
        "run_id": run, "core_status": "CREATED", "execution_submitted": False,
        "action_authorized": False, "production_authorized": False,
    } and all(gateway[k] is False for k in (
        "execution_submitted", "action_authorized", "production_authorized")),
        "foreign gateway receipt")
    # Supply the existing n8n_measured_handoff.read_admission closure. It
    # verifies the full Core contract, including eligibility and identity.
    current = read_admission(run)
    require(type(current) is dict and current.get("run_id") == run
            and current.get("incident_id") == INCIDENT and current.get("family") == FAMILY
            and current.get("core_status") == "CREATED" and current.get("evidence_ids") == []
            and current.get("operational_decision") == "DENY"
            and current.get("synthetic") is True
            and all(current.get(k) is False for k in (
                "action_authorized", "execution_submitted", "production_authorized")),
            "Core does not match the installed intake")
    return deepcopy(current)
