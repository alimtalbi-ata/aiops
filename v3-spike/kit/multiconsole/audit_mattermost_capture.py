"""Audit the native Mattermost screenshot against its exact business receipt."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import struct
from zipfile import ZipFile

MAX_BUSINESS=128*1024
MAX_CAPTURE=8*1024*1024


def require(condition, label):
    if not condition:
        raise ValueError(label)


def unique_pairs(items):
    result={}
    for key,value in items:
        require(key not in result,"duplicate receipt key")
        result[key]=value
    return result


def zip_members(raw,digest,limit,required):
    require(re.fullmatch(r"[a-f0-9]{64}",digest)
            and 0<len(raw)<=limit and sha256(raw).hexdigest()==digest,"archive identity")
    with ZipFile(io.BytesIO(raw)) as archive:
        members=archive.infolist()
        names=[m.filename for m in members]
        require(len(names)<=8 and len(names)==len(set(names)) and set(required)<=set(names)
                and all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.(?:json|png)",n) for n in names)
                and sum(m.file_size for m in members)<=2*limit,"unexpected archive members")
        require(archive.testzip() is None,"archive CRC")
        return {name:archive.read(name) for name in required}


def receipt(raw):
    value=json.loads(raw,object_pairs_hook=unique_pairs)
    require(type(value) is dict,"receipt object required")
    return value


def audit(business_archive,business_digest,capture_archive,capture_digest,expected_sha):
    business=receipt(zip_members(business_archive,business_digest,MAX_BUSINESS,("receipt.json",))["receipt.json"])
    require(re.fullmatch(r"[a-f0-9]{40}",expected_sha)
            and business.get("source_sha")==expected_sha
            and business.get("classification")=="V3_NATIVE_MATTERMOST_CANONICAL_CHATOPS"
            and business.get("result")=="PASS" and business.get("response_type")=="ephemeral"
            and business.get("canonical_tables_unchanged")==6
            and business.get("operational_decision")=="DENY"
            and business.get("production_authorized") is False
            and business.get("evidence_count")==2,"unverified ChatOps business receipt")
    files=zip_members(capture_archive,capture_digest,MAX_CAPTURE,("receipt.json","mattermost-chatops.png"))
    proof=receipt(files["receipt.json"])
    require(proof.get("classification")=="V3_NATIVE_MATTERMOST_CHATOPS_CAPTURE" and proof.get("result")=="PASS"
            and all(proof.get(k)==business[k] for k in ("source_sha","run_id","incident_id","evidence_count"))
            and proof.get("production_authorized") is False and proof.get("viewport")==[1920,1080]
            and type(proof.get("native_commands_forwarded")) is int and proof["native_commands_forwarded"]==1,
            "screenshot does not prove the same command response")
    png=files["mattermost-chatops.png"]
    require(len(png)>=33 and png[:16]==b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            and struct.unpack(">II",png[16:24])==(1920,1080)
            and sha256(png).hexdigest()==proof.get("capture_sha256"),"PNG identity or geometry")
    return {"result":"PASS","source_sha":expected_sha,"run_id":proof["run_id"],"incident_id":proof["incident_id"],
            "response_type":"ephemeral","evidence_count":proof["evidence_count"],
            "png_sha256":proof["capture_sha256"],"resolution":[1920,1080],
            "business_archive_sha256":business_digest,"capture_archive_sha256":capture_digest,
            "production_authorized":False}


def bounded(path, size):
    with path.open("rb") as file:
        return file.read(size+1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("business",type=Path)
    parser.add_argument("capture",type=Path)
    for name in ("business-sha256","capture-sha256","expected-sha"):
        parser.add_argument("--"+name,required=True)
    args=parser.parse_args()
    print(json.dumps(audit(bounded(args.business,MAX_BUSINESS),args.business_sha256,
         bounded(args.capture,MAX_CAPTURE),args.capture_sha256,args.expected_sha),indent=2,sort_keys=True))


if __name__=="__main__":
    main()
