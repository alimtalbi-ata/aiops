import hashlib,hmac,json,os,re
from fastapi import FastAPI,Header,HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel,Field
from shared.db import db
from shared.ids import new
app=FastAPI(title='ACME Evidence Service',version='2.0.0')
class In(BaseModel):source:str;external_id:str|None=None;observed_at:str|None=None;claim:str;confidence:float=Field(ge=0,le=1);provenance:dict={};payload:dict={}
@app.get('/health')
def health():return {'status':'ok','component':'evidence','append_only':True}
@app.get('/api/evidence')
def search(source:str|None=None,run_id:str|None=None,limit:int=100):
    with db() as c:
        if run_id:r=c.execute("select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload from aiops.evidence where provenance->>'run_id'=%s order by known_at desc limit %s",(run_id,min(limit,500))).fetchall()
        elif source:r=c.execute("select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload from aiops.evidence where source=%s order by known_at desc limit %s",(source,min(limit,500))).fetchall()
        else:r=c.execute("select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload from aiops.evidence order by known_at desc limit %s",(min(limit,500),)).fetchall()
    k=['evidence_id','source','external_id','observed_at','known_at','claim','confidence','provenance','payload_hash','payload'];return {'items':[dict(zip(k,x)) for x in r]}
@app.post('/api/evidence')
def create(x:In):
    payload=json.dumps(x.payload,sort_keys=True,separators=(',',':')); h=hashlib.sha256(payload.encode()).hexdigest()
    with db() as c:
        dup=c.execute('select evidence_id from aiops.evidence where payload_hash=%s and source=%s',(h,x.source)).fetchone()
        if dup:return {'evidence_id':dup[0],'payload_hash':h,'deduplicated':True}
        eid=new('EVD');c.execute('insert into aiops.evidence(evidence_id,source,external_id,observed_at,claim,confidence,provenance,payload_hash,payload) values(%s,%s,%s,%s,%s,%s,%s,%s,%s)',(eid,x.source,x.external_id,x.observed_at,x.claim,x.confidence,json.dumps(x.provenance),h,json.dumps(x.payload)))
    return {'evidence_id':eid,'payload_hash':h,'synthetic':bool(x.provenance.get('synthetic',False))}
@app.get('/api/evidence/{eid}')
def get(eid:str):
    with db() as c:r=c.execute('select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload from aiops.evidence where evidence_id=%s',(eid,)).fetchone()
    if not r:raise HTTPException(404,'evidence not found')
    k=['evidence_id','source','external_id','observed_at','known_at','claim','confidence','provenance','payload_hash','payload'];return dict(zip(k,r))

@app.get("/internal/evidence/e32-cache/{rid}", include_in_schema=False)
def read_e32_cache_evidence(rid:str, authorization:str|None=Header(default=None)):
    """Fixed, read-only view over the three synthetic E32 cache signals."""
    headers={"Cache-Control":"no-store"}
    if os.getenv("AIOPS_V3_E32_POLICY_READBACK")!="1":
        raise HTTPException(404,"e32_readback_unavailable",headers=headers)
    secret=os.getenv("AIOPS_INTERNAL_TOKEN","")
    if not 32<=len(secret)<=256 or not secret.isascii() or any(not 33<=ord(c)<=126 for c in secret):
        raise HTTPException(503,"e32_readback_unavailable",headers=headers)
    supplied=authorization or ""
    if not supplied.isascii() or not hmac.compare_digest(supplied,"Bearer "+secret):
        raise HTTPException(401,"e32_readback_unavailable",headers=headers)
    if re.fullmatch(r"RUN-[A-F0-9]{16}",rid) is None:
        raise HTTPException(422,"e32_readback_unavailable",headers=headers)
    with db() as c:
        rows=c.execute(
            "select evidence_id,source,provenance,payload_hash,payload "
            "from aiops.evidence where provenance->>'run_id'=%s order by evidence_id limit 4",
            (rid,)).fetchall()
    if len(rows)!=3:
        raise HTTPException(409,"e32_readback_unavailable",headers=headers)
    items=[]
    for eid,source,provenance,payload_hash,payload in rows:
        try:
            sig=payload["signal"]
            if (source!="v3-synthetic-ingestion" or provenance["synthetic"] is not True
                    or provenance["run_id"]!=rid or payload["run_id"]!=rid
                    or payload["resource"]!="NODE-CI-ENT-CACHE-PAY"
                    or sig["enterprise"]["asset_id"]!="NODE-CI-ENT-CACHE-PAY"
                    or sig["source"] not in ("event:lab-dependency-preaction","event:lab-dependency-preaction-review")):
                raise ValueError("foreign readback")
        except (KeyError,TypeError,ValueError):
            raise HTTPException(409,"e32_readback_unavailable",headers=headers) from None
        items.append({"evidence_id":eid,"source":source,
                      "provenance":{"synthetic":True,"run_id":rid},
                      "payload_hash":payload_hash,"payload":payload})
    return JSONResponse({"items":items},headers=headers)




