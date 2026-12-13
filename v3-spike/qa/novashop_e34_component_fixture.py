"""Deterministic model TEST DOUBLE for the disposable E34 component recipe.
Never import into product Worker, real model qualification or production.
It checks actual measured arrays rather than forcing agreement.
"""
from novashop_s3_admission import require

MODELS=("novashop-fixture-analyst","novashop-fixture-critic")

def response(role,provider,payload,timeout,domain):
    require(domain=="NOVASHOP_PREACTION_V2" and role in ("ANALYST","CRITIC")
            and provider["model"]==MODELS[0 if role=="ANALYST" else 1]
            and type(timeout) is int and timeout>=1)
    candidates=payload["candidates"]
    require(type(candidates) is list and len(candidates)==1)
    c=candidates[0]
    supported=(c["s3_up"]==[1,0,0] and c["media_503"]==[3,3] and c["pg_up"]==[1,1]
               and c["candidate_id"]=="C001" and c["evidence_ids"]==["O001","O002","O003"])
    if role=="CRITIC":
        supported=supported and payload["analyst_selection"]=={"candidate_id":"C001","evidence_ids":["O001","O002","O003"],"verdict":"SELECT_CANDIDATE"}
    answer={"candidate_id":"C001" if supported else None,
            "evidence_ids":["O001","O002","O003"] if supported else [],
            "verdict":("SELECT_CANDIDATE" if role=="ANALYST" else "AGREE_CANDIDATE") if supported else "ABSTAIN"}
    return answer,{"role":role,"model":provider["model"],"prompt_version":"E34_V2",
        "request_bytes":1,"request_count":1,"retry_count":0,"cost":None,"ttft_ms":None,
        "provider_identity_attested":False,"usage_source":"unavailable","prompt_tokens":None,
        "completion_tokens":None,"total_tokens":None,"latency_ms":0,"status":"RECEIVED"}
