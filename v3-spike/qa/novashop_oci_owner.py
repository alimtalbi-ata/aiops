"""Deployment-owned OCI guard. Authenticate the kit once before the live window.
A signed historical report alone never authorizes an effect: the consumer engine,
actual installed tasks, and exact local S3 specification are checked.
"""
from copy import deepcopy
import json
from pathlib import Path
import sys
from novashop_oci_candidate import guard,validate_bom,task_snapshot,sha,docker,SERVICES
from novashop_redis_campaign import service
from novashop_s3_preaction import identity
from novashop_s3_admission import require
from policy.lab_autonomy import digest

class VerifiedOCIInstall:
    def __init__(self,bundle,root,*,source,producer,key_sha):
        guard()
        # This import is explicit; default source paths do not acquire OCI authority.
        release=Path(__file__).resolve().parents[1]/"kit/release-lab"
        if str(release) not in sys.path:sys.path.insert(0,str(release))
        from novashop_signed_distribution import authenticate,support_hashes
        doc=authenticate(bundle,key_sha,source,producer)
        support=root/"support"
        require(support_hashes(support)==doc["support_files"])
        bom=validate_bom(json.loads((support/"image-bom.json").read_text()),source)
        receipt=json.loads((root/"import-receipt.json").read_text())
        self._daemon=docker("info","--format","{{.ID}}")
        expected={k:v["manifest_digest"] for k,v in bom["images"].items()}
        require(self._daemon!=producer and receipt["classification"]=="NOVASHOP_SIGNED_LAB_IMPORT"
                and receipt["result"]=="PASS" and receipt["source_sha"]==source
                and receipt["producer_daemon_id"]==producer and receipt["consumer_daemon_id"]==self._daemon
                and receipt["public_key_sha256"]==key_sha and receipt["archive_sha256"]==doc["archive_sha256"]
                and receipt["bom_sha256"]==doc["support_files"]["image-bom.json"]
                and receipt["altered_signature_rejected"] is True and receipt["fresh_target_references"] is True
                and receipt["upstream_image_pull_performed"] is False and receipt["production_authorized"] is False
                and receipt["restore"]["manifests"]==expected and receipt["restore"]["result"]=="PASS")
        self._bom=deepcopy(bom)
        self._pin=bom["images"]["nova-s3"]["reference"]
        self._bom_sha=doc["support_files"]["image-bom.json"]
        # Read all nine actual services and eleven tasks before the incident.
        tasks=task_snapshot(bom)
        require(set(tasks)==set(SERVICES) and all(tasks[n]["replicas"]==count and tasks[n]["reference"]==bom["images"][alias]["reference"] and len(tasks[n]["tasks"])==count for n,(alias,count) in SERVICES.items()))
        self._baseline=deepcopy(service("novashop_s3"))
        require(identity(self._baseline,expected_oci_image=self._pin)["replicas"]==1)
        self._provenance={"classification":"NOVASHOP_VERIFIED_OCI_INSTALL_OWNER","source_sha":source,
                          "bom_sha256":self._bom_sha,"archive_sha256":doc["archive_sha256"],
                          "consumer_daemon_id":self._daemon,"producer_daemon_id":producer,
                          "public_key_sha256":key_sha,"s3_reference":self._pin,
                          "production_authorized":False}
        self.check(1)
    @property
    def pin(self):return self._pin
    def provenance(self):return deepcopy(self._provenance)
    def check(self,replicas):
        """Re-read local identity and complete spec. No archive rehash during TTL."""
        guard()
        require(type(replicas) is int and replicas in (0,1)
                and docker("info","--format","{{.ID}}")==self._daemon
                and docker("info","--format","{{.Swarm.ControlAvailable}}")=="true"
                and len(docker("node","ls","-q").splitlines())==1)
        names=set(docker("stack","services","novashop","--format","{{.Name}}").splitlines())
        require(names=={"novashop_"+s for s in SERVICES})
        row=service("novashop_s3");ident=identity(row,expected_oci_image=self._pin)
        expected=deepcopy(self._baseline["Spec"]);expected["Mode"]["Replicated"]["Replicas"]=replicas
        require(row["ID"]==self._baseline["ID"] and row["Spec"]==expected and ident["replicas"]==replicas
                and ident["service_version"]>=self._baseline["Version"]["Index"])
        # Guard dependencies and source of the local image without a network pull.
        for name in ("api","redis","postgres"):
            alias,n=SERVICES[name];s=service("novashop_"+name)["Spec"]
            require(s["TaskTemplate"]["ContainerSpec"]["Image"]==self._bom["images"][alias]["reference"]
                    and s["Mode"]["Replicated"]["Replicas"]==n)
        require(docker("image","inspect","--format","{{.Id}}",self._pin)==self._bom["images"]["nova-s3"]["engine_image_id"])
        return row
    def final_tasks(self):
        self.check(1)
        return task_snapshot(self._bom)
