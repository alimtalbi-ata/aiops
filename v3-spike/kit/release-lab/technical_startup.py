"""Bounded diagnostics for the disposable Enterprise Compose receiver."""
import re
import subprocess

UP = ("up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "300")


def category(value):
    # Return only fixed labels. Do not copy stderr, URLs, paths or environment.
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if not isinstance(value, str) or not value:
        return "UNAVAILABLE"
    for label, pattern in (
        ("PORT_BUSY", r"address already in use|port is already allocated"),
        ("STORAGE_FULL", r"no space left on device|disk quota exceeded"),
        ("PERMISSION", r"permission denied|operation not permitted"),
        ("MOUNT", r"error mounting|invalid mount|not a directory"),
        ("UNHEALTHY", r"unhealthy|failed healthcheck"),
        ("CONTAINER_INIT", r"failed to create shim|oci runtime create failed|container init"),
        ("TIMEOUT", r"context deadline exceeded|timed out"),
    ):
        if re.search(pattern, value[-8192:], re.I):
            return label
    return "OTHER"


def start(run, receipt):
    # Avoid concurrent first mounts of Grafana's data volume and dashboard bind.
    # Do not retry failed starts or weaken the subsequent full health gate.
    for phase, services in (("GRAFANA", ("grafana",)), ("FULL", ())):
        receipt["phase"] = phase
        try:
            run(*UP, *services)
        except subprocess.TimeoutExpired:
            receipt["category"] = "TIMEOUT"
            raise
        except subprocess.CalledProcessError as exc:
            receipt["category"] = category(exc.stderr)
            raise
    receipt["phase"] = "READY"
