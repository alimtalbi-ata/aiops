"""Read-only HTTP exercises against the private disposable Compose stack."""
import json
import sys
import time
import tempfile
from pathlib import Path
from gamma_watch_novashop import HERE, get, capture, parse, review, require, RESULTS


def checks():
    prefix="process_start_time_seconds 1.700124e+09\n"
    lines=[f'shop_media_requests_total{{kind="{kind}",result="{result}"}} 0.0'
           for kind in ("image","video","text") for result in RESULTS]
    ok=prefix+"\n".join(lines)
    require(len(parse(ok)[1])==9,"labels")
    for bad in [ok+"\n"+lines[0],ok.replace("0.0","-1"),ok.replace("0.0","0.1"),
                ok.replace("missing","unknown"),ok.replace(prefix,""),prefix+"\n".join(lines[:-1])]:
        try:
            parse(bad)
        except ValueError:
            continue
        raise AssertionError("invalid series accepted")
    print("NOVASHOP_INPUT_PASS 6 refus")


def run(root,port):
    states=[]
    previous=capture(port)
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/"shop.sqlite"
        for count,expected in [(0,"NORMAL"),(4,"GUIDE"),(0,"RETURN")]:
            start=time.monotonic()
            statuses=[]
            for k in range(10):
                missing=k<count
                key="absent.png" if missing else "image.png"
                status,data=get(port,"/api/media/products/1/"+key)
                require(status==(404 if missing else 200),"status mismatch")
                if not missing:
                    require(data.startswith(b"\x89PNG\r\n\x1a\n"),"image missing")
                statuses.append(status)
            time.sleep(max(0,5.2-(time.monotonic()-start)))
            current=capture(port)
            result=review(root,db,previous,current)
            row,=result["rows"]
            require(row["state"]==expected and row["values"]==[10*count] and
                    result["counts"]==dict(ok=10-count,missing=count,error=0),"counter mismatch")
            if count:
                require(row["citations"]==["t1","t2"] and row["guide"] and
                        review(root,None,previous,current)["rows"][0]["state"]=="MISSING_BEFORE","wrong baseline")
            states.append(dict(previous=previous,current=current,statuses=statuses,result=result))
            previous=current
    doc=(root/"GAMMA-Supervision-P061.html").read_text(encoding="utf-8")
    rev=json.loads(doc.split('id="data">')[1].split('</script>')[0])["revision"]
    report=dict(revision=rev,windows=states,environment="LAB",action_authorized=False,production_authorized=False,
                worker_submissions=0,root_cause="UNKNOWN")
    raw=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)
    (root/"novashop.json").write_text(raw,encoding="utf-8")
    template=(HERE/"gamma_watch_novashop.html").read_text(encoding="utf-8")
    (root/"GAMMA-Console-P065.html").write_text(template.replace("/*DATA*/",raw.replace("<","\\u003c")),encoding="utf-8")
    print("NOVASHOP_S3_PASS 30 HTTP 26 OK 4 missing 0 error NORMAL GUIDE RETURN")


if __name__=="__main__":
    checks()
    if len(sys.argv)>1:
        run(Path(sys.argv[1]).resolve(),int(sys.argv[2]))