@app.get('/metrics')
def metrics():
    with db() as c:
        count=c.execute('select count(*) from aiops.evidence').fetchone()[0]
    return PlainTextResponse(f'aiops_evidence_total {count}\n', media_type='text/plain; version=0.0.4')


@app.get(
    "/internal/evidence/e36/{rid}/{eid}",
    include_in_schema=False
)
def read_e36_evidence(
    rid: str,
    eid: str,
    offset: int = 0,
    limit: int = 16384,
    authorization: str | None = Header(default=None)
):
    """Opt-in synthetic LAB readback, never operational authority."""
    import base64

    headers = {"Cache-Control": "no-store"}

    def deny(status):
        raise HTTPException(
            status,
            "e36_readback_unavailable",
            headers=headers
        )

    if os.getenv("AIOPS_V3_E36_EVIDENCE_READBACK") != "1":
        deny(404)

    secret = os.getenv("AIOPS_INTERNAL_TOKEN", "")
    if (
        not 32 <= len(secret) <= 256
        or not secret.isascii()
        or any(not 33 <= ord(c) <= 126 for c in secret)
    ):
        deny(503)

    supplied = authorization or ""
    if not supplied.isascii() or not hmac.compare_digest(
        supplied, "Bearer " + secret
    ):
        deny(401)

    if (
        re.fullmatch(r"RUN-[A-F0-9]{16}", rid) is None
        or re.fullmatch(r"EVD-[A-F0-9]{16}", eid) is None
        or not 0 <= offset <= 10485760
        or not 1 <= limit <= 16384
    ):
        deny(422)

    with db() as c:
        row = c.execute(
            "select provenance,payload_hash,payload "
            "from aiops.evidence "
            "where evidence_id=%s "
            "and provenance->>'run_id'=%s",
            (eid, rid)
        ).fetchone()

    if row is None:
        deny(404)

    provenance, expected_hash, payload = row

    if (
        not isinstance(provenance, dict)
        or provenance.get("synthetic") is not True
        or provenance.get("run_id") != rid
        or not isinstance(payload, dict)
        or not isinstance(expected_hash, str)
        or re.fullmatch(r"[a-f0-9]{64}", expected_hash) is None
    ):
        deny(409)

    try:
        raw = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False
        ).encode("utf-8")
    except (ValueError, TypeError, RecursionError):
        deny(409)

    if len(raw) > 10485760:
        deny(413)

    actual_hash = hashlib.sha256(raw).hexdigest()

    if not hmac.compare_digest(actual_hash, expected_hash):
        deny(409)

    if offset > len(raw):
        deny(416)

    chunk = raw[offset:offset + limit]
    end = offset + len(chunk)

    return JSONResponse({
        "classification": "SYNTHETIC_E36_READBACK",
        "run_id": rid,
        "evidence_id": eid,
        "payload_hash": actual_hash,
        "total_bytes": len(raw),
        "offset": offset,
        "next_offset": end if end < len(raw) else None,
        "chunk_base64": base64.b64encode(chunk).decode("ascii"),
        "complete": end == len(raw),
        "operational_decision": "DENY",
        "production_authorized": False
    }, headers=headers)
