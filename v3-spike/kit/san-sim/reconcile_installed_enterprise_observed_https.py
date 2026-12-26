"""GET-only installed Enterprise Evidence reconciliation after OCI restart.

No POST is possible through this script. Requires independent Enterprise tenant/
Run authorization and a fresh Enterprise-issued short-lived service token.
Never claims full provenance or GAMMA qualification.
"""
import json

from observed_enterprise_http_adapter import EnterpriseObservedHTTPAdapter
from observed_receiver_preflight import prepare_receiver_batch_from_play
from observed_source_presentation import project_observed_source_status
from observed_enterprise_exchange import reconcile_observed_sources_read_only
from probe_installed_enterprise_observed_https import _required
from test_storage_play_binding import BindingTests


def main():
    base_url = _required("AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN")
    token = _required("AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN")
    tenant = _required("AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT")
    run = _required("AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN")
    fixture = BindingTests()
    fixture.setUp()
    receipt = fixture.receipt
    adapter = EnterpriseObservedHTTPAdapter(
        base_url=base_url, bearer_token=token,
        authorization={"tenant_id": tenant, "core_run_id": run,
                       "authorized": True})
    # Deliberately pass a facade with no submit method to prevent writes.
    class ReadOnly:
        def authorize(self, tenant_id, core_run_id):
            return adapter.authorize(tenant_id, core_run_id)

        def read_source(self, tenant_id, core_run_id, external_id):
            return adapter.read_source(tenant_id, core_run_id, external_id)

    result = reconcile_observed_sources_read_only(
        receipt, receipt["scenario_id"], tenant, run, adapter=ReadOnly())
    if (result.get("tenant_id") != tenant or result.get("core_run_id") != run
            or result["matched_count"] != 3 or result["write_attempts"] != 0
            or not result["source_packet_bytes_verified"]
            or result["full_provenance_envelope_verified"]
            or result["authenticated_server_readback_qualified"]
            or result["gamma_readback_qualified"]
            or result["production_authorized"]):
        raise ValueError("Enterprise source-only reconciliation invariant failed")
    plan = prepare_receiver_batch_from_play(receipt, receipt["scenario_id"], tenant, run)
    projection = project_observed_source_status(result, plan["observations"])
    print(json.dumps({"synthetic_ui_fixture": True,
                      "result": "SOURCE_BYTES_VERIFIED_ONLY",
                      "matched_count": 3, "write_attempts": 0,
                      "full_provenance_envelope_verified": False,
                      "authenticated_server_readback_qualified": False,
                      "gamma_readback_qualified": False,
                      "production_authorized": False,
                      "presentation": projection}, sort_keys=True))


if __name__ == "__main__":
    main()
