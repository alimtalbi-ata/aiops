"""Prometheus history derived from measured NAS wire receipts and the pinned GAMMA dossier."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

from nas_wire_verify import PROTOCOLS, PHASES, RUN, SHA, match, require, stamp
from nas_wire_verify_readback import build_plan

GAMMA_SHA="f14af3d012a70a1016089e1ec4c7e88304c6ef66"
GAMMA_RUN=48769746805
GAMMA_ARTIFACT=16513884033
GAMMA_ZIP_SHA="378b964fb4af66ee4db0454fda6566392d577b0c527faae239dc5019ba8c8697"
METRIC="aiops_nas_lab_read_success"
DIMENSIONS={"scope","run_id","sim_run_id","profile","protocol","phase","archive_sha256"}


def raw_hash(data):
    return hashlib.sha256(data).hexdigest()


def joined(gamma_path, log_path):
    payload=gamma_path.read_bytes()
    require(len(payload)<=2_000_000 and raw_hash(payload)==GAMMA_ZIP_SHA,"foreign GAMMA archive")
    with zipfile.ZipFile(gamma_path) as z:
        require(len(z.infolist())==7 and sum(i.file_size for i in z.infolist())<=4_000_000
                and z.testzip() is None,"invalid GAMMA inventory")
        manifest=json.loads(z.read("manifest.json"))
    require(manifest["source_sha"]==GAMMA_SHA and manifest["result"]=="PASS" and
            manifest["wire_replayed"] is False and manifest["historical"] is True,"unverified GAMMA lineage")
    plan={sim:(rows,h) for sim,rows,h in build_plan(log_path.read_text())}
    sources=manifest["sources"]
    require(len(sources)==3 and {x["sim_run_id"] for x in sources}==set(plan)
            and len({x["run_id"] for x in sources})==3,"foreign Run inventory")
    for x in sources:
        sim=x["sim_run_id"]
        rows,h=plan[sim]
        meta=json.loads(rows[0]["enterprise"]["message"])
        refs=x["evidence"]
        require(match(RUN,x["run_id"]) and x["run_id"] not in plan and x["receipt_sha256"]==h
                and (x["profile"],x["protocol"])==(meta["v"],meta["p"])
                and len(refs)==5 and len({r["evidence_id"] for r in refs})==5
                and all(match(SHA,r["payload_hash"]) for r in refs),"mismatched GAMMA dossier")
        yield x,[json.loads(row["enterprise"]["message"]) for row in rows[1:]]


def generate(gamma, log, out):
    metrics=[];panels=[];cases=[]
    for case, samples in joined(gamma,log):
        rid=case["run_id"]; sim=case["sim_run_id"]
        cases.append({k:case[k] for k in ("run_id","sim_run_id","profile","protocol","receipt_sha256")})
        for i,sample in enumerate(samples):
            dt=stamp(sample["a"])
            # Retain exact millisecond timestamps from the observed wire receipts.
            seconds=int(dt.timestamp())
            time=f"{seconds}.{dt.microsecond//1000:03d}"
            for j,protocol in enumerate(PROTOCOLS):
                labels={"scope":"historical_lab","run_id":rid,"sim_run_id":sim,"profile":case["profile"],
                        "protocol":protocol,"phase":PHASES[i],"archive_sha256":case["receipt_sha256"]}
                selector=METRIC+"{"+",".join(f'{k}="{v}"' for k,v in sorted(labels.items()))+"}"
                value=int(sample["w"][j])
                metrics.append(f"{selector} {value} {time}")
                panels.append({**labels,"timestamp_utc":sample["a"],"expression":selector+" @ "+time,"expected":value})
    require(len(metrics)==24 and len(set(metrics))==24,"wrong observation count")
    out.mkdir(exist_ok=False)
    openmetrics=f"# TYPE {METRIC} gauge\n"+"\n".join(sorted(metrics))+"\n# EOF\n"
    (out/"nas-wire.om").write_text(openmetrics)
    receipt={"classification":"HISTORICAL_GAMMA_BOUND_NAS_WIRE_EXPORT","samples":24,"cases":cases,
             "query_contract":panels,"openmetrics_sha256":raw_hash(openmetrics.encode()),
             "gamma_run":GAMMA_RUN,"gamma_artifact":GAMMA_ARTIFACT,"gamma_archive_sha256":GAMMA_ZIP_SHA,
             "live":False,"wire_replayed":False,"vendor_appliance_qualified":False,"production_authorized":False}
    write(out/"receipt.json",receipt)


def write(path, data):
    path.write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")


def series(path):
    out={}
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        row=re.fullmatch(r'([a-z_]+)\{([^}]+)\}\s+(\S+)\s+(\S+)',line)
        require(row and row[1]==METRIC,"foreign metric")
        parts=row[2].split(",")
        labels={}
        for part in parts:
            label=re.fullmatch(r'([a-z_][a-z_0-9]*)="([A-Za-z0-9_-]+)"',part.strip())
            require(label and label[1] not in labels,"invalid label")
            labels[label[1]]=label[2]
        require(set(labels)==DIMENSIONS,"foreign label inventory")
        key=(tuple(sorted(labels.items())),Decimal(row[4]))
        require(key not in out and Decimal(row[3]) in (0,1),"invalid sample")
        out[key]=Decimal(row[3])
    return out


def verify(out, native):
    receipt=json.loads((out/"receipt.json").read_text())
    original=out/"nas-wire.om"
    require(receipt["openmetrics_sha256"]==raw_hash(original.read_bytes()),"modified export")
    series_a,series_b=series(original),series(native)
    require(len(series_a)==len(series_b)==24 and series_a==series_b,"native sample mismatch")
    result={"result":"NAS_GAMMA_PROMETHEUS_NATIVE_PASS","samples":len(series_b),"runs":receipt["cases"],
            "gamma_artifact":GAMMA_ARTIFACT,"gamma_run":GAMMA_RUN,"native_readback_sha256":raw_hash(native.read_bytes()),
            "source_export_sha256":receipt["openmetrics_sha256"],"live":False,"wire_replayed":False,
            "vendor_appliance_qualified":False,"production_authorized":False}
    write(out/"native-receipt.json",result)
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    if len(sys.argv)==5 and sys.argv[1]=="export":
        generate(*map(Path,sys.argv[2:]))
    elif len(sys.argv)==4 and sys.argv[1]=="verify":
        verify(*map(Path,sys.argv[2:]))
    else:
        raise SystemExit("export GAMMA_ZIP WIRE_LOG OUT | verify OUT NATIVE_OPENMETRICS")
