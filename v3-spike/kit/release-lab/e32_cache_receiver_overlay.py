"""Generate the private E32 receiver overlay after exact cold-receipt checks.

No token values, Docker commands, public ports, image substitution or build.
Use the normal receiver to authenticate the original package first.
"""
from hashlib import sha256
import json
import re

PROFILE = "E32_DISPOSABLE_DEPENDENCY_LAB_V1"
READBACK_SOURCE = "8641caade2ed06182c8043b8dc81659a5c88421f"
POLICY_STATE = "/var/lib/aiops-lab-policy"
POLICY_VOLUME = "e32-policy-state"
ROLES = ("core","twin","evidence","policy","worker","postgres","temporal","temporal-postgres")

ACTION = "V3_DEPENDENCY_ACTIVITY_TOKEN"
READ = "V3_DEPENDENCY_READBACK_TOKEN"
PREFLIGHT = "V3_DEPENDENCY_POLICY_READBACK_TOKEN"
ISSUER = "V3_E32_CACHE_ISSUER_TOKEN"
CONSUMER = "V3_E32_CACHE_CONSUMER_TOKEN"
OWNER_READ = "V3_E32_CACHE_OWNER_READER_TOKEN"
CLIENT_SHA = "V3_CLIENT_SOURCE_SHA"
LAB = "V3_LAB_TOKEN"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def envrefs(*names):
    return {k:"${"+k+":?required}" for k in names}


def verify_safe_stock(compose, bom):
    require(type(compose) is dict and compose["networks"]["backend"].get("internal") is True
            and not compose["networks"]["backend"].get("external"),
            "backend must be private")
    roles = compose["services"]
    require(type(roles) is dict and set(ROLES) <= set(roles), "signed runtime is incomplete")
    for role in ROLES:
        service = roles[role]
        image = bom["images"][role]["reference"]
        require(type(image) is str and re.fullmatch(r"[^\s]+@sha256:[a-f0-9]{64}",image)
                and service.get("image") == image and service.get("networks") == ["backend"],
                "foreign image or network for "+role)
        require(not any(k in service for k in ("build","network_mode","privileged","ports","devices","cap_add")),
                "unexpected privilege or image source for "+role)
        require(not any("docker.sock" in str(v) for v in service.get("volumes",[])),
                "runtime contains Docker socket")
    require("dependency-target" not in roles and POLICY_VOLUME not in compose["volumes"]
            and not roles["policy"].get("volumes")
            and all(type(roles[k].get("environment")) is dict for k in ("evidence","policy","worker")),
            "unexpected signed state or helper")
    require(roles["worker"]["environment"].get("AIOPS_V3_BOUNDARY") == "1"
            and roles["worker"]["environment"].get("CORE_URL") == "http://core:810"
            and roles["worker"]["environment"].get("TEMPORAL_ADDRESS") == "temporal:7233"
            and roles["worker"]["environment"].get("AIOPS_INTERNAL_TOKEN") == envrefs(LAB)[LAB],
            "foreign Worker boundary")
    require(all(not any(k in roles[r]["environment"] for k in (
                "AIOPS_LAB_AUTONOMY_PROFILE","AIOPS_V3_E32_CACHE_ADMISSION",
                "AIOPS_V3_E32_CACHE_POLICY_WORKER","AIOPS_V3_E32_POLICY_READBACK"))
                for r in ("evidence","policy","worker")), "stock must not pre-authorize E32")


def plan(receipt, raw_bom, compose, *, source_sha, producer_run):
    """Check cold receipt identities and return an overlay plus role manifests."""
    require(type(source_sha) is str and re.fullmatch(r"[a-f0-9]{40}",source_sha)
            and source_sha != READBACK_SOURCE and type(producer_run) is int and producer_run > 0,
            "a distinct exact signed candidate is required")
    require(type(raw_bom) is bytes and 0 < len(raw_bom) <= 262144
            and type(receipt) is dict and receipt.get("classification") == "V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
            and receipt.get("result") == "PASS" and receipt.get("source_sha") == source_sha
            and type(receipt.get("producer_run")) is int and receipt["producer_run"] == producer_run
            and receipt.get("bom_sha256") == "sha256:"+sha256(raw_bom).hexdigest()
            and all(receipt.get(k) is False for k in ("production_authorized","product_build",
                "product_source_checkout","business_campaign_executed")), "foreign or unverified cold receipt")
    bom = json.loads(raw_bom)
    require(bom.get("source_sha") == source_sha and bom.get("production_authorized") is False
            and type(bom.get("images")) is dict and len(bom["images"]) == 17
            and "enterprise-owner" in bom["images"], "unexpected signed image inventory")
    return render_overlay(compose, bom, source_sha=source_sha, producer_run=producer_run)


def render_overlay(compose, bom, *, source_sha, producer_run):
    """Render from an admitted profile; this is not a receipt admission function."""
    verify_safe_stock(compose,bom)
    read = {"AIOPS_V3_E32_POLICY_READBACK":"1"}
    profile = {"AIOPS_LAB_AUTONOMY_PROFILE":PROFILE}
    return {
        "classification":"E32_SIGNED_RECEIVER_LOCAL_OVERLAY_ONLY","source_sha":source_sha,
        "producer_run":producer_run,"runtime_qualified":False,"production_authorized":False,
        "start_services":list(ROLES),
        "compose_overlay":{"services":{
            "evidence":{"pull_policy":"never","environment":read},
            "policy":{"pull_policy":"never","user":"1000:1000","read_only":True,
                "tmpfs":["/tmp:mode=1777"],"volumes":[POLICY_VOLUME+":"+POLICY_STATE],
                "environment":read|profile|{"AIOPS_V3_E32_CACHE_ADMISSION":"1","PYTHONDONTWRITEBYTECODE":"1"}
                                    |envrefs(PREFLIGHT,ISSUER,CONSUMER,OWNER_READ)},
            "worker":{"pull_policy":"never","environment":profile|{
                "AIOPS_V3_DEPENDENCY_TARGET":"http://dependency-target:818",
                "AIOPS_V3_E32_CACHE_POLICY_WORKER":"1","AIOPS_V3_E32_CACHE_POLICY_URL":"http://policy:813"}
                                    |envrefs(ACTION,READ,CONSUMER)}},
            "volumes":{POLICY_VOLUME:{}}},
        "private_state_init":{"volume":POLICY_VOLUME,"mount":POLICY_STATE,"uid":1000,"gid":1000,"mode":"0700"},
        "owner_environment":read|{"E32_OWNER_INTERNAL_LAB":"1","AIOPS_V3_E32_CACHE_POLICY_OWNER":"1"}
                                 |envrefs(LAB,CLIENT_SHA,ACTION,READ,PREFLIGHT,OWNER_READ),
        "driver_environment":profile|{"AIOPS_V3_E32_CACHE_POLICY_DRIVER":"1"}
                                    |envrefs(LAB,CLIENT_SHA,ISSUER,READ),
    }
