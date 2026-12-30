"""Noninteractive E36 LAB qualification with fresh Core and PostgreSQL.

Only image IDs are reused from the installed LAB. No Enterprise credentials,
volumes, backend or application data are read or mounted into the trial.
"""
import inspect
import json
import os
import re
import secrets
import subprocess
import time
from pathlib import Path

from e36_backend import TARGET, REFERENCE, healthy, probe

CORE_REF = "v3-lab-enterprise-core-1"
DB_REF = "v3-lab-enterprise-postgres-1"
LLM_NET = "aiops-e36-llm"
ROOT = Path(__file__).resolve().parents[2]
SEED = """
BEGIN;
INSERT INTO aiops.incidents(incident_id,external_id,title,severity,state,opened_at,source,synthetic,payload)
VALUES ('INC-CI-INGEST-eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee','E36-ISOLATED',
'Synthetic E36 catalogue fixture','P2','OPEN',now(),'e36-isolated',true,'{}');
INSERT INTO aiops.runs(run_id,incident_id,mode,scenario_id,status,idempotency_key)
VALUES ('RUN-EEEEEEEEEEEEEEEE','INC-CI-INGEST-eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee',
'DEMO','CI-INGEST','CREATED','e36-isolated');
COMMIT;
"""


class TrialError(RuntimeError):
    pass


def require(ok, code):
    if not ok:
        raise TrialError(code)


def docker(*args, env=None, source=None, timeout=75):
    """Never include diagnostic output or process environment in errors."""
    try:
        p = subprocess.run(["docker", "--context", "rootless", *args],
                           env=env, input=source, text=True, capture_output=True,
                           timeout=timeout, check=True)
        return p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        raise TrialError("E36_DOCKER_COMMAND_FAILED") from None


def image(name):
    value = docker("inspect", "--type", "container", "--format", "{{.Image}}", name)
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", value), "E36_IMAGE_ID_INVALID")
    return value


def wait_ready(check, code, timeout=75):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except TrialError:
            pass
        time.sleep(2)
    raise TrialError(code)


def catalogue_identity():
    """Run inside disposable GAMMA; print only a boolean, never a payload."""
    import json
    import os
    from http.client import HTTPConnection

    expected_run = "RUN-EEEEEEEEEEEEEEEE"
    expected_incident = "INC-CI-INGEST-" + "e" * 32
    results = []
    for port, path, headers in (
        (18110, "/api/noc/incident-catalog",
         {"Authorization": "Bearer " + os.environ["AIOPS_INTERNAL_TOKEN"]}),
        (18080, "/api/v1/incident-catalog", {}),
    ):
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            raw = response.read(65537)
            if response.status != 200 or len(raw) > 65536:
                print("DENY")
                return
            data = json.loads(raw)
            items = data.get("items")
            if (data.get("production_authorized") is not False
                    or data.get("operational_decision") != "DENY"
                    or not isinstance(items, list) or len(items) != 1
                    or items[0].get("run_id") != expected_run
                    or items[0].get("incident_id") != expected_incident):
                print("DENY")
                return
            results.append(data)
        finally:
            conn.close()
    print("PASS" if results[0] == results[1] else "DENY")


