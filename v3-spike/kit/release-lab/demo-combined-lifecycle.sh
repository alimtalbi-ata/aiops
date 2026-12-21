#!/usr/bin/env bash
set -euo pipefail

# Snapshot standalone Enterprise container identities
set -euo pipefail
umask 077
docker ps -q --no-trunc | sort > "$RUNNER_TEMP/enterprise-running-before.txt"
test -s "$RUNNER_TEMP/enterprise-running-before.txt"
# Preserve runtime start timestamps to detect hidden Enterprise restarts.
python3 - <<'PY'
import json, os, subprocess
from pathlib import Path
root = Path(os.environ["RUNNER_TEMP"])
ids = (root/"enterprise-running-before.txt").read_text().splitlines()
assert ids
states = {}
for cid in ids:
    row = json.loads(subprocess.check_output(["docker","inspect",cid],text=True))[0]
    assert row["State"]["Running"] is True
    states[cid] = {"started_at": row["State"]["StartedAt"],
                   "health": row["State"].get("Health", {}).get("Status")}
with (root/"enterprise-started-before.json").open("x") as f:
    json.dump(states,f,sort_keys=True)
PY
docker volume ls -q | sort > "$RUNNER_TEMP/enterprise-volumes-before.txt"
docker network ls -q --no-trunc | sort > "$RUNNER_TEMP/enterprise-networks-before.txt"


# Install optional Demo modules on the admitted Enterprise daemon
set -euo pipefail
umask 077
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
test "$(docker info --format '{{.DockerRootDir}}')" = /tmp/aiops-v3-rootless-ci/docker-data
python3 - <<'PY'
import json, subprocess
from pathlib import Path
proof = json.loads(Path("/tmp/aiops-v3-rootless-ci/full-receiver-proof/receipt.json").read_text())
daemon = subprocess.check_output(["docker","info","--format","{{.ID}}"],text=True).strip()
assert proof["receiver_daemon"] == daemon and proof["result"] == "PASS"
PY
sudo timeout 240 apt-get install -y skopeo
storage="$RUNNER_TEMP/demo-storage-admission"
nova="$RUNNER_TEMP/demo-novashop-admission"
contract="$RUNNER_TEMP/demo-compatibility-fixture.json"
printf '%s\n' '{"product":"AIOps Enterprise","contract_major":1,"capabilities":{"synthetic_ingest":1,"evidence_read":1}}' > "$contract"
python3 v3-spike/kit/release-lab/democtl.py install-all \
  "$storage/bundle" "$storage/trusted-storage.pem" "$nova/bundle" \
  "$RUNNER_TEMP/demo-installed" 941d9e70cb5452013614420ff3b0d86e6d48c6e0 \
  f5c8a4f0-e844-4a68-8e0e-aef6d6f4d520 \
  sha256:930e3df2d44c7fd32698a282433cb14934012b00b8d493ac73eca4c361929df5 \
  --enterprise-contract "$contract"


# Verify Demo coexistence without replacing Enterprise
set -euo pipefail
PYTHONPATH=v3-spike/kit/release-lab python3 - <<'PY'
import json, os, subprocess
from pathlib import Path
from demo_project_inventory import EXPECTED, verify_project
root = Path(os.environ["RUNNER_TEMP"])
def docker(*args):
    return subprocess.check_output(["docker",*args],text=True).splitlines()
before = set((root/"enterprise-running-before.txt").read_text().splitlines())
assert before and before <= set(docker("ps","-q","--no-trunc"))
# Assert continuity at the installation boundary, not just after removal.
started = json.loads((root/"enterprise-started-before.json").read_text())
assert set(started) == before
for cid, original in started.items():
    row = json.loads(subprocess.check_output(["docker","inspect",cid],text=True))[0]
    assert row["State"]["Running"] is True, "Enterprise stopped during Demo install: " + cid
    assert row["State"]["StartedAt"] == original["started_at"], "Enterprise restarted during Demo install: " + cid
    if original["health"] == "healthy":
        assert row["State"].get("Health",{}).get("Status") == "healthy", "Enterprise unhealthy after Demo install: " + cid
