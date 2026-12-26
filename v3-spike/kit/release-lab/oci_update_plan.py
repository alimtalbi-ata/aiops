"""Read-only image delta; not a service restart or build dependency plan."""
from oci_transport import read_bom, digest, require, FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES

def plan(baseline_raw, target_raw, baseline_sha, target_sha):
    require(digest(baseline_raw) == baseline_sha and digest(target_raw) == target_sha,
            'BOM identity mismatch')
    old, new = read_bom(baseline_raw), read_bom(target_raw)
    require(old['classification'] == new['classification'] == FULL_ENTERPRISE_PROFILE
            and set(old['images']) == set(new['images']) == FULL_ENTERPRISE_SERVICES,
            'exact Enterprise inventory required')
    changed = sorted(k for k in FULL_ENTERPRISE_SERVICES if old['images'][k] != new['images'][k])
    return dict(classification='V3_ENTERPRISE_IMAGE_DELTA_ONLY',
                baseline_bom_sha256=baseline_sha, target_bom_sha256=target_sha,
                changed_images=changed, unchanged_images=sorted(FULL_ENTERPRISE_SERVICES-set(changed)),
                baseline_source_sha=old['source_sha'], target_source_sha=new['source_sha'],
                changed_image_count=len(changed), unchanged_image_count=len(FULL_ENTERPRISE_SERVICES)-len(changed),
                image_changes_required=bool(changed),
                service_restart_plan_qualified=False, support_delta_qualified=False,
                schema_compatibility_qualified=False, production_authorized=False)


def activation_preview(baseline_raw, target_raw, baseline_sha, target_sha, running):
    """Compare observed role-to-reference inventory; never execute Compose."""
    result = plan(baseline_raw, target_raw, baseline_sha, target_sha)
    old, new = read_bom(baseline_raw), read_bom(target_raw)
    require(isinstance(running, dict) and set(running) <= FULL_ENTERPRISE_SERVICES,
            'unknown running role')
    drift = sorted(role for role, ref in running.items()
                   if ref != old['images'][role]['reference'])
    changed = set(result['changed_images'])
    return {**result, 'classification': 'V3_ENTERPRISE_ACTIVATION_PREVIEW_ONLY',
            'baseline_drift': drift,
            'running_changed_roles': sorted(changed & set(running)),
            'inactive_changed_roles': sorted(changed - set(running)),
            'running_unchanged_roles': sorted(set(running) - changed),
            'candidate_image_replacements': {
                role: {'before': old['images'][role]['reference'],
                       'after': new['images'][role]['reference']}
                for role in sorted(changed & set(running))
                if role not in drift and old['images'][role]['reference'] != new['images'][role]['reference']},
            'observed_inventory_matches_baseline': not drift,
            'activation_performed': False}


def live_activation_preview(baseline_raw, target_raw, baseline_sha, target_sha, project, *, docker=None):
    """Read-only snapshot of base and optional business Compose projects."""
    import json
    import re
    if docker is None:
        from e17_lab_status import docker
    require(re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project), "invalid LAB project")
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless daemon required")
    daemon = docker("info", "--format", "{{.ID}}")
    require(bool(daemon), "missing daemon identity")
    running, observed = {}, {}
    projects = (project, project+"-glpi", project+"-mattermost")
    for name in projects:
        ids = docker("container", "ls", "-q", "--no-trunc", "--filter",
                     "label=com.docker.compose.project="+name).splitlines()
        for cid in ids:
            require(re.fullmatch(r"[a-f0-9]{64}", cid), "invalid container ID")
            row, = json.loads(docker("inspect", "--type", "container", cid))
            labels = row["Config"]["Labels"]
            service = labels.get("com.docker.compose.service")
            role = "glpi-db" if name == project+"-glpi" and service == "db" else service
            require(row["Id"] == cid, "container identity mismatch: "+cid)
            require(labels.get("com.docker.compose.project") == name,
                    "Compose project mismatch: "+cid)
            require(row["State"]["Status"] == "running", "container state changed: "+cid)
            require(role in FULL_ENTERPRISE_SERVICES,
                    "unknown Compose service: "+repr(service)+" in "+name)
            require(role not in running, "duplicate running role: "+role+" in "+name)
            running[role] = row["Config"]["Image"]
            observed[role] = {"project": name, "compose_service": service, "container_id": cid,
                              "engine_image_id": row["Image"],
                              "compose_working_dir": labels.get("com.docker.compose.project.working_dir"),
                              "compose_environment_files": labels.get("com.docker.compose.project.environment_file"),
                              "compose_files": labels.get("com.docker.compose.project.config_files")}
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    result = activation_preview(baseline_raw, target_raw, baseline_sha, target_sha, running)
    old = read_bom(baseline_raw)
    engine_drift = sorted(role for role, row in observed.items()
                          if row["engine_image_id"] != old["images"][role]["engine_image_id"])
    for role in engine_drift:
        result["candidate_image_replacements"].pop(role, None)
    result['candidate_engine_ids'] = {role: {'forward': read_bom(target_raw)['images'][role]['engine_image_id'], 'rollback': old['images'][role]['engine_image_id']} for role in result['candidate_image_replacements']}
    return {**result, "project": project, "observed_services": observed,
            "engine_image_drift": engine_drift,
            "observed_inventory_matches_baseline": bool(running) and not engine_drift and not result["baseline_drift"],
            "live_snapshot_atomic": False}


def compose_preview(report):
    """Group candidate image overrides by observed Compose invocation; no file writes."""
    from pathlib import Path
    require(report["classification"] == "V3_ENTERPRISE_ACTIVATION_PREVIEW_ONLY"
            and report["observed_inventory_matches_baseline"] is True,
            "baseline inventory mismatch")
    groups = {}
    for role, replacement in sorted(report["candidate_image_replacements"].items()):
        row = report["observed_services"][role]
        files = row["compose_files"]
        require(isinstance(files, str) and bool(files), "missing Compose files: "+role)
        paths = tuple(files.split(","))
        require(all(Path(p).is_absolute() for p in paths) and len(set(paths)) == len(paths),
                "invalid observed Compose paths: "+role)
        workdir = row.get("compose_working_dir")
        env = row.get("compose_environment_files")
        env_paths = tuple(env.split(",")) if env else ()
        require(isinstance(workdir, str) and Path(workdir).is_absolute(), "missing Compose working directory: "+role)
        require(all(Path(p).is_absolute() for p in env_paths), "invalid environment file paths: "+role)
        key = (row["project"], paths, workdir, env_paths)
        group = groups.setdefault(key, {"project": row["project"], "compose_files": list(paths),
                                        "working_dir": workdir, "environment_files": list(env_paths),
                                        "services": [], "expected_engine_ids": {}, "forward_override": {"services": {}},
                                        "rollback_override": {"services": {}}})
        service = row["compose_service"]
        require(service not in group["services"], "duplicate Compose service")
        group["services"].append(service)
        group["expected_engine_ids"][service] = report.get("candidate_engine_ids", {}).get(role, {})
        group["forward_override"]["services"][service] = {"image": replacement["after"]}
        group["rollback_override"]["services"][service] = {"image": replacement["before"]}
    return {"classification": "V3_ENTERPRISE_COMPOSE_OVERRIDE_PREVIEW_ONLY",
            "baseline_bom_sha256": report["baseline_bom_sha256"],
            "target_bom_sha256": report["target_bom_sha256"],
            "groups": list(groups.values()), "activation_performed": False,
            "compose_files_verified": False, "schema_compatibility_qualified": False,
            "support_delta_qualified": False, "production_authorized": False}


