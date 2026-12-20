"""Render a separate NovaShop Compose candidate from authenticated LAB support.

No Docker command or Enterprise access. The caller must qualify imports and
compatibility before starting this project. Secrets are generated per render.
"""
import argparse
import json
from pathlib import Path
import secrets
import shutil

from distribution_manifest import canonical, read_regular, sha, write_new
from novashop_signed_distribution import authenticate
from oci_transport import read_bom, require

PROJECT = "aiops-demo-novashop"
CONFIGS = {
    "nginx/default.conf": "/etc/nginx/conf.d/default.conf",
    "prometheus.yml": "/etc/prometheus/prometheus.yml",
    "blackbox.yml": "/etc/blackbox_exporter/config.yml",
    "grafana/datasource.yml": "/etc/grafana/provisioning/datasources/novashop.yml",
    "grafana/provider.yml": "/etc/grafana/provisioning/dashboards/novashop.yml",
    "grafana/dashboard.json": "/etc/grafana/provisioning/dashboards/novashop.json",
}


def model(bom, *, loopback=False):
    def service(role, **kwargs):
        digest = bom["images"]["nova-" + role]["manifest_digest"][7:]
        return {"image": "aiops-demo-lab/nova-" + role + ":" + digest,
                "pull_policy": "never", "networks": ["shop"],
                "security_opt": ["no-new-privileges:true"], **kwargs}

    def config(path):
        return {"type": "bind", "source": "./config/" + path,
                "target": CONFIGS[path], "read_only": True,
                "bind": {"create_host_path": False}}

    s3 = {"AWS_ACCESS_KEY_ID": "${NOVA_S3_KEY:?required}",
          "AWS_SECRET_ACCESS_KEY": "${NOVA_S3_SECRET:?required}",
          "S3_BUCKET": "novashop-media"}
    services = {
        "api": service("api", environment={
            **s3, "DATABASE_URL": "postgresql://shop:${NOVA_DB_PASSWORD:?required}@postgres:5432/shop",
            "REDIS_URL": "redis://redis:6379/0", "LAB_FAULTS": "0",
            "S3_ENDPOINT": "http://s3:8333"},
            depends_on={"postgres": {"condition": "service_healthy"},
                        "redis": {"condition": "service_healthy"}},
            deploy={"replicas": 2, "resources": {"limits": {"cpus": "1.0", "memory": "512M"}}}),
        "nginx": service("nginx", volumes=[config("nginx/default.conf")],
            depends_on={"api": {"condition": "service_healthy"}},
            healthcheck={"test": ["CMD-SHELL", "wget -q -O /dev/null http://127.0.0.1:8080/nginx-health || exit 1"],
                         "interval": "5s", "timeout": "2s", "retries": 3}),
        "postgres": service("postgres", environment={"POSTGRES_USER": "shop",
            "POSTGRES_PASSWORD": "${NOVA_DB_PASSWORD:?required}", "POSTGRES_DB": "shop"},
            volumes=["pgdata:/var/lib/postgresql/data"],
            healthcheck={"test": ["CMD", "pg_isready", "-U", "shop", "-d", "shop"],
                         "interval": "3s", "timeout": "3s", "retries": 30}),
        "redis": service("redis", command=["redis-server", "--maxmemory", "128mb",
                                           "--maxmemory-policy", "allkeys-lru"],
                         healthcheck={"test": ["CMD", "redis-cli", "ping"],
                                      "interval": "3s", "timeout": "3s", "retries": 20}),
        "prometheus": service("prometheus", volumes=[config("prometheus.yml")]),
        "blackbox": service("blackbox", volumes=[config("blackbox.yml")]),
        "s3": service("s3", environment=s3, command=["mini", "-dir=/data"],
                      volumes=["s3data:/data"]),
        "s3-latency": service("api", entrypoint=["python"],
                              command=["/app/s3_latency_proxy.py"],
                              healthcheck={"test": ["CMD", "python", "-c",
                                  "import http.client; c=http.client.HTTPConnection('127.0.0.1',8333,timeout=5); c.request('GET','/'); r=c.getresponse(); assert 200 <= r.status < 500; c.close()"],
                                  "interval": "5s", "timeout": "7s", "retries": 20},
                              deploy={"resources": {"limits": {"cpus": "0.5", "memory": "128M"}}}),
        "grafana": service("grafana", environment={
            "GF_AUTH_ANONYMOUS_ENABLED": "false", "GF_AUTH_DISABLE_LOGIN_FORM": "false",
            "GF_SECURITY_ADMIN_PASSWORD": "${NOVA_GRAFANA_PASSWORD:?required}",
            "GF_ANALYTICS_REPORTING_ENABLED": "false", "GF_ANALYTICS_CHECK_FOR_UPDATES": "false"},
            volumes=[config(p) for p in CONFIGS if p.startswith("grafana/")]),
    }
    if loopback:
        services["nginx"]["ports"] = ["127.0.0.1:18082:8080"]
    return {"name": PROJECT, "services": services,
            "networks": {"shop": {"driver": "bridge", "internal": True}},
            "volumes": {"pgdata": {}, "s3data": {}}}


def render(bundle, root, source, producer, key_sha, *, loopback=False):
    doc = authenticate(bundle, key_sha, source, producer)
    bom_raw = read_regular(bundle / "support/image-bom.json", 1024**2)
    require(sha(bom_raw) == doc["support_files"]["image-bom.json"], "BOM changed")
    bom = read_bom(bom_raw, novashop=True)
    root.mkdir(mode=0o700)
    try:
        for path in CONFIGS:
            raw = read_regular(bundle / "support" / path, 1024**2)
            require(sha(raw) == doc["support_files"][path], "support changed: " + path)
            # Original Swarm-only DNS name must become Compose service DNS.
            if path == "prometheus.yml":
                require(raw.count(b"tasks.api") == 2, "unexpected Swarm discovery")
                raw = raw.replace(b"tasks.api", b"api")
            dest = root / "config" / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            write_new(dest, raw)
            # Compose bind-mounted configuration must be readable by image users.
            dest.chmod(0o644)
        compose = canonical(model(bom, loopback=loopback))
        write_new(root / "compose.json", compose)
        env = {k: secrets.token_hex(24) for k in (
            "NOVA_DB_PASSWORD", "NOVA_S3_KEY", "NOVA_S3_SECRET", "NOVA_GRAFANA_PASSWORD")}
        env_raw = "".join(k + "=" + v + "\n" for k,v in env.items()).encode()
        write_new(root / ".env", env_raw)
        receipt = {"classification": "V3_DEMO_NOVASHOP_COMPOSE_RENDER_ONLY",
                   "project": PROJECT, "source_sha": source, "services": 9,
                   "images": 8, "compose_sha256": sha(compose),
                   "env_sha256": sha(env_raw),
                   "loopback_gateway": loopback, "runtime_qualified": False,
                   "enterprise_interop_qualified": False, "production_authorized": False}
        write_new(root / "receipt.json", canonical(receipt))
        return receipt
    except BaseException:
        shutil.rmtree(root)
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle", type=Path)
    p.add_argument("new_root", type=Path)
    p.add_argument("source")
    p.add_argument("producer")
    p.add_argument("trusted_key_sha")
    p.add_argument("--loopback-gateway", action="store_true")
    a = p.parse_args()
    print(json.dumps(render(a.bundle,a.new_root,a.source,a.producer,a.trusted_key_sha,
                            loopback=a.loopback_gateway),sort_keys=True))


if __name__ == "__main__":
    main()
