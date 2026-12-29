"""Real Core + PostgreSQL source-level qualification, hosted CI only.

No OCI build, existing Enterprise daemon, model inference, or production access.
"""
import os
import secrets
import socket
import threading
import time
from http.client import HTTPConnection

from e36_isolated_trial import SEED
from core_read import read_catalog

DB_URL = "postgresql:///aiops_e36_ci"
PATH = "/api/noc/incident-catalog"


def require(ok, code):
    if not ok:
        raise RuntimeError(code)


def status(port, token=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        headers = {} if token is None else {"Authorization": "Bearer " + token}
        connection.request("GET", PATH, headers=headers)
        response = connection.getresponse()
        response.read(65537)
        return response.status
    finally:
        connection.close()


def gamma_hd(port, token, expected):
    from http_demo import server
    from playwright.sync_api import sync_playwright, expect

    with server(core_config=(port, token, "RUN-CI-CONTEXT")) as http:
        worker = threading.Thread(target=http.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1920, "height": 1080})
                base = f"http://127.0.0.1:{http.server_port}"
                page.goto(base + "/")
                with page.expect_response(base + "/api/v1/incident-catalog") as received:
                    page.locator("#overview-persisted-refresh").click(timeout=8000)
                require(received.value.status == 200 and received.value.json() == expected,
                        "E36_GAMMA_CATALOG_MISMATCH")
                item = expected["items"][0]
                choice = page.locator("#overview-persisted")
                expect(choice.locator("option")).to_have_count(2)
                expect(choice.locator("option").last).to_contain_text(item["incident_id"])
                choice.select_option(item["run_id"], timeout=5000)
                expect(page.locator("#overview-persisted-open")).to_be_enabled()
                browser.close()
        finally:
            http.shutdown()
            worker.join(5)
            require(not worker.is_alive(), "E36_GAMMA_STOP_FAILED")
    print("E36_GAMMA_CORE_POSTGRES_HD_PASS")


def main():
    require(os.getenv("GITHUB_ACTIONS") == "true"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops"
            and os.getenv("GITHUB_REF_NAME") in ("lab/e36-isolated-auto-provision-20261229",
                                                  "lab/e36-core-gamma-hd-36b5d440")
            and os.getenv("DATABASE_URL") == DB_URL, "E36_DISPOSABLE_CI_ONLY")
    # New independent credentials for this process; never emit them.
    token, denied_token = secrets.token_hex(32), secrets.token_hex(32)
    os.environ["AIOPS_INTERNAL_TOKEN"] = token
    os.environ.pop("AIOPS_ADMIN_TOKEN", None)
    import psycopg
    import uvicorn
    from core.main import app

    with psycopg.connect(DB_URL, autocommit=True) as db:
        require(db.execute("select current_database()").fetchone()[0] == "aiops_e36_ci",
                "E36_WRONG_DB")
        require(db.execute("select count(*) from aiops.runs").fetchone()[0] == 0,
                "E36_NONEMPTY_DB")
        db.execute(SEED)

    # Bind an ephemeral loopback port before starting the real ASGI application.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        require(port not in {7770, 7777, 7790}, "E36_PORT_NOT_ALLOWED")
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical",
                                              access_log=False, lifespan="off"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]},
                                  daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.1)
            require(server.started, "E36_CORE_START_FAILED")
            require(status(port) == 401, "E36_MISSING_CREDENTIAL_NOT_DENIED")
            require(status(port, denied_token) == 401, "E36_WRONG_CREDENTIAL_NOT_DENIED")
            require(status(port, token) == 200, "E36_PROVISIONED_CREDENTIAL_REJECTED")
            data = read_catalog(port, token)
            require(len(data["items"]) == 1
                    and data["items"][0]["run_id"] == "RUN-EEEEEEEEEEEEEEEE"
                    and data["items"][0]["incident_id"] == "INC-CI-INGEST-" + "e"*32,
                    "E36_CATALOG_IDENTITY_MISMATCH")
            require(data["production_authorized"] is False
                    and data["operational_decision"] == "DENY", "E36_POLICY_CHANGED")
            gamma_hd(port, token, data)
        finally:
            server.should_exit = True
            thread.join(10)
            require(not thread.is_alive(), "E36_CORE_STOP_FAILED")
            os.environ.pop("AIOPS_INTERNAL_TOKEN", None)

    print("E36_CORE_POSTGRES_SOURCE_AUTH_PASS")
    print("oci_runtime_qualified=false enterprise_catalog_integration_qualified=false production_authorized=false")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Fixed classification only; do not dump DB errors or credentials.
        print("E36_CORE_POSTGRES_SOURCE_AUTH_FAILED", type(exc).__name__)
        raise SystemExit(2) from None
