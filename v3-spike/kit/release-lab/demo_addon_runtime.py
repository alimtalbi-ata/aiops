"""Qualify the active NovaShop add-on on an isolated GitHub-hosted CI runner only.

Upstream images are pulled from their declared repositories. Only the owned
API is built from source and placed in an ephemeral local registry. No external
deployment, image export, fault injection, or production authorization.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler
from uuid import uuid4

import demo_addon as a
import demo_addon_install as i

ROOT = a.ROOT
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
SOURCE = re.compile(r"[0-9a-f]{40}")
REGISTRY = "127.0.0.1:15080"
REGISTRY_NAME = "novashop-addon-ci-registry"
SERVICES = {"api": ("api", 2), "nginx": ("nginx", 2), "postgres": ("postgres", 1),
            "redis": ("redis", 1), "prometheus": ("prometheus", 1), "blackbox": ("blackbox", 1),
            "s3": ("s3", 1), "s3-latency": ("api", 1), "grafana": ("grafana", 1)}


def docker(*args, timeout=30):
    return subprocess.check_output(["docker", *args], text=True, timeout=timeout).strip()


def guard(source, *, fresh=False):
    a.require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
              and not os.getenv("DOCKER_HOST") and not os.getenv("DOCKER_CONTEXT"),
              "disposable local GitHub-hosted runner required")
    a.require(SOURCE.fullmatch(source) and source == os.getenv("GITHUB_SHA")
              and subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip() == source,
              "source checkout identity mismatch")
    context = json.loads(docker("context", "inspect", docker("context", "show")))
    a.require(context[0]["Endpoints"]["docker"]["Host"] == "unix:///var/run/docker.sock",
              "default local Docker socket required")
    if fresh:
        a.require(docker("info", "--format", "{{.Swarm.LocalNodeState}}") == "inactive"
                  and not docker("ps", "-aq"), "empty disposable daemon required")


def normalized(repo):
    for prefix in ("docker.io/", "index.docker.io/"):
        if repo.startswith(prefix):
            repo = repo[len(prefix):]
            break
    return repo.removeprefix("library/")


def select_ref(repository, repo_digests):
    matches = {ref.split("@", 1)[1] for ref in repo_digests
               if isinstance(ref, str) and ref.count("@") == 1
               and normalized(ref.split("@", 1)[0]) == normalized(repository)
               and DIGEST.fullmatch(ref.split("@", 1)[1])}
    a.require(len(matches) == 1, "unique repository digest required: " + repository)
    return repository + "@" + matches.pop()


def inspect(ref):
    rows = json.loads(docker("image", "inspect", ref))
    a.require(len(rows) == 1, "ambiguous image")
    row = rows[0]
    a.require(DIGEST.fullmatch(row["Id"]) and (row["Os"], row["Architecture"]) == ("linux", "amd64"),
              "incompatible image")
    return row


def resolve(tag):
    repository = tag.rsplit(":", 1)[0]
    docker("pull", "--platform", "linux/amd64", tag, timeout=300)
    original = inspect(tag)
    ref = select_ref(repository, original["RepoDigests"])
    docker("pull", "--platform", "linux/amd64", ref, timeout=300)
    exact = inspect(ref)
    a.require(original["Id"] == exact["Id"], "tag and digest identity mismatch")
    return {"reference": ref, "engine_image_id": exact["Id"], "source": "upstream-registry"}


def project_image():
    docker("run", "-d", "--name", REGISTRY_NAME, "-p", REGISTRY + ":5000", "registry:2", timeout=180)
    opener = build_opener(ProxyHandler({}))
    for _ in range(30):
        try:
            with opener.open("http://" + REGISTRY + "/v2/", timeout=2) as res:
                if res.status == 200:
                    break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("local registry not ready")
    tag = a.NOVA_LAB_API_REPOSITORY + ":ci"
    docker("build", "--platform", "linux/amd64", "-t", tag, str(ROOT / "v3-spike/qa/novashop/app"), timeout=600)
    docker("push", tag, timeout=300)
    row = inspect(tag)
    ref = select_ref(a.NOVA_LAB_API_REPOSITORY, row["RepoDigests"])
    return {"reference": ref, "engine_image_id": row["Id"], "source": "owned-api-local-registry"}


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")


def prepare(out, source):
    guard(source, fresh=True)
    out.mkdir(mode=0o700)
    a.build(out / "layout")
    install = i.install(out / "layout", out / "store", i.NONE, "LAB")
    images = {name: resolve(tag) for name, tag in sorted(a.NOVA_IMAGES.items()) if name != "api"}
    images["api"] = project_image()
    lock = {name: row["reference"] for name, row in images.items()}
    rendered = i.render_active(out / "store", lock, out / "config", install["active"])
    write(out / "prepare.json", {"source_sha": source, "active": install["active"],
          "configuration": rendered["files"], "images": images, "modules": len(install["added"]),
          "production_authorized": False, "runtime_started": False, "l4": "HOLD"})


def check_render(out, source, receipt):
    a.require(receipt["source_sha"] == source and receipt["production_authorized"] is False
              and set(receipt["images"]) == set(a.NOVA_IMAGES), "invalid prepare receipt")
    state = i.status(out / "store")
    a.require(state["active"] == receipt["active"], "active configuration changed")
    actual = {str(p.relative_to(out / "config")): a.digest(p.read_bytes())
              for p in (out / "config").rglob("*") if p.is_file()}
    a.require(actual == receipt["configuration"], "rendered configuration changed")
    for name, row in receipt["images"].items():
        repo = a.NOVA_LAB_API_REPOSITORY if name == "api" else a.NOVA_IMAGES[name].rsplit(":", 1)[0]
        a.require(select_ref(repo, [row["reference"]]) == row["reference"]
                  and DIGEST.fullmatch(row["engine_image_id"]), "invalid image receipt")


def tasks(images):
    a.require(docker("info", "--format", "{{.Swarm.ControlAvailable}}") == "true"
              and len(docker("node", "ls", "-q").splitlines()) == 1, "single-node manager required")
    names = set(docker("stack", "services", "novashop", "--format", "{{.Name}}").splitlines())
    a.require(names == {"novashop_" + s for s in SERVICES}, "unexpected service inventory")
    result = {}
    for service, (component, count) in SERVICES.items():
        name = "novashop_" + service
        expected = images[component]
        spec, = json.loads(docker("service", "inspect", name))
        a.require(spec["Spec"]["TaskTemplate"]["ContainerSpec"]["Image"] == expected["reference"]
                  and spec["Spec"]["Mode"]["Replicated"]["Replicas"] == count, "service image/replicas mismatch")
        ids = docker("service", "ps", "--no-trunc", "--filter", "desired-state=running",
                     "--format", "{{.ID}}", name).splitlines()
        a.require(len(ids) == count, "task count mismatch")
        for task in json.loads(docker("inspect", "--type", "task", *ids)):
            a.require(task["Status"]["State"] == "running", "task not running")
            container, = json.loads(docker("inspect", "--type", "container", task["Status"]["ContainerStatus"]["ContainerID"]))
            a.require(container["State"]["Running"] is True and container["Image"] == expected["engine_image_id"]
                      and container["Config"]["Image"] == expected["reference"]
                      and container["Config"]["Labels"].get("com.docker.swarm.service.name") == name,
                      "running image identity mismatch")
        result[service] = {"reference": expected["reference"], "replicas": count,
                           "engine_image_id": expected["engine_image_id"]}
    return result


def verify(out, source):
    guard(source)
    receipt = json.loads((out / "prepare.json").read_text())
    check_render(out, source, receipt)
    sys.path[:0] = [str(ROOT / "v3-spike/qa"), str(ROOT / "v3-spike/vertical"), str(ROOT / "app")]
    from novashop_swarm_campaign import wait_healthy
    from novashop_redis_campaign import wait_dependency, catalog_probe, order
    from novashop_s3_campaign import wait_state, exec_media, wait_media
    wait_healthy(2, timeout=200)
    wait_dependency(False, 9090, timeout=120)
    wait_state("NOVASHOP_S3_DOWN", False)
    exec_media(["seed"])
    media = wait_media(200)
    catalog = catalog_probe()
    key = str(uuid4())
    first = order(key)
    again = order(key, first["body"])
    end = time.monotonic() + 120
    while True:
        try:
            running = tasks(receipt["images"])
            break
        except (ValueError, KeyError, subprocess.CalledProcessError):
            if time.monotonic() >= end:
                raise
            time.sleep(2)
    write(out / "runtime.json", {"source_sha": source, "result": "PASS", "active": receipt["active"],
          "services": running, "running_tasks": sum(r["replicas"] for r in running.values()),
          "catalog_http": catalog["status"], "media": media, "order_http": first["status"],
          "order_replay_http": again["status"], "production_authorized": False,
          "operational_decision": "DENY", "l4": "HOLD", "worker_executions": 0,
          "fault_injected": False, "enterprise_runtime_qualified": False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "check", "verify"])
    parser.add_argument("out", type=Path)
    parser.add_argument("source")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.out.absolute(), args.source)
    elif args.command == "check":
        guard(args.source)
        check_render(args.out, args.source, json.loads((args.out / "prepare.json").read_text()))
    else:
        verify(args.out.absolute(), args.source)


if __name__ == "__main__":
    main()
