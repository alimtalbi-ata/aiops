"""Cross-check D's application recovery with the signed E17 profile, offline only."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

from named_e17_signed_render import main as render
from runtime_payload import require

ROOT = Path(__file__).resolve().parents[3]
RECEIVER = "0962563c77c2398701dc13e82aaeb6b9dffd2a75"
D_SHA = "sha256:dd7e7038d69df482556c0c6cbee84dac3d48c54ea116c1e147fd0edd1da58c5a"
PROFILE_SHA = "sha256:ff4cbc53183f5ca2c141def907fbd40dbfa59341a3f1ceac5134048b95b39d58"


def check(path, expected):
    require("sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() == expected, "foreign ZIP")


def audit(support, receipt, dest):
    pin = json.loads((ROOT / ".github/lab-pins/full-enterprise-e4e006c.json").read_bytes())
    require(pin["producer_run"] == 50549280079 and
            pin["source_sha"] == "e4e006cff5cd36828135a31c550b767aaad444d3", "foreign source")
    check(support, pin["artifacts"]["v3-full-enterprise-release-signed-producer"]["digest"])
    check(receipt, D_SHA)
    with ZipFile(receipt) as z:
        def read(name):
            entry, = [e for e in z.namelist() if e.endswith("/full-receiver-proof/" + name + ".json")]
            return json.loads(z.read(entry))
        cold, demo, restored = map(read, ("receipt", "latency-845/report", "d-restore"))
        images = read("cold-images")
    require(all(r["result"] == "PASS" and r["production_authorized"] is False
                and r["source_sha"] == pin["source_sha"] and r["producer_run"] == 50549280079
                for r in (cold, demo, restored)), "foreign profile")
    require(cold["bom_sha256"] == pin["bom_sha256"] and cold["archive_sha256"] == pin["content_tar_sha256"]
            and cold["receiver_daemon"] != pin["producer_daemon_id"] and cold["restored_manifests"] == 24
            and cold["signature_verified"] is cold["sbom_verified"] is True, "cold transport")
    require(demo["receiver_sha"] == restored["receiver_sha"] == RECEIVER and restored["job_run"] == "50603767952"
            and all(demo[k] == restored[k] for k in ("run_id", "incident_id", "evidence"))
            and len(demo["evidence"]) == 4 and restored["database_image"] == images["postgres"]["reference"]
            and restored["fresh_volume"] and restored["overwrite_refused"] and restored["wrong_digest_refused"]
            and restored["network"] == "none" and restored["published_ports"] == 0, "restore identity")
    tables = restored["snapshot"]["tables"]
    require(len(tables) == restored["tables"] == 20 and sum(t["rows"] for t in tables.values()) == restored["rows"]
            and all(tables[t]["rows"] == 0 for t in ("e17_lab_ownership", "e17_lab_decision_grants",
                    "e17_lab_read_grants", "execution_receipts")), "review episode ownership")
    with ZipFile(support) as z:
        z.extractall(dest, [n for n in z.namelist() if n.startswith(("bundle/", "proof/auth/"))
                            or n == "proof/full-enterprise-support.py"])
    bundle, auth = dest / "bundle", dest / "proof/auth"
    render(bundle, dest / "proof/full-enterprise-support.py", auth / "manifest.json", auth / "manifest.sig",
           auth / "public.der", pin["public_der_sha256"], pin["source_sha"], pin["producer_daemon_id"], dest / "named")
    profile = json.loads((dest / "named/profile/compose.named.json").read_bytes())
    result = json.loads((dest / "named/receipt.json").read_bytes())
    require(result["profile_sha256"] == PROFILE_SHA and result["runtime_qualified"] is False
            and len(profile["services"]) == 10 and all(not row.get("ports") and
            row["image"] == images[role]["reference"] for role, row in profile["services"].items()), "profile drift")
    hashes = json.loads((bundle / "named-e17-context-report.json").read_bytes())["files"]
    for path in ("kit/poc-temporal-e17-smoke.py", "kit/poc-multiasset-observed.py",
                 "vertical/portal/e17_measured_episode.py", "vertical/portal/e17_named_runtime.py"):
        src = ROOT / (("v3-spike/" + path) if path.startswith("kit/") else path.replace("vertical/", "app/"))
        require(hashlib.sha256(src.read_bytes()).hexdigest() == hashes[path], "foreign target source")
    return dict(result, receiver_sha=RECEIVER, run_id=demo["run_id"], incident_id=demo["incident_id"],
                restore_tables=len(tables), restore_rows=restored["rows"], named_runtime="NOT_RUN",
                existing_run_e17_ownership=False, signed_target_sources=4, services_matched=10, l4="HOLD")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        report = audit(Path(sys.argv[1]), Path(sys.argv[2]), Path(tmp).resolve())
    Path("binding.json").write_text(json.dumps(report, indent=2) + "\n")
