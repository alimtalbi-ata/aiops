"""Read-only native psql display evidence for the exact two owned E17 Runs."""
import csv
import hashlib
import io
import re
from named_e17_native_readback import digest, pins, require, sql_query, validate_sql

HEADER=["run_id","status","version","evidence_count","policy_state","policy_decision"]
FILE="postgres-e17-runs.csv"
RECEIPT="named-postgres-console.json"

def expected_rows(native):
    rows=[]
    for run in sorted(native["runs"],key=lambda row:row["run_id"]):
        rid=run["run_id"]
        policy,=[row for row in native["policy"] if row["run_id"]==rid]
        rows.append([rid,run["status"],str(run["version"]),
                     str(sum(row["run_id"]==rid for row in native["evidence"])),
                     policy["state"],policy["decision"]])
    return rows

def statement(p):
    original=sql_query(p)
    start="BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
    end=";\nCOMMIT;"
    require(original.startswith(start) and original.endswith(end),"foreign SQL contract")
    body=original[len(start):-len(end)]
    require(body.startswith("SELECT json_build_object("),"native projection shape")
    return start+"WITH snapshot(data) AS ("+body+""")
SELECT r->>'run_id' AS run_id,r->>'status' AS status,r->>'version' AS version,
       (SELECT count(*) FROM json_array_elements(data->'evidence') e
        WHERE e->>'run_id'=r->>'run_id') AS evidence_count,
       g->>'state' AS policy_state,g->>'decision' AS policy_decision
FROM snapshot,
     LATERAL json_array_elements(data->'runs') r,
     LATERAL json_array_elements(data->'policy') g
WHERE g->>'run_id'=r->>'run_id'
ORDER BY r->>'run_id';
COMMIT;"""

def validate(raw,native):
    require(type(raw) is bytes and 0<len(raw)<=4096,"bounded native psql output")
    rows=list(csv.reader(io.StringIO(raw.decode("ascii")),strict=True))
    require(rows==[HEADER,*expected_rows(native)],"native psql table differs from qualified snapshot")
    return rows[1:]

def capture(run,root,source,episode,report,native,db_image,emit):
    p=pins(episode,report)
    validate_sql(native,p)
    require(re.fullmatch(r"[a-f0-9]{40}",source)
            and re.fullmatch(r"sha256:[a-f0-9]{64}",db_image),"native DB pins")
    raw=run("exec","-T","postgres","psql","-X","-q","--csv","-v","ON_ERROR_STOP=1",
            "-U","aiops","-d","aiops",data=statement(p).encode(),timeout=30)
    rows=validate(raw,native)
    with (root/FILE).open("xb") as f:f.write(raw)
    emit(RECEIPT,{"classification":"V3_E17_NATIVE_POSTGRES_CONSOLE",
                  "source_sha":source,"run_id":p["run_id"],"comparison_run_id":p["comparison_run_id"],
                  "snapshot_sha256":digest(native),"postgres_image_id":db_image,
                  "file":FILE,"sha256":hashlib.sha256(raw).hexdigest(),
                  "columns":HEADER,"rows":rows,"read_only":True,
                  "native_psql":True,"production_authorized":False,"result":"PASS"})
