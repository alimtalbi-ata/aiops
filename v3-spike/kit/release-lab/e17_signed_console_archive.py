"""Independent signed E17 console receipt crosscheck (no runtime execution).

Inputs: original producer metadata ZIP and receiver ZIP, exact externally
reviewed receiver SHA and ZIP digest. The signature and cold runtime checks
are separate from this companion-only crosscheck.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import zipfile
import zlib

SOURCE="b0cc99568df55d2bbeb26403e9010f0700d33540"
PRODUCER=48410245342
METADATA_SHA="96e4dffcbeb7424879b2f52b99fbae3e352513603a2b0618746bd02c5055e94b"
BOM_SHA="sha256:1a84d345dece8e8adf5005b2acbf99fd5ae163f616240da5f186237f247c6fd0"
SUPPORT_SHA="sha256:9f8ea1cee988c52f30266402f4dfd5b863bac40f939d35e43ea8da869315c4a4"
ROOT="tmp/aiops-v3-rootless-ci/"
VIEWS={"gamma-context-1920x1080.png":(1920,1080),"gamma-verify-1920x1080.png":(1920,1080),
       "gamma-verify-1440x900.png":(1440,900),"temporal-history-1920x1080.png":(1920,1080)}

def require(ok,reason):
    if not ok: raise ValueError(reason)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def unique(pairs):
    out={}
    for k,v in pairs:
        require(k not in out,"duplicate JSON key")
        out[k]=v
    return out

def read_zip(path,expected):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=32*1024**2,"archive bounds")
    require(sha(path.read_bytes())==expected,"archive digest")
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        require(len(infos)==len({i.filename for i in infos})<=180,"archive inventory")
        require(sum(i.file_size for i in infos)<=64*1024**2,"expanded archive bounds")
        for i in infos:
            p=PurePosixPath(i.filename)
            require(not p.is_absolute() and ".." not in p.parts and not i.is_dir()
                    and not stat.S_ISLNK(i.external_attr>>16) and i.file_size<=16*1024**2,"archive member")
        require(z.testzip() is None,"archive CRC")
        return {i.filename:z.read(i) for i in infos}

def png(raw,digest,viewport):
    require(sha(raw)==digest and raw[:16]==bytes.fromhex("89504e470d0a1a0a0000000d49484452")
            and struct.unpack(">II",raw[16:24])==tuple(viewport),"PNG digest or viewport")
    off=8; end=False
    while off<len(raw):
        require(off+12<=len(raw),"PNG chunk bounds")
        n=struct.unpack(">I",raw[off:off+4])[0]
        require(off+12+n<=len(raw),"PNG chunk length")
        body=raw[off+4:off+8+n]
        require(zlib.crc32(body)&0xffffffff==struct.unpack(">I",raw[off+8+n:off+12+n])[0],"PNG chunk CRC")
        off+=12+n
        if body[:4]==b"IEND":
            require(n==0 and off==len(raw),"PNG trailing bytes")
            end=True; break
    require(end,"PNG IEND")

def audit(metadata,archive,archive_sha,receiver_sha):
    require(re.fullmatch(r"[a-f0-9]{64}",archive_sha) and re.fullmatch(r"[a-f0-9]{40}",receiver_sha),"reviewed pins")
    a=read_zip(metadata,METADATA_SHA)
    b=read_zip(archive,archive_sha)
    parse=lambda raw:json.loads(raw,object_pairs_hook=unique)
    raw=a["bundle/full-enterprise-bom.json"]
    require("sha256:"+sha(raw)==BOM_SHA,"signed BOM pin")
    bom=parse(raw)
    require(bom["source_sha"]==SOURCE and bom["production_authorized"] is False and len(bom["images"])==24,"BOM scope")
    images=bom["images"]
    def get(name):return parse(b[ROOT+name])
    def pin(role):return {k:images[role][k] for k in ("reference","engine_image_id")}
    def engine(role):return images[role]["engine_image_id"]
    cold=get("full-receiver-proof/receipt.json")
    inv=get("full-receiver-proof/cold-images.json")
    base=get("named-signed-cold-functional.json")
    installed=get("named-installed-result.json")
    require(inv=={k:{f:v[f] for f in ("reference","engine_image_id","config_digest")} for k,v in images.items()},"cold inventory")
    require(cold["source_sha"]==base["source_sha"]==SOURCE and cold["producer_run"]==base["producer_run"]==PRODUCER
            and cold["bom_sha256"]==base["bom_sha256"]==BOM_SHA and base["receiver_sha"]==receiver_sha
            and cold["receiver_daemon"]==base["receiver_daemon"]!=cold["producer_daemon"]
            and cold["signature_verified"] is cold["support_verified"] is cold["sbom_verified"] is True
            and cold["result"]==base["result"]==installed["result"]=="PASS" and base["product_build"] is False,
            "cold/runtime identity")
    rid=base["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and installed["run_id"]==rid and base["verification"]=="RECOVERED","functional Run")
    def receipt(name):
        d=get(name)
        require(d["source_sha"]==SOURCE and d["run_id"]==rid and d["result"]=="PASS"
                and d["production_authorized"] is False,"foreign or failed receipt: "+name)
        return d
    def aggregate(name,roles):
        d=receipt(name)
        require(d["images"]=={k:pin(k) for k in roles} and d["receiver_sha"]==receiver_sha
                and d["receiver_daemon"]==cold["receiver_daemon"] and d["producer_run"]==PRODUCER
                and d["bom_sha256"]==BOM_SHA,"signed companion scope")
        return d
    ui=aggregate("named-signed-console-result.json",("temporal-ui","enterprise-browser"))
    obs=aggregate("named-signed-observability-result.json",("prometheus","grafana","enterprise-browser"))
    business=aggregate("named-signed-business-consoles.json",("glpi","glpi-db","n8n","enterprise-browser"))
    cap=receipt("named-console-capture.json")
    require(cap["signed_console_images"]==ui["images"] and cap["captures"]==ui["captures"]
            and cap["same_origin_write_attempts"]==0 and cap["browser_id"]==engine("enterprise-browser")
            and cap["temporal_ui"]==pin("temporal-ui")["reference"],"UI capture scope")
    temporal=get("named-temporal-native.json")
    require(cap["temporal_run_id"]==temporal["temporal_run_id"] and temporal["workflow_id"]==rid
            and cap["action_receipt_sha256"]==temporal["action_receipt_sha256"]
            and cap["temporal_event_projection_sha256"]==temporal["event_projection_sha256"],"Temporal proof mismatch")
    seen=set()
    def check(file,digest,size):
        require(file not in seen and "/" not in file,"duplicate capture")
        png(b[ROOT+file],digest,size);seen.add(file)
    require(len(cap["captures"])==4 and {v["file"] for v in cap["captures"]}==set(VIEWS),"UI inventory")
    for v in cap["captures"]:
        require(v["source_sha"]==SOURCE and v["run_id"]==rid and tuple(v["viewport"])==VIEWS[v["file"]],"UI identity")
        check(v["file"],v["sha256"],v["viewport"])
    for name,file,role in (
        ("grafana-retained-capture.json","grafana-retained-1920x1080.png","grafana"),
        ("named-e17-measured-grafana.json","grafana-e17-measured-1920x1080.png","grafana"),
        ("named-e17-prometheus-capture.json","prometheus-e17-targets-1920x1080.png","prometheus"),
        ("named-glpi-capture.json","glpi-e17-ticket-1920x1080.png","glpi"),
        ("named-n8n-capture.json","n8n-e17-workflow-1920x1080.png","n8n")):
        d=receipt(name)
        require(d["capture"]==file and d[role+"_image_id"]==engine(role)
                and d["browser_image_id"]==engine("enterprise-browser") and (d["width"],d["height"])==(1920,1080),"capture image identity")
        check(file,d["sha256"],(1920,1080))
    rendered=get("named-observability-render.json")
    require(rendered["signed_images"]==obs["images"] and rendered["support_manifest_sha256"]==SUPPORT_SHA
            and rendered["published_host_ports"]==0,"observability assets")
    g=receipt("named-e17-measured-grafana.json"); p=receipt("named-e17-measured-prometheus.json")
    targets=receipt("named-e17-prometheus-capture.json")
    v=get("named-verification.json")["verification"]["verification"]["measurements"]
    require(g["median_ms"]==p["median_ms"]=={k:v[k+"_ms"] for k in ("baseline","incident","recovery")}
            and g["metrics_sha256"]==p["metrics_sha256"]==targets["metrics_sha256"]
            and g["snapshot_only"] is p["snapshot_only"] is True and len(targets["target_inventory"])==6
            and all(x["health"]=="up" for x in targets["target_inventory"]),"native measurements")
    ticket=receipt("named-glpi-native-ticket.json"); gc=receipt("named-glpi-capture.json")
    require(ticket["ticket_id"]==gc["ticket_id"]==business["ticket_id"]
            and ticket["native_ticket_sha256"]==gc["native_ticket_sha256"]
            and ticket["native_rest_created"] is ticket["native_rest_readback"] is gc["ticket_readback_unchanged"] is True
            and ticket["glpi_image"]==pin("glpi")["reference"] and ticket["glpi_db_image"]==pin("glpi-db")["reference"],"GLPI readback")
    n=receipt("named-n8n-handoff.json"); nc=receipt("named-n8n-capture.json")
    require(n["n8n_image"]==pin("n8n")["reference"] and n["n8n_image_id"]==engine("n8n")
            and n["gateway_image_id"]==engine("enterprise-browser")
            and n["native_cli_executions"]==n["gateway_reads"]==business["native_n8n_reads"]==1
            and n["sql_before_sha256"]==n["sql_after_sha256"] and n["handoff_sha256"]==nc["handoff_sha256"]
            and nc["additional_execution"] is False and nc["canonical_unchanged"] is nc["gateway_reads_unchanged"] is True,"n8n readback")
    require(len(seen)==9 and {k.removeprefix(ROOT) for k in b if k.endswith(".png")}==seen,"capture inventory")
    return {"classification":"V3_E17_SIGNED_CONSOLE_ARCHIVE_CROSSCHECK_ONLY","result":"PASS",
            "source_sha":SOURCE,"receiver_sha":receiver_sha,"producer_run":PRODUCER,"run_id":rid,
            "archive_sha256":archive_sha,"bom_sha256":BOM_SHA,"verified_png_count":len(seen),
            "production_authorized":False,"independent_signature_verification":False,
            "runtime_executed_by_auditor":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("metadata",type=Path);p.add_argument("archive",type=Path)
    p.add_argument("archive_sha");p.add_argument("receiver_sha")
    args=p.parse_args()
    print(json.dumps(audit(args.metadata,args.archive,args.archive_sha,args.receiver_sha),sort_keys=True))
