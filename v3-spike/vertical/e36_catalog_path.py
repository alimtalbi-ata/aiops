"""Compare deployed GAMMA catalog paths. No inference, mutation or raw payload output."""
import json
import subprocess


def diagnose(r):
    if r.get("gamma") == 200 and type(r.get("items")) is int:
        return "CATALOG_OK"
    if r.get("dns") != "OK":
        return "CORE_DNS_UNAVAILABLE"
    if r.get("tcp") != "OK":
        return "CORE_TCP_UNAVAILABLE"
    if r.get("relay") in (401, 403):
        return "AUTH_OR_POLICY_DENIED"
    if r.get("relay") == 200:
        return "CHECK_CATALOG_SCHEMA_OR_GAMMA_CONFIG"
    return "CHECK_RELAY_OR_CORE"


def inside():
    from http.client import HTTPConnection
    import socket
    import os
    result = {}
    try:
        socket.getaddrinfo("core", 810, type=socket.SOCK_STREAM)
        result["dns"] = "OK"
        with socket.create_connection(("core", 810), 3):
            result["tcp"] = "OK"
    except OSError as exc:
        result["tcp" if "dns" in result else "dns"] = type(exc).__name__

    for name, port, path in (("gamma", 18080, "/api/v1/incident-catalog"),
                             ("relay", 18110, "/api/noc/incident-catalog")):
        conn = HTTPConnection("127.0.0.1", port, timeout=9)
        try:
            headers = {}
            if name == "relay":
                headers["Authorization"] = "Bearer " + os.environ["AIOPS_INTERNAL_TOKEN"]
            conn.request("GET", path, headers=headers)
            res = conn.getresponse()
            result[name] = res.status
            if res.status == 200:
                data = json.loads(res.read(65537))
                if isinstance(data, dict) and isinstance(data.get("items"), list):
                    result["items" if name == "gamma" else "relay_items"] = len(data["items"])
        except Exception as exc:
            result[name + "_error"] = type(exc).__name__
        finally:
            conn.close()
    print(json.dumps(result))


def main():
    import inspect
    source = "import json\n" + inspect.getsource(inside) + "\ninside()\n"
    failed = False
    for target in ("aiops-e36-gamma-qualification", "v3-lab-enterprise-gamma-1"):
        print(target, flush=True)
        docker = ["docker", "--context", "rootless"]
        try:
            networks = subprocess.check_output(docker + ["inspect", "--format",
                "{{range $n,$v := .NetworkSettings.Networks}}{{$n}} {{end}}", target],
                text=True, timeout=10)
            print("networks", networks.strip())
            raw = subprocess.run(docker + ["exec", "-i", target, "python", "-I", "-B", "-"],
                                 input=source, text=True, capture_output=True, check=True, timeout=35)
            result = json.loads(raw.stdout)
            status = diagnose(result)
            print(status, result)
            failed |= status != "CATALOG_OK"
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print("PROBE_UNAVAILABLE", type(exc).__name__)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
