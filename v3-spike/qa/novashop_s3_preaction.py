"""NovaShop S3 pre-action candidate. Observations only, no action authority.
Deployment owner calls the existing checked service and physical probes.
"""
from copy import deepcopy
import re
import time
from enterprise_context import digest
from novashop_lab import records

def validate_image(image,expected_oci_image=None):
    if not isinstance(image,str):
        raise ValueError("invalid S3 image")
    if expected_oci_image is None:
        if image.split("@")[0]!="chrislusf/seaweedfs:4.54":
            raise ValueError("foreign source S3 image")
    elif (not isinstance(expected_oci_image,str)
          or not re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/nova-s3@sha256:[a-f0-9]{64}",expected_oci_image)
          or image!=expected_oci_image):
        raise ValueError("foreign OCI S3 image")

def identity(service,*,expected_oci_image=None):
    spec=service["Spec"]
    cs=spec["TaskTemplate"]["ContainerSpec"]
    sid=service["ID"]
    if (not isinstance(sid,str) or not re.fullmatch(r"[a-z0-9]{25}",sid)
        or spec["Name"]!="novashop_s3" or spec["Labels"].get("com.docker.stack.namespace")!="novashop"):
        raise ValueError("foreign S3 service")
    validate_image(cs["Image"],expected_oci_image)
    volumes=[m for m in cs["Mounts"] if m.get("Type")=="volume" and m.get("Source")=="novashop_s3data" and m.get("Target")=="/data"]
    if len(volumes)!=1: raise ValueError("missing persistent volume")
    replicas=spec["Mode"]["Replicated"]["Replicas"]
    version=service["Version"]["Index"]
    if type(replicas) is not int or replicas not in (0,1) or type(version) is not int or version<=0:
        raise ValueError("invalid service state")
    return {"service_id":sid,"service_version":version,"replicas":replicas,
            "image":cs["Image"],"volume":"novashop_s3data","spec_sha256":digest(spec)}

def scale_only_transition(baseline_service, fault_service,*,expected_oci_image=None):
    """Compare actual Swarm specifications, allowing exactly the 1 -> 0 change.
    The original raw spec stays private: only its existing identity hash is published.
    Do not normalize other fields or accept a foreign mount, network or command.
    """
    base=identity(baseline_service,expected_oci_image=expected_oci_image)
    fault=identity(fault_service,expected_oci_image=expected_oci_image)
    if (base["replicas"]!=1 or fault["replicas"]!=0
            or base["service_id"]!=fault["service_id"]
            or fault["service_version"]<=base["service_version"]):
        raise ValueError("invalid S3 scale transition")
    expected=deepcopy(baseline_service["Spec"])
    expected["Mode"]["Replicated"]["Replicas"]=0
    if expected!=fault_service["Spec"]:
        raise ValueError("S3 specification changed beyond replica count")
    return fault

def prepare(baseline, before, s3, postgres, media, after, *, now,expected_oci_image=None):
    """Pure validator; a successful result is not admission or execution."""
    if type(now) is not int or type(baseline) is not dict:
        raise ValueError("invalid time or baseline")
    for row in (baseline,before,after):validate_image(row["image"],expected_oci_image)
    if baseline["replicas"]!=1 or before["replicas"]!=0 or before!=after:
        raise ValueError("fault target changed")
    for k in ("service_id","image","volume"):
        if baseline[k]!=before[k]: raise ValueError("foreign target")
    if before["service_version"]<=baseline["service_version"]:
        raise ValueError("missing service transition")
    records(s3)
    if s3["scenario_id"]!="NOVASHOP_S3_DOWN" or s3["value"]!=0:
        raise ValueError("S3 outage no longer observed")
    if (postgres["scenario_id"]!="NOVASHOP_POSTGRES_DOWN" or postgres["resource"]!="novashop-postgres"
        or postgres["classification"]!="PROMETHEUS_LAB_OBSERVATION" or postgres["production_authorized"] is not False
        or postgres["triggered"] is not False or postgres["value"]!=1 or postgres["threshold"]!=1
        or postgres["unit"]!="boolean" or postgres["comparison"]!="lt"):
        raise ValueError("PostgreSQL continuity not observed")
    for row in (s3,postgres):
        if not 0<=now-row["observed_at"]<=10 or not 0<=now-row["oldest_sample_at"]<=20:
            raise ValueError("expired dependency observation")
    expected={"products/1/image.png","products/1/description.txt","products/1/demo.mp4"}
    if type(media) is not list or len(media)!=3 or {m["key"] for m in media}!=expected or any(m["status"]!=503 for m in media):
        raise ValueError("physical media fault not confirmed")
    body={"classification":"NOVASHOP_S3_PREACTION_OBSERVATION_ONLY","target":before,
          "baseline_sha256":digest(baseline),"s3":s3,"postgres":postgres,"media":media,
          "observed_at":now,"proposed_action":"RESTORE_LAB_S3_SINGLE_REPLICA",
          "max_attempts":0,"action_authorized":False,"production_authorized":False,
          "operational_decision":"DENY","worker_action_verified":False}
    return {**body,"observation_sha256":digest(body)}
