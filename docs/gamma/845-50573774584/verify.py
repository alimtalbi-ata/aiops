"""Read-only verification of the archived installed GAMMA demonstration."""
from hashlib import sha256
from pathlib import Path
import json
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
NAMES = ("01-queue", "02-diagnosis", "02-citations", "03-policy", "04-progress", "05-learn")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(path):
    check(sha256(path.read_bytes()).hexdigest() ==
          "5ebc69441731e2993bbab62902738eec4e4bf7b1242679beafc996551b17047d", "archive")
    with zipfile.ZipFile(path) as archive:
        def original(name):
            entry, = [e for e in archive.namelist() if e.endswith("/latency-845/" + name)]
            raw = archive.read(entry)
            check(raw == (HERE / name).read_bytes(), name)
            return raw

        r = json.loads(original("report.json"))
        check(r["source_sha"] == "e4e006cff5cd36828135a31c550b767aaad444d3"
              and r["producer_run"] == 50549280079
              and r["receiver_sha"] == "2872aa50c70ff0f7957167e192e3c88c6e84d890"
              and r["run_id"] == "RUN-425FFEE7B7F3E569"
              and r["incident_id"] == "INC-CI-INGEST-748eb90dfaeebece2b9a31daedfcd46a", "identity")
        check(r["result"] == "PASS" and r["raw"] == len(r["evidence"]) == 4
              and r["incidents"] == 1 and r["affected_nodes"] == 2, "correlation")
        check(r["synthetic"] is True and r["policy"] == "SIMULATE"
              and r["operational_decision"] == "DENY" and r["l4"] == "HOLD"
              and r["dispatcher"] == "NO_LOCAL_DISPATCH" and r["learned_cases"] == 0
              and all(r[k] is False for k in ("production_authorized", "worker_requested",
                      "ai_runtime_enabled", "new_inference", "measured_recovery")), "scope")
        check(set(r["screenshots"]) == set(NAMES), "gallery")
        guide = (HERE / "README.md").read_text()
        for name in NAMES:
            raw = original(name + ".png")
            check(raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                  and struct.unpack(">II", raw[16:24]) == (1920, 1080)
                  and sha256(raw).hexdigest() == r["screenshots"][name]
                  and "(" + name + ".png)" in guide, name)
            print(name, "1920x1080", sha256(raw).hexdigest())


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