def validate_compose_preview(preview, *, docker=None):
    """Resolve existing Compose context without exposing interpolated secrets."""
    import json
    if docker is None:
        from e17_lab_status import docker
    require(preview["classification"] == "V3_ENTERPRISE_COMPOSE_OVERRIDE_PREVIEW_ONLY",
            "invalid Compose preview")
    groups = []
    for group in preview["groups"]:
        args = ["compose", "--project-directory", group["working_dir"], "-p", group["project"]]
        for path in group["environment_files"]:
            args.extend(["--env-file", path])
        for path in group["compose_files"]:
            args.extend(["-f", path])
        model = json.loads(docker(*args, "--profile", "*", "config", "--format", "json"))
        services = model["services"]
        require(set(group["services"]) <= set(services), "candidate service missing from Compose")
        profiles = sorted({p for name in group["services"] for p in services[name].get("profiles", [])})
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from copy import deepcopy
        with TemporaryDirectory(prefix="aiops-compose-preview-") as tmp:
            for direction in ("forward", "rollback"):
                override = group[direction+"_override"]
                path = Path(tmp) / (direction+".json")
                path.write_text(json.dumps(override))
                expected = deepcopy(model)
                for service, value in override["services"].items():
                    expected["services"][service]["image"] = value["image"]
                resolved = json.loads(docker(*args, "-f", str(path), "--profile", "*",
                                             "config", "--format", "json"))
                require(resolved == expected, direction+" override changes non-image configuration")
        groups.append({**group, "required_profiles": profiles,
                       "candidate_services_resolved": True,
                       "image_only_overrides_verified": True})
    return {**preview, "groups": groups, "compose_context_resolved": True}


def local_image_readiness(preview, *, docker=None):
    """Check local digest references without pulling or starting images."""
    import subprocess
    if docker is None:
        from e17_lab_status import docker
    rows = []
    for group in preview["groups"]:
        for direction in ("forward", "rollback"):
            for service, value in sorted(group[direction+"_override"]["services"].items()):
                ref = value["image"]
                try:
                    image_id = docker("image", "inspect", "--format", "{{.Id}}", ref)
                    available = bool(image_id)
                except subprocess.CalledProcessError:
                    image_id, available = None, False
                expected = group.get("expected_engine_ids", {}).get(service, {}).get(direction)
                rows.append({"expected_engine_image_id": expected, "engine_identity_matches_bom": available and expected is not None and image_id == expected,
                             "project": group["project"], "service": service,
                             "direction": direction, "reference": ref,
                             "engine_image_id": image_id, "available_locally": available})
    return {**preview, "local_image_checks": rows,
            "all_candidate_images_available_locally": all(r["available_locally"] for r in rows),
            "all_candidate_engine_ids_match_bom": all(r["engine_identity_matches_bom"] for r in rows),
            "image_pull_performed": False}


def backup_inventory(project, *, docker=None):
    """Discover persistent mounts of running Enterprise services, without reading data."""
    import json
    import re
    if docker is None:
        from e17_lab_status import docker
    require(re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project), "invalid LAB project")
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless daemon required")
    volumes, binds, services = {}, [], []
    configuration_paths = set()
    for name in (project, project+"-glpi", project+"-mattermost"):
        ids = docker("container", "ls", "-q", "--no-trunc", "--filter",
                     "label=com.docker.compose.project="+name).splitlines()
        for cid in ids:
            row, = json.loads(docker("inspect", "--type", "container", cid))
            labels = row["Config"]["Labels"]
            require(row["Id"] == cid and labels.get("com.docker.compose.project") == name,
                    "container identity mismatch")
            service = labels["com.docker.compose.service"]
            owner = {"project": name, "service": service}
            services.append(owner)
            for label in ("com.docker.compose.project.config_files", "com.docker.compose.project.environment_file"):
                configuration_paths.update(p for p in (labels.get(label) or "").split(",") if p)
            for mount in row.get("Mounts", []):
                entry = {**owner, "destination": mount["Destination"], "writable": mount["RW"]}
                if mount["Type"] == "volume":
                    volumes.setdefault(mount["Name"], []).append(entry)
                elif mount["Type"] == "bind":
                    binds.append({**entry, "source": mount["Source"]})
    return {"classification": "V3_ENTERPRISE_BACKUP_INVENTORY_ONLY",
            "project": project, "services": services, "volumes": volumes,
            "bind_mounts": binds, "configuration_paths": sorted(configuration_paths | {b["source"] for b in binds if not b["writable"]}),
            "backup_performed": False,
            "restore_verified": False}


def backup_plan(inventory):
    """Classify discovered mounts by service and destination, not volume name."""
    require(inventory["classification"] == "V3_ENTERPRISE_BACKUP_INVENTORY_ONLY",
            "invalid backup inventory")
    methods = {
        ("postgres", "/var/lib/postgresql/data"): "postgres-logical",
        ("temporal-postgres", "/var/lib/postgresql/data"): "postgres-logical",
        ("db", "/var/lib/mysql"): "mariadb-logical",
        ("glpi", "/var/glpi"): "consistent-file-backup",
        ("gamma", "/audit"): "consistent-file-backup",
        ("grafana", "/var/lib/grafana"): "consistent-file-backup",
        ("n8n", "/home/node/.n8n"): "consistent-file-backup",
        ("prometheus", "/prometheus"): "prometheus-snapshot",
        ("alertmanager", "/alertmanager"): "consistent-file-backup",
    }
    rows = []
    for name, mounts in sorted(inventory["volumes"].items()):
        choices = {methods.get((m["service"], m["destination"]), "manual-review")
                   for m in mounts}
        method = next(iter(choices)) if len(choices) == 1 else "manual-review"
        rows.append({"volume": name, "mounts": mounts, "method": method,
                     "execution_qualified": False})
    return {**inventory, "classification": "V3_ENTERPRISE_BACKUP_PLAN_ONLY",
            "volume_plan": rows,
            "all_volumes_classified": bool(rows) and all(r["method"] != "manual-review" for r in rows),
            "configuration_backup_required": True,
            "cross_store_consistency_qualified": False}


