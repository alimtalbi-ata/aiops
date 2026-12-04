"""Bind the real GLPI PNG to its capture digest and to audited installed receipts."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import struct
from zipfile import ZipFile

from audit_installed_incident_receipts import audit, MAX_ZIP, require, unique_pairs

MAX_CAPTURE = 8 * 1024 * 1024


def verify_capture(data, digest, business):
    require(0<len(data)<=MAX_CAPTURE and re.fullmatch(r"[a-f0-9]{64}",digest)
            and sha256(data).hexdigest()==digest,"capture archive identity")
    require(business.get("glpi_verified") is True
            and business.get("production_authorized") is False
            and business.get("execution_submitted") is False,"audited installed GLPI receipt required")
    with ZipFile(io.BytesIO(data)) as archive:
        members=archive.infolist()
        require(len(members)==2 and {m.filename for m in members}=={"receipt.json","glpi-ticket.png"}
                and all(0<m.file_size<=MAX_CAPTURE for m in members)
                and archive.getinfo("receipt.json").file_size<=16384, "capture archive members")
        require(archive.testzip() is None,"capture ZIP CRC")
        proof=json.loads(archive.read("receipt.json"),object_pairs_hook=unique_pairs)
        png=archive.read("glpi-ticket.png")
    require(type(proof) is dict and proof.get("classification")=="V3_INSTALLED_GLPI_TICKET_CAPTURE"
            and proof.get("result")=="PASS" and proof.get("source_sha")==business["receiver_sha"]
            and all(proof.get(key)==business[key] for key in
                    ("receiver_daemon","run_id","incident_id","ticket_id","evidence"))
            and proof.get("viewport")==[1920,1080] and proof.get("readback_after_capture") is True
            and type(proof.get("business_writes_forwarded")) is int and proof["business_writes_forwarded"]==0
            and proof.get("production_authorized") is False,"capture is not of the verified GLPI incident")
    require(len(png)>=33 and png[:16]==b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            and struct.unpack(">II",png[16:24])==(1920,1080)
            and sha256(png).hexdigest()==proof.get("capture_sha256"),"PNG identity or geometry")
    return {"result":"PASS","run_id":proof["run_id"],"ticket_id":proof["ticket_id"],
            "resolution":[1920,1080],"png_sha256":proof["capture_sha256"],
            "production_authorized":False,"business_writes_forwarded":0}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("business_zip",type=Path)
    parser.add_argument("capture_zip",type=Path)
    parser.add_argument("--business-sha256",required=True)
    parser.add_argument("--capture-sha256",required=True)
    parser.add_argument("--receiver-sha",required=True)
    args=parser.parse_args()
    with args.business_zip.open("rb") as f:
        business=audit(f.read(MAX_ZIP+1),args.business_sha256,args.receiver_sha,glpi=True)
    with args.capture_zip.open("rb") as f:
        verified=verify_capture(f.read(MAX_CAPTURE+1),args.capture_sha256,business)
    print(json.dumps(verified,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
