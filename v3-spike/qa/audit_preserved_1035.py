"""Read-only verification of the preserved original #1035 OCI archives."""
import hashlib
import json
from pathlib import Path
import stat
import tempfile
import zipfile
import sys

OUTER=(493886971,"bded466076a57e6af9afb94adffb4d912ae966c7302747c66869976fedd49246")
PINS={
"15751487393-v3-e17-content-payload.zip":(490854544,"7a9998838318b88af7f70cc5dae68e77188c3b5c90ddb22ba36456a93ede34ef"),
"15749259067-v3-e17-runtime-support.zip":(104348,"e6e1e04b9fedc2f1f19fe605a5f689d0b5c57a637f30959d4a33129292428e7a"),
"15751691767-v3-e17-signed-distribution.zip":(2925700,"91acf39df0c12943f4dbd339c81446ce47e8041d46dfa0d82381bf5540698322")}
BASE="ef8dc21b052416f2e1fdc9e5dba449b464505fe4"
HEAD="4a2386612e308a734980e552fe27de1b11e00afd"
MERGE="bd9c4bd59e762a65184ebc07844cdc13efe40d1f"
PRESERVATION="40a4f2ba7a1546b10150d65ea1950e14e0fcb57e"

def require(ok,msg):
    if not ok:raise ValueError(msg)

def audit(path,outer=OUTER,pins=PINS):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size==outer[0],"outer size")
    with path.open("rb") as f:require(hashlib.file_digest(f,"sha256").hexdigest()==outer[1],"outer hash")
    with zipfile.ZipFile(path) as z:
        names=set(pins)|{"retention-report.json"}
        require(len(z.infolist())==len(names) and set(z.namelist())==names,"outer inventory")
        require(z.getinfo("retention-report.json").file_size<=32768,"report bounds")
        report=json.loads(z.read("retention-report.json"))
        require(report["classification"]=="ORIGINAL_CI_EVIDENCE_RETENTION_ONLY" and report["result"]=="PASS_ORIGINAL_BYTES_VERIFIED" and report["source_run"]==47154712981 and str(report["preservation_run"])=="47159310904" and report["preservation_sha"]==PRESERVATION and report["expected_base"]==BASE and report["expected_pr_head"]==HEAD and report["expected_merge"]==MERGE and report["source_workflow_head_sha"] in (HEAD,MERGE) and report["qualification_transferred"] is False and report["production_authorized"] is False,"report scope")
        rows=report["archives"]
        require(type(rows) is list and len(rows)==len(pins) and {r["file"] for r in rows}==set(pins),"report inventory")
        verified=[]
        for r in rows:
            name=r["file"];size,sha=pins[name]
            ident,label=name[:-4].split("-",1)
            require(r["artifact_id"]==int(ident) and r["name"]==label and r["size_bytes"]==size and r["sha256"]==sha and r["crc_ok"] is True and z.getinfo(name).file_size==size,"original binding")
            with tempfile.TemporaryFile() as f:
                h=hashlib.sha256();count=0
                with z.open(name) as src:
                    while chunk:=src.read(1024*1024):
                        count+=len(chunk);require(count<=size,"original bounds")
                        h.update(chunk);f.write(chunk)
                require(count==size and h.hexdigest()==sha,"original digest")
                f.seek(0)
                with zipfile.ZipFile(f) as inner:
                    members=inner.infolist()
                    require(len(members)==r["members"] and len({m.filename for m in members})==len(members),"inner inventory")
                    require(inner.testzip() is None,"inner CRC")
                verified.append({"artifact_id":int(ident),"bytes":size,"sha256":sha,"members":len(members)})
    return {"result":"PASS_RETAINED_ORIGINAL_BYTES_AUDIT_ONLY","source_merge":MERGE,"retention_artifact":15753051653,"outer_sha256":outer[1],"archives":sorted(verified,key=lambda r:r["artifact_id"]),"qualification_transferred":False,"production_authorized":False,"l4_ready":False}

if __name__=="__main__":print(json.dumps(audit(Path(sys.argv[1])),sort_keys=True))
