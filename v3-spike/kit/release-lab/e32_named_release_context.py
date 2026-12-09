"""Explicit named Full Enterprise release binding for the existing E32 receiver.

No mutation of the historical receiver module, no action grant and no fallback.
"""
import os
from importlib import import_module
from types import SimpleNamespace
from full_enterprise_producer_pins import NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER
from oci_transport import require

PINS_NAME="e17-named-b0cc9956.json"
MARKERS={"RECOVERED":"e32-named-b0cc9956-recovered-activate.json",
         "NOT_RECOVERED":"e32-named-b0cc9956-nonrecovered-activate.json"}

def selected(env=None):
    env=os.environ if env is None else env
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

def bind(cold):
    require(selected(),"named mode required")
    def admit(root,args):
        require(root==cold.ROOT,"foreign receiver workspace")
        return cold.admit(root,args,source=NAMED_SOURCE,named_e17=True)
    return SimpleNamespace(ROOT=cold.ROOT,SOURCE=NAMED_SOURCE,PRODUCER_RUN=NAMED_RUN,
                           BRANCH=NAMED_RECEIVER,docker=cold.docker,admit=admit)