counts = {}
for project in EXPECTED:
    ids = docker("ps","-q","--no-trunc","--filter","label=com.docker.compose.project="+project)
    rows = [json.loads(subprocess.check_output(["docker","inspect",cid],text=True))[0] for cid in ids]
    counts[project] = verify_project(project, rows, before)
print(json.dumps({"enterprise_original_containers_running":len(before),
    "demo_projects_running":2,"demo_running_services":counts,"classification":"LAB_CONTAINER_COEXISTENCE_ONLY",
    "functional_qualified":False,"production_authorized":False}))
PY


# Remove only Demo and verify Enterprise continuity
set -euo pipefail
storage="$RUNNER_TEMP/demo-storage-admission"
controller=v3-spike/kit/release-lab/democtl.py
python3 "$controller" status-all > "$RUNNER_TEMP/demo-status-before-stop.json"
python3 "$controller" recover-plan "$RUNNER_TEMP/demo-installed" > "$RUNNER_TEMP/demo-recover-plan.json"
python3 "$controller" stop-all "$storage/bundle" "$storage/trusted-storage.pem" "$RUNNER_TEMP/demo-installed" > "$RUNNER_TEMP/demo-stop-all.json"
python3 "$controller" remove-all "$storage/bundle" "$storage/trusted-storage.pem" "$RUNNER_TEMP/demo-installed" > "$RUNNER_TEMP/demo-remove-all.json"
python3 - <<'PY'
import json, os
from pathlib import Path
root = Path(os.environ["RUNNER_TEMP"])
def read(name):
    return json.loads((root/name).read_text())
before = read("demo-status-before-stop.json")
plan = read("demo-recover-plan.json")
stopped = read("demo-stop-all.json")
removed = read("demo-remove-all.json")
assert set(before["modules"]) == {"storage", "novashop"}
assert all(m["running"] > 0 for m in before["modules"].values())
assert plan["journal_state"] == "both-start-commands-completed"
assert plan["retry_authorized"] is False and plan["docker_mutated"] is False
assert stopped["action"] == "stop" and removed["action"] == "remove"
assert all(m["running"] == 0 for m in stopped["modules"].values())
assert all(m["containers"] == 0 for m in removed["modules"].values())
for receipt in (before, plan, stopped, removed):
    assert receipt["production_authorized"] is False
PY
python3 - <<'PY'
import json, os, subprocess
from pathlib import Path
root = Path(os.environ["RUNNER_TEMP"])
def docker(*args):
    return set(subprocess.check_output(["docker",*args],text=True).splitlines())
checks = (
    ("enterprise-running-before.txt", ("ps","-q","--no-trunc")),
    ("enterprise-volumes-before.txt", ("volume","ls","-q")),
    ("enterprise-networks-before.txt", ("network","ls","-q","--no-trunc")))
# A preserved container ID alone does not prove absence of restart.
started = json.loads((root/"enterprise-started-before.json").read_text())
assert started
for cid, original_state in started.items():
    row = json.loads(subprocess.check_output(["docker","inspect",cid],text=True))[0]
    assert row["State"]["Running"] is True, cid
    assert row["State"]["StartedAt"] == original_state["started_at"], "Enterprise restarted: " + cid
    if original_state["health"] == "healthy":
        assert row["State"].get("Health", {}).get("Status") == "healthy", "Enterprise health regressed: " + cid
counts = {}
for filename, command in checks:
    original = set((root/filename).read_text().splitlines())
    assert original <= docker(*command), filename
    counts[filename] = len(original)
for project in ("aiops-demo-lab","aiops-demo-novashop"):
    assert not docker("ps","-aq","--filter","label=com.docker.compose.project="+project), project
receipt = {"classification":"LAB_DEMO_REMOVAL_RESOURCE_CONTINUITY_ONLY",
    "result":"PASS","preserved_resources":counts,"enterprise_containers_not_restarted":len(started),"enterprise_initially_healthy_preserved":sum(v["health"] == "healthy" for v in started.values()),"demo_containers_remaining":0,
    "enterprise_functional_qualified":False,"evidence_persistence_qualified":False,
    "production_authorized":False}
with (root/"demo-removal-receipt.json").open("x") as f:
    json.dump(receipt,f,sort_keys=True)
print(json.dumps(receipt,sort_keys=True))
PY

