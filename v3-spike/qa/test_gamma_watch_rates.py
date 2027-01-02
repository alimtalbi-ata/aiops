"""One real Linux delta when available, local file reads, and controlled threshold tests."""
import json
import sys
import tempfile
import time
from pathlib import Path
from gamma_watch_rates import CPU, OBJECT, HERE, METRICS, delta, require, sample, snapshot, object_snapshot, submit


def send(root,state,signal,asset):
    r=submit(root,state,signal,resource=asset,metric=METRICS[asset])
    return r["rows"][0]


def validate(path):
    counter=0
    def reject(f):
        nonlocal counter
        try:
            f()
        except ValueError:
            counter+=1
            return
        raise AssertionError("invalid input accepted")
    require(delta(OBJECT,(0,0),(0,0)) is None,"idle")
    require(delta(CPU,(0,)*8,(1,1,1,2,1,1,1,2))==(5,10),"CPU accounting")
    reject(lambda:delta(CPU,(0,)*8,(True,)*8))
    reject(lambda:delta(OBJECT,(10,1),(9,2)))
    reject(lambda:delta(OBJECT,(10,1),(11,3)))
    reject(lambda:sample(OBJECT,"x",("A",1,(0,0)),("B",6,(2,0))))
    reject(lambda:sample(OBJECT,"x",("A",1,(0,0)),("A",41,(2,0))))
    template=dict(environment="LAB",resource=OBJECT,instance="A",requests=10,errors=1,at=100,production_authorized=False)
    for patch in [dict(at=89),dict(at=101),dict(environment="PROD"),dict(resource=CPU),
                  dict(production_authorized=True),dict(errors=12),dict(requests=True)]:
        path.write_text(json.dumps({**template,**patch}))
        reject(lambda:object_snapshot(path,100))
    path.write_text('{"at":100,'+json.dumps(template)[1:])
    reject(lambda:object_snapshot(path,100))
    return counter


def measured(root,folder):
    cpu=sys.platform.startswith("linux") and Path("/proc/stat").exists()
    export=folder/"counter.json"
    good=folder/"available"
    good.write_bytes(b"LAB")
    totals=[0,0]
    def publish():
        d=dict(environment="LAB",resource=OBJECT,instance="reader",requests=totals[0],errors=totals[1],
               at=int(time.time()),production_authorized=False)
        stage=folder/"pending"
        stage.write_text(json.dumps(d))
        stage.replace(export)
        return snapshot(OBJECT,export)
    start=snapshot(CPU,None) if cpu else None
    earlier=publish()
    proof={"cpu":None,"object":[]}
    for faults in [0,4]:
        for i in range(20):
            totals[0]+=1
            try:
                (folder/"absent" if i<faults else good).read_bytes()
            except FileNotFoundError:
                totals[1]+=1
        time.sleep(5.1)
        later=publish()
        if start:
            stop=snapshot(CPU,None)
            signal=sample(CPU,"local-proc",start,stop)
            require(signal is not None,"no CPU ticks")
            row=send(root,folder/"cpu.sqlite",signal,CPU)
            busy,total=delta(CPU,start[2],stop[2])
            proof["cpu"]=dict(busy=busy,total=total,percent=row["values"][0],state=row["state"])
            start=None
        signal=sample(OBJECT,str(export),earlier,later)
        row=send(root,folder/"object.sqlite",signal,OBJECT)
        require(row["state"]==("GUIDE" if faults else "NORMAL"),"unexpected object state")
        proof["object"].append(dict(errors=faults,requests=20,at=signal["at"],state=row["state"],percent=row["values"][0]))
        earlier=later
    return proof


def trial(root,folder,asset,index,n):
    def record(values):
        return ("case"+str(index),1700000000+5*len(history),values)
    history=[]
    history.append(record((0,)*8 if asset==CPU else (0,0)))
    key=asset+str(index)
    rows=[]
    for j in range(n+1):
        percent=(20 if j==0 else 90+j%7) if asset==CPU else (0 if j==0 else 10+5*(j%3))
        diff=(percent,0,0,100-percent,0,0,0,0) if asset==CPU else (100,percent)
        history.append(record(tuple(x+y for x,y in zip(history[-1][2],diff))))
        signal=sample(asset,key,*history[-2:])
        warm=send(root,folder/(key+".sqlite"),signal,asset)
        cold=send(root,folder/(key+"-cold.sqlite"),signal,asset) if j else None
        if not j:
            require(warm["state"]=="NORMAL","reference")
        else:
            require(warm["state"]=="GUIDE" and warm["citations"]==["t1","t"+str(j+1)] and
                    cold["state"]=="MISSING_BEFORE" and cold["guide"] is None,"comparison")
        rows.append(dict(numerator=percent,denominator=100,at=signal["at"],state=warm["state"],
                         guide=warm["guide"],cold=cold and cold["state"],citations=warm["citations"]))
    return dict(asset=asset,metric=METRICS[asset],rows=rows)


def main(root):
    doc=(root/"GAMMA-Supervision-P061.html").read_text(encoding="utf-8")
    rev=json.loads(doc.split('id="data">')[1].split('</script>')[0])["revision"]
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        rejected=validate(folder/"invalid")
        live=measured(root,folder)
        trials=[trial(root,folder,asset,i,n) for asset,counts in [(CPU,[6,8,4]),(OBJECT,[5,10,3])]
                for i,n in enumerate(counts)]
    report=dict(revision=rev,environment="LAB",worker_submissions=0,production_authorized=False,
                action_authorized=False,measured=live,rejected=rejected,trials=trials)
    if len(sys.argv)>1:
        raw=json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)
        (root/"rates.json").write_text(raw,encoding="utf-8")
        page=(HERE/"gamma_watch_rates.html").read_text(encoding="utf-8")
        (root/"GAMMA-Mesures-P064.html").write_text(page.replace("/*DATA*/",raw.replace("<","\\u003c")),encoding="utf-8")
    print("MESURES_OK",rejected,"refus, 36 comparaisons",live)


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else HERE)
