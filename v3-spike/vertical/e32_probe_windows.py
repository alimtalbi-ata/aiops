"""Retain the time window of the existing E32 LAB probe, not a time series."""
from contextlib import contextmanager
from datetime import datetime, timezone
import re
from threading import RLock
import time

from dependency_component_archive import digest, require
from lab_service_dependency_fixtures import DependencyFixture, N, verify_component

CACHE = "CACHE_CONNECTION_FAILURE"
PHASES = ("baseline", "incident", "after")
_NS = 10**9


def _utc_ns(value_ns):
    seconds, remainder = divmod(value_ns, _NS)
    return (datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
            + f".{remainder:09d}Z")


class ProbeWindowBook:
    """Optional recipe telemetry. The underlying probe and verdict stay unchanged."""

    def __init__(self, target):
        require(type(target) is DependencyFixture and target.kind == CACHE
                and re.fullmatch(r"[a-f0-9]{32}", target.target_id) is not None,
                "disposable cache fixture required")
        self._target = target
        self._target_id = target.target_id
        self._probe = target.probe
        self._lock = RLock()
        self._windows = []
        self._invalid = False

    def measure(self):
        """Delegate exactly once, preserving the probe result and exceptions."""
        with self._lock:
            mono_from, utc_from = time.monotonic_ns(), time.time_ns()
            result = self._probe()
            utc_to, mono_to = time.time_ns(), time.monotonic_ns()
            elapsed, wall = mono_to - mono_from, utc_to - utc_from
            prior = self._windows[-1] if self._windows else None
            if (self._target.target_id != self._target_id or len(self._windows) >= 128
                    or not 0 < elapsed <= 60 * _NS or wall < 0
                    or abs(wall - elapsed) > _NS // 10
                    or (prior is not None and (mono_from < prior[3] or utc_from < prior[2]))):
                self._invalid = True
            if not self._invalid:
                self._windows.append((digest(result), utc_from, utc_to, mono_to))
            return result

    def for_verify(self, envelope, *, run_id, incident_id, source_sha):
        """Project only the three actual windows kept by private Verify."""
        with self._lock:
            require(not self._invalid and self._target.target_id == self._target_id,
                    "invalid probe clock or scope")
            require(re.fullmatch(r"RUN-[A-F0-9]{16}", run_id) is not None
                    and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", incident_id) is not None
                    and re.fullmatch(r"[a-f0-9]{40}", source_sha) is not None,
                    "invalid capture identity")
            require(type(envelope) is dict and set(envelope) == {"record", "record_sha256"}
                    and digest(envelope["record"]) == envelope["record_sha256"], "Verify record mismatch")
            record = envelope["record"]
            v = record["verification"]
            require(record.get("classification") == "SYNTHETIC_E32_LOCAL_VERIFY_RECORD"
                    and record.get("production_authorized") is False
                    and v.get("classification") == "SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY"
                    and v.get("incident_type") == CACHE
                    and v.get("run_id") == run_id and v.get("incident_id") == incident_id
                    and v.get("target_id") == self._target_id
                    and v.get("operational_decision") == "DENY"
                    and v.get("production_authorized") is False, "foreign or actionable Verify record")
            samples = v["measurements"]
            require(type(samples) is dict and set(samples) == set(PHASES)
                    and verify_component(CACHE, *(samples[k] for k in PHASES))
                    == v["component_verdict"], "Verify measurements differ")
            windows = []
            prior_end = None
            used = set()
            for phase in PHASES:
                sample = samples[phase]
                pin = digest(sample)
                matches = [(s, f) for h, s, f, _ in self._windows if h == pin]
                require(len(matches) == 1 and pin not in used, "missing or ambiguous measured window")
                used.add(pin)
                start, end = matches[0]
                require(prior_end is None or start >= prior_end, "Verify windows out of order")
                prior_end = end
                windows.append({"phase": phase, "started_at_utc": _utc_ns(start),
                                "ended_at_utc": _utc_ns(end), "attempts": N,
                                "successes": sample["successes"], "probe_sha256": pin})
            result = {"classification":"E32_LAB_VERIFY_MEASUREMENT_WINDOWS_ONLY",
                      "source_sha":source_sha, "run_id":run_id, "incident_id":incident_id,
                      "target_id":self._target_id, "verify_record_sha256":envelope["record_sha256"],
                      "windows":windows, "continuous_series":False, "production_authorized":False}
            return {**result, "projection_sha256":digest(result)}

@contextmanager
def retained_probe_windows(target):
    """Instrument only this fixture for the private owner recipe lifetime."""
    require("probe" not in vars(target), "fixture probe already replaced")
    book = ProbeWindowBook(target)
    target.probe = book.measure
    try:
        yield book
    finally:
        del target.probe


def project_measured_window(book, owner_verify, **identity):
    """Presentation-only result; missing telemetry never changes Verify."""
    if owner_verify["status"] != "MEASURED":
        return {"result":"NOT_MEASURED","projection":None}
    try:
        projection = book.for_verify(owner_verify["verification"], **identity)
    except (ValueError, KeyError, TypeError, OSError, OverflowError):
        return {"result":"NOT_AVAILABLE","projection":None}
    return {"result":"PASS","projection":projection}
