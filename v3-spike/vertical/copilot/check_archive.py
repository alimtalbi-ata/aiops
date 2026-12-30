"""Offline cross-check of the three local advisory cards against #1042."""
from pathlib import Path
import json
import sys
import zipfile


def check(path):
    widget = Path(__file__).with_name("copilot.js").read_text()
    with zipfile.ZipFile(path) as archive:
        def read(name):
            return json.loads(archive.read(name + ".json"))
        ledger = read("ai-readback")
        glpi = read("glpi-readback")
        assert glpi == read("glpi-after-n8n")
        assert ledger["cases"] == [r["assessment"] for r in ledger["ledger_receipts"]]
        assert len(glpi["tickets"]) == len(ledger["cases"]) == 3
        assert {t["ticket_id"] for t in glpi["tickets"]} == {2,3,4}
        for t in glpi["tickets"]:
            b = t["binding"]
            c, = [v for v in ledger["cases"] if v["run_id"] == b["run"]]
            assert c["incident_id"] == b["incident"] and c["scenario_id"] == b["scenario"]
            assert c["case_sha256"] == b["case_sha256"]
            assert c["evidence"] == [{"evidence_id": b["evidence"], "payload_hash": b["evidence_sha256"]}]
            assert c["action_authorized"] is c["production_authorized"] is c["causality_established"] is False
            assert c["operational_decision"] == "DENY" and c["root_cause"] == "UNKNOWN"
            for role, verdict in [("analyst","SELECT_CANDIDATE"),("critic","AGREE_CANDIDATE")]:
                assert c[role] == {"candidate_id":"C001","evidence_ids":[b["evidence"]],"verdict":verdict}
            line, = [l for l in widget.splitlines() if l.strip().startswith(str(t["ticket_id"])+":[")]
            assert all(value in line for value in (b["run"], b["evidence"], c["review_sha256"][:12]))
    print("GAMMA_COPILOT_ARCHIVE_PASS")


if __name__ == "__main__":
    check(sys.argv[1])
