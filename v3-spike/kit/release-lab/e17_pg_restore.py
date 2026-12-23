"""Check actual E17 LAB application schema restore before disposable runtime teardown.

Called only from guarded rootless E17 harness. Not a general backup utility.
Temporal and collector authority are not restored by this check.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time

TABLES = {
    "runs", "run_events", "evidence", "gates", "twin_nodes", "twin_edges",
    "scenarios", "command_receipts", "twin_facts", "incidents", "observations",
    "changes", "impact_assessments", "scenario_steps", "run_stage_state",
    "api_audit", "execution_receipts",
}
WRITERS = ("gamma", "worker", "core", "twin", "evidence", "policy")
MAX_BYTES = 32 * 1024**2


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


ENTERPRISE_TABLES = TABLES | {"e17_lab_ownership", "e17_lab_decision_grants", "e17_lab_read_grants"}


def snapshot(query, *, named_enterprise=False):
    tables = set(query("SELECT tablename FROM pg_tables WHERE schemaname='aiops' ORDER BY tablename;").decode().splitlines())
    require(tables == (ENTERPRISE_TABLES if named_enterprise else TABLES), "unexpected LAB application tables")
    result = {}
    total = 0
    for table in sorted(tables):
        require(re.fullmatch(r"[a-z_][a-z0-9_]*", table), "invalid table identifier")
        raw = query('SELECT to_jsonb(t)::text FROM aiops.'+table+' t ORDER BY to_jsonb(t)::text COLLATE "C";')
        count = int(query("SELECT count(*) FROM aiops."+table+";"))
        total += len(raw)
        require(total <= MAX_BYTES and len(raw.splitlines()) == count, "invalid LAB snapshot")
        result[table] = {"rows": count, "sha256": sha(raw)}
    metadata = query("""
