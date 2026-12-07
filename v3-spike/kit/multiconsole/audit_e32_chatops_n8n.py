"""Audit exact E32 archives offline, without opening either console or replaying E32."""
import argparse
import hashlib
import json
import struct
from contextlib import ExitStack
from pathlib import Path
from zipfile import ZipFile

PINS = (
    (12173, "83ff7e474130dbfbe990240577be3a7a901c2933f2d2b428593e049bc21d027a", 11),
    (227700, "bcb616a39f06231a8a73833651ab07b11512f9d35f8198cb4f962f882724ea4f", 4),
    (213306, "c99aabd56fc554bbb686655e9fd57b4d50df9ead08c3ed8e04b675c5f6af9d28", 10),
    (110912, "0bc9573f5692f2b9750ceba1ba3461ca7c0e92437d0b160478562f89863e972f", 4),
)


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def read(z, name):
    return json.loads(z.read(name))


def verify_zip(ctx, path, pin):
    size, digest, entries = pin
    check(path.stat().st_size == size and sha(path.read_bytes()) == digest, "archive identity")
    z = ctx.enter_context(ZipFile(path))
    check(len(z.namelist()) == len(set(z.namelist())) == entries and z.testzip() is None, "archive integrity")
    return z


def historical(d):
    check(d["archive_sha256"] == PINS[0][1] and d["historical_only"] is True
          and d["live_runtime_bound"] is False, "archive or scope mismatch")


def png(z, name, digest):
    b = z.read(name)
    check(b[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", b[16:24]) == (1920,1080)
          and sha(b) == digest, "capture identity")


def audit(paths):
    with ExitStack() as ctx:
        original, glpi, mm, n8n = [verify_zip(ctx, p, k) for p,k in zip(paths,PINS,strict=True)]
        j = read(original,"e32-action-proof/joined-cache-receipt.json")
        c = read(original,"e32-action-proof/canonical-cache-receipt.json")
        g = read(glpi,"historical-receipt.json")
        m = read(mm,"historical-receipt.json")
        dossier = read(mm,"historical-dossiers.json")
        snap = read(mm,"capture/receipt.json")
        lane = read(n8n,"receipt.json")
        values = read(n8n,"projected-values.json")
        for d in (g,m,dossier,lane):
            historical(d)
        check(all(d["result"]=="PASS" for d in (g,m,snap,lane))
              and all(d["production_authorized"] is False for d in (m,lane)), "no LAB witness")
        check(len(m["cases"])==len(g["tickets"])==len(dossier["cases"])==1,"one incident")
        mc,gc,dc=m["cases"][0],g["tickets"][0],dossier["cases"][0]
        for k in ("run_id","incident_id","incident_type"):
            check(c[k]==mc[k]==gc[k]==dc[k]==values[k], "cross-console case mismatch")
        check(j["run_id"] == snap["run_id"] == lane["run_id"] == c["run_id"], "capture run")
        references = [c["original_signals"][k] for k in ("O001","O002","O003")]
        check(mc["evidence"]==gc["evidence"]==dc["evidence"]==references, "evidence digests")
        check(all(values[k]==c["original_signals"][k]["evidence_id"] for k in ("O001","O002","O003")),
              "n8n evidence IDs")
        text=dc["mattermost"]["text"]
        check(sha(text.encode())==snap["text_sha256"]==mc["text_sha256"]==gc["text_sha256"],
              "Mattermost/GLPI text digest")
        check(all(values[k]==f'{j["probe_successes"][k]}/5' and
                  f'{k.upper()}: {values[k]}' in text for k in ("baseline","incident","after"))
              and values["physical_verdict"]==mc["verdict"]==gc["verdict"]==j["component_verdict"]
              and values["operational_decision"]==c["operational_decision"]=="DENY"
              and values["target"]==j["resource"] and values["archive_sha256"]==PINS[0][1], "measured outcome")
        check(m["response_type"]=="ephemeral" and m["action_command_denied"] is True
              and m["execution_submitted"] is False and m["core_runtime_started"] is False
              and m["backend_unavailable_denied"] is True and snap["native_commands_forwarded"]==1,
              "native ChatOps boundary")
        check(lane["native_local_executions"]==1 and lane["business_requests_forwarded"]==0,
              "native n8n boundary")
        png(mm,"capture/mattermost-chatops.png",snap["capture_sha256"])
        check(set(lane["captures"])=={"n8n-result.png","n8n-workflow.png"},"n8n capture names")
        for name,digest in lane["captures"].items():
            png(n8n,name,digest)
        return {"run_id":j["run_id"],"console_projections":["GLPI","Mattermost","n8n"],
                "original_evidence_ids":3,"probes":[j["probe_successes"][k] for k in ("baseline","incident","after")],
                "verdict":j["component_verdict"],"historical_only":True,"live_runtime_bound":False}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original",type=Path)
    p.add_argument("glpi",type=Path)
    p.add_argument("mattermost",type=Path)
    p.add_argument("n8n",type=Path)
    a=p.parse_args()
    print(json.dumps(audit((a.original,a.glpi,a.mattermost,a.n8n)),sort_keys=True))
