"""Private, read-only Policy client used by the E32 LAB target owner."""
import http.client
import json
import os

from worker.v3_autonomous_contract import match, require, validate_dependency_consumption

READER = "V3_E32_CACHE_OWNER_READER_TOKEN"
READ_PREFIX = "/internal/e32-cache/admissions/"


def _read(admission_id, token):
    connection = http.client.HTTPConnection("policy", 813, timeout=3)
    try:
        connection.request("GET", READ_PREFIX+admission_id,
                           headers={"Authorization":"Bearer "+token})
        response = connection.getresponse()
        raw = response.read(65537)
        require(response.status == 200 and 0 < len(raw) <= 65536)
        return json.loads(raw)
    finally:
        connection.close()


def owner_policy_reader(*, env=None, transport=_read):
    env = os.environ if env is None else env
    token = env.get(READER)
    require(env.get("E32_OWNER_INTERNAL_LAB") == "1"
            and env.get("AIOPS_V3_E32_CACHE_POLICY_OWNER") == "1"
            and match(token, r"[a-f0-9]{64}") and token not in {
                env.get(k) for k in ("V3_DEPENDENCY_ACTIVITY_TOKEN", "V3_DEPENDENCY_READBACK_TOKEN",
                    "V3_DEPENDENCY_POLICY_READBACK_TOKEN", "V3_E32_CACHE_CONSUMER_TOKEN",
                    "V3_E32_CACHE_ISSUER_TOKEN", "V3_LAB_TOKEN", "AIOPS_INTERNAL_TOKEN")})
    def read(admission_id):
        require(match(admission_id, r"LAB-[a-f0-9]{32}"))
        receipt = transport(admission_id, token)
        require(type(receipt) is dict and receipt.get("admission_id") == admission_id
                and receipt.get("production_authorized") is False
                and receipt.get("execution_status") == "NOT_EXECUTED")
        return receipt
    return read


def verified_owner_consumption(reader, run, args, current_prepared):
    """Verify a persisted Policy receipt, never consume or execute a grant."""
    receipt = reader(args["admission_id"])
    validate_dependency_consumption(run, args, receipt, current_prepared, "CACHE_CONNECTION_FAILURE")
    return receipt
