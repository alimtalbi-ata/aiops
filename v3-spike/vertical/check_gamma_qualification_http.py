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
        def request(method, expected, headers=None):
            client = HTTPConnection("127.0.0.1", http.server_port, timeout=10)
            try:
                client.request(method, "/api/v1/gamma/qualification", headers=headers or {})
                response = client.getresponse()
                assert response.status == expected, response.status
                return json.loads(response.read())
            finally:
                client.close()
        try:
            request("POST", 403)
            headers = {"Origin": "http://127.0.0.1:%d" % http.server_port, "X-Gamma-Lab":"offline"}
            for invalid in ("", "live", "extended,differential", "--live-lab"):
                assert request("POST", 400, dict(headers, **{"X-Gamma-Campaign": invalid}))["status"] == "invalid_campaign"
            assert request("GET", 200)["status"] == "idle"
            groups = {"extended": {"extended": 203}, "differential": {"differential": 60},
                      "uncertainty": {"CONTROL": 60, "MISSING": 30, "CONFLICT": 30, "BOTH": 30}}
            previous = None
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
        finally:
            http.shutdown()


if __name__ == "__main__":
    check()
