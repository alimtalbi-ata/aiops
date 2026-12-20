"""Read-only verification of the archived installed GAMMA demonstration."""
from hashlib import sha256
from pathlib import Path
import base64
import json
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
NAMES = ("01-queue", "02-diagnosis", "02-citations", "03-policy", "04-progress", "05-learn", "06-timeline")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(path):
    check(sha256(path.read_bytes()).hexdigest() ==
          "94ccf7a54579427805586f1055b7e0d46256e1e566bbc75d027d2361c2d5917a", "archive")
    with zipfile.ZipFile(path) as archive:
        def original(name, folder="/latency-845/"):
            entry, = [e for e in archive.namelist() if e.endswith(folder + name)]
            raw = archive.read(entry)
            check(raw == (HERE / name).read_bytes(), name)
            return raw

        r = json.loads(original("report.json"))
        check(r["source_sha"] == "e4e006cff5cd36828135a31c550b767aaad444d3"
              and r["producer_run"] == 50549280079
              and r["receiver_sha"] == "cbc42307127be48cf0ae7f0c66b2051a6e1ddb0e"
              and r["run_id"] == "RUN-91376C7ED0197A8C"
              and r["incident_id"] == "INC-CI-INGEST-748eb90dfaeebece2b9a31daedfcd46a", "identity")
        check(r["result"] == "PASS" and r["raw"] == len(r["evidence"]) == 4
              and r["incidents"] == 1 and r["affected_nodes"] == 2, "correlation")
        check(r["synthetic"] is True and r["policy"] == "SIMULATE"
              and r["operational_decision"] == "DENY" and r["l4"] == "HOLD"
              and r["dispatcher"] == "NO_LOCAL_DISPATCH" and r["learned_cases"] == 0
              and all(r[k] is False for k in ("production_authorized", "worker_requested",
                      "ai_runtime_enabled", "new_inference", "measured_recovery")), "scope")
        check(set(r["screenshots"]) == set(NAMES), "gallery")
        restart = json.loads(original("d-restart.json", "/full-receiver-proof/"))
        check(all(restart[k] == r[k] for k in ("source_sha", "producer_run", "receiver_sha",
              "run_id", "incident_id", "evidence", "production_authorized")), "cross-run receipt")
        check(restart["result"] == "PASS" and restart["job_run"] == "50577120353"
              and restart["before_denial_http"] == restart["after_denial_http"] == 503
              and restart["restore"] == "NOT_RUN"
              and set(restart["before"]) == set(restart["after"]) == {"postgres","core","evidence","gamma"}
              and all(restart["after"][k] > v for k,v in restart["before"].items()), "restart")
        html = (HERE / "index.html").read_text()
        check(r["run_id"] in html and restart["job_run"] in html, "viewer identity")
        guide = (HERE / "README.md").read_text()
        for name in NAMES:
            raw = original(name + ".png")
            check(raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                  and struct.unpack(">II", raw[16:24]) == (1920, 1080)
                  and sha256(raw).hexdigest() == r["screenshots"][name]
                  and "(" + name + ".png)" in guide, name)
            marker = '"' + name + '.png"'
            check(html.count(marker) == 1, "viewer link")
            html = html.replace(marker, '"data:image/png;base64,' + base64.b64encode(raw).decode() + '"')
            print(name, "1920x1080", sha256(raw).hexdigest())
        Path("GAMMA-845.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
