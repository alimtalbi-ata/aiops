"""Strict single-flag overlay for internal Storage transport, no port publication."""
from copy import deepcopy
import re
from storage_signed_loopback_plan import COMPOSE_SHA,SOURCE,SERVICES,normalized_port,need
PROJECT="v3-lab-storage-internal"
ROLES={"postgres","core","evidence","twin"}

def overlay():
    return {"services":{"core":{"environment":{"AIOPS_V3_STORAGE_READBACK":"1"}}}}

def validate(base,merged):
    need(type(base) is dict and type(merged) is dict and base.get("name")==merged.get("name")==PROJECT)
    need(set(base["services"])==set(merged["services"])==SERVICES
         and base["networks"]["backend"]["internal"] is True)
    adjusted=deepcopy(merged)
    for role,service in base["services"].items():
        need(not service.get("build") and not service.get("privileged") and not service.get("network_mode"))
        if role=="gamma":
            p=service.get("ports",[])
            need(len(p)==1 and normalized_port(p[0],18080,18080))
        else:
            need(not service.get("ports"))
        if role in ROLES:
            need(set(service["networks"])=={"backend"})
    env=adjusted["services"]["core"]["environment"]
    need("AIOPS_V3_STORAGE_READBACK" not in base["services"]["core"]["environment"]
         and env.pop("AIOPS_V3_STORAGE_READBACK",None)=="1")
    need(adjusted==base)
    return {"classification":"V3_STORAGE_SIGNED_INTERNAL_RENDER_ONLY","result":"PASS",
            "source_sha":SOURCE,"base_compose_sha256":COMPOSE_SHA,"project":PROJECT,
            "backend_internal":True,"host_ports_added":0,"runtime_exercised":False,
            "production_authorized":False}

def validate_container(row,role,image,network):
    need(role in ROLES and row["Config"]["Labels"]["com.docker.compose.service"]==role
         and row["Config"]["Labels"]["com.docker.compose.project"]==PROJECT
         and row["Image"]==image and row["State"]["Running"] is True
         and row["HostConfig"]["Privileged"] is False
         and set(row["NetworkSettings"]["Networks"])=={network}
         and not row["HostConfig"].get("PortBindings")
         and not any((row["NetworkSettings"]["Ports"] or {}).values()))

def validate_members(containers,members):
    """Docker network inspect uses complete 64-hex container IDs, never prefixes."""
    need(type(containers) is dict and set(containers)==ROLES
         and type(members) is set
         and all(type(x) is str and re.fullmatch(r"[a-f0-9]{64}",x) for x in containers.values())
         and len(set(containers.values()))==len(ROLES)
         and members==set(containers.values()))
