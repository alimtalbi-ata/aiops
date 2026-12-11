"""Hash the signed content.tar member without extracting, loading or running images."""
import hashlib
import json
from pathlib import Path
import stat
import sys
from zipfile import ZipFile

from full_enterprise_receiver_stage import OCI_LIMIT
from full_enterprise_producer_pins import require, TUPLE, NAMES
from verify_gamma_status_v2_transport import IDENTITY, PINS_SHA256

def original_tar(path, pins):
    with ZipFile(path) as archive:
        rows=archive.infolist()
        require(len(rows)==1,"one OCI ZIP member required")
        row=rows[0]
        require(row.filename==row.orig_filename=="content.tar" and not row.is_dir() and
                0<row.file_size<=OCI_LIMIT and not row.flag_bits&1 and
                stat.S_IFMT(row.external_attr>>16) in (0,stat.S_IFREG),"unexpected OCI ZIP member")
        count=0
        digest=hashlib.sha256()
        with archive.open(row) as part:
            while block:=part.read(8*1024**2):
                count+=len(block)
                require(count<=row.file_size,"content.tar grew")
                digest.update(block)
    sha="sha256:"+digest.hexdigest()
    require(count==row.file_size and sha==pins["content_tar_sha256"],"signed TAR digest mismatch")
    return {"result":"V2_ORIGINAL_OCI_ZIP_AND_TAR_BYTES_PASS","producer_run":IDENTITY[1],
            "source_sha":IDENTITY[0],"tar_bytes":count,"tar_sha256":sha,
            "artifact_id":16510510661,"cold_restore_performed":False,"durable_copy_verified":False,
            "production_authorized":False}

if __name__=="__main__":
    require(len(sys.argv)==4,"pins, ZIP and transport receipt required")
    raw=Path(sys.argv[1]).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==PINS_SHA256,"changed V2 pins")
    transport=json.loads(Path(sys.argv[3]).read_text())
    require(transport["stage"]=="ZIP_BYTES_VERIFIED" and
            transport["cold_receiver_tuple"]==[json.loads(raw)[k] for k in TUPLE] and
            transport["artifact_ids"]=={k:json.loads(raw)["artifacts"][k]["id"] for k in NAMES},
            "both exact original ZIPs required")
    print(json.dumps(original_tar(Path(sys.argv[2]),json.loads(raw)),sort_keys=True))