SELECT jsonb_build_object(
 'columns',(SELECT jsonb_agg(to_jsonb(c) ORDER BY table_name,ordinal_position)
 FROM (SELECT table_name,column_name,ordinal_position,data_type,udt_name,is_nullable,column_default
 FROM information_schema.columns WHERE table_schema='aiops') c),
 'constraints',(SELECT jsonb_agg(to_jsonb(c) ORDER BY rel, name)
 FROM (SELECT conrelid::regclass::text rel,conname name,pg_get_constraintdef(oid) definition
 FROM pg_constraint WHERE connamespace='aiops'::regnamespace) c),
 'indexes',(SELECT jsonb_agg(to_jsonb(i) ORDER BY tablename,indexname)
 FROM (SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='aiops') i)
)::text;
""")
    require(bool(metadata) and len(metadata) <= MAX_BYTES, "invalid schema projection")
    return {"tables": result, "schema_sha256": sha(metadata)}


def verify_business_policy(query, campaign):
    """Read actual API-produced rows, never write fixtures or infer from counts."""
    require(campaign["classification"]=="V3_GUARDED_E17_TWO_EPISODE_CAMPAIGN"
            and campaign["result"]=="PASS" and campaign["production_authorized"] is False
            and len(campaign["episodes"])==2, "invalid business campaign")
    verified=[]
    for ep in campaign["episodes"]:
        receipt=ep["ingestion_policy_audit"]
        rid=ep["workflow_id"]
        iid=receipt["incident_id"]
        gid,aid=receipt["gate_id"],receipt["audit_id"]
        require(all(isinstance(v,str) and re.fullmatch(pattern,v) for v,pattern in (
            (rid,r"RUN-[A-F0-9]{16}"),(iid,r"INC-CI-INGEST-[a-f0-9]{32}"),
            (gid,r"GATE-[A-F0-9]{16}"),(aid,r"AUD-[A-F0-9]{16}"))),
            "invalid business identity")
        refs=receipt["evidence_sha256"]
        require(type(refs) is dict and 1<=len(refs)<=20
                and all(re.fullmatch(r"EVD-[A-F0-9]{16}",e)
                        and isinstance(h,str) and re.fullmatch(r"[a-f0-9]{64}",h)
                        for e,h in refs.items()),"invalid business Evidence")
        original=ep["verification"]["original_evidence"]
        require(len(original)==len(refs) and
                {e["evidence_id"]:e["payload_hash"] for e in original}==refs,
                "business Evidence differs from Verify")
        record={k:v for k,v in receipt.items() if k not in ("audit_id","record_sha256")}
        require(receipt["run_id"]==rid
                and record["classification"]=="V3_SYNTHETIC_INGESTION_POLICY_AUDIT"
                and record["policy_response"]["state"]=="PASS"
                and record["policy_response"]["decision"]=="SIMULATE"
                and record["production_authorized"] is False
                and record["hitl_approval_verified"] is False
                and hashlib.sha256(json.dumps(record,sort_keys=True,separators=(",",":")).encode()).hexdigest()
                    ==receipt["record_sha256"],"invalid business receipt")
        record["record_sha256"]=receipt["record_sha256"]
        run=json.loads(query("SELECT coalesce(json_agg(json_build_array(incident_id,mode,scenario_id)),'[]')::text FROM aiops.runs WHERE run_id='"+rid+"';"))
        require(run==[[iid,"DEMO","CI-INGEST"]],"business Run mismatch")
        gates=json.loads(query("SELECT coalesce(json_agg(json_build_array(gate_id,state,decision,evidence_ids,reason)),'[]')::text FROM aiops.gates WHERE run_id='"+rid+"' AND stage='POLICY';"))
        require(gates==[[gid,"PASS","SIMULATE",sorted(refs),record["policy_response"]["reason"]]],"business Gate mismatch")
        audits=json.loads(query("SELECT coalesce(json_agg(json_build_array(audit_id,request_id,actor,method,status_code,payload)),'[]')::text FROM aiops.api_audit WHERE path='/api/runs/"+rid+"/gates';"))
        require(audits==[[aid,gid,"internal-synthetic-policy","POST",200,record]],"business Audit mismatch")
        evidence=json.loads(query("SELECT coalesce(json_object_agg(evidence_id,payload_hash),'{}')::text FROM aiops.evidence WHERE payload->>'run_id'='"+rid+"' AND payload->>'incident_id'='"+iid+"' AND provenance->>'run_id'='"+rid+"' AND source='v3-synthetic-ingestion';"))
        require(evidence==refs,"business Evidence persistence mismatch")
        verified.append({"run_id":rid,"incident_id":iid,"gate_id":gid,"audit_id":aid,
                         "record_sha256":receipt["record_sha256"],"evidence_sha256":refs})
    for key in ("run_id","incident_id","gate_id","audit_id","record_sha256"):
        require(len({v[key] for v in verified})==2,"reused business identity")
    require(not set(verified[0]["evidence_sha256"]) & set(verified[1]["evidence_sha256"]),
            "cross-episode Evidence reuse")
    return verified



# Executed inside the digest-pinned Core container; no host port or HTTP proxy.
_REPLAY_HTTP = """
import json, os, re, sys, urllib.request, urllib.error
request = json.load(sys.stdin)
assert re.fullmatch(r"RUN-[A-F0-9]{16}", request["run_id"])
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
headers = {"Content-Type": "application/json", "Accept": "application/json"}
if request["authenticated"]:
    headers["Authorization"] = "Bearer " + os.environ["AIOPS_INTERNAL_TOKEN"]
url = "http://127.0.0.1:810/api/runs/" + request["run_id"] + "/gates"
req = urllib.request.Request(url, data=json.dumps(request["body"], allow_nan=False).encode(),
                             headers=headers, method="POST")
try:
    response = opener.open(req, timeout=8)
except urllib.error.HTTPError as error:
    response = error
with response:
    raw = response.read(65537)
    assert len(raw) <= 65536
    print(json.dumps({"status": response.status, "body": json.loads(raw)}, sort_keys=True))
