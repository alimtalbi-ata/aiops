"""Pinned model identity checks shared by LAB runtime and E21 experiment.

No fixture imports, inference, or network activity at import time.
"""
import json
import re
from urllib.request import build_opener, ProxyHandler
from dual_model_advisory import NoRedirect

SPECS=(("qwen2.5:0.5b-instruct","a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"),("qwen2.5:7b-instruct","845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e"))
IMAGE="ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99"

def get(port,path):
    with build_opener(ProxyHandler({}),NoRedirect()).open("http://127.0.0.1:"+str(port)+path,timeout=10) as response:
        raw=response.read(65537)
        if len(raw)>65536:raise ValueError("metadata exceeds bound")
        return json.loads(raw)

def attest(port,model,expected_digest):
    entries=get(port,"/api/tags")["models"]
    rows=[row for row in entries if row.get("name")==model]
    if len(rows)!=1:raise ValueError("expected single model")
    sha=rows[0]["digest"].removeprefix("sha256:")
    if not re.fullmatch("[a-f0-9]{64}",sha) or sha!=expected_digest:
        raise ValueError("pinned model fingerprint mismatch")
    version=get(port,"/api/version")["version"]
    if version!="0.11.4":raise ValueError("unexpected Ollama version")
    return {"model":model,"manifest_sha256":sha,"expected_digest":expected_digest,
            "full_digest_preconfigured":True,"engine_version":version}

