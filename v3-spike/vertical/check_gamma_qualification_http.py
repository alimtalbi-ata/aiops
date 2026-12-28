"""Integration check against an installed temporary LAB store."""
from http.client import HTTPConnection
import json
import os
import threading
import time

from http_demo import server


def check():
    with server() as http:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        def request(method, expected, headers=None, path="/api/v1/gamma/qualification"):
            client = HTTPConnection("127.0.0.1", http.server_port, timeout=10)
            try:
                client.request(method, path, headers=headers or {})
                response = client.getresponse()
                assert response.status == expected, response.status
                return json.loads(response.read())
            finally:
                client.close()
        try:
            path = "/api/v1/gamma/demo/catalog"
            request("POST", 403, path=path)
            request("GET", 403, {"Origin": "http://foreign.invalid"}, path)
            request("GET", 403, {"Host": "foreign.invalid"}, path)
            catalog = request("GET", 200, path=path)
            assert catalog["active"] == os.environ["GAMMA_OCI_ACTIVE"]
            assert catalog["schema"] == "aiops.demo.operator-catalog.v1"
            assert catalog["environment"] == "LAB" and catalog["operational_decision"] == "DENY"
            assert catalog["production_authorized"] is False
            entries = catalog["entries"]
            assert len(entries) == len({row["module"] for row in entries})
            assert {row["module"] for row in entries if row["category"] == "qualification"} == {
                "qualification-extended", "qualification-differential", "qualification-uncertainty"}
            assert all(row["execution_authorized"] is False and row["qualification_state"] == "NOT_ATTESTED" for row in entries)
            assert not any(set(row) - {"module","digest","category","requires_modules","qualification_state","execution_authorized"} for row in entries)
            active = os.environ["GAMMA_OCI_ACTIVE"]
            try:
                os.environ["GAMMA_OCI_ACTIVE"] = "sha256:" + "0"*64
                request("GET", 503, path=path)
            finally:
                os.environ["GAMMA_OCI_ACTIVE"] = active
            request("POST", 403)
            headers = {"Origin": "http://127.0.0.1:%d" % http.server_port, "X-Gamma-Lab":"offline"}
            for invalid in ("", "live", "extended,differential", "--live-lab"):
                assert request("POST", 400, dict(headers, **{"X-Gamma-Campaign": invalid}))["status"] == "invalid_campaign"
            assert request("GET", 200)["status"] == "idle"
            groups = {"extended": {"extended": 203}, "differential": {"differential": 60},
                      "uncertainty": {"CONTROL": 60, "MISSING": 30, "CONFLICT": 30, "BOTH": 30}}
            previous = None
            completed = []
            for selection in (None, *groups):
                selected = list(groups) if selection is None else [selection]
                expected = {key: size for name in selected for key, size in groups[name].items()}
                launch = headers if selection is None else dict(headers, **{"X-Gamma-Campaign": selection})
                state = request("POST", 202, launch)
                job = state["job"]
                assert job != previous and state["campaigns"] == selected and state["total"] == len(selected)
                previous = job
                conflict = request("POST", 409, dict(headers, **{"X-Gamma-Campaign": "uncertainty"}))
                assert conflict["job"] == job and conflict["campaigns"] == selected
                done = 0
                for _ in range(240):
                    state = request("GET", 200)
                    assert state["job"] == job and state["campaigns"] == selected
                    assert state["total"] == len(selected) and done <= state["done"] <= state["total"]
                    done = state["done"]
                    if state["status"] != "running":
                        break
                    time.sleep(.5)
                assert state["status"] == "complete", state["status"]
                assert done == len(selected)
                report = state["report"]
                assert report["addon"]["active"] == os.environ["GAMMA_OCI_ACTIVE"]
                assert report["addon"]["live_requested"] is False
                assert report["addon"]["campaigns"] == selected
                assert {key: row["idle"] for key, row in report["campaigns"].items()} == expected
                completed.append((job, report))
            if os.environ.get("GAMMA_OCI_HISTORY"):
                rows = request("GET", 200, {"X-Gamma-History": "list"})["history"]
                assert [row["job"] for row in rows] == [job for job, _ in reversed(completed)]
                for job, report in completed:
                    archive = request("GET", 200, {"X-Gamma-History": job})
                    assert archive["report"] == report and archive["metadata"]["job"] == job
                    assert archive["metadata"]["revision"] == report["sha"]
                request("GET", 403, {"X-Gamma-History": "list", "Origin": "http://foreign.invalid"})
        finally:
            http.shutdown()

    # Start a new server and a new Jobs instance with the same archive directory.
    if os.environ.get("GAMMA_OCI_HISTORY"):
        with server() as http:
            threading.Thread(target=http.serve_forever, daemon=True).start()
            try:
                assert request("GET", 200)["status"] == "idle"
                rows = request("GET", 200, {"X-Gamma-History": "list"})["history"]
                assert [row["job"] for row in rows] == [job for job, _ in reversed(completed)]
                for job, report in completed:
                    assert request("GET", 200, {"X-Gamma-History": job})["report"] == report
            finally:
                http.shutdown()


if __name__ == "__main__":
    check()
