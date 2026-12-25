"""Opt-in local OCI launcher acceptance; no request is sent to GAMMA.

Temporarily recreates only the optional Demo service with a synthetic HTTPS origin.
Restores the default unconfigured service in a finally block.
Requires docker compose and access to the Docker daemon.
"""
import json
import os
import subprocess
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
COMPOSE = HERE / "compose.ontap-demo-optional.yml"
ORIGIN = "https://gamma.example.org"
BASE = "http://127.0.0.1:18773"


def compose(*args, env=None):
    return subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE), *args],
        cwd=HERE, env=env, check=True, capture_output=True, text=True,
        timeout=120,
    )


def fetch_launcher():
    import time
    last = None
    for _ in range(20):
        try:
            with urlopen(BASE + "/launch", timeout=3) as response:
                assert response.status == 200
                return response.read().decode("utf-8")
        except Exception as exc:
            last = exc
            time.sleep(0.5)
    raise RuntimeError(f"optional OCI launcher unavailable: {last}")


def main():
    default_env = dict(os.environ)
    default_env.pop("AIOPS_DEMO_GAMMA_HTTPS_ORIGIN", None)
    demo_env = dict(default_env, AIOPS_DEMO_GAMMA_HTTPS_ORIGIN=ORIGIN)
    configured = json.loads(compose("config", "--format", "json", env=demo_env).stdout)
    command = configured["services"]["ontap-demo-optional"]["command"]
    assert command[-2:] == ["--cockpit-url", ORIGIN], command
    try:
        compose("up", "-d", "--no-build", "--force-recreate", env=demo_env)
        page = fetch_launcher()
        assert 'href="https://gamma.example.org"' in page
        assert 'rel="noopener noreferrer"' in page
        assert "données synthétiques" in page
        assert "aucun droit de lecture" in page
        print("OPTIONAL_DEMO_GAMMA_OUTBOUND_LINK_PASS")
    finally:
        # Never leave the synthetic test cockpit URL configured.
        compose("up", "-d", "--no-build", "--force-recreate", env=default_env)
        restored = fetch_launcher()
        assert 'href="https://gamma.example.org"' not in restored
        assert "Adresse du cockpit GAMMA non configurée" in restored
        print("OPTIONAL_DEMO_DEFAULT_RESTORED_PASS")


if __name__ == "__main__":
    main()
