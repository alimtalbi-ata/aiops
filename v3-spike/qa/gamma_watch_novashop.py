"""One explicitly selected local NovaShop LAB replica. No metrics from the load balancer."""
import argparse
from decimal import Decimal
import hashlib
import http.client
import json
import re
import time
from pathlib import Path
from gamma_watch_rates import HERE, OBJECT, METRICS, require, sample, submit

NAME="shop_media_requests_total"
RESULTS=("ok","missing","error")


def get(port,path):
    require(type(port) is int and 1024<=port<=65535, "port local invalide")
    require(path in ("/metrics","/healthz","/api/media/products/1/image.png",
                     "/api/media/products/1/absent.png"),"chemin non autorisé")
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=6)
    try:
        conn.request("GET",path,headers={"Connection":"close"})
        res=conn.getresponse()
        data=res.read(1048577)
        require(len(data)<=1048576,"réponse trop grande")
        return res.status,data
    finally:
        conn.close()


def parse(text):
    counters={}
    boot=None
    for line in text.splitlines():
        if line.startswith("process_start_time_seconds "):
            require(boot is None,"date de démarrage en double")
            boot=line.split()[1]
            require(re.fullmatch(r"[0-9.]+(?:e[+-]?\d+)?",boot) and Decimal(boot).is_finite()
                    and Decimal(boot)>0,"date de démarrage invalide")
        if not line.startswith(NAME):
            continue
        m=re.fullmatch(NAME+r'\{([^{}]+)\}\s+(\d+(?:\.\d+)?(?:e[+-]?\d{1,2})?)',line)
        require(m is not None,"compteur média illisible")
        labels=m[1].split(",")
        require(len(labels)==2 and all(re.fullmatch(r'(kind|result)="[a-z]+"',x) for x in labels),"labels invalides")
        fields=dict(x.replace('"','').split("=") for x in labels)
        key=(fields.get("kind"),fields.get("result"))
        n=Decimal(m[2])
        require(key[0] in ("image","video","text") and key[1] in RESULTS and key not in counters
                and 0<=n<2**53 and n==n.to_integral_value(),"série ambiguë")
        counters[key]=int(n)
    require(boot is not None and len(counters)==9,"aucun compteur média initialisé")
    return boot,{".".join(k):v for k,v in counters.items()}


def capture(port):
    def replica():
        status,body=get(port,"/healthz")
        require(status==200,"API NovaShop indisponible")
        name=json.loads(body).get("instance")
        require(isinstance(name,str) and re.fullmatch(r"[a-zA-Z0-9._-]{1,100}",name),"instance invalide")
        return name
    name=replica()
    code,raw=get(port,"/metrics")
    require(code==200,"métriques indisponibles")
    boot,series=parse(raw.decode("utf8"))
    require(name==replica(),"réplique modifiée")
    instance=hashlib.sha256((name+"|"+boot).encode()).hexdigest()[:32]
    return dict(instance=instance,at=int(time.time()),series=series)


def point(s):
    total=sum(s["series"].values())
    failures=sum(v for k,v in s["series"].items() if not k.endswith(".ok"))
    return s["instance"],s["at"],(total,failures)


def review(root,state,prev,cur):
    require(all(cur["series"].get(k,-1)>=v for k,v in prev["series"].items()),"compteur perdu ou réinitialisé")
    sig=sample(OBJECT,"NovaShop-media",point(prev),point(cur))
    diffs={k:v-prev["series"].get(k,0) for k,v in cur["series"].items()}
    counts={tag:sum(v for k,v in diffs.items() if k.endswith("."+tag)) for tag in RESULTS}
    if sig is None:
        return dict(state="NO_ACTIVITY",guide=None,action_authorized=False,production_authorized=False,worker_submissions=0)
    result=submit(root,state,sig,resource=OBJECT,metric=METRICS[OBJECT])
    row,=result["rows"]
    if row["state"]!="GUIDE":
        advice="Vérifier la continuité des mesures avant de conclure."
    elif counts["error"]:
        advice="Comparer les erreurs par type de média avec les journaux de la passerelle S3 et les délais de lecture."
    else:
        advice="Vérifier la présence des clés demandées dans le compartiment et leurs références dans le catalogue NovaShop."
    return dict(**result,counts=counts,control=advice)


def follow(root,port,state,number):
    require(1<=number<=720 and state.suffix==".sqlite" and not state.is_symlink(),"paramètres LAB invalides")
    prev=capture(port)
    for _ in range(number):
        time.sleep(5.1)
        cur=capture(port)
        print(json.dumps(review(root,state,prev,cur),ensure_ascii=False),flush=True)
        prev=cur


if __name__=="__main__":
    p=argparse.ArgumentParser(description="Lecture locale d’une réplique NovaShop du LAB")
    p.add_argument("--port-api-lab",required=True,type=int)
    p.add_argument("--etat",required=True,type=Path)
    p.add_argument("--nombre",default=12,type=int)
    args=p.parse_args()
    root=HERE if (HERE/"suivre.cjs").exists() else Path.cwd()
    follow(root,args.port_api_lab,args.etat,args.nombre)