class Trial:
    def __init__(self):
        self.label = "aiops-e36-isolated-" + secrets.token_hex(8)
        self.network = self.label + "-net"
        self.ids = []
        self.network_id = None
        self.token = secrets.token_hex(32)
        self.password = secrets.token_hex(24)

    def create(self, role, image_id, *, env=None, args=(), command=(), start=True):
        env = env or {}
        # Values are passed only in the Docker client environment.
        cid = docker("create", "--pull=never", "--name", self.label + "-" + role,
                     "--label", "aiops.e36.trial=" + self.label,
                     "--network", self.network, "--network-alias", role,
                     "--security-opt=no-new-privileges", *args,
                     *(arg for key in env for arg in ("-e", key)),
                     image_id, *command, env=dict(os.environ, **env))
        require(re.fullmatch(r"[a-f0-9]{64}", cid), "E36_CONTAINER_ID_INVALID")
        self.ids.append(cid)
        if start:
            docker("start", cid)
        return cid

    def cleanup(self):
        failed = False
        # Discover only resources carrying our unpredictable per-run label,
        # including a create that completed just before a client timeout.
        try:
            found = docker("ps", "-aq", "--no-trunc", "--filter",
                           "label=aiops.e36.trial=" + self.label).splitlines()
            for cid in found:
                require(re.fullmatch(r"[a-f0-9]{64}", cid), "E36_CONTAINER_ID_INVALID")
                if cid not in self.ids:
                    self.ids.append(cid)
        except TrialError:
            failed = True
        for cid in reversed(self.ids):
            try:
                docker("rm", "-f", "-v", cid)
            except TrialError:
                failed = True
        try:
            found = docker("network", "ls", "-q", "--no-trunc", "--filter",
                           "label=aiops.e36.trial=" + self.label).splitlines()
            for nid in found:
                require(re.fullmatch(r"[a-f0-9]{64}", nid), "E36_NETWORK_ID_INVALID")
                docker("network", "rm", nid)
        except TrialError:
            failed = True
        try:
            for args in (("ps", "-aq", "--no-trunc"), ("network", "ls", "-q", "--no-trunc")):
                if docker(*args, "--filter", "label=aiops.e36.trial=" + self.label):
                    failed = True
        except TrialError:
            failed = True
        require(not failed, "E36_CLEANUP_FAILED")
        print("E36_ISOLATED_TRIAL_REMOVED")

    def run(self, *, install=False, models=False):
        security = json.loads(docker("info", "--format", "{{json .SecurityOptions}}"))
        require(isinstance(security, list) and "name=rootless" in security,
                "E36_ROOTLESS_REQUIRED")
        require(healthy(probe(REFERENCE)), "E36_REFERENCE_UNHEALTHY")
        gamma_image, core_image, db_image = map(image, (TARGET, CORE_REF, DB_REF))
        require(gamma_image.startswith("sha256:467ab2a2c1c6"), "E36_GAMMA_IMAGE_CHANGED")
        # Confirm model network is already attached to the candidate; do not
        # join either Enterprise edge/backend or modify existing containers.
        nets = json.loads(docker("inspect", "--format",
                                 "{{json .NetworkSettings.Networks}}", TARGET))
        llm_id = nets.get(LLM_NET, {}).get("NetworkID", "")
        require(re.fullmatch(r"[a-f0-9]{64}", llm_id), "E36_LLM_NETWORK_MISSING")
        require(set(nets) == {LLM_NET, "v3-lab-enterprise_edge"}, "E36_TARGET_TOPOLOGY_CHANGED")
        retained = False
        try:
            self.network_id = docker("network", "create", "--internal", "--label",
                                     "aiops.e36.trial=" + self.label, self.network)
            require(re.fullmatch(r"[a-f0-9]{64}", self.network_id), "E36_NETWORK_ID_INVALID")
            db = self.create("postgres", db_image, env={
                "POSTGRES_DB": "aiops", "POSTGRES_USER": "aiops",
                "POSTGRES_PASSWORD": self.password})
            wait_ready(lambda: docker("exec", db, "pg_isready", "-h", "127.0.0.1",
                                      "-U", "aiops", "-d", "aiops"), "E36_DB_NOT_READY")
            sql = "\n".join((ROOT / "db/migrations" / name).read_text() for name in
                            ("001_schema.sql", "004_operational_model.sql", "008_event_idempotency.sql"))
            docker("exec", "-i", db, "psql", "-v", "ON_ERROR_STOP=1",
                   "-U", "aiops", "-d", "aiops", source=sql + "\n" + SEED)
            core = self.create("core", core_image, env={
                "DATABASE_URL": "postgresql://aiops:" + self.password + "@postgres:5432/aiops",
                "AIOPS_INTERNAL_TOKEN": self.token,
                "POLICY_URL": "http://policy:813", "WORKER_URL": "http://worker:815"},
                args=("--cap-drop=ALL",))
            wait_ready(lambda: docker("exec", core, "python", "-c",
                       "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:810/health',timeout=3).status)") == "200",
                       "E36_CORE_NOT_READY")
            # Verify the real Core rejects unauthenticated catalogue reads.
            denied = docker("exec", core, "python", "-c",
                            "import http.client; c=http.client.HTTPConnection('127.0.0.1',810,timeout=5); "
                            "c.request('GET','/api/noc/incident-catalog'); print(c.getresponse().status)")
            require(denied in ("401", "403"), "E36_AUTH_NEGATIVE_FAILED")
            gamma = self.create("gamma", gamma_image, env={
                "AIOPS_INTERNAL_TOKEN": self.token, "AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
                "AIOPS_V3_GAMMA_DGX_LAB": "1", "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB": "1",
                "AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "qwen35-9b-shared"},
                args=("--read-only", "--user", "1000:1000", "--cap-drop=ALL",
                      "--tmpfs", "/audit:rw,noexec,nosuid,nodev,size=64m,uid=1000,gid=1000,mode=0700",
                      "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
                      "--mount", f"type=bind,src={ROOT / 'v3-spike/vertical'},dst=/lab/vertical,readonly",
                      "--mount", f"type=bind,src={ROOT / 'v3-spike/kit/gamma-container.py'},dst=/lab/gamma-container.py,readonly",
                      "--entrypoint", "python"),
                command=("-B", "/lab/gamma-container.py"), start=False)
            docker("network", "connect", llm_id, gamma)
            docker("start", gamma)

            def qualified():
                result = probe(gamma, True)
                require(all(result.get(k) not in (401, 403) for k in ("gamma", "relay")),
                        "E36_AUTH_DENIED")
                return (healthy(result) and result.get("items") == 1
                        and all(result.get(k) is True for k in ("dgx", "qwen", "runtime")))

            # Authentication denials are terminal, not retried.
            deadline = time.monotonic() + 75
            while not qualified():
                require(time.monotonic() < deadline, "E36_QUALIFICATION_TIMEOUT")
                time.sleep(2)
            def verify_catalogue():
                result = docker("exec", "-i", gamma, "python", "-I", "-B", "-",
                                source=inspect.getsource(catalogue_identity) + "\ncatalogue_identity()\n")
                require(result == "PASS", "E36_CATALOG_IDENTITY_MISMATCH")

            verify_catalogue()
            if models:
                for option, marker in (("--infer", "E36_DIRECT_MODELS_OK"),
                                       ("--route-qwen35", "E36_ROUTED_MODELS_OK"),
                                       ("--simulate-dgx-timeout", "E36_SYNTHETIC_DGX_TIMEOUT_QWEN_PAIR_OK")):
                    try:
                        output = docker("exec", "-e", "AIOPS_INTERNAL_TOKEN=", gamma,
                                        "python", "-E", "-B", "/lab/vertical/e36_isolated_models.py",
                                        option, timeout=480)
                    except TrialError:
                        raise TrialError("E36_MODEL_PROBE_FAILED " + option) from None
                    require(output.splitlines()[-1:] == [marker], "E36_MODEL_RESULT_MISSING")
                    print(marker, flush=True)
                require(qualified(), "E36_RUNTIME_CHANGED_AFTER_PROBES")
                verify_catalogue()
                print("E36_CANDIDATE_PROBES_PASS standalone_only=true", flush=True)
            if install:
                require(healthy(probe(REFERENCE)), "E36_REFERENCE_UNHEALTHY_AFTER")
                print("E36_ISOLATED_INSTALLED", self.label,
                      "enterprise_catalog_integration_qualified=false production_authorized=false",
                      flush=True)
                retained = True
                return
        finally:
            if not retained:
                self.cleanup()
        require(healthy(probe(REFERENCE)), "E36_REFERENCE_UNHEALTHY_AFTER")
        print("E36_ISOLATED_CATALOG_TRIAL_PASS")
        print("enterprise_catalog_integration_qualified=false production_authorized=false")


def remove(label):
    require(re.fullmatch(r"aiops-e36-isolated-[0-9a-f]{16}", label), "E36_INVALID_LABEL")
    security = json.loads(docker("info", "--format", "{{json .SecurityOptions}}"))
    require(isinstance(security, list) and "name=rootless" in security,
            "E36_ROOTLESS_REQUIRED")
    candidate = Trial()
    candidate.label = label
    candidate.cleanup()


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true")
    mode.add_argument("--remove", metavar="LABEL")
    parser.add_argument("--models", action="store_true",
                        help="Run standalone direct, routed and simulated DGX timeout inference in the isolated candidate")
    args = parser.parse_args(argv)
    if args.remove is not None and args.models:
        parser.error("--remove cannot run model probes")
    try:
        if args.remove is not None:
            remove(args.remove)
        else:
            Trial().run(install=args.install, models=args.models)
    except TrialError as exc:
        print(str(exc))
        return 2
    except Exception as exc:
        print("E36_TRIAL_FAILED", type(exc).__name__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
