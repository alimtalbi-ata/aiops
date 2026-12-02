"""Real E32 live proxy review on disposable hosted CI; never authorize actions."""
import json,os,subprocess,time
from dependency_preaction import PreactionOwner,MAX_AGE_NS
from dependency_preaction_review import review
from dependency_component_archive import digest,require
from lab_service_dependency_fixtures import DependencyFixture,KINDS
from model_attestation import SPECS,IMAGE,attest

def run():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci" and os.getuid()!=0
            and os.environ.get("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","disposable rootless CI required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(sha==os.environ.get("GITHUB_SHA") and os.environ.get("OLLAMA_IMAGE")==IMAGE,"exact source/runtime required")
    info=json.loads(subprocess.check_output(["docker","info","--format","{{json .}}"],timeout=30))
    require(any("name=rootless" in s for s in info["SecurityOptions"]) and info["DockerRootDir"]=="/tmp/aiops-v3-ci/docker-data","wrong daemon")
    ports=(18134,18135)
    attestations=[attest(port,*spec) for port,spec in zip(ports,SPECS)]
    providers=[{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]} for port,spec in zip(ports,SPECS)]
    episodes=[]
    for kind in KINDS:
        with DependencyFixture(kind) as target:
            owner=PreactionOwner(target)
            target.inject()
            observation=owner.observe()
            start=time.monotonic_ns()
            error=None
            result=None
            try:
                result=review(owner,observation,*providers,timeout_seconds=50)
            except ValueError as exc:
                # A rejected freshness check is a recorded rejection, not a PASS.
                if str(exc)!="expired observation":raise
                error="EXPIRED_OBSERVATION"
            elapsed=time.monotonic_ns()-start
            require(target.attempts==0 and target.state=="FAULT","unexpected intervention")
            require(target.probe()["successes"]==0,"fault not retained")
            if result is not None:
                require(result["target_id"]==target.target_id and result["observation_sha256"]==observation["observation_sha256"]
                        and result["review_sha256"]==digest({k:v for k,v in result.items() if k!="review_sha256"})
                        and result["root_cause"]=="UNKNOWN" and result["operational_decision"]=="DENY"
                        and all(result[k] is False for k in ("persisted_evidence","causality_established","action_authorized","worker_action_verified","learn_eligible","production_authorized")),"unbound review")
                inv=result["invocations"]
                require([v["role"] for v in inv] in (["ANALYST"],["ANALYST","CRITIC"])
                        and all(v["model"]==SPECS[i][0] and v["prompt_version"]=="E32_V1" and v["retry_count"]==0 for i,v in enumerate(inv)),"unexpected invocation identity")
            episodes.append({"incident_type":kind,"observation":observation,"review":result,"rejection":error,
                             "review_elapsed_ns":elapsed,"controller_restorations":target.attempts,
                             "fault_still_observed":True,"production_authorized":False})
    validated=sum(e["review"] is not None and len(e["review"]["invocations"])==2 and all(v["status"]=="VALIDATED" for v in e["review"]["invocations"]) for e in episodes)
    return {"classification":"V3_E32_REAL_LIVE_DEPENDENCY_REVIEW","source_sha":sha,"runtime_image":IMAGE,
            "model_attestations":attestations,"freshness_ns":MAX_AGE_NS,"episodes":episodes,
            "validated_pairs":validated,"result":"PASS_OBSERVATION_ONLY" if validated==len(KINDS) else "INCOMPLETE_MODEL_REVIEW",
            "policy_admissions":0,"worker_submissions":0,"learn_eligible":False,"production_authorized":False}

if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,allow_nan=False))
