from pathlib import Path
import base64, re, sys
s=Path("operator-guide.js").read_text()
s=s[s.index("// Only reviewed LAB snapshots"):]
s=s[:s.index(' const toolbar=')]+s[s.index(' document.body.insertAdjacentHTML'):]
s=s.replace('<dialog id="wall"', '<div id="wall"').replace('</dialog>', '</div>').replace('<button id="wall-close" autofocus>Fermer &nbsp; ×</button>','')
s=s.replace('wall.showModal();','')
s=s[:s.index(' $("wall-open").onclick')]+s[s.index(' $("wall-grafana").onclick'):]
entry='vcenterView(true,1);vcWalk(true);' if sys.argv[2:]==['--vcenter'] else 'linkOpen(0);'
if sys.argv[2:]==['--parcours']:entry='gdOpen("payment");'
if sys.argv[2:]==['--incidents']:entry='linkOpen(0);wall.dataset.journal="yes";'
guided=sys.argv[2:3]==["--dossiers"]
if guided and len(sys.argv)!=4:
 raise ValueError("--dossiers requiert le ZIP native-relay")
if len(sys.argv)==4 and sys.argv[2] in ("--relays","--dossiers"):
 # Only the reviewed, synthetic GLPI / Mattermost capture run may enter this export.
 import hashlib, json, zipfile, io
 raw=Path(sys.argv[3]).read_bytes()
 if hashlib.sha256(raw).hexdigest()!="b65b522aba1d02f3589472c6b2fa2369b64f4411bd2f9a8e877be017ae843aae":
  raise ValueError("Archive attendue · GAMMA native-relay 53028036321")
 cases=json.loads(Path("copilot/incidents.json").read_text())
 snapshots={}
 relays={}
 with zipfile.ZipFile(io.BytesIO(raw)) as archive:
  for key,c in cases.items():
   r=json.loads(archive.read("relay-"+key+".json"))
   if (r["ticket"],r["run"],r["evidence"],r["source"])!=(int(key),c["run"],c["evidence"],"Mattermost"):
    raise ValueError("Liaison de ticket incorrecte")
   relays[key]={field:r[field] for field in ("channel","decision")}
   rows=[]
   for prefix,title,note in [
    ("01-glpi","GLPI · Demande",c["alert"]+" Le brouillon reste dans cet onglet."),
    ("canal","Mattermost · Canal",r["channel"]+" · Cinq messages de démonstration. "+c["question"]),
    ("02-mattermost","Mattermost · Reprise","Le relecteur retrouve la demande sans le brouillon GLPI. Le motif reste privé."),
    ("audit-mattermost","Mattermost · Avis IA","Lecture des mesures archivées. "+c["scope"]+" La cause reste inconnue."),
    ("03-glpi-retour","GLPI · Retour",r["decision"]+" dans Mattermost. Le ticket reste ouvert et les messages sont inchangés."),
    ("decision","GLPI · Relecture","Après rechargement, la session retrouve la décision sans le motif. Aucune action réelle.")]:
    data=archive.read(prefix+"-"+key+".png")
    rows.append([title,"data:image/png;base64,"+base64.b64encode(data).decode(),note])
   snapshots[key]=rows
 if guided:
  entry='linkOpen(0);wall.dataset.journal="yes";'
  pins=Path("http_demo.py").read_text()
  for key,c in cases.items():
   assets={}
   c["relay"]=relays[key]
   for name,(title,image,note) in zip(("request","channel","resume","audit","return","readback"),snapshots[key]):
    assets[name]=dict(title=title,image=image,note=note,source="CI 53028036321")
   for name,stem,title,note in [
     ("ticket","glpi-s3","GLPI · Réception",c["alert"]),
     ("grafana","gamma-s3","Grafana · Signal",c["scope"]),
     ("journal","journal","GLPI · Suivis privés","Les sept suivis du LAB précèdent votre exercice. Le ticket historique reste ouvert.")]:
    f=Path("demo-shots")/(stem+"-"+key+".png")
    data=f.read_bytes()
    if '"/'+str(f)+'": "'+hashlib.sha256(data).hexdigest()+'"' not in pins:
     raise ValueError("Capture non vérifiée "+str(f))
    assets[name]=dict(title=title,image="data:image/png;base64,"+base64.b64encode(data).decode(),
                      note=note,source="Capture LAB · "+f.name)
   for phase,title,note in [("during","CLI · Lectures S3",c["alert"]),
      ("after","Santé · Lectures S3","Mesures historiques, sans lien causal avec la simulation. "+c["criteria"]+".")]:
    assets[phase]=dict(title=title,note=note,source="CI 49044515561 · "+c["file"])
   c["assets"]=assets
 else:
  anchor='  const replayScreens='
  if s.count(anchor)!=1:raise ValueError("Guide incompatible")
  s=s[:s.index(anchor)]+anchor+'keep?[]:'+json.dumps(snapshots,ensure_ascii=False).replace('<','\\u003c')+'[tickets[k][0]];\n'+s[s.index('  let replaying=false,previous=step;'):]
  s=s.replace('(k===0?"52860786763":"52863946075")','"53028036321"')
  s=s.replace('  showSteps(step);','  showSteps(step);if(!keep) $("link-relay").click();')
  entry='linkOpen(0);'
s=s.replace('})();',' open(0);'+entry+'\n})();')
assert s.count('open(0);')==1
def uri(f,mime):return 'data:'+mime+';base64,'+base64.b64encode(Path(f).read_bytes()).decode()
for f in Path("demo-shots").glob("*.png"):
 if "/"+str(f) in s:s=s.replace("/"+str(f),uri(f,"image/png"))
for f in Path("noc").glob("*.json"):
 s=s.replace('download href="/'+str(f)+'"','download="'+f.name+'" href="'+uri(f,'application/json')+'"')
assert s.count('data:application/json;base64,')==9
assert 'wall-from' not in s.replace('#wall-from','') and 'wall-open' not in s.replace('#wall-open','')
s='const $=id=>document.getElementById(id);\n'+s
widget=Path("copilot/copilot.js").read_text()
if not guided:
 s+="\n;"+widget
else:
 # Keep the optional reader private to this export, outside the Studio event stream.
 anchor=" function report(id,s){"
 if widget.count(anchor)!=1:raise ValueError("Dossier incompatible")
 reader=""" readReview=id=>{
  const state=states.get(id);
  if(id!==cid||step!==9||!state?.end||!book.open)return null;
  return {events:timeline(id).events.filter(e=>e.kind!=="Interaction locale"),
   history:state.log.map(r=>({...r,phase:labels[r.i]})),next:state.next,health:state.health,status:statusOf(state)};
 };
"""
 s+="\n;(()=>{let readReview;\n"+widget.replace(anchor,reader+anchor)
 s+="\n;"+Path("copilot/phase_viewer.js").read_text()
 s+="\ninstallPhaseViewer("+json.dumps(cases,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c") +",readReview);})();"
html='''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>GAMMA · Parcours NOC</title><style>body{margin:0;background:#07111f}#wall{min-width:1150px}</style></head><body><script>'''+s+'''</script></body></html>'''
p=Path(sys.argv[1])
assert "/demo-shots/" not in s and "/noc/" not in s
p.write_text(html)
for name,encoded in re.findall('download="([^"]+)" href="data:application/json;base64,([^"]+)"',html):
 assert base64.b64decode(encoded)==(Path('noc')/name).read_bytes()
print(p,p.stat().st_size)
