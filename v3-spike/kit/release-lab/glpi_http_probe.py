"""Read-only loopback HTTP reachability probe for the bound GLPI LAB service."""
from http.client import HTTPConnection, HTTPException

EXPECTED = (200, 301, 302, 303)


def probe_glpi_http(port):
    """Check the signed-profile root route; no credentials or redirect follow."""
    if type(port) is not int or not 1024 <= port <= 65535 or port == 18080:
        raise ValueError("invalid private GLPI port")
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/", headers={"Connection": "close"})
        response = conn.getresponse()
        return {
            "status": response.status,
            "state": "HTTP_RESPONDING" if response.status in EXPECTED else "HTTP_UNEXPECTED_STATUS",
            "http_verified": response.status in EXPECTED,
        }
    except (OSError, HTTPException):
        return {"status": None, "state": "HTTP_UNAVAILABLE", "http_verified": False}
    finally:
        conn.close()