"""


def prove_policy_replay(docker, root, bom, project, cid, source, envfile,
                        query, baseline, campaign, network_id):
    """Actual API replay on restored PostgreSQL, never on the original source."""
    require(len(campaign["episodes"]) == 2, "two business episodes required")
    core_ref = bom["images"]["core"]["reference"]
    require(re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/core@sha256:[a-f0-9]{64}", core_ref),
            "wrong Core image")
    network = project + "-restore-replay"
    core_name = network + "-core"
    require(core_name not in docker("container", "ls", "-a", "--format", "{{.Names}}").decode().splitlines(),
            "replay Core exists")
    info = json.loads(docker("network", "inspect", network_id))[0]
    require(info["Internal"] is True and info["Name"] == network and set(info["Containers"]) == {cid},
            "restore network is not exclusive")
    require(json.loads(docker("inspect", "--type", "container", source))[0]["State"]["Running"] is False,
            "source running before replay")
    password = dict(line.split("=", 1) for line in envfile.read_text().splitlines())["POSTGRES_PASSWORD"]
    require(re.fullmatch(r"[a-f0-9]{48}", password), "invalid ephemeral database identity")
    core_env = root / "e17-restore-replay-core.env"
    fd = os.open(core_env, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as out:
        out.write("DATABASE_URL=postgresql://aiops:" + password + "@restored-pg:5432/aiops\n"
                  "AIOPS_INTERNAL_TOKEN=" + secrets.token_hex(32) + "\n"
                  "POLICY_URL=http://unavailable-policy.invalid:813\n"
                  "WORKER_URL=http://unavailable-worker.invalid:815\n")
    core_id = None
    results = []
    def inspect_container(identity):
        return json.loads(docker("inspect", "--type", "container", identity))[0]
    def check_network():
        info = json.loads(docker("network", "inspect", network_id))[0]
        require(info["Internal"] is True and set(info["Containers"]) == {cid, core_id},
                "unexpected replay network membership")
        for identity in (cid, core_id):
            item = inspect_container(identity)
            require(not item["HostConfig"]["PortBindings"]
                    and set(item["NetworkSettings"]["Networks"]) == {network},
                    "replay service not confined")
        require(inspect_container(source)["State"]["Running"] is False,
                "original database started during replay")
    try:
        core_id = docker("create", "--pull", "never", "--network", network_id, "--name", core_name,
                         "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                         "--env-file", str(core_env), core_ref).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{64}", core_id), "invalid replay Core identity")
        require(inspect_container(core_id)["Image"] == bom["images"]["core"]["engine_image_id"],
                "replay Core image mismatch")
        docker("start", core_id)
        for _ in range(45):
            try:
                docker("exec", core_id, "python", "-c",
                       "import urllib.request; urllib.request.urlopen('http://127.0.0.1:810/health',timeout=2).read()",
                       timeout=5)
                break
            except ValueError:
                time.sleep(1)
        else:
            raise ValueError("restored Core not ready")
        check_network()
        require(snapshot(query) == baseline, "Core startup mutated restored database")
        receipts = [ep["ingestion_policy_audit"] for ep in campaign["episodes"]]
        def call(label, receipt, body, expected_status, authenticated=True):
            raw = docker("exec", "-i", core_id, "python", "-c", _REPLAY_HTTP,
                         data=json.dumps({"run_id": receipt["run_id"], "body": body,
                                          "authenticated": authenticated}).encode(), timeout=20)
            reply = json.loads(raw)
            require(reply["status"] == expected_status, "unexpected replay HTTP status: " + label)
            if expected_status == 200:
                require(json.dumps(reply["body"], sort_keys=True, separators=(",", ":")) ==
                        json.dumps(receipt, sort_keys=True, separators=(",", ":")),
                        "restored API receipt changed")
            require(snapshot(query) == baseline, "replay mutated restored database: " + label)
            check_network()
            results.append({"case": label, "run_id": receipt["run_id"], "status": expected_status,
                            "snapshot_unchanged": True, "receipt_exact": expected_status == 200})
        for i, receipt in enumerate(receipts):
            ids = sorted(receipt["evidence_sha256"])
            foreign = sorted(receipts[1-i]["evidence_sha256"])[0]
            body = {"stage": "POLICY", "evidence_ids": ids}
            call("exact", receipt, body, 200)
            call("permutation", receipt, {"stage": "POLICY", "evidence_ids": list(reversed(ids))}, 200)
            call("foreign_evidence", receipt, {"stage": "POLICY", "evidence_ids": [foreign]}, 422)
            call("duplicate_evidence", receipt, {"stage": "POLICY", "evidence_ids": [ids[0], ids[0]]}, 422)
            call("missing_evidence", receipt, {"stage": "POLICY", "evidence_ids": ["EVD-0000000000000000"]}, 422)
            call("client_decision", receipt, {**body, "decision": "ALLOW"}, 422)
            call("missing_auth", receipt, body, 401, False)
            call("exact_after_negatives", receipt, body, 200)
    finally:
        try:
            if core_id and re.fullmatch(r"[a-f0-9]{64}", core_id):
                docker("rm", "-f", core_id)
        finally:
            core_env.unlink()
    require(snapshot(query) == baseline, "replay teardown changed restored database")
    require(inspect_container(source)["State"]["Running"] is False, "original database resumed")
    return {"classification": "V3_E17_RESTORED_POLICY_API_REPLAY", "result": "PASS",
            "source_sha": bom["source_sha"], "cases": results, "source_stopped": True,
            "core_image": core_ref, "policy_service_present": False, "worker_present": False,
            "restored_snapshot_unchanged": True, "collector_nonce_replay": "NOT_RUN",
            "atomic_multistore_recovery": False, "production_authorized": False}


def prove(docker, compose, root, bom, project, *, business_campaign=None, named_context=None):
    named = named_context is not None
    if named:
        from named_e17_recovery_gate import admit, admit_daemon
        require(business_campaign is None, "mixed recovery profiles")
        admit(root, project, bom, named_context["cold"])
        admit_daemon(docker, named_context["cold"])
    else:
        require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("V3_PG_RESTORE_CHECK")=="1" and os.getuid()!=0
            and root==Path("/tmp/aiops-v3-rootless-ci")
            and root.resolve()==root and project=="v3-e17-pinned-runtime-ci"
            and bom["production_authorized"] is False, "disposable E17 restore only")
    ref = bom["images"]["postgres"]["reference"]
    require(re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/postgres@sha256:[a-f0-9]{64}",ref), "wrong PostgreSQL image")
    # Stop writers after all E17 and browser proofs have completed. This is a
    # quiesced application DB check, not an atomic multi-store backup.
    if named:
        services = compose("config", "--services").decode().splitlines()
        require("postgres" in services and set(WRITERS).issubset(services),
                "incomplete named service inventory")
        stopped = sorted(set(services) - {"postgres", "temporal", "temporal-postgres"})
        compose("stop", *stopped)
        for service in stopped:
            for identity in compose("ps", "-a", "-q", service).decode().splitlines():
                require(re.fullmatch(r"[a-f0-9]{12,64}", identity), "invalid writer identity")
                require(json.loads(docker("inspect", "--type", "container", identity))[0]["State"]["Running"] is False,
                        "named writer still running")
    else:
        compose("stop", *WRITERS)
    source = compose("ps","-q","postgres").decode().strip()
    require(re.fullmatch(r"[a-f0-9]{12,64}",source),"missing source database")
    psql_args = ("psql","-X","-qAt","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops")
    def source_query(sql):
        return compose("exec","-T","postgres",*psql_args,data=("SET TIME ZONE 'UTC';\n"+sql).encode())
    before = snapshot(source_query, named_enterprise=named)
    # E17 explicitly does not qualify the full business stages. In particular,
    # an empty gates table is legitimate and must be preserved, not populated
    # artificially. Bind the actual E17 runs and evidence instead of assuming
    # every stage table contains a row.
    print(json.dumps({"classification":"V3_E17_PG_SOURCE_CARDINALITY",
                      "rows":{t:r["rows"] for t,r in before["tables"].items()},
                      "production_authorized":False},sort_keys=True),flush=True)
    if named:
        from named_e17_pg_readback import verify as verify_named
        from named_e17_native_readback import pins
        ctx = named_context
        p = pins(ctx["episode"], ctx["report"])
        refs = {row["evidence_id"]: row["payload_hash"] for rows in p["refs"].values() for row in rows}
        def verify_e17(query):
            return verify_named(query, ctx["episode"], ctx["report"], ctx["native"], ctx["core_readback"])
        change_before = verify_e17(source_query)
    else:
        report=json.loads((root/"temporal-e17-product.json").read_text())
        require(report["result"]=="PASS" and report["production_authorized"] is False,
                "invalid E17 proof")
        original=report["workflow_id"]
        comparison=report["verification"]["comparison_run_id"]
        require(original!=comparison and all(re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
                for rid in (original,comparison)), "invalid run identities")
        refs={}
        for role in ("original_evidence","comparison_evidence"):
            group=report["verification"][role]
            require(isinstance(group,list) and 1<=len(group)<=20,"missing verified evidence")
            for item in group:
                eid,h=item["evidence_id"],item["payload_hash"]
                require(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",eid) and re.fullmatch(r"[a-f0-9]{64}",h)
                        and eid not in refs,"invalid or duplicate evidence identity")
                refs[eid]=h
        def verify_e17(query):
            ids=json.loads(query("SELECT coalesce(json_agg(run_id ORDER BY run_id),'[]')::text FROM aiops.runs WHERE run_id IN ('"+original+"','"+comparison+"');"))
            require(ids==sorted((original,comparison)),"missing E17 run identity")
            evidence=json.loads(query("SELECT coalesce(json_object_agg(evidence_id,payload_hash),'{}')::text FROM aiops.evidence WHERE evidence_id IN ("+
                                      ",".join("'"+eid+"'" for eid in sorted(refs))+");"))
            require(evidence==refs,"E17 evidence identity or digest mismatch")
        verify_e17(source_query)
        # The verifier is part of the signed, exact runtime support inventory.
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from poc_restore_verified_change import verify as verify_change
        expected_change=json.loads((root/"temporal-e17-core-change.json").read_text())
        require(expected_change["original_run_id"]==original and expected_change["comparison_run_id"]==comparison
                and expected_change["worker"]["action_receipt_sha256"]==report["action_receipt_sha256"],
                "unbound E17 change receipt")
        change_before=verify_change(source_query,expected_change)
    business_before=None
    if business_campaign is not None:
        require(business_campaign.get("source_sha")==bom["source_sha"],"business campaign SHA mismatch")
        business_before=verify_business_policy(source_query,business_campaign)
    dump = compose("exec","-T","postgres","pg_dump","-Fc","--schema=aiops",
                   "--no-owner","--no-privileges","-U","aiops","-d","aiops")
    require(0<len(dump)<=MAX_BYTES,"invalid application dump")
    expected = sha(dump)
    compose("stop","postgres")
    state = json.loads(docker("inspect","--type","container",source))[0]
    require(state["State"]["Running"] is False,"source database still running")
    name = project+"-restore-pg"
    volume = name+"-data"
    require(name not in docker("container","ls","-a","--format","{{.Names}}").decode().splitlines()
            and volume not in docker("volume","ls","--format","{{.Name}}").decode().splitlines(),"restore destination exists")
    envfile = root/"e17-restore-pg.env"
    fd=os.open(envfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:
        f.write("POSTGRES_USER=aiops\nPOSTGRES_DB=aiops\nPOSTGRES_PASSWORD="+secrets.token_hex(24)+"\n")
    created_volume=False
    cid=None
    network_id=None
    try:
        docker("volume","create","--label","com.docker.compose.project="+project,volume)
        created_volume=True
        network_args = ["--network", "none"]
        if business_campaign is not None:
            network = project + "-restore-replay"
            require(network not in docker("network", "ls", "--format", "{{.Name}}").decode().splitlines(),
                    "restore network exists")
            network_id = docker("network", "create", "--internal", "--label",
                                "com.docker.compose.project=" + project, network).decode().strip()
            require(re.fullmatch(r"[a-f0-9]{64}", network_id), "invalid restore network")
            network_args = ["--network", network_id, "--network-alias", "restored-pg"]
        cid=docker("run","-d","--pull","never",*network_args,"--name",name,
                   "--env-file",str(envfile),"--mount",f"type=volume,source={volume},target=/var/lib/postgresql/data",
                   ref).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{64}",cid) and not cid.startswith(source),"destination identity invalid")
        info=json.loads(docker("inspect","--type","container",cid))[0]
        require(info["Image"]==bom["images"]["postgres"]["engine_image_id"]
                and not info["HostConfig"]["PortBindings"],"unsafe restore container")
        if network_id is None:
            require(info["HostConfig"]["NetworkMode"]=="none", "restore network must be none")
        else:
            net = json.loads(docker("network", "inspect", network_id))[0]
            require(net["Internal"] is True and set(net["Containers"]) == {cid}
                    and set(info["NetworkSettings"]["Networks"]) == {network}, "unsafe restore network")
        for _ in range(60):
            try:
                docker("exec",cid,"pg_isready","-h","127.0.0.1","-U","aiops","-d","aiops",timeout=5)
                break
            except (ValueError, RuntimeError):
                time.sleep(1)
        else:
            raise ValueError("destination database not ready")
        def dest_query(sql):
            return docker("exec","-i",cid,*psql_args,data=("SET TIME ZONE 'UTC';\n"+sql).encode())
        def restore(raw, expected_sha):
            require(0<len(raw)<=MAX_BYTES and sha(raw)==expected_sha,"backup digest mismatch")
            require(dest_query("SELECT count(*) FROM pg_namespace WHERE nspname='aiops';").strip()==b"0",
                    "restore destination not empty")
            docker("exec","-i",cid,"pg_restore","--exit-on-error","--single-transaction","--no-owner",
                   "--no-privileges","-U","aiops","-d","aiops",data=raw)
        try:
            restore(dump,"sha256:"+"0"*64)
        except ValueError as exc:
            require(str(exc)=="backup digest mismatch","wrong digest rejection failure")
        else:
            raise ValueError("wrong digest accepted")
        restore(dump,expected)
        after=snapshot(dest_query, named_enterprise=named)
        if named:
            require(verify_e17(dest_query)==change_before,"restored named identity mismatch")
        else:
            verify_e17(dest_query)
            require(verify_change(dest_query,expected_change)==change_before,"restored change identity mismatch")
        if business_before is not None:
            require(verify_business_policy(dest_query,business_campaign)==business_before,
                    "restored business identity mismatch")
        require(before==after,"application schema or rows differ")
        try:
            restore(dump,expected)
        except ValueError as exc:
            require(str(exc)=="restore destination not empty","overwrite rejection failure")
        else:
            raise ValueError("existing restore destination accepted")
        require(snapshot(dest_query, named_enterprise=named)==after,"overwrite refusal mutated state")
        policy_replay = None
        if business_campaign is not None:
            policy_replay = prove_policy_replay(docker, root, bom, project, cid, source, envfile,
                                                dest_query, after, business_campaign, network_id)
        receipt={"classification":"V3_E17_APPLICATION_PG_RESTORE","result":"PASS",
                 "source_sha":bom["source_sha"],"backup_sha256":expected,"backup_bytes":len(dump),
                 "source_stopped":True,"writers_stopped":True,"distinct_volume":True,
                 "wrong_digest_refused":True,"overwrite_refused":True,"e17_runs_verified":2,
                 "e17_evidence_refs_verified":len(refs),"snapshot":after,"verified_change":change_before,
                 "tables":len(after["tables"]),"rows":sum(x["rows"] for x in after["tables"].values()),
                 "temporal_restore":"NOT_RUN","collector_authority_restore":"NOT_RUN",
                 "same_daemon":True,"production_authorized":False}
        filename="e17-application-pg-restore.json"
        if named:
            filename="named-e17-application-pg-restore.json"
            receipt.update(classification="V3_NAMED_E17_APPLICATION_PG_RESTORE",
                           named_readback=receipt.pop("verified_change"),
                           atomic_multistore_recovery=False, destination_api="NOT_RUN")
        if business_before is not None:
            filename="e17-business-pg-restore.json"
            receipt.update(classification="V3_E17_BUSINESS_PG_RESTORE",
                           business_policy_audit="PASS",business_runs=business_before,
                           restored_policy_api_replay=policy_replay,
                           hitl_restore="NOT_RUN",atomic_multistore_recovery=False)
    finally:
        try:
            if cid and re.fullmatch(r"[a-f0-9]{64}",cid):
                docker("rm","-f",cid)
        finally:
            try:
                if created_volume:
                    docker("volume","rm",volume)
            finally:
                try:
                    if network_id and re.fullmatch(r"[a-f0-9]{64}", network_id):
                        docker("network", "rm", network_id)
                finally:
                    envfile.unlink()
    # A PASS receipt must not survive a failed teardown.
    with (root/filename).open("x") as out:
        out.write(json.dumps(receipt,sort_keys=True)+"\n")
    print(json.dumps(receipt,sort_keys=True),flush=True)
