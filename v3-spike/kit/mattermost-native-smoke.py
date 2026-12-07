"""Native Mattermost smoke, fresh disposable server only."""
import json
import hashlib
import os
import re
import secrets
import urllib.request
import urllib.error

port=int(os.environ["MM_LAB_PORT"])
if not 1024<=port<=65535 or port in (7770,7777,7790):
    raise ValueError("invalid lab port")
base=f"http://127.0.0.1:{port}/api/v4"
token=None
def call(method,path,data=None):
    headers={"Content-Type":"application/json"}
    if token: headers["Authorization"]="Bearer "+token
    req=urllib.request.Request(base+path,data=None if data is None else json.dumps(data).encode(),headers=headers,method=method)
    try:
        with urllib.request.urlopen(req,timeout=30) as response:
            return json.loads(response.read()),response.headers
    except urllib.error.HTTPError as exc:
        error=json.loads(exc.read(8192))
        print("Mattermost API error:",exc.code,error.get("id","unknown"))
        raise
if os.environ.get("MM_LAB_EXECUTE")=="1":
    with open(os.environ["MM_LAB_BINDING_FILE"]) as f:
        binding=json.load(f)
    token=binding["auth"]
    if os.environ.get("V3_MM_MEASURED_HISTORY")=="1":
        assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
        assert os.environ.get("MM_LAB_BACKEND_MODE")=="real"
        with open(os.path.join(os.environ["MM_LAB_BINDING_DIR"],"expected.json")) as f: expected=json.load(f)
        assert expected["historical_only"] is True and expected["live_runtime_bound"] is False and expected["production_authorized"] is False
        campaign=os.getenv("V3_MM_MEASURED_CAMPAIGN")=="1"
        if campaign:
            assert expected["classification"]=="V3_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS" and expected["source_sha"]==os.environ["GITHUB_SHA"]
            assert expected["same_campaign_runtime_verified_at_export"] is True
            provenance={k:expected[k] for k in ("report_sha256","restart_sha256","binding_sha256","service_ids")}
        else:
            assert expected["classification"]=="V3_MEASURED_HISTORICAL_CONSOLE_DOSSIERS"
            provenance={"archive_sha256":expected["archive_sha256"]}
        verified=[]
        for c in expected["cases"]:
            r,_=call("POST","/commands/execute",{"channel_id":binding["channel_id"],"team_id":binding["team_id"],"command":"/aiops history "+c["run_id"]})
            assert r["response_type"]=="ephemeral" and r["text"]==c["mattermost"]["text"]
            assert hashlib.sha256(r["text"].encode()).hexdigest()==c["text_sha256"]
            verified.append({k:c[k] for k in ("run_id","incident_id","comparison_run_id","incident_type","verdict","evidence","text_sha256")})
        enterprise=not campaign and (expected["source_sha"],expected.get("archive_sha256"),expected.get("campaign_profile"))==("e582cf2cbce253e34354cd3adae120fb8d2079fc","7bdc2addc03fe38d018be58cb71128a9462e4ccac1d9376811da9026d8437caa","unified-two")
        profile=expected.get("campaign_profile","historical-six")
        assert profile in ("historical-six","unified-two")
        enterprise=enterprise or (campaign and profile=="unified-two")
        assert profile!="unified-two" or enterprise
        n=2 if enterprise else 6
        if enterprise:
            assert {(r["incident_type"],r["verdict"]) for r in verified}=={("VCENTER_API_DOWN","RECOVERED"),("NAS_PROTOCOL_UNAVAILABLE","NOT_RECOVERED")}
        assert len(verified)==len({r["run_id"] for r in verified})==n
        assert len({e["evidence_id"] for r in verified for e in r["evidence"]})==7*n
        fd=os.open(os.environ["MM_LAB_PROOF_FILE"],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f: json.dump({"classification":"V3_NATIVE_MATTERMOST_MEASURED_HISTORY_READBACK",
            "result":"PASS","source_sha":os.environ["GITHUB_SHA"],"historical_source_sha":expected["source_sha"],
            **provenance,"cases":verified,"response_type":"ephemeral",
            "historical_only":True,"live_runtime_bound":False,"browser_qualified":False,
            "model_inference_performed":False,"execution_submitted":False,"production_authorized":False},f,sort_keys=True)
        if os.environ.get("V3_MM_HISTORY_CAPTURE")=="1" and (enterprise or campaign):
            # Explicitly publish a historical readback in the disposable LAB channel.
            # This is not a live slash-command response or a new Core action.
            for c in expected["cases"]:
                message="**Historical Enterprise LAB — verified ChatOps readback**\n\n"+c["mattermost"]["text"]
                post,_=call("POST","/posts",{"channel_id":binding["channel_id"],"message":message})
                assert post["channel_id"]==binding["channel_id"] and post["message"]==message
                readback,_=call("GET","/posts/"+post["id"])
                assert readback["message"]==message and readback["channel_id"]==binding["channel_id"]
            print("Native historical channel publication verified (not ephemeral browser command)")
        print("Native Mattermost measured historical dossiers readback PASS")
        raise SystemExit(0)
    if os.environ.get("V3_MM_E12")=="1":
        assert os.environ.get("MM_LAB_BACKEND_MODE")=="real" and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
        with open(os.path.join(os.environ["MM_LAB_BINDING_DIR"],"expected.json")) as f: expected=json.load(f)
        assert expected["source_sha"]==os.environ["GITHUB_SHA"] and len(expected["cases"])==16
        verified=[]
        for c in expected["cases"]:
            r,_=call("POST","/commands/execute",{"channel_id":binding["channel_id"],"team_id":binding["team_id"],"command":"/aiops incident "+c["run_id"]})
            assert r["response_type"]=="ephemeral"
            text=r["text"]
            assert all(x in text for x in ("MODELED LAB",c["run_id"],c["incident_id"],c["scenario_id"],"UNKNOWN","DENY"))
            assert "MOCK BACKEND" not in text and all(e["evidence_id"] in text and e["payload_hash"] in text for e in c["evidence"])
            verified.append({"run_id":c["run_id"],"incident_id":c["incident_id"],"scenario_id":c["scenario_id"],
                             "evidence":c["evidence"],"response_sha256":hashlib.sha256(text.encode()).hexdigest()})
        assert len({c["run_id"] for c in verified})==16
        fd=os.open(os.environ["MM_LAB_PROOF_FILE"],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f: json.dump({"classification":"V3_E12_NATIVE_MATTERMOST_READBACK","result":"PASS",
            "source_sha":expected["source_sha"],"cases":verified,"response_type":"ephemeral","model_inference_qualified":False,
            "production_authorized":False,"operational_decision":"DENY"},f,sort_keys=True)
        print("Native Mattermost E12 16-case ephemeral readback PASS")
        raise SystemExit(0)
    result,_=call("POST","/commands/execute",{"channel_id":binding["channel_id"],"team_id":binding["team_id"],"command":"/aiops incident"})
    assert result["response_type"]=="ephemeral",result
    assert all(x in result["text"] for x in ("UNKNOWN","DENY"))
    if os.environ.get("MM_LAB_BACKEND_MODE","mock")=="real":
        with open(os.path.join(os.environ["MM_LAB_BINDING_DIR"],"expected.json")) as f:
            expected=json.load(f)
        assert "MOCK BACKEND" not in result["text"]
        assert expected["incident_id"] in result["text"] and expected["run_id"] in result["text"]
        assert expected["sources"] and all(e["evidence_id"] in result["text"] and e["payload_hash"] in result["text"] for e in expected["sources"])
    else:
        assert "MOCK BACKEND" in result["text"]
    proof=os.environ.get("MM_LAB_PROOF_FILE")
    if proof:
        if os.environ.get("MM_LAB_BACKEND_MODE")!="real" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
            raise ValueError("real disposable proof only")
        data={"classification":"V3_NATIVE_MATTERMOST_CANONICAL_CHATOPS","result":"PASS",
              "source_sha":os.environ["GITHUB_SHA"],"run_id":expected["run_id"],
              "incident_id":expected["incident_id"],"evidence_count":len(expected["sources"]),
              "response_sha256":hashlib.sha256(result["text"].encode()).hexdigest(),
              "response_type":"ephemeral","operational_decision":"DENY",
              "production_authorized":False,"model_inference_qualified":False,
              **({"evidence_refs":expected["sources"],"dynamic_ingestion_bound":True} if os.environ.get("V3_SHARED_DYNAMIC_BINDING")=="1" else {})}
        fd=os.open(proof,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f: json.dump(data,f,sort_keys=True)
    print("Native slash command response verified")
    raise SystemExit(0)
password=secrets.token_urlsafe(24)+"Aa1!"
user={"email":"operator@example.invalid","username":"laboperator","password":password}
call("POST","/users",user)
me,headers=call("POST","/users/login",{"login_id":user["email"],"password":password})
token=headers["Token"]
team,_=call("POST","/teams",{"name":"aiops-lab","display_name":"AIOPS synthetic lab","type":"O"})
channel,_=call("POST","/channels",{"team_id":team["id"],"name":"incident-lab","display_name":"Incident lab","type":"O"})
url=os.environ["MM_LAB_COMMAND_URL"]
if not re.fullmatch(r"http://[a-z0-9-]+:[0-9]+/api/v1/mattermost/command",url):
    raise ValueError("invalid lab callback")
command,_=call("POST","/commands",{"team_id":team["id"],"trigger":"aiops","method":"P","url":url,"display_name":"AIOPS lab"})
# Callback receiver must be configured with the generated command token and channel.
# Emit only to a caller-owned 0600 file, never stdout.
path=os.environ["MM_LAB_BINDING_FILE"]
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,"w") as f:
    json.dump({"token":command["token"],"channel_id":channel["id"],"team_id":team["id"],"auth":token},f)
login=os.environ.get("MM_LAB_BROWSER_LOGIN_FILE")
if login:
    if os.environ.get("MM_LAB_BACKEND_MODE")!="real" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("disposable browser login only")
    fd=os.open(login,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f: json.dump({"login_id":user["email"],"password":password},f)
print("Native Mattermost user/team/channel/command created")
