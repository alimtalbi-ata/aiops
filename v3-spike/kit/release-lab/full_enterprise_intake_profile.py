"""Explicit receiver profile for one synthetic intake; never enables remediation."""
import os

BRANCH = "archive/v3-enterprise-b35854e1-intake-20261213"
READBACK_BRANCH = "archive/v3-enterprise-b35854e1-evidence-core-readback-20261214"
MEASUREMENT_BRANCH = "archive/v3-enterprise-b35854e1-measurement-binding-20261214"
GLPI_BRANCH = "archive/v3-enterprise-b35854e1-glpi-native-20261213"

def receiver_branch(args, startup_branch, env=None):
    """Require the independent branch, first attempt and only the intake mode."""
    if env is None:
        env = os.environ
    intake = getattr(args, "converged_intake_only", False)
    converged = getattr(args, "converged_enterprise", False)
    native = getattr(args, "converged_glpi", False)
    readback = env.get("V3_FULL_INSTALLED_CORE_READBACK", "0")
    measure = env.get("V3_FULL_INSTALLED_N8N_MEASUREMENT", "0")
    wanted = MEASUREMENT_BRANCH if measure=="1" else READBACK_BRANCH if readback=="1" else GLPI_BRANCH if native else BRANCH
    def require(ok, message):
        if not ok:
            raise ValueError(message)
    require(type(intake) is bool and type(converged) is bool and type(native) is bool, "explicit receiver mode")
    require(measure in ("0","1") and (measure=="0" or (readback=="1" and intake and converged and not native)),
            "measurement requires its own verified intake profile")
    require(readback in ("0","1") and (readback=="0" or (intake and converged and not native)),
            "Core readback requires separate intake profile")
    require(not native or (intake and converged), "native GLPI requires exact intake profile")
    require(not intake or converged, "intake requires exact converged candidate")
    flags = tuple(env.get(k, "0") for k in (
        "V3_FULL_INSTALLED_N8N_INTAKE", "V3_FULL_RETAINED_DOSSIER", "V3_FULL_INSTALLED_GLPI_TICKET"))
    if intake:
        require(env.get("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops"
                and env.get("GITHUB_REF_NAME") == wanted
                and env.get("GITHUB_RUN_ATTEMPT") == "1"
                and env.get("GITHUB_ACTIONS") == "true"
                and env.get("RUNNER_ENVIRONMENT") == "github-hosted",
                "intake CI boundary")
        require(flags == ("1", "0", "0"), "intake only, without dossier or ticket")
        return wanted
    if converged:
        require(flags == ("0", "0", "0"), "converged startup only")
    return startup_branch
