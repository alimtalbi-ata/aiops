"""Bounded synthetic topology generator; not a runtime or action authority."""
import random
from enterprise_context import Graph, P, ROOT, CHILD, digest

def generate(seed, sites=2, apps_per_site=3):
    if type(seed) is not int or type(sites) is not int or type(apps_per_site) is not int:
        raise ValueError("integer configuration required")
    if not 1 <= sites <= 5 or not 1 <= apps_per_site <= 8:
        raise ValueError("configuration outside bounded profile")
    if 3 + sites*(6+3*apps_per_site)>100:
        raise ValueError("canonical graph capacity exceeded")
    rng=random.Random(seed)
    nodes=[]; edges=[]
    def node(i,t,site):
        nodes.append(dict(node_id=i,type=t,name=i,site=site))
        return i
    def edge(a,b,r):
        edges.append(dict(source_id=a,target_id=b,relation_type=r))
    node(ROOT,"service","LAB"); node(CHILD,"service","LAB")
    company=node(P+"COMPANY","enterprise","LAB")
    networks=[]
    for s in range(sites):
        site="SITE-%02d"%s
        location=node(P+site,"site",site)
        infra=node(P+site+"-INFRA","infrastructure",site)
        edge(company,location,"contains"); edge(location,infra,"contains")
        net=node(P+site+"-NET","network",site)
        networks.append(net)
        compute=node(P+site+"-COMPUTE","compute",site)
        storage=node(P+site+"-STORAGE","storage",site)
        host=node(P+site+"-HOST","asset",site)
        edge(host,compute,"requires")
        for asset in (net,compute,storage,host): edge(infra,asset,"contains")
        edge(compute,net,"requires")
        for a in range(apps_per_site):
            key=P+site+"-APP-%02d"%a
            app=node(key,"application",site)
            db=node(key+"-DB","database",site)
            group=node(key+"-GROUP","user_group",site)
            edge(infra,db,"contains")
            edge(app,host,"depends_on")
            edge(app,db,"requires"); edge(db,storage,"requires")
            edge(group,app,"uses")
    # A seeded WAN tree varies inter-site dependencies without cycles.
    for i in range(1,len(networks)):
        edge(networks[i],networks[rng.randrange(i)],"requires")
    nodes.sort(key=lambda n:n["node_id"])
    edges.sort(key=lambda e:(e["source_id"],e["target_id"],e["relation_type"]))
    raw={"nodes":nodes,"edges":edges}
    Graph(raw)
    return {"classification":"SYNTHETIC_REFERENCE_ONLY","seed":seed,
            "graph":raw,"sha256":digest(raw),"production_authorized":False,
            "operational_decision":"DENY"}
