"""Summarize already published installed-receiver receipts, never run a campaign.

Usage: python3 summarize-retained-acceptance.py /path/to/extracted/full-receiver-proof RECEIVER_RUN
Missing receipts are INCOMPLETE, not PASS. A capture failure is reported separately.
This is a read-only evidence crosswalk, not signature or production attestation.
"""
import hashlib,json,re,struct,sys
from pathlib import Path

SOURCE="b812ad4b412b55571aadc262c4fdd3e6d490e252"
BOM="sha256:c0bf8404d11c6513892cfee833e40be5fe0698a4fa1e02375525453dcd42503d"
ARCHIVE="sha256:e00a66062a8f5c9edb1bc65e2a93da910cb141a15bba761e542b88cf71e3217b"
PRODUCER="f2fc19b1-b50b-4211-8947-c720beb255cc"

def require(ok,reason):
    if not ok:raise ValueError(reason)

def sha(raw):return hashlib.sha256(raw).hexdigest()

def summarize(root, receiver_run):
    require(receiver_run in (48171235947,48173619051),"reviewed receiver run required")
    root=Path(root)
    require(root.is_dir() and not root.is_symlink(),"receipt directory required")
    result={"source_sha":SOURCE,"receiver_workflow_run":receiver_run,
            "classification":"EXISTING_RECEIPT_CROSSWALK_ONLY","production_authorized":False,
            "checks":{},"run_id":None}
    def read(name):
        p=root/name
        if not p.exists():raise FileNotFoundError(name)
        require(p.is_file() and not p.is_symlink() and p.stat().st_size<=32*1024*1024,"bounded receipt")
        return json.loads(p.read_bytes())
    def check(name,fn):
        try:fn();result["checks"][name]="PASS"
        except FileNotFoundError:result["checks"][name]="INCOMPLETE"
        except (ValueError,TypeError,KeyError,OSError):result["checks"][name]="FAIL"
    def identity(r,c):
        require(r["source_sha"]==SOURCE and r["bom_sha256"]==BOM
                and r["archive_sha256"]==ARCHIVE and r["receiver_daemon"]==c["receiver_daemon"]
                and r["production_authorized"] is False,"foreign receipt")
    def cold():
        c=read("receipt.json")
        identity(c,c)
        require(c["result"]=="PASS" and c["producer_run"]==48168782921
                and c["producer_daemon"]==PRODUCER and c["receiver_daemon"]!=PRODUCER
                and c["images"]==c["restored_manifests"]==24
                and c["signature_verified"] is c["support_verified"] is c["sbom_verified"] is True
                and c["product_build"] is False and c["application_containers_started"]==0
                and len(read("cold-images.json"))==24,"cold boundary")
    def startup():
        c=read("receipt.json");t=read("technical-startup.json");b=read("business-startup.json")
        images=read("cold-images.json");containers=read("containers.json")
        require(all(r["result"]=="PASS" and r["source_sha"]==SOURCE
                    and r["receiver_daemon"]==c["receiver_daemon"]
                    and r["bom_sha256"]==BOM for r in (t,b)),"startup identity")
        require(len(containers)==t["containers"]==13 and len(b["services"])==6
                and not (set(containers)&set(b["services"]))
                and all(v["image_id"]==images[k]["engine_image_id"]
                        for k,v in (containers|b["services"]).items()),"19 installed images")
    def intake():
        c=read("receipt.json");n=read("n8n-installed-intake.json");identity(n,c)
        x=n["canonical"];rid=x["run_id"];iid=x["incident_id"]
        require(n["result"]=="PASS" and n["executions"]==1 and n["execution_receipts"]==0
                and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
                and iid=="INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"
                and x["status"]=="CREATED" and x["gates"]==x["nonpending_stages"]==0
                and n["action_authorized"] is False,"canonical intake")
        result["run_id"]=rid
        t=read("glpi-installed-ticket.json");identity(t,c)
        require(t["result"]=="PASS" and t["run_id"]==rid and t["incident_id"]==iid
                and t["native_rest_created"] is t["native_rest_readback"] is True
                and t["ticket_status"]==1 and t["action_authorized"] is False
                and t["intake_receipt_sha256"]=="sha256:"+sha((root/"n8n-installed-intake.json").read_bytes()),
                "native ticket binding")
        result["ticket_id"]=t["ticket_id"]
    def dossier():
        n=read("n8n-installed-intake.json");o=read("n8n-retained-owner.json");g=read("n8n-retained-gamma.json")
        require(o["source_sha"]==SOURCE and o["result"]=="PASS_INTEGRATED_REAL_MODEL_PAIR"
                and o["admission_source"]=="EXISTING_CANONICAL_N8N_RUN"
                and o["gateway_receipt"] is None and o["retained_owner_state"] is True
                and o["worker_executions"]==0 and o["witness_state"]=="READY"
                and g==o["gamma"] and g["run_id"]==n["canonical"]["run_id"]
                and g["incident_id"]==n["canonical"]["incident_id"],"owner dossier binding")
        require(g["persisted_evidence_count"]==4 and g["action_eligible_evidence_count"]==0
                and g["operational_decision"]=="DENY" and g["root_cause"]=="UNKNOWN"
                and g["action_authorized"] is g["production_authorized"] is g["execution_submitted"] is False,
                "read-only referral")
        calls=g["invocations"];refs=g["evidence_references"]
        require(len(calls)==2 and all(x["status"]=="VALIDATED" and x["retry_count"]==0 for x in calls)
                and {x["role"].lower() for x in calls}=={"analyst","critic"},"real pair")
        q=o["sql"]
        require(q["run_id"]==g["run_id"] and q["incident_id"]==g["incident_id"]
                and q["evidence_count"]==len(refs)==4
                and q["evidence_refs"]=={v["evidence_id"]:v["payload_hash"] for v in refs.values()}
                and q["gates"]==q["execution_receipts"]==q["nonpending_stages"]==0
                and q["read_only"] is True,"SQL evidence identity")
        def canonical(v):
            return sha(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii"))
        review=o["review_journal"];evidence=o["evidence_journal"];referral=o["referral"]
        require(canonical(review["review"])==review["record_sha256"]==g["review_record_sha256"]
                and canonical(evidence["record"])==evidence["record_sha256"]==g["evidence_record_sha256"]
                and canonical(referral["record"])==referral["referral_sha256"]==g["referral_sha256"],
                "canonical record digests")
        result["review_state"]=g["review_state"]
    def hashes():
        r=read("n8n-retained-store-hashes.json")
        require(r["result"]=="PASS" and r["source_sha"]==SOURCE and r["run_id"]==result["run_id"]
                and r["owner_stopped"] is True and r["read_only_fingerprint_appliance"] is True
                and set(r["before_and_after"])=={"world.sqlite3","dossier.ready.json","authority.db","witness.db"}
                and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in r["before_and_after"].values()),"original stores")
    def capture(name,proof):
        r=read(proof)
        require(r["result"]=="PASS" and r["source_sha"]==SOURCE and r["run_id"]==result["run_id"],"capture identity")
        if name=="gamma":
            entries=r["captures"]
            require(set(entries)=={"gamma-1920x1080.png","gamma-1440x900.png"},"two desktop views")
        else:entries={r["capture"]:r}
        for filename,p in entries.items():
            require(re.fullmatch(r"[a-z0-9-]+[.]png",filename),"capture path")
            f=root/filename
            if not f.exists():raise FileNotFoundError(filename)
            require(f.is_file() and not f.is_symlink() and f.stat().st_size<=6*1024*1024,"capture file")
            raw=f.read_bytes()
            require(len(raw)>=24 and raw[:8]==bytes.fromhex("89504e470d0a1a0a") and sha(raw)==p["sha256"]
                    and struct.unpack(">II",raw[16:24])==(p["width"],p["height"]),"capture digest")
    check("cold_oci",cold)
    check("installed_startup",startup)
    check("n8n_glpi_identity",intake)
    check("diagnosis_evidence_referral",dossier)
    check("original_store_readback",hashes)
    for name in ("gamma","grafana","glpi"):
        proof={"gamma":"n8n-retained-browser.json","grafana":"grafana-retained-capture.json","glpi":"glpi-retained-capture.json"}[name]
        check(name+"_capture",lambda name=name,proof=proof:capture(name,proof))
        if (root/(name+"-retained-capture-failure.json")).exists():result["checks"][name+"_capture"]="FAIL"
    business=[result["checks"][k] for k in ("cold_oci","installed_startup","n8n_glpi_identity","diagnosis_evidence_referral","original_store_readback")]
    result["business_crosswalk"]="FAIL" if "FAIL" in business else "PASS" if all(v=="PASS" for v in business) else "INCOMPLETE"
    result["demo_captures"]="PASS" if all(result["checks"][k+"_capture"]=="PASS" for k in ("gamma","grafana","glpi")) else "NOT_QUALIFIED"
    return result

if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit("usage: summarize-retained-acceptance.py PROOF_DIRECTORY RECEIVER_RUN")
    print(json.dumps(summarize(sys.argv[1],int(sys.argv[2])),sort_keys=True,indent=2))