def backup_configuration(inventory, destination):
    """Create a private configuration-only backup; never modify source files."""
    import hashlib
    import json
    import os
    import stat
    from pathlib import Path
    require(inventory["classification"] == "V3_ENTERPRISE_BACKUP_INVENTORY_ONLY",
            "invalid backup inventory")
    paths = inventory["configuration_paths"]
    require(bool(paths), "no configuration paths discovered")
    root = Path(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    files = root / "configuration"
    files.mkdir(mode=0o700)
    entries = []
    for index, name in enumerate(sorted(set(paths))):
        source = Path(name)
        require(source.is_absolute(), "configuration path must be absolute")
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as src:
            before = os.fstat(src.fileno())
            require(stat.S_ISREG(before.st_mode), "configuration must be a regular file")
            raw = src.read(16 * 1024**2 + 1)
            after = os.fstat(src.fileno())
            require(len(raw) <= 16 * 1024**2 and before.st_size == len(raw)
                    and before.st_mtime_ns == after.st_mtime_ns
                    and before.st_ctime_ns == after.st_ctime_ns, "configuration changed or too large")
        relative = "configuration/%04d" % index
        with os.fdopen(os.open(root / relative, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(raw)
        entries.append({"source": name, "file": relative, "bytes": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "source_mode": stat.S_IMODE(before.st_mode)})
    receipt = {"classification": "V3_ENTERPRISE_CONFIGURATION_BACKUP_ONLY",
               "project": inventory["project"], "files": entries,
               "configuration_backup_performed": True, "backup_performed": False,
               "restore_verified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def verify_configuration_backup(destination):
    """Verify local configuration backup integrity, not authenticity or restoration."""
    import hashlib
    import json
    from pathlib import Path
    root = Path(destination)
    manifest = json.loads((root / "manifest.json").read_text())
    require(manifest["classification"] == "V3_ENTERPRISE_CONFIGURATION_BACKUP_ONLY",
            "invalid configuration backup")
    entries = manifest["files"]
    require(isinstance(entries, list) and bool(entries), "empty configuration backup")
    seen = set()
    for index, entry in enumerate(entries):
        relative = "configuration/%04d" % index
        require(entry["file"] == relative and entry["source"] not in seen,
                "invalid backup entry")
        seen.add(entry["source"])
        path = root / relative
        require(path.is_file() and not path.is_symlink(), "missing or invalid backup file")
        require(path.stat().st_size == entry["bytes"] and entry["bytes"] <= 16 * 1024**2,
                "backup size mismatch")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"],
                "backup digest mismatch")
    return {"classification": "V3_ENTERPRISE_CONFIGURATION_INTEGRITY_ONLY",
            "verified_files": len(entries), "integrity_verified": True,
            "restore_verified": False, "backup_performed": False}


def postgres_backup_inventory(project, *, docker=None):
    """Discover connectable non-template databases without exposing credentials."""
    import re
    if docker is None:
        from e17_lab_status import docker
    require(re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project), "invalid LAB project")
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless daemon required")
    instances = []
    for service in ("postgres", "temporal-postgres"):
        ids = docker("container", "ls", "-q", "--no-trunc", "--filter",
                     "label=com.docker.compose.project="+project, "--filter",
                     "label=com.docker.compose.service="+service).splitlines()
        require(len(ids) == 1, "expected one running database service: "+service)
        raw = docker("exec", ids[0], "sh", "-c",
                     'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -At -c "$1"',
                     "sh", "SELECT datname FROM pg_database WHERE datallowconn AND NOT datistemplate ORDER BY datname;")
        names = raw.splitlines()
        require(bool(names) and len(names) == len(set(names)), "invalid database inventory")
        require(all(re.fullmatch(r"[A-Za-z0-9_.-]+", n) for n in names),
                "database name requires manual review")
        instances.append({"service": service, "container_id": ids[0],
                          "databases": names, "dump_format": "custom",
                          "globals_required": True})
    return {"classification": "V3_ENTERPRISE_POSTGRES_BACKUP_INVENTORY_ONLY",
            "project": project, "instances": instances,
            "backup_performed": False, "restore_verified": False}


def backup_postgres(project, destination):
    """Stream logical dumps from running rootless PostgreSQL instances."""
    import hashlib
    import json
    import os
    import subprocess
    from pathlib import Path
    from e17_lab_status import docker
    inventory = postgres_backup_inventory(project)
    root = Path(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    socket = Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/"+str(os.getuid()))) / "docker.sock"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "XDG_RUNTIME_DIR") if k in os.environ}
    prefix = ["docker", "--host", "unix://"+str(socket)]
    entries = []
    def capture(cid, relative, command, *args):
        path = root / relative
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            result = subprocess.run(prefix+["exec", cid, "sh", "-c", command, "sh", *args],
                                    env=env, stdout=out, stderr=subprocess.PIPE, timeout=3600)
            require(result.returncode == 0, "PostgreSQL backup failed: "+relative)
        require(path.stat().st_size > 0, "empty PostgreSQL backup")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        entries.append({"file": relative, "bytes": path.stat().st_size, "sha256": digest})
    for instance in inventory["instances"]:
        service, cid = instance["service"], instance["container_id"]
        (root / service).mkdir(mode=0o700)
        capture(cid, service+"/globals.sql",
                'exec pg_dumpall -U "$POSTGRES_USER" --globals-only')
        for index, database in enumerate(instance["databases"]):
            capture(cid, service+"/db-%04d.dump" % index,
                    'exec pg_dump -U "$POSTGRES_USER" -Fc --dbname="$1"', database)
            entries[-1]["database"] = database
    require(postgres_backup_inventory(project) == inventory, "database inventory changed during backup")
    receipt = {**inventory, "classification": "V3_ENTERPRISE_POSTGRES_BACKUP_ONLY",
               "files": entries, "postgres_backup_performed": True,
               "cross_store_consistency_qualified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def verify_backup(destination):
    """Dispatch local integrity verification by backup manifest type."""
    import hashlib
    import json
    from pathlib import Path
    root = Path(destination)
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["classification"] == "V3_ENTERPRISE_CONFIGURATION_BACKUP_ONLY":
        return verify_configuration_backup(destination)
    if manifest["classification"] == "V3_ENTERPRISE_BACKUP_SET_PARTIAL":
        expected = {"configuration": "V3_ENTERPRISE_CONFIGURATION_BACKUP_ONLY",
                    "postgres": "V3_ENTERPRISE_POSTGRES_BACKUP_ONLY",
                    "mariadb": "V3_ENTERPRISE_MARIADB_BACKUP_ONLY",
                    "sqlite": "V3_ENTERPRISE_SQLITE_BACKUP_ONLY",
                    "application-files": "V3_ENTERPRISE_APPLICATION_FILES_CAPTURE_ONLY",
                    "prometheus": "V3_ENTERPRISE_PROMETHEUS_BLOCK_CAPTURE_ONLY"}
        verified = []
        for component in manifest["components"]:
            name = component["directory"]
            require(name in expected, "unexpected backup component")
            child = root / name
            child_manifest = child / "manifest.json"
            require(child.is_dir() and not child.is_symlink() and child_manifest.is_file()
                    and not child_manifest.is_symlink(), "invalid component manifest")
            raw = child_manifest.read_bytes()
            require(hashlib.sha256(raw).hexdigest() == component["manifest_sha256"],
                    "component manifest digest mismatch")
            require(json.loads(raw)["classification"] == expected.pop(name),
                    "component classification mismatch")
            result = verify_backup(child)
            require(result["integrity_verified"], "component verification failed")
            verified.append(result)
        require(not expected, "missing backup components")
        return {"classification": "V3_ENTERPRISE_BACKUP_SET_INTEGRITY_ONLY",
                "verified_components": len(verified),
                "verified_files": sum(v["verified_files"] for v in verified),
                "integrity_verified": True, "backup_performed": False,
                "cross_store_consistency_qualified": False, "restore_verified": False,
                "prometheus_wal_included": False, "prometheus_head_included": False}
    if manifest["classification"] == "V3_ENTERPRISE_PROMETHEUS_BLOCK_CAPTURE_ONLY":
        import gzip
        import re
        import tarfile
        blocks = set(manifest["blocks"])
        require(bool(blocks) and len(blocks) == manifest["block_count"] == len(manifest["blocks"])
                and all(re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{26}", b) for b in blocks),
                "invalid TSDB block inventory")
        require(len(manifest["files"]) == 1, "expected one TSDB archive")
        entry = manifest["files"][0]
        require(entry["file"] == "prometheus-blocks.tar.gz", "unexpected TSDB archive")
        path = root / entry["file"]
        require(path.is_file() and not path.is_symlink(), "invalid TSDB archive")
        require(path.stat().st_size == entry["bytes"] and entry["bytes"] > 0,
                "archive size mismatch")
        with path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"],
                    "archive digest mismatch")
        with gzip.open(path, "rb") as stream:
            while stream.read(1024*1024):
                pass
        with tarfile.open(path, "r:gz") as archive:
            members = archive.getmembers()
            require({m.name.split("/")[0] for m in members} == blocks, "block coverage mismatch")
            names = {m.name for m in members if m.isfile()}
            for block in blocks:
                require(block+"/meta.json" in names and block+"/index" in names
                        and any(n.startswith(block+"/chunks/") for n in names),
                        "incomplete TSDB block")
        return {"classification": "V3_ENTERPRISE_PROMETHEUS_BLOCK_INTEGRITY_ONLY",
                "verified_files": 1, "verified_blocks": len(blocks), "integrity_verified": True,
                "wal_included": False, "head_included": False, "restore_verified": False,
                "backup_performed": False}
    if manifest["classification"] == "V3_ENTERPRISE_APPLICATION_FILES_CAPTURE_ONLY":
        import gzip
        import tarfile
        expected = {name+".tar.gz" for name in ("gamma", "grafana", "n8n", "alertmanager", "glpi")}
        for entry in manifest["files"]:
            name = entry["file"]
            require(name in expected, "unexpected application archive")
            expected.remove(name)
            path = root / name
            require(path.is_file() and not path.is_symlink(), "invalid archive file")
            require(path.stat().st_size == entry["bytes"] and entry["bytes"] > 0,
                    "archive size mismatch")
            with path.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"],
                        "archive digest mismatch")
            with gzip.open(path, "rb") as stream:
                while stream.read(1024*1024):
                    pass
            with tarfile.open(path, "r:gz") as archive:
                require(bool(archive.getmembers()), "empty archive")
        require(not expected, "missing application archives")
        return {"classification": "V3_ENTERPRISE_APPLICATION_FILES_INTEGRITY_ONLY",
                "verified_files": len(manifest["files"]), "integrity_verified": True,
                "consistency_qualified": False, "restore_verified": False,
                "backup_performed": False}
    if manifest["classification"] == "V3_ENTERPRISE_SQLITE_BACKUP_ONLY":
        import sqlite3
        from contextlib import closing
        expected = {"grafana.sqlite", "n8n.sqlite"}
        for entry in manifest["files"]:
            name = entry["file"]
            require(name in expected, "unexpected SQLite backup entry")
            expected.remove(name)
            path = root / name
            require(path.is_file() and not path.is_symlink(), "invalid SQLite backup file")
            require(path.stat().st_size == entry["bytes"] and entry["bytes"] > 0,
                    "backup size mismatch")
            with path.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"],
                        "backup digest mismatch")
            with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
                require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                        "SQLite integrity check failed")
        require(not expected, "missing SQLite backup entries")
        return {"classification": "V3_ENTERPRISE_SQLITE_INTEGRITY_ONLY",
                "verified_files": len(manifest["files"]), "integrity_verified": True,
                "sqlite_integrity_verified": True, "restore_verified": False,
                "backup_performed": False}
    if manifest["classification"] == "V3_ENTERPRISE_MARIADB_BACKUP_ONLY":
        expected = {"databases.sql", "accounts.sql"}
        for entry in manifest["files"]:
            name = entry["file"]
            require(name in expected, "unexpected MariaDB backup entry")
            expected.remove(name)
            path = root / name
            require(path.is_file() and not path.is_symlink(), "invalid backup file")
            require(path.stat().st_size == entry["bytes"] and entry["bytes"] > 0,
                    "backup size mismatch")
            with path.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"],
                        "backup digest mismatch")
        require(not expected, "missing MariaDB backup entries")
        return {"classification": "V3_ENTERPRISE_MARIADB_INTEGRITY_ONLY",
                "verified_files": len(manifest["files"]), "integrity_verified": True,
                "restore_verified": False, "backup_performed": False}
    require(manifest["classification"] == "V3_ENTERPRISE_POSTGRES_BACKUP_ONLY",
            "unsupported backup classification")
    expected = {}
    services = set()
    for instance in manifest["instances"]:
        service = instance["service"]
        require(service in ("postgres", "temporal-postgres") and service not in services,
                "invalid PostgreSQL service")
        services.add(service)
        expected[service+"/globals.sql"] = None
        for index, database in enumerate(instance["databases"]):
            expected[service+"/db-%04d.dump" % index] = database
    require(services == {"postgres", "temporal-postgres"}, "missing PostgreSQL instance")
    for entry in manifest["files"]:
        relative = entry["file"]
        require(relative in expected and entry.get("database") == expected.pop(relative),
                "unexpected backup entry")
        path = root / relative
        require(path.is_file() and not path.is_symlink() and not path.parent.is_symlink(),
                "invalid backup file")
        require(path.stat().st_size == entry["bytes"] and entry["bytes"] > 0,
                "backup size mismatch")
        with path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"],
                    "backup digest mismatch")
    require(not expected, "missing backup entries")
    return {"classification": "V3_ENTERPRISE_POSTGRES_INTEGRITY_ONLY",
            "verified_files": len(manifest["files"]), "integrity_verified": True,
            "restore_verified": False, "backup_performed": False}


