"""Install only the canonical synthetic Twin inventory into the named rootless LAB."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from dgx_gamma_trial import CONTAINER, require
from enterprise_context import CHILD, Graph, P, ROOT

POSTGRES = "v3-lab-enterprise-postgres-1"
SEED_SHA = "8ab639e499579cd32e8abed995d1896a04b9ed6170318e8ed8a0fc381b056504"
ANCHORS = {ROOT, CHILD, P+"COMPANY", P+"DB-PAY", P+"STORAGE-PAR"}
LINK = (P+"DB-PAY", P+"STORAGE-PAR", "requires")


def inventory(docker):
    # Read through GAMMA's own Twin relay, not a second topology source.
    raw = json.loads(docker("exec", CONTAINER, "python", "-B", "-c",
        "import sys,json;sys.path.insert(0,'/lab/vertical');from lab_context import get;"
        "print(json.dumps(get(18111,'/api/twin/graph')))"))
    ids = [n["node_id"] for n in raw["nodes"]
           if n["node_id"] in (ROOT, CHILD) or n["node_id"].startswith(P)]
    missing = ANCHORS.difference(ids)
    print("Twin nodes", len(ids), "missing", sorted(missing), flush=True)
    require(len(ids) <= 100, "Twin exceeds 100 synthetic nodes; no automatic deletion")
    require(len(ids) == len(set(ids)), "duplicate Twin identifiers")
    if not missing:
        return LINK in Graph(raw).edges
    return False


def transaction(path):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SEED_SHA, "unexpected LAB seed revision")
    seed = raw.decode().split("INSERT INTO aiops.twin_nodes", 1)[1]
    sql = "INSERT INTO aiops.twin_nodes"+seed.rsplit("COMMIT;", 1)[0]
    nodes = re.findall(r"\('(NODE-CI-[A-Z0-9-]+)','([a-z_]+)'", sql)
    edges = re.findall(r"\('(EDGE-CI-[A-Z0-9-]+)','(NODE-CI-[A-Z0-9-]+)','(NODE-CI-[A-Z0-9-]+)','([a-z_]+)'", sql)
    require(len(nodes)==34 and len(edges)==51, "unexpected Twin seed shape")
    # Only the pinned static tuples above reach SQL. No values from HTTP.
    def tuples(rows):
        return ",".join("('"+"','".join(row)+"')" for row in rows)
    return f"""BEGIN;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='15s';
LOCK TABLE aiops.twin_nodes, aiops.twin_edges IN SHARE ROW EXCLUSIVE MODE;
{sql}
DO $lab$
BEGIN
 IF (SELECT count(*) FROM aiops.twin_nodes WHERE node_id IN ('NODE-CI-ROOT','NODE-CI-CHILD')
     OR node_id LIKE 'NODE-CI-ENT-%') > 100 THEN
   RAISE EXCEPTION 'LAB Twin capacity exceeded';
 END IF;
 IF EXISTS (SELECT * FROM (VALUES {tuples(nodes)}) AS v(id,kind)
            EXCEPT SELECT node_id::text,type::text FROM aiops.twin_nodes)
 OR EXISTS (SELECT * FROM (VALUES {tuples(edges)}) AS v(id,src,dst,rel)
            EXCEPT SELECT edge_id::text,source_id::text,target_id::text,relation_type::text
                   FROM aiops.twin_edges) THEN
   RAISE EXCEPTION 'LAB Twin identity conflict';
 END IF;
END;
$lab$;
COMMIT;
"""


def integrate(docker, inspect):
    gamma = inspect(CONTAINER)
    require((gamma["Config"]["Labels"] or {}).get("aiops.gamma.dgx.revision")
            and "AIOPS_V3_GAMMA_CONTAINER_LAB=1" in gamma["Config"]["Env"], "DGX LAB required")
    if inventory(docker):
        return
    db = inspect(POSTGRES)
    labels = db["Config"]["Labels"] or {}
    require(db["State"]["Running"] and labels.get("com.docker.compose.project")=="v3-lab-enterprise"
            and labels.get("com.docker.compose.service")=="postgres", "unexpected LAB database")
    sql = transaction(Path(__file__).resolve().parents[1]/"kit"/"poc-seed.sql")
    subprocess.run(["docker","--context","rootless","exec","-i",db["Id"],"psql",
                    "-X","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops"],
                   input=sql, text=True, check=True)
    require(inventory(docker), "Twin still incomplete after commit; inspect the Twin database binding")
