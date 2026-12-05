"""One installed GAMMA admission and PostgreSQL readback; no add-on business campaign."""
from importlib import import_module
import json
import os

business = import_module("business-startup-ci")
cold = business.cold
BRANCH = "v3-spike/po-installed-sql-witness-20261205"


def on_started(bundle, env, daemon):
    root = cold.ROOT
    cmd = business.project_cmd("v3-console-cold-ci",
                               [bundle / "compose.yml", bundle / "compose.consoles.yml"])
    postgres_id = business.run(cmd, env, "ps", "-q", "postgres")
    gamma_id = business.run(cmd, env, "ps", "-q", "gamma")
    containers = json.loads((root / "receiver-proof/containers.json").read_text())
    business.require(postgres_id == containers["postgres"]["container_id"] and
                     gamma_id == containers["gamma"]["container_id"], "installed service identity")
    observed = business.installed_incident(cmd, env, root, daemon, sql_capture=True)
    actual = json.loads((root / "receiver-proof/installed-postgres-witness.json").read_text())
    business.require(actual["run_id"] == observed["run_id"] and
                     actual["evidence"] == observed["evidence"], "same GAMMA and PostgreSQL Run")
    result = {
        "classification": "V3_INSTALLED_GAMMA_POSTGRES_WITNESS_ONLY",
        "result": "PASS",
        "receiver_sha": os.environ["GITHUB_SHA"],
        "base_source_sha": cold.SOURCE,
        "producer_checkout_sha": cold.PRODUCER,
        "producer_run": 47424226909,
        "receiver_daemon": daemon,
        "run_id": actual["run_id"],
        "incident_id": actual["incident_id"],
        "matches_gamma": True,
        "postgres_transaction_read_only": True,
        "evidence": actual["evidence"],
        "execution_receipt_count": actual["execution_receipt_count"],
        "single_synthetic_admission": True,
        "workflow_replayed": False,
        "addon_services_started": False,
        "production_authorized": False,
    }
    cold.write(root / "receiver-proof/installed-gamma-postgres-proof.json", result)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    cold.main(allowed_ref=BRANCH, on_started=on_started)
