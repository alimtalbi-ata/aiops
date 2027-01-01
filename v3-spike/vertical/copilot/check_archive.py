"""Offline cross-check of the three local advisory cards against #1042."""
from pathlib import Path
import json
import sys
import zipfile


def check(path):
    widget = Path(__file__).with_name("copilot.js").read_text()
    def embedded(name):
        line, = [l for l in widget.splitlines() if l.startswith(" const "+name+"=")]
        return json.loads(line.split("=", 1)[1][:-1])
    reviews = embedded("reviews")
    cases = embedded("cases")
    assert cases == json.loads(Path(__file__).with_name("incidents.json").read_text())
    assert set(cases) == set(reviews) == {"2","3","4"}
    threads = {"2": embedded("thread"), **embedded("extraThreads")}
    assert set(threads) == set(cases)
    for key, thread in threads.items():
        assert len(thread) == 5 and all(len(row)==3 and all(row) for row in thread)
        assert thread[0][1] == f"Ticket GLPI #{key} · {cases[key]['run']} · {cases[key]['evidence']}"
        assert thread[3][1] == cases[key]["question"]
        for other, case in cases.items():
            if other != key:
                assert all(case[k] not in str(thread) for k in ("run","evidence","incident"))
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
            key = str(t["ticket_id"])
            assert all(cases[key][k] == b[k] for k in ("run","incident","scenario","evidence"))
            receipt, = [r for r in ledger["ledger_receipts"] if r["assessment"] == c]
            view = reviews[key]
            assert receipt["receipt_persisted"] is True
            for field in ("review_id","receipt_sha256","receipt_persisted"):
                assert view[field] == receipt[field]
            for field in ("analyst","critic","review_sha256","case_sha256","context_sha256","evidence",
                          "state","root_cause","operational_decision","learn_eligible","action_authorized",
                          "production_authorized","causality_established"):
                assert view[field] == c[field]
            fields = ("role","model","prompt_version","status","provider_identity_attested","total_tokens","latency_ms")
            assert view["invocations"] == [{k:i[k] for k in fields} for i in c["invocations"]]
            line, = [l for l in widget.splitlines() if l.strip().startswith(str(t["ticket_id"])+":[")]
            assert all(value in line for value in (b["run"], b["evidence"], c["review_sha256"][:12]))
    print("GAMMA_COPILOT_ARCHIVE_PASS")


if __name__ == "__main__":
    check(sys.argv[1])