def mariadb_backup_inventory(project, *, docker=None):
    """Discover GLPI MariaDB databases using container-local authentication."""
    import re
    if docker is None:
        from e17_lab_status import docker
    require(re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project), "invalid LAB project")
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless daemon required")
    ids = docker("container", "ls", "-q", "--no-trunc", "--filter",
                 "label=com.docker.compose.project="+project+"-glpi", "--filter",
                 "label=com.docker.compose.service=db").splitlines()
    require(len(ids) == 1, "expected one running GLPI database")
    raw = docker("exec", ids[0], "sh", "-c",
                 'set -eu; export MYSQL_PWD="${MARIADB_ROOT_PASSWORD:-${MYSQL_ROOT_PASSWORD:-}}"; exec mariadb -u root --batch --skip-column-names -e "$1"',
                 "sh", "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME NOT IN ('information_schema','performance_schema','mysql','sys') ORDER BY SCHEMA_NAME")
    names = raw.splitlines()
    require(bool(names) and len(names) == len(set(names)), "invalid MariaDB inventory")
    return {"classification": "V3_ENTERPRISE_MARIADB_BACKUP_INVENTORY_ONLY",
            "project": project, "container_id": ids[0], "databases": names,
            "account_backup_required": True, "backup_performed": False,
            "restore_verified": False}


