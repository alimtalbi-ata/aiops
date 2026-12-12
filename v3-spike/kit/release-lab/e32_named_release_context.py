"""Explicit named Full Enterprise release binding for the existing E32 receiver.

No mutation of the historical receiver module, no action grant and no fallback.
"""
import os
from pathlib import Path
from importlib import import_module
from types import SimpleNamespace
from full_enterprise_producer_pins import NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER
from oci_transport import require

PINS_NAME="e17-named-b0cc9956.json"
MARKERS={"RECOVERED":"e32-named-b0cc9956-recovered-activate.json",
         "NOT_RECOVERED":"e32-named-b0cc9956-nonrecovered-activate.json"}

COMMON_PINS="common-oci-d482ff84.json"
COMMON_MARKERS={"NOT_RECOVERED":"e32-common-d482ff84-negative-evidence-activate.json"}
COMMON_PINS_SHA256="ccb35f987dfccd1e21271c55b730233802fd36e32029504161b330499c7e609e"

def common_selected(env=None):
    env=os.environ if env is None else env
    flag=env.get("E32_SIGNED_COMMON_RELEASE","0")
    require(flag in ("0","1"),"explicit common release mode")
    if flag=="0":
        return False
    from common_oci_cold_receiver import E32_RECOVERY_BRANCH, IDENTITY
    require(env.get("E32_SIGNED_NAMED_RELEASE","0")=="0" and env.get("GITHUB_ACTIONS")=="true"
            and env.get("RUNNER_ENVIRONMENT")=="github-hosted" and env.get("GITHUB_RUN_ATTEMPT")=="1"
            and env.get("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops"
            and env.get("GITHUB_REF_NAME")==E32_RECOVERY_BRANCH
            and env.get("E32_SIGNED_EXPECTED_SOURCE_SHA")==IDENTITY[0]
            and env.get("E32_SIGNED_EXPECTED_PRODUCER_RUN")==str(IDENTITY[1])
            and env.get("E32_SIGNED_EXPECTED_VERDICT")=="NOT_RECOVERED",
            "foreign E32 common receiver tuple")
    return True


def selected(env=None):
    env=os.environ if env is None else env
    if common_selected(env):
        return True
    mode=env.get("E32_SIGNED_NAMED_RELEASE","0")
    require(mode in ("0","1"),"explicit E32 named release mode")
    if mode=="0":
        return False
    require(env.get("GITHUB_ACTIONS")=="true"
            and env.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and env.get("GITHUB_RUN_ATTEMPT")=="1"
            and env.get("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops"
            and env.get("GITHUB_REF_NAME")==NAMED_RECEIVER
            and env.get("E32_SIGNED_EXPECTED_SOURCE_SHA")==NAMED_SOURCE
            and env.get("E32_SIGNED_EXPECTED_PRODUCER_RUN")==str(NAMED_RUN),
            "foreign E32 named receiver tuple")
    return True

def pins_name():
    return COMMON_PINS if common_selected() else PINS_NAME

def markers():
    return COMMON_MARKERS if common_selected() else MARKERS

def verify_pins(path):
    if common_selected():
        from common_oci_cold_receiver import exact_pins
        reviewed=Path(__file__).resolve().parents[3]/".github/lab-pins"/COMMON_PINS
        require(path==reviewed,"foreign common receiver pin path")
        exact_pins(path,COMMON_PINS_SHA256)

def bind(cold):
    require(selected(),"named mode required")
    if common_selected():
        from common_oci_cold_receiver import E32_RECOVERY_BRANCH, IDENTITY, require_disposable
        require_disposable(E32_RECOVERY_BRANCH)
        source,run,_=IDENTITY
        branch=E32_RECOVERY_BRANCH
    else:
        source,run,branch=NAMED_SOURCE,NAMED_RUN,NAMED_RECEIVER
    def admit(root,args):
        require(root==cold.ROOT,"foreign receiver workspace")
        return cold.admit(root,args,source=source,named_e17=True)
    return SimpleNamespace(ROOT=cold.ROOT,SOURCE=source,PRODUCER_RUN=run,
                           BRANCH=branch,docker=cold.docker,admit=admit)
