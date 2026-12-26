"""Opt-in installed Enterprise Evidence interoperability probe.

Requires a real HTTPS Enterprise receiver, a short-lived Enterprise-issued
service token, and a tenant/Core Run independently admitted by Enterprise.
Never derives authorization from Demo and never generates signing secrets.
This script WRITES three original ONTAP source packets exactly once.
Run only against an explicitly authorized disposable qualification Run.
"""
import json
import os

from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter
from observed_enterprise_exchange import (publish_observed_sources_once,
                                          reconcile_observed_sources_read_only)
from test_storage_play_binding import BindingTests


def _required(name):
    value = os.environ.get(name, "")
    if not value:
        raise ValueError("required Enterprise qualification configuration missing: " + name)
    return value


def main():
    if os.environ.get("AIOPS_DEMO_OBSERVED_PROBE_EXPLICIT_WRITE") != "YES":
        raise ValueError("explicit write acknowledgement required")
    base_url = _required("AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN")
    token = _required("AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN")
    tenant = _required("AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT")
    run = _required("AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN")
    fixture = BindingTests()
    fixture.setUp()
    receipt = fixture.receipt
    scenario = receipt["scenario_id"]

    def adapter():
        return EnterpriseObservedHTTPAdapter(
            base_url=base_url, bearer_token=token,
            authorization={"tenant_id": tenant, "core_run_id": run,
                           "authorized": True})

    publication = publish_observed_sources_once(
        receipt, scenario, tenant, run, adapter=adapter())
    # New client instance, no local draft cache. This is a separate GET-only pass.
    readback = reconcile_observed_sources_read_only(
        receipt, scenario, tenant, run, adapter=adapter())
    if (publication["packet_count"] != 3 or readback["matched_count"] != 3
            or readback["write_attempts"] != 0
            or publication["full_provenance_envelope_verified"]
            or readback["authenticated_server_readback_qualified"]
            or readback["gamma_readback_qualified"]
            or readback["production_authorized"]):
        raise ValueError("Enterprise source-only qualification invariant failed")
    print(json.dumps({
        "result": "SOURCE_BYTES_VERIFIED_ONLY",
        "packet_count": 3,
        "read_only_reconciliation": True,
        "full_provenance_envelope_verified": False,
        "authenticated_server_readback_qualified": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
