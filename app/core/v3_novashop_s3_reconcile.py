"""Internal NovaShop E34 transaction. Not mounted as an HTTP or operator route."""
from copy import deepcopy
import json
from uuid import uuid4

from shared.novashop_s3_closure import ROLES, build_plan
from shared.novashop_s3_contract import digest, match as matches, require

SOURCE = "novashop-s3-live-preaction"


def _event(conn, rid, seq, stage, kind, status, evidence, data, key):
    conn.execute(
        """INSERT INTO aiops.run_events(event_id,run_id,sequence,stage,event_type,status,evidence_ids,payload,event_key)
           VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s)""",
        ("EVT-"+uuid4().hex, rid, seq, stage, kind, status, json.dumps(evidence), json.dumps(data), key))


def _locked_original(conn, rid, iid, run):
    rows = conn.execute(
        """SELECT evidence_id, external_id, provenance, payload_hash, payload
           FROM aiops.evidence WHERE source=%s AND provenance->>'run_id'=%s
           ORDER BY evidence_id LIMIT 4 FOR SHARE""", (SOURCE, rid)).fetchall()
    return _original_from_rows(rows, rid, iid, run)


def _original_from_rows(rows, rid, iid, run):
    require(len(rows)==3)
    by_role={}
    for eid, external, prov, sha, payload in rows:
        role=payload["observation_role"]
        require(role in ROLES and role not in by_role and prov=={"run_id":rid,"synthetic":True}
                and type(payload) is dict and set(payload)=={"run_id","incident_id","observation_role","observation"}
                and payload["run_id"]==rid and payload["incident_id"]==iid and digest(payload)==sha)
        by_role[role]=(eid, external, sha, payload["observation"])
    require(set(by_role)==set(ROLES))
    fault=by_role["FAULT"][3]["observation_sha256"]
    refs=[]; observations={}
    for role in ROLES:
        eid, external, sha, obs=by_role[role]
        require(external=="e34-"+fault[:32]+"-"+role.lower())
        refs.append({"evidence_id":eid,"payload_hash":sha,"run_id":rid,"incident_id":iid,"observation_role":role})
        observations[role]=obs
    return {"run":run,"evidence":refs,"observations":observations}


def _record_closure(conn, rid, expected_version, *, read_owner, expected_oci_image,
                    installation_sha256, confirm_runtime, admit_database, expected_plan=None):
    """Server-private core transaction, with no default permission.

    The caller must own the prevalidated connection and provide in-process
    readers for the live installation. The only caller currently is
    the disposable CI adapter. Never accept caller/ZIP receipts or expose
    this helper directly to an HTTP request.
    """
    require(conn.autocommit is True and matches(rid,r"RUN-[A-F0-9]{16}")
            and type(expected_version) is int and 1<=expected_version<2**31-2
            and matches(expected_oci_image,r"127\.0\.0\.1:15080/aiops-v3/nova-s3@sha256:[a-f0-9]{64}")
            and matches(installation_sha256,r"[a-f0-9]{64}")
            and all(callable(f) for f in (read_owner,confirm_runtime,admit_database)))
    reviewed=deepcopy(expected_plan)
    require(reviewed is None or type(reviewed) is dict)
    require(admit_database(conn) is True and confirm_runtime()==installation_sha256)
    first=deepcopy(read_owner()); second=deepcopy(read_owner())
    require(type(first) is tuple and len(first)==4 and type(second) is tuple
            and len(second)==4 and all(type(x) is dict for x in (*first,*second))
            and digest(first)==digest(second))
    with conn.transaction():
        require(admit_database(conn) is True)
        row=conn.execute(
            "SELECT incident_id,mode,scenario_id,status,version FROM aiops.runs WHERE run_id=%s FOR UPDATE",
            (rid,)).fetchone()
        require(row is not None)
        iid,mode,scenario,status,version=row
        require(matches(iid,r"INC-CI-INGEST-[a-f0-9]{32}") and mode=="DEMO" and scenario=="CI-INGEST")
        incident=conn.execute(
            "SELECT source,synthetic,external_id,payload FROM aiops.incidents WHERE incident_id=%s FOR SHARE",
            (iid,)).fetchone()
        require(incident is not None)
        origin,synthetic,external,payload=incident
        require(origin=="v3-synthetic-ingestion" and synthetic is True and "INC-"+external==iid
                and payload["classification"]=="SYNTHETIC_INGESTION" and
                matches(payload["batch_sha256"],r"[a-f0-9]{64}") and iid=="INC-CI-INGEST-"+payload["batch_sha256"][:32])
        run={"run_id":rid,"incident_id":iid,"mode":mode,"scenario_id":scenario,"status":"CREATED"}
        canonical={**run,"version":expected_version,"synthetic":True,"production_authorized":False}
        original=_locked_original(conn,rid,iid,run)
        plan=build_plan(canonical,original,*first,expected_oci_image=expected_oci_image)
        # Compare the reviewed plan against the actual locked Run and Evidence.
        # A mismatch must abort before either event or the Run is written.
        require(reviewed is None or plan==reviewed)
        terminal=plan["proposed_transitions"][-1]
        key=digest([plan["idempotency_key"], installation_sha256])
        event_key="e34-closure:"+key
        require(confirm_runtime()==installation_sha256)
        recorded={**plan,"classification":"NOVASHOP_E34_PRIVATE_CLOSURE_RECORDED","core_write_performed":True,
                  "installation_sha256":installation_sha256,
                  "requires_live_installation_binding":True,"idempotency_key":"E34-RECONCILE-"+key,
                  "final_version":expected_version+2,"terminal_status":terminal,"canonical_batch_sha256":payload["batch_sha256"]}
        old=conn.execute(
            "SELECT payload FROM aiops.run_events WHERE run_id=%s AND event_key=%s",
            (rid,event_key)).fetchone()
        if old is not None:
            require(old[0]==recorded and status==terminal and version==recorded["final_version"])
            return {**recorded,"idempotent":True}
        require(status=="CREATED" and version==expected_version)
        seq=conn.execute("SELECT coalesce(max(sequence),0) FROM aiops.run_events WHERE run_id=%s",(rid,)).fetchone()[0]
        ids=[e["evidence_id"] for e in original["evidence"]]
        _event(conn,rid,seq+1,"RUN","STATE_TRANSITION","RUNNING",ids,{"scope":"E34_QA"},event_key+":start")
        _event(conn,rid,seq+2,"RECONCILE","E34_TERMINAL_RECONCILED",terminal,ids,recorded,event_key)
        require(conn.execute(
            """UPDATE aiops.runs SET status=%s,version=%s,started_at=coalesce(started_at,now()),
               completed_at=case when %s='RESOLVED' then now() else null end
               WHERE run_id=%s AND status='CREATED' AND version=%s""",
            (terminal,recorded["final_version"],terminal,rid,expected_version)).rowcount==1)
        return {**recorded,"idempotent":False}
