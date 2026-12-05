"""Read-only cross-audit of the original unified producer and stock receiver ZIPs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

SOURCE="8a08bef13c054a7c88418992de5614d6b0b073cf"
PRODUCER="71982185849d7d041044cf556adb975e2d26ee4481480fe86a18a4882b9f8aac"
RECEIVER="b1fca35c07ee3af4f4c6c4beb874b216f1d4c827930ede60c53063cc5564d727"
APPLIANCES={"capacity-client","e17-target","enterprise-owner","enterprise-browser"}
SERVICES={"alertmanager","core","evidence","gamma","grafana","policy","postgres","prometheus",
          "temporal","temporal-postgres","temporal-ui","twin","worker"}

def need(ok,message):
    if not ok: raise ValueError(message)

def sha(b): return "sha256:"+hashlib.sha256(b).hexdigest()

def packet(path,expected):
    with open(path,"rb") as stream:
        raw=stream.read(8*1024*1024+1)
    need(len(raw)<=8*1024*1024 and sha(raw)=="sha256:"+expected,"unexpected ZIP digest")
    z=zipfile.ZipFile(path)
    need(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"archive CRC or duplicate names")
    return z

def parse(raw):
    def pairs(xs):
        x={}
        for k,v in xs:
            need(k not in x,"duplicate JSON key")
            x[k]=v
        return x
    return json.loads(raw,object_pairs_hook=pairs)

def compare_roles(expected, import_rows, running_rows, restored):
    need(set(expected)==set(import_rows)==set(restored)==SERVICES|APPLIANCES,"foreign image roster")
    need(set(running_rows)==SERVICES,"foreign runtime roles")
    for role, full in expected.items():
        subset=import_rows[role]
        need(full["os"]=="linux" and full["architecture"]=="amd64"
             and all(subset[k]==full[k] for k in ("engine_image_id","config_digest","reference"))
             and full["manifest_digest"]==restored[role] and full["reference"].endswith("@"+full["manifest_digest"]),
             "image identity mismatch: "+role)
        if role in SERVICES:
            need(running_rows[role]["image_id"]==subset["engine_image_id"],"running image mismatch: "+role)
    need(len({c["container_id"] for c in running_rows.values()})==13 and
         all(re.fullmatch(r"[a-f0-9]{64}",c["container_id"]) for c in running_rows.values()),"container ID mismatch")

def check(prod_path,receiver_path):
    with packet(prod_path,PRODUCER) as p, packet(receiver_path,RECEIVER) as r:
        raw_bom=p.read("proof/image-bom.json")
        raw_statement=p.read("proof/auth/manifest.json")
        need(raw_bom==p.read("bundle/enterprise-console-bom.json"),"producer and bundle BOM differ")
        public=p.read("proof/auth/public.der")
        signature=p.read("proof/auth/manifest.sig")
        statement=parse(raw_statement); bom=parse(raw_bom)
        receipt=parse(r.read("receipt.json")); signature_receipt=parse(r.read("signature.json"))
        unpack=parse(r.read("unpack.json")); restore=parse(r.read("restore.json"))
        need(statement["source_sha"]==bom["source_sha"]==receipt["source_sha"]==receipt["producer_checkout_sha"]==SOURCE
             and receipt["producer_run"]==47445450016 and statement["producer_daemon_id"]==receipt["producer_daemon"]
             and receipt["receiver_daemon"]!=receipt["producer_daemon"],"producer/receiver identity mismatch")
        need(signature_receipt["statement"]==statement and signature_receipt["statement_sha256"]==sha(raw_statement)
             and signature_receipt["public_key_sha256"]==sha(public)
             and statement["bom_sha256"]==receipt["bom_sha256"]==restore["bom_sha256"]==unpack["bom_sha256"]==sha(raw_bom)
             and statement["archive_sha256"]==receipt["archive_sha256"]==unpack["archive_sha256"],
             "signed statement/BOM/content mismatch")
        need(receipt["result"]=="PASS" and receipt["images"]==17 and receipt["containers"]==13
             and set(receipt["appliance_images_verified"])==APPLIANCES
             and all(receipt[k] is False for k in ("production_authorized","business_campaign_executed",
                   "appliance_campaign_executed","product_build","product_source_checkout")),"wrong receipt scope")
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            for name,data in (("public.der",public),("manifest.json",raw_statement),("manifest.sig",signature)):
                (base/name).write_bytes(data)
            subprocess.run(["openssl","pkeyutl","-verify","-pubin","-keyform","DER","-inkey",str(base/"public.der"),
                            "-rawin","-in",str(base/"manifest.json"),"-sigfile",str(base/"manifest.sig")],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        compare_roles(bom["images"],parse(r.read("cold-images.json")),parse(r.read("containers.json")),restore["manifests"])
    return {"result":"PASS_ORIGINAL_STOCK_PROOF_ONLY","source_sha":SOURCE,"signed_manifest_verified":True,
            "imports_matched":17,"runtime_images_matched":13,"policy_engine_image_id":bom["images"]["policy"]["engine_image_id"],
            "policy_config_digest":bom["images"]["policy"]["config_digest"],
            "original_big_archive_available":None,"lab_running_now":None,
            "business_campaign_qualified":False,"production_authorized":False}

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("producer_zip")
    a.add_argument("receiver_zip")
    o=a.parse_args()
    print(json.dumps(check(o.producer_zip,o.receiver_zip),sort_keys=True))
