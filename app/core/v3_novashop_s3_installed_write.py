"""Private E34 signed-install transaction adapter (disposable hosted LAB only).

No route, CLI, default enablement, credentials or archive ingestion.
The installation-owned provider supplies two independently opened connections
and the already reviewed live read-only plan. The existing Core transaction
remains the only writer. The read-only admission is not relaxed.
"""
from copy import deepcopy
import os

from core.v3_novashop_s3_installed_pg import (
    _InstalledPostgresPin, _check_database_mode, _prepare_with_installed_peer,
)
from core.v3_novashop_s3_reconcile import _record_closure
from shared.novashop_s3_contract import digest, require


def _record_installed_original(read_conn, write_conn, *, pin, reviewed_plan,
                               read_owner, expected_oci_image, confirm_runtime):
    require(os.getenv("NOVASHOP_E34_SIGNED_WRITE")=="1"
            and os.getenv("GITHUB_ACTIONS")=="true"
            and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and type(pin) is _InstalledPostgresPin
            and read_conn is not write_conn
            and read_conn.autocommit is True and write_conn.autocommit is True
            and type(reviewed_plan) is dict
            and callable(read_owner) and callable(confirm_runtime))
    expected=deepcopy(reviewed_plan)
    require(expected.get("classification")=="NOVASHOP_E34_SIGNED_CORE_READ_ONLY_PLAN"
            and expected.get("installation_sha256")==pin.installation_sha256
            and expected.get("requires_live_installation_binding") is True
            and expected.get("requires_atomic_version_check") is True
            and all(expected.get(k) is False for k in ("provider_attested","core_write_performed",
                        "action_authorized","learn_eligible","production_authorized"))
            and expected.get("component_verdict") in ("RECOVERED","NOT_RECOVERED")
            and expected.get("proposed_transitions")==["RUNNING",
                "RESOLVED" if expected["component_verdict"]=="RECOVERED" else "BLOCKED"])
    rid,version=expected["run_id"],expected["expected_version"]
    # Revalidate every independent live receipt on each invocation, including
    # inside the existing writer's pre-transaction reads. No archive is accepted.
    def owners():
        rows=deepcopy(read_owner())
        require(type(rows) is tuple and len(rows)==4 and all(type(x) is dict for x in rows))
        policy,effect,history,verify=rows
        require(digest(policy)==expected["policy_sha256"]
                and digest(effect)==expected["effect_sha256"]
                and history["history_sha256"]==expected["temporal_history_sha256"]
                and digest(verify)==expected["verify_sha256"])
        return rows

    current=_prepare_with_installed_peer(read_conn,rid,version,pin=pin,
                read_owner=owners,expected_oci_image=expected_oci_image,
                confirm_runtime=confirm_runtime)
    require(current==expected and confirm_runtime()==pin.installation_sha256)

    def admit_writer(candidate):
        require(candidate is write_conn)
        return _check_database_mode(candidate,pin,read_only=False)

    # Reuse the canonical lock/version/Event transaction without opening a
    # permission path from the existing read-only connection.
    require(admit_writer(write_conn) is True)
    locked_plan={k:v for k,v in expected.items() if k not in ("installation_sha256","provider_attested")}
    locked_plan["classification"]="NOVASHOP_E34_CORE_PLAN_ONLY"
    recorded=_record_closure(write_conn,rid,version,read_owner=owners,
                expected_oci_image=expected_oci_image,
                installation_sha256=pin.installation_sha256,
                confirm_runtime=confirm_runtime,admit_database=admit_writer,expected_plan=locked_plan)
    require(recorded["run_id"]==rid and recorded["incident_id"]==expected["incident_id"]
            and recorded["expected_version"]==version and recorded["final_version"]==version+2
            and recorded["terminal_status"]==expected["proposed_transitions"][-1]
            and recorded["installation_sha256"]==pin.installation_sha256
            and recorded["core_write_performed"] is True
            and recorded["action_authorized"] is False
            and recorded["production_authorized"] is False)
    return recorded
