"""Check the exact signed E17 source boundary offline; no auth or runtime action."""
from argparse import ArgumentParser
import ast
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import re

SOURCE = "b812ad4b412b55571aadc262c4fdd3e6d490e252"
GAMMA = "v3-spike/kit/gamma-container.py"
HTTP_DEMO = "v3-spike/vertical/http_demo.py"
OPERATOR = "v3-spike/vertical/e17_operator_http.py"
SCOPED = "v3-spike/vertical/e17_scoped_submission.py"
BROWSER = "v3-spike/kit/e17_live_operator_browser.py"
FILES = (GAMMA, HTTP_DEMO, OPERATOR, SCOPED, BROWSER)
PINS = {'v3-spike/kit/gamma-container.py': '423ca6ddd1e3ae3e6e08689884ca3ce1edebf1734251ff7165ec4c826a235cb2', 'v3-spike/vertical/http_demo.py': '662ba7328b56cfea2b0ebd448768da370a9a8c58e8822e5447c2f96b20675292', 'v3-spike/vertical/e17_operator_http.py': '8282845ca490f197c5d8c1850ecda6d00b1517b8675fdf6d50d824060af03d43', 'v3-spike/vertical/e17_scoped_submission.py': '161d89c16c953e7be4aee24dfdd9a07c6db3da3a27225e2b61c6193dee8de1a9', 'v3-spike/kit/e17_live_operator_browser.py': '538cbf29296dda347ce5dbe096332f180a97e6985cb7067aa021e842f9bdcb26'}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def fn(tree, name):
    node, = [x for x in ast.walk(tree) if isinstance(x, ast.FunctionDef) and x.name == name]
    return node


def audit(files):
    parsed = {p:ast.parse(files[p]) for p in FILES}
    calls = [node for node in ast.walk(parsed[GAMMA]) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == "server"]
    require(len(calls)==3 and all(k.arg not in ("e17_operator",None) for c in calls for k in c.keywords),
            "packaged server topology changed; review, do not infer approval")
    require(any(k.arg=="container_lab" and isinstance(k.value,ast.Constant) and k.value.value is True
                for c in calls for k in c.keywords), "standard container binding changed")
    server = fn(parsed[HTTP_DEMO],"server")
    guard, = [x for x in server.body if isinstance(x,ast.If) and ast.unparse(x.test)=="e17_operator is not None"]
    require(any(isinstance(x,ast.If) and {"container_lab","collector_guard","port"}<=
                {v.id for v in ast.walk(x.test) if isinstance(v,ast.Name)}
                and any(isinstance(y,ast.Raise) for y in x.body) for x in guard.body),
            "isolated E17 restriction changed; review")
    browser_decide = fn(parsed[BROWSER],"_decide")
    require(any(isinstance(x,ast.Constant) and x.value=="SIMULATE_ONLY" for x in ast.walk(browser_decide)),
            "browser expectation changed; review")
    method = fn(parsed[SCOPED],"decide")
    require([a.arg for a in method.args.args]==["self","run_id","request_id","approved"],
            "operator identity parameter changed; review")
    # Execute only the early-denial paths of the two exact pure dispatch functions.
    # No server is created, no request body consumed, and no scoped service attached.
    module = ast.Module(body=[fn(parsed[OPERATOR],"dispatch"),fn(parsed[OPERATOR],"dispatch_read")],type_ignores=[])
    prefix="/api/v1/e17/operator/"
    scope={"json":json,"re":re,"PREFIX":prefix,"ROUTES":{prefix+n:None for n in ("request","decide","submit")}}
    exec(compile(module,OPERATOR,"exec"),scope)
    cases=[("dispatch",cmd) for cmd in ("request","decide","submit")]
    cases.append(("dispatch_read","availability?run_id=RUN-"+16*"A"))
    for entry, path in cases:
        out=[]
        handler=SimpleNamespace(path=prefix+path,reply=lambda code,raw:out.append((code,json.loads(raw))))
        require(scope[entry](handler,None) is True and out==[(404,{"state":"UNKNOWN",
               "operational_decision":"DENY","production_authorized":False})], "unconfigured route did not fail closed")
    return {"source_sha":SOURCE,"packaged_server_calls_without_e17_service":len(calls),
            "unconfigured_routes_deny_404":len(cases),"browser_approval":"SIMULATE_ONLY",
            "operator_authenticated":False,"runtime_qualified":False,"production_authorized":False}


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path,help="read-only snapshot of the exact signed producer source")
    args=p.parse_args()
    files={n:(args.source/n).read_bytes() for n in FILES}
    hashes={n:sha256(raw).hexdigest() for n,raw in files.items()}
    require(hashes==PINS, "source bytes do not match the reviewed producer")
    result=audit(files)
    result["source_file_sha256"]=hashes
    print(json.dumps(result,sort_keys=True))
