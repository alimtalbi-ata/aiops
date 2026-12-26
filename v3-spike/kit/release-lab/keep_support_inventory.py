"""Expanded LAB support profile; call only after authenticating the candidate."""
import hashlib
import json
from pathlib import Path

NAMES = frozenset("""
keep_adapter.py keep_demo_bridge.py keep_owned_publication.py keep_replay.py
event_store.py event.schema.json KEEP-ADAPTER.md KEEP-PROVIDERS.md KEEP-OCI-GATES.md
keep_pending.py keep_atomic_queue.py keep_queue_worker.py keep_connector_config.py
keep_connector_repository.py KEEP-ENTERPRISE-RECEIPT.md
keep_lab_api.py keep_lab_server.py keep_lab_gateway.py keep_connector_permission.py
keep_connector_grant_source.py keep_authorized_write.py keep_browser_api.py
keep_named_operator_app.py keep_operator_ui.py keep_secret_bindings.py keep_ingress_lab.py
012_keep_connector_lab.sql 013_keep_connector_lab_grants.sql
""".split())

def verify_expanded(bundle, inventory):
    root=Path(bundle)/"keep-lab"
    expected={"keep-lab/"+name for name in NAMES}
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Keep support directory")
    if {key for key in inventory if key.startswith("keep-lab/")} != expected:
        raise ValueError("Keep support manifest inventory")
    if {p.name for p in root.iterdir()} != NAMES:
        raise ValueError("Keep support disk inventory")
    for name in sorted(NAMES):
        path=root/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size>1024**2:
            raise ValueError("Keep support file")
        if hashlib.sha256(path.read_bytes()).hexdigest()!=inventory["keep-lab/"+name]:
            raise ValueError("Keep support digest")
    return {"files":len(NAMES),"production_authorized":False}
