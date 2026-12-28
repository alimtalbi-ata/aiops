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
            job = request("POST", 202, headers)["job"]
            assert request("POST", 409, headers)["job"] == job
            for _ in range(240):
                state = request("GET", 200)
                assert state["job"] == job
                if state["status"] != "running":
                    break
                time.sleep(.5)
            assert state["status"] == "complete", state["status"]
            report = state["report"]
            assert report["addon"]["active"] == os.environ["GAMMA_OCI_ACTIVE"]
            assert not report["addon"]["live_requested"]
            assert sum(r["idle"] for r in report["campaigns"].values()) == 413
        finally:
            http.shutdown()


if __name__ == "__main__":
    check()