def backup_mariadb(project, destination):
    """Stream GLPI logical backup and account definitions to private files."""
    import hashlib
    import json
    import os
    import subprocess
    from pathlib import Path
    inventory = mariadb_backup_inventory(project)
    root = Path(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    socket = Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/"+str(os.getuid()))) / "docker.sock"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "XDG_RUNTIME_DIR") if k in os.environ}
    prefix = ["docker", "--host", "unix://"+str(socket), "exec", inventory["container_id"], "sh", "-c"]
    auth = 'set -eu; export MYSQL_PWD="${MARIADB_ROOT_PASSWORD:-${MYSQL_ROOT_PASSWORD:-}}"; '
    entries = []
    def capture(name, command, *args):
        path = root / name
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            result = subprocess.run(prefix+[auth+command, "sh", *args], env=env,
                                    stdout=out, stderr=subprocess.PIPE, timeout=3600)
            require(result.returncode == 0, "MariaDB backup failed: "+name)
        require(path.stat().st_size > 0, "empty MariaDB backup")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        entries.append({"file": name, "bytes": path.stat().st_size, "sha256": digest})
    capture("databases.sql", 'exec mariadb-dump -u root --single-transaction --quick --routines --events --triggers --databases "$@"', *inventory["databases"])
    capture("accounts.sql", 'exec mariadb-dump -u root --system=users')
    require(mariadb_backup_inventory(project) == inventory, "MariaDB inventory changed during backup")
    receipt = {**inventory, "classification": "V3_ENTERPRISE_MARIADB_BACKUP_ONLY",
               "files": entries, "mariadb_backup_performed": True,
               "cross_store_consistency_qualified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def application_backup_inventory(project, *, docker=None):
    """Discover non-SQL volume drivers and owners without copying live data."""
    import json
    if docker is None:
        from e17_lab_status import docker
    inventory = backup_plan(backup_inventory(project, docker=docker))
    rows = []
    for row in inventory["volume_plan"]:
        if row["method"] in ("postgres-logical", "mariadb-logical"):
            continue
        name = row["volume"]
        detail, = json.loads(docker("volume", "inspect", name))
        require(detail["Name"] == name, "volume identity mismatch")
        rows.append({**row, "driver": detail["Driver"],
                     "scope": detail["Scope"],
                     "requires_consistency_strategy": True})
    return {"classification": "V3_ENTERPRISE_APPLICATION_BACKUP_INVENTORY_ONLY",
            "project": project, "volumes": rows, "backup_performed": False,
            "restore_verified": False}


def application_backup_readiness(project, *, docker=None):
    """Probe existing container tools without changing application state."""
    if docker is None:
        from e17_lab_status import docker
    inventory = application_backup_inventory(project, docker=docker)
    rows = []
    for volume in inventory["volumes"]:
        for mount in volume["mounts"]:
            service = mount["service"]
            ids = docker("container", "ls", "-q", "--no-trunc", "--filter",
                         "label=com.docker.compose.project="+mount["project"],
                         "--filter", "label=com.docker.compose.service="+service).splitlines()
            require(len(ids) == 1, "ambiguous application container")
            raw = docker("exec", ids[0], "sh", "-c",
                         'for tool in tar sqlite3 curl wget promtool; do if command -v "$tool" >/dev/null 2>&1; then printf "%s\\n" "$tool"; fi; done')
            rows.append({"service": service, "volume": volume["volume"],
                         "tools": raw.splitlines(), "method": volume["method"]})
    return {"classification": "V3_ENTERPRISE_APPLICATION_BACKUP_READINESS_ONLY",
            "project": project, "services": rows, "backup_performed": False,
            "consistency_qualified": False, "restore_verified": False}


def backup_sqlite(project, destination, *, docker=None):
    """Online SQLite database backups; does not cover other application files."""
    import hashlib
    import json
    import os
    import sqlite3
    from pathlib import Path
    if docker is None:
        from e17_lab_status import docker
    inventory = application_backup_inventory(project, docker=docker)
    sources = {}
    for volume in inventory["volumes"]:
        for mount in volume["mounts"]:
            service = mount["service"]
            if service not in ("grafana", "n8n"):
                continue
            require(service not in sources, "ambiguous SQLite volume")
            detail, = json.loads(docker("volume", "inspect", volume["volume"]))
            require(detail["Driver"] == "local", "local volume required")
            filename = "grafana.db" if service == "grafana" else "database.sqlite"
            sources[service] = Path(detail["Mountpoint"]) / filename
    require(set(sources) == {"grafana", "n8n"}, "missing SQLite application volume")
    root = Path(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    entries = []
    for service, source in sorted(sources.items()):
        require(source.is_file(), "missing SQLite source: "+service)
        name = service+".sqlite"
        path = root / name
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        from contextlib import closing
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True, timeout=30)) as src:
            with closing(sqlite3.connect(path)) as dst:
                src.backup(dst, pages=256, sleep=0.1)
                require(dst.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                        "SQLite integrity check failed")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        entries.append({"file": name, "service": service, "bytes": path.stat().st_size,
                        "sha256": digest, "sqlite_integrity_verified": True})
    receipt = {"classification": "V3_ENTERPRISE_SQLITE_BACKUP_ONLY", "project": project,
               "files": entries, "sqlite_backup_performed": True,
               "backup_performed": False, "application_files_included": False,
               "cross_store_consistency_qualified": False, "restore_verified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def backup_application_files(project, destination):
    """Capture live file archives, explicitly without consistency qualification."""
    import hashlib
    import json
    import os
    import subprocess
    import tarfile
    from pathlib import Path
    from e17_lab_status import docker
    inventory = application_backup_inventory(project)
    roots = {"gamma": "/audit", "grafana": "/var/lib/grafana",
             "n8n": "/home/node/.n8n", "alertmanager": "/alertmanager", "glpi": "/var/glpi"}
    excludes = {"grafana": ["grafana.db", "grafana.db-wal", "grafana.db-shm", "grafana.db-journal"],
                "n8n": ["database.sqlite", "database.sqlite-wal", "database.sqlite-shm", "database.sqlite-journal"]}
    root = Path(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    socket = Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/"+str(os.getuid()))) / "docker.sock"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "XDG_RUNTIME_DIR") if k in os.environ}
    entries = []
    seen = set()
    for volume in inventory["volumes"]:
        for mount in volume["mounts"]:
            service = mount["service"]
            if service not in roots:
                continue
            require(service not in seen and mount["destination"] == roots[service],
                    "unexpected application mount")
            seen.add(service)
            ids = docker("container", "ls", "-q", "--no-trunc", "--filter",
                         "label=com.docker.compose.project="+mount["project"],
                         "--filter", "label=com.docker.compose.service="+service).splitlines()
            require(len(ids) == 1, "ambiguous application container")
            name = service+".tar.gz"
            path = root / name
            command = ["docker", "--host", "unix://"+str(socket), "exec", ids[0],
                       "tar", "-czf", "-", "-C", roots[service]]
            command += ["--exclude=./"+item for item in excludes.get(service, [])]
            command += ["."]
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
                result = subprocess.run(command, env=env, stdout=out, stderr=subprocess.PIPE, timeout=3600)
                require(result.returncode == 0, "application archive failed: "+service)
            with tarfile.open(path, "r:gz") as archive:
                members = archive.getmembers()
                require(bool(members), "empty application archive")
                require(not any(m.name.removeprefix("./") in excludes.get(service, []) for m in members),
                        "SQLite exclusion failed")
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            entries.append({"file": name, "service": service, "bytes": path.stat().st_size,
                            "sha256": digest, "excluded": excludes.get(service, [])})
    require(seen == set(roots), "missing application volume")
    receipt = {"classification": "V3_ENTERPRISE_APPLICATION_FILES_CAPTURE_ONLY",
               "project": project, "files": entries, "application_files_captured": True,
               "backup_performed": False, "consistency_qualified": False,
               "restore_verified": False, "prometheus_included": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def backup_prometheus_blocks(project, destination):
    """Capture persisted TSDB blocks only, excluding WAL and head."""
    import hashlib
    import json
    import os
    import re
    import subprocess
    import tarfile
    from pathlib import Path
    from e17_lab_status import docker
    inventory = application_backup_inventory(project)
    matches = [(v, m) for v in inventory["volumes"] for m in v["mounts"]
               if m["service"] == "prometheus" and m["destination"] == "/prometheus"]
    require(len(matches) == 1, "expected one Prometheus volume")
    ids = docker("container", "ls", "-q", "--no-trunc", "--filter",
                 "label=com.docker.compose.project="+project, "--filter",
                 "label=com.docker.compose.service=prometheus").splitlines()
    require(len(ids) == 1, "expected one Prometheus container")
    cid = ids[0]
    def blocks():
        raw = docker("exec", cid, "promtool", "tsdb", "list", "/prometheus")
        rows = [line.split() for line in raw.splitlines() if line.strip()]
        result = {row[0]: row[1:] for row in rows
                  if re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{26}", row[0])}
        require(bool(result), "no persisted TSDB blocks")
        return result
    before = blocks()
    root = Path(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    path = root / "prometheus-blocks.tar.gz"
    socket = Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/"+str(os.getuid()))) / "docker.sock"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "XDG_RUNTIME_DIR") if k in os.environ}
    command = ["docker", "--host", "unix://"+str(socket), "exec", cid,
               "tar", "-czf", "-", "-C", "/prometheus", *sorted(before)]
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        result = subprocess.run(command, env=env, stdout=out, stderr=subprocess.PIPE, timeout=3600)
        require(result.returncode == 0, "Prometheus block archive failed")
    require(blocks() == before, "TSDB block inventory changed during capture")
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        require({m.name.split("/")[0] for m in members} == set(before), "block coverage mismatch")
        names = {m.name for m in members if m.isfile()}
        for block in before:
            require(block+"/meta.json" in names and block+"/index" in names,
                    "incomplete TSDB block")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    receipt = {"classification": "V3_ENTERPRISE_PROMETHEUS_BLOCK_CAPTURE_ONLY",
               "project": project, "blocks": sorted(before), "block_count": len(before),
               "files": [{"file": path.name, "bytes": path.stat().st_size, "sha256": digest}],
               "wal_included": False, "head_included": False, "backup_performed": False,
               "consistency_qualified": False, "restore_verified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def backup_enterprise(project, destination):
    """Orchestrate existing backup engines without claiming atomic recovery."""
    import hashlib
    import json
    import os
    from pathlib import Path
    root = Path(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    engines = (
        ("configuration", lambda p: backup_configuration(backup_inventory(project), p)),
        ("postgres", lambda p: backup_postgres(project, p)),
        ("mariadb", lambda p: backup_mariadb(project, p)),
        ("sqlite", lambda p: backup_sqlite(project, p)),
        ("application-files", lambda p: backup_application_files(project, p)),
        ("prometheus", lambda p: backup_prometheus_blocks(project, p)),
    )
    components = []
    for name, capture in engines:
        child = root / name
        capture(child)
        verification = verify_backup(child)
        require(verification["integrity_verified"], "component verification failed: "+name)
        with (child / "manifest.json").open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        components.append({"directory": name, "manifest_sha256": digest,
                           "verification": verification})
    receipt = {"classification": "V3_ENTERPRISE_BACKUP_SET_PARTIAL",
               "project": project, "components": components,
               "component_count": len(components), "all_component_integrity_verified": True,
               "verified_files": sum(c["verification"]["verified_files"] for c in components),
               "backup_performed": False, "backup_set_created": True,
               "cross_store_consistency_qualified": False, "restore_verified": False,
               "prometheus_wal_included": False, "prometheus_head_included": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def restore_plan(destination):
    """Describe isolated restore inputs without touching a running deployment."""
    import json
    from pathlib import Path
    root = Path(destination)
    verified = verify_backup(root)
    require(verified["classification"] == "V3_ENTERPRISE_BACKUP_SET_INTEGRITY_ONLY",
            "Enterprise backup set required")
    def manifest(name):
        return json.loads((root / name / "manifest.json").read_text())
    pg = manifest("postgres")
    steps = [
        {"component": "configuration", "method": "copy-to-new-lab-directory",
         "files": len(manifest("configuration")["files"])},
        {"component": "postgres", "method": "isolated-postgres-globals-and-pg-restore",
         "instances": [{"service": i["service"], "databases": i["databases"]}
                       for i in pg["instances"]]},
        {"component": "mariadb", "method": "isolated-mariadb-logical-import",
         "databases": manifest("mariadb")["databases"]},
        {"component": "sqlite", "method": "restore-to-new-application-volumes",
         "services": ["grafana", "n8n"]},
        {"component": "application-files", "method": "extract-to-new-application-volumes",
         "services": ["gamma", "grafana", "n8n", "alertmanager", "glpi"]},
        {"component": "prometheus", "method": "restore-persisted-blocks-to-new-volume",
         "blocks": manifest("prometheus")["block_count"], "wal_included": False,
         "head_included": False},
    ]
    return {"classification": "V3_ENTERPRISE_ISOLATED_RESTORE_PLAN_ONLY",
            "source_project": json.loads((root / "manifest.json").read_text())["project"],
            "verified_files": verified["verified_files"], "steps": steps,
            "requires_new_lab": True, "restore_performed": False,
            "restore_verified": False, "cross_store_consistency_qualified": False}


def restore_stage(destination, new_directory):
    """Stage verified configuration and SQLite copies in a new private directory."""
    import hashlib
    import json
    import os
    import shutil
    import sqlite3
    from contextlib import closing
    from pathlib import Path
    source = Path(destination)
    plan = restore_plan(source)
    root = Path(new_directory)
    root.mkdir(mode=0o700, exist_ok=False)
    staged = []
    for component in ("configuration", "sqlite"):
        base = source / component
        manifest = json.loads((base / "manifest.json").read_text())
        target = root / component
        target.mkdir(mode=0o700)
        for index, entry in enumerate(manifest["files"]):
            name = "%04d" % index if component == "configuration" else entry["file"]
            output = target / name
            with (base / entry["file"]).open("rb") as src:
                with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as dst:
                    shutil.copyfileobj(src, dst)
            with output.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"],
                        "staged file digest mismatch")
            if component == "sqlite":
                with closing(sqlite3.connect(output.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
                    require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                            "staged SQLite integrity failure")
            staged.append({"component": component, "file": component+"/"+name,
                           "source": entry.get("source", entry["file"]), "sha256": entry["sha256"]})
    receipt = {"classification": "V3_ENTERPRISE_ISOLATED_RESTORE_STAGE_ONLY",
               "source_project": plan["source_project"], "staged_files": len(staged),
               "files": staged, "sqlite_copies_verified": True,
               "restore_performed": False, "restore_verified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def restore_archive_stage(destination, new_directory):
    """Extract verified archives into fresh private directories, never live volumes."""
    import json
    import os
    import tarfile
    from pathlib import Path, PurePosixPath
    source = Path(destination)
    plan = restore_plan(source)
    root = Path(new_directory)
    root.mkdir(mode=0o700, exist_ok=False)
    results = []
    for component in ("application-files", "prometheus"):
        base = source / component
        manifest = json.loads((base / "manifest.json").read_text())
        for entry in manifest["files"]:
            name = entry["file"]
            target = root / name.removesuffix(".tar.gz")
            target.mkdir(mode=0o700)
            with tarfile.open(base / name, "r:gz") as archive:
                members = archive.getmembers()
                for member in members:
                    p = PurePosixPath(member.name)
                    require(not p.is_absolute() and ".." not in p.parts,
                            "unsafe archive path")
                    require(member.isfile() or member.isdir(),
                            "archive contains non-regular member; review required")
                archive.extractall(target, members=members, filter="data")
                files = [m for m in members if m.isfile()]
                require(all((target / m.name).is_file() and
                            (target / m.name).stat().st_size == m.size for m in files),
                        "extracted file mismatch")
                results.append({"archive": name, "files": len(files),
                                "bytes": sum(m.size for m in files)})
    receipt = {"classification": "V3_ENTERPRISE_ARCHIVE_RESTORE_STAGE_ONLY",
               "source_project": plan["source_project"], "archives": results,
               "staged_archives": len(results), "restore_performed": False,
               "restore_verified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def restore_sql(destination, pg_image, maria_image, *, retain=False, identities=False):
    """Qualify application SQL imports in disposable network-isolated containers."""
    import json
    import os
    import re
    import subprocess
    import time
    import uuid
    from pathlib import Path
    from e17_lab_status import docker
    root = Path(destination)
    plan = restore_plan(root)
    require("rootless" in docker("info", "--format", "{{json .SecurityOptions}}"), "rootless Docker required")
    for image in (pg_image, maria_image):
        require(re.fullmatch(r"sha256:[0-9a-f]{64}", image), "exact local image ID required")
        require(docker("image", "inspect", "--format", "{{.Id}}", image).strip() == image,
                "local image mismatch")
    socket = Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/"+str(os.getuid()))) / "docker.sock"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "XDG_RUNTIME_DIR") if k in os.environ}
    prefix = ["docker", "--host", "unix://"+str(socket)]
    def run(*args, stream=None):
        return subprocess.run(prefix+list(args), env=env, stdin=stream,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=3600, check=True).stdout.decode().strip()
    def ready(cid, args):
        for _ in range(120):
            try:
                if run("exec", cid, *args) == "1":
                    return
            except subprocess.CalledProcessError:
                pass
            time.sleep(2)
        raise RuntimeError("SQL readiness timeout: "+cid)
    pg = json.loads((root / "postgres/manifest.json").read_text())
    rows = []
    retained = []
    for service, databases in (("postgres", ["aiops"]), ("temporal-postgres", ["temporal", "temporal_visibility"]), ("mariadb", ["glpi"])):
        name = "aiops-restore-"+uuid.uuid4().hex[:16]
        maria = service == "mariadb"
        args = ["run", "-d", "--name", name, "--pull=never", "--network", "none"]
        args += ["-e", "MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=1", maria_image] if maria else [
            "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-e", "POSTGRES_USER=restore_admin", pg_image]
        cid = run(*args)
        try:
            if maria:
                ready(cid, ["mariadb", "--protocol=TCP", "-h", "127.0.0.1", "-u", "root", "-Nse", "SELECT 1"])
                with (root / "mariadb/databases.sql").open("rb") as stream:
                    run("exec", "-i", cid, "mariadb", "-u", "root", stream=stream)
                if identities:
                    account = r"(?:`glpi`|'glpi')\s*@\s*(?:`%`|'%')"
                    lines = (root / "mariadb/accounts.sql").read_text().splitlines()
                    creates = [s.strip() for s in lines if re.match(r"^\s*CREATE USER\s+"+account+r"(?=\s|;|$)", s, re.I)]
                    grants = [s.strip() for s in lines if re.match(r"^\s*GRANT\s+(?:USAGE\s+ON\s+\*\.\*|ALL PRIVILEGES\s+ON\s+`glpi`\.\*)\s+TO\s+"+account+r"(?=\s|;|$)", s, re.I)]
                    require(len(creates) == 1 and len(grants) == 2, "GLPI identity selection mismatch")
                    require(all(s.endswith(";") for s in creates+grants), "GLPI SQL terminator missing")
                    import tempfile
                    with tempfile.TemporaryFile() as stream:
                        stream.write(("\n".join(creates+grants)+"\n").encode())
                        stream.seek(0)
                        run("exec", "-i", cid, "mariadb", "-u", "root", stream=stream)
                    require(run("exec", cid, "mariadb", "-u", "root", "-Nse",
                                "SELECT COUNT(*) FROM mysql.user WHERE User='glpi' AND Host='%'") == "1",
                            "GLPI account missing")
                run("exec", cid, "mariadb-check", "-u", "root", "--databases", "glpi")
                count = int(run("exec", cid, "mariadb", "-u", "root", "-Nse",
                                "SELECT count(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='glpi'"))
                require(count > 0, "empty GLPI schema")
                rows.append({"database": "glpi", "tables": count})
            else:
                ready(cid, ["psql", "-h", "127.0.0.1", "-U", "restore_admin", "-d", "postgres", "-Atc", "SELECT 1"])
                owner = "aiops" if service == "postgres" else "temporal"
                if identities:
                    with (root / "postgres" / service / "globals.sql").open("rb") as stream:
                        run("exec", "-i", cid, "psql", "-X", "-U", "restore_admin", "-d", "postgres",
                            "-v", "ON_ERROR_STOP=1", stream=stream)
                for db in databases:
                    matches = [f["file"] for f in pg["files"] if f.get("database") == db and f["file"].startswith(service+"/")]
                    require(len(matches) == 1, "ambiguous PostgreSQL dump")
                    run("exec", cid, "createdb", "-U", "restore_admin", *(["-O", owner] if identities else []), db)
                    with (root / "postgres" / matches[0]).open("rb") as stream:
                        run("exec", "-i", cid, "pg_restore", "-U", "restore_admin", "-d", db,
                            *([] if identities else ["--no-owner", "--no-privileges"]), "--exit-on-error", "--single-transaction", stream=stream)
                    count = int(run("exec", cid, "psql", "-U", "restore_admin", "-d", db, "-Atc",
                                    "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema')"))
                    require(count > 0, "empty PostgreSQL schema")
                    if identities:
                        owned = int(run("exec", cid, "psql", "-U", "restore_admin", "-d", db, "-Atc",
                                        "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema') AND tableowner='"+owner+"'"))
                        require(owned == count, "historical table owner mismatch")
                    rows.append({"database": db, "tables": count})
        except Exception as exc:
            raise RuntimeError("isolated SQL restore failed; retained container: "+name) from exc
        if retain:
            run("stop", cid)
            retained.append({"service": service, "container": name, "container_id": cid,
                             "image_id": maria_image if maria else pg_image,
                             "mounts": json.loads(run("inspect", "--format", "{{json .Mounts}}", cid))})
        else:
            run("rm", "-fv", cid)
    return {"classification": "V3_ENTERPRISE_ISOLATED_SQL_IMPORT_PROOF",
            "retained_stopped_containers": retained,
            "source_project": plan["source_project"], "databases": rows,
            "restored_tables": sum(r["tables"] for r in rows),
            "sql_import_verified": True, "application_identities_restored": identities,
            "roles_and_grants_restored": False,
            "restore_verified": False, "runtime_qualified": False}


def restore_enterprise_proof(destination, new_directory, pg_image, maria_image):
    """Assemble existing restore qualification steps without activating services."""
    import json
    import os
    from pathlib import Path
    plan = restore_plan(destination)
    root = Path(new_directory)
    root.mkdir(mode=0o700, exist_ok=False)
    stage = restore_stage(destination, root / "configuration-sqlite")
    archives = restore_archive_stage(destination, root / "application-archives")
    sql = restore_sql(destination, pg_image, maria_image)
    require(sql["sql_import_verified"], "SQL import proof failed")
    receipt = {"classification": "V3_ENTERPRISE_ISOLATED_RESTORE_PROOF_PARTIAL",
               "source_project": plan["source_project"],
               "verified_backup_files": plan["verified_files"],
               "staged_configuration_sqlite_files": stage["staged_files"],
               "staged_archives": archives["staged_archives"],
               "extracted_files": sum(a["files"] for a in archives["archives"]),
               "sql": sql, "sql_import_verified": True,
               "roles_and_grants_restored": False, "runtime_qualified": False,
               "restore_verified": False, "restore_performed": False,
               "cross_store_consistency_qualified": False}
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def restore_sql_retain(destination, new_directory, pg_image, maria_image):
    """Retain isolated restored database containers and their private volumes."""
    import json
    import os
    from pathlib import Path
    root = Path(new_directory)
    restore_plan(destination)
    root.mkdir(mode=0o700, exist_ok=False)
    receipt = restore_sql(destination, pg_image, maria_image, retain=True, identities=True)
    receipt["classification"] = "V3_ENTERPRISE_PERSISTENT_SQL_STAGE_ONLY"
    receipt["persistent_sql_stage"] = True
    with os.fdopen(os.open(root / "manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(receipt, out, indent=2, sort_keys=True)
    return receipt


def activation_commands(preview, directory, *, docker=None):
    """Prepare persistent image-only Compose overrides and explicit commands.

    No container is changed here. Both directions must be locally available.
    """
    import json
    from pathlib import Path
    checked = local_image_readiness(validate_compose_preview(preview, docker=docker), docker=docker)
    require(checked["all_candidate_engine_ids_match_bom"], "candidate images missing or mismatched")
    root = Path(directory).resolve()
    root.mkdir(mode=0o700, exist_ok=False)
    commands = []
    for index, group in enumerate(checked["groups"]):
        args = ["compose", "--project-directory", group["working_dir"], "-p", group["project"]]
        for path in group["environment_files"]:
            args.extend(["--env-file", path])
        for path in group["compose_files"]:
            args.extend(["-f", path])
        for profile in group["required_profiles"]:
            args.extend(["--profile", profile])
        entry = {"project": group["project"], "services": sorted(group["services"])}
        for direction in ("forward", "rollback"):
            path = root / ("%03d-%s.json" % (index, direction))
            path.write_text(json.dumps(group[direction+"_override"], indent=2))
            entry[direction] = args + ["-f", str(path), "up", "-d", "--no-deps",
                                       "--no-build", "--pull", "never", *entry["services"]]
        commands.append(entry)
    result = {"classification": "V3_ENTERPRISE_ACTIVATION_COMMANDS_ONLY",
              "groups": commands, "activation_performed": False,
              "schema_compatibility_qualified": False}
    (root / "commands.json").write_text(json.dumps(result, indent=2))
    return result
