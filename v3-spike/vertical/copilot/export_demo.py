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
 # Allow only the reviewed synthetic GLPI and Mattermost archives.
 import hashlib, json, zipfile, io
 raw=Path(sys.argv[3]).read_bytes()
 campaigns={
  "9e73f7dd94188fd71f4432927cfb8a498999bec328872d83c6ac4290aadde664":"53148320598",
  "b65b522aba1d02f3589472c6b2fa2369b64f4411bd2f9a8e877be017ae843aae":"53028036321"
 }
 campaign=campaigns.get(hashlib.sha256(raw).hexdigest())
 if not campaign:raise ValueError("Archive de relais non vérifiée")
 reload_chat=campaign=="53148320598"
 cases=json.loads(Path("copilot/incidents.json").read_text())
 snapshots={}
 journals={}
 relays={}
 with zipfile.ZipFile(io.BytesIO(raw)) as archive:
  for key,c in cases.items():
   r=json.loads(archive.read("relay-"+key+".json"))
   if (r["ticket"],r["run"],r["evidence"],r["source"])!=(int(key),c["run"],c["evidence"],"Mattermost"):
    raise ValueError("Liaison de ticket incorrecte")
   relays[key]={field:r[field] for field in ("channel","decision")}
   rows=[]
   screens=[
    ("01-glpi","GLPI · Demande",c["alert"]+" Le brouillon reste dans cet onglet."),
    ("canal","Mattermost · Canal",r["channel"]+" · Cinq messages de démonstration. "+c["question"]),
    ("02-mattermost","Mattermost · Reprise","Le relecteur retrouve la demande sans le brouillon GLPI. Le motif reste privé."),
    ("audit-mattermost","Mattermost · Avis IA","Lecture des mesures archivées. "+c["scope"]+" La cause reste inconnue."),
    ("03-glpi-retour","GLPI · Retour",r["decision"]+" dans Mattermost. Le ticket reste ouvert et les messages sont inchangés."),
    ("decision","GLPI · Relecture","Après rechargement, la session retrouve la décision sans le motif. Aucune action réelle.")]
   if reload_chat:
    if (r["version"]!="1.5.1" or not r["mattermost_reload"] or not r["glpi_reload"]
        or not r["drafts_preserved"] or r["private_reason_transferred"] or not r["posts_unchanged"]
        or r["production_authorized"] or len(set(r["message_sha256"]))!=5):
     raise ValueError("Relecture native non qualifiée")
    screens.insert(4,("mattermost-relecture","Mattermost · Décision",r["decision"]+" après rechargement du canal "+r["channel"]+". Le motif privé reste absent. Les cinq messages sont inchangés."))
   for prefix,title,note in screens:
    data=archive.read(prefix+"-"+key+".png")
    rows.append([title,"data:image/png;base64,"+base64.b64encode(data).decode(),note])
   snapshots[key]=rows
   if guided and reload_chat:journals[key]=archive.read("journal-"+key+".png")
 if guided:
  entry='linkOpen(0);wall.dataset.journal="yes";'
  # The same verified pictures are already embedded in the case viewer.
  # Reuse the verified channel capture and metadata without any local input.
  hook='   const notes={2:"/demo-shots/journal-2.png"'
  shortcut='$("wall-mm").onclick=()=>linkOpen(0,3);'
  if s.count(hook)!=1 or s.count(shortcut)!=1:
   raise ValueError("Navigation S3 incompatible")
  channels={}
  for key in ("3","4"):
   channel=relays[key]["channel"]
   if channel!="incident-lab-"+key:raise ValueError("Canal S3 incompatible")
   channels[key]=["Mattermost · #"+channel,snapshots[key][1][1],
    "Ticket nº "+key+" · Reprenez la revue dans Copilot. La capture du canal reste inchangée.",
    "Mattermost · CI "+campaign+" · "+cases[key]["evidence"]]
  block='   if(tid===3||tid===4)views.push(('+json.dumps(channels,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")+')[tid]);\n'
  s=s.replace(hook,block+hook)
  s=s.replace(shortcut,'''$("wall-mm").onclick=()=>{
  const current=!$("wall-links").hidden?$("link-image"):$("wall-native").hidden?null:$("wall-image");
  const id=current?.dataset.ticket;
  if(id==="archive")return;
  linkOpen(({2:0,3:3,4:1})[id]??0,3);
 };''')
  pins=Path("http_demo.py").read_text()
  for key,c in cases.items():
   assets={}
   uid="gamma-s3-"+key
   board=Path("noc")/(uid+".json")
   raw_board=board.read_bytes()
   data_board=json.loads(raw_board)
   if ('"/'+str(board)+'": "'+hashlib.sha256(raw_board).hexdigest()+'"' not in pins
       or data_board["uid"]!=uid
       or data_board["description"].split(" · ")[1:4]!=[c["scenario"],c["run"],c["evidence"]]
       or s.count('id="s3-file-'+key+'" download href="/'+str(board)+'"')!=1):
    raise ValueError("Tableau Grafana non vérifié pour le ticket "+key)
   c["relay"]=relays[key]
   names=["request","channel","resume","audit","return","readback"]
   if reload_chat:names.insert(4,"decision")
   for name,(title,image,note) in zip(names,snapshots[key],strict=True):
    assets[name]=dict(title=title,image=image,note=note,source="CI "+campaign)
   for name,stem,title,note in [
     ("ticket","glpi-s3","GLPI · Réception",c["alert"]),
     ("grafana","gamma-s3","Grafana · Signal",c["scope"]),
     ("journal","journal","GLPI · Suivis privés","Les sept suivis du LAB précèdent votre exercice. Le ticket historique reste ouvert.")]:
    f=Path("demo-shots")/(stem+"-"+key+".png")
    from_zip=name=="journal" and key in journals
    data=journals[key] if from_zip else f.read_bytes()
    if not from_zip and '"/'+str(f)+'": "'+hashlib.sha256(data).hexdigest()+'"' not in pins:
     raise ValueError("Capture non vérifiée "+str(f))
    assets[name]=dict(title=title,image="data:image/png;base64,"+base64.b64encode(data).decode(),
                      note=note,source="CI "+campaign if from_zip else "Capture LAB · "+f.name)
   for phase,title,note in [("during","CLI · Lectures S3",c["alert"]),
      ("after","Santé · Lectures S3","Mesures historiques, sans lien causal avec la simulation. "+c["criteria"]+".")]:
    assets[phase]=dict(title=title,note=note,source="CI 49044515561 · "+c["file"])
   c["assets"]=assets
 else:
  anchor='  const replayScreens='
  if s.count(anchor)!=1:raise ValueError("Guide incompatible")
  s=s[:s.index(anchor)]+anchor+'keep?[]:'+json.dumps(snapshots,ensure_ascii=False).replace('<','\\u003c')+'[tickets[k][0]];\n'+s[s.index('  let replaying=false,previous=step;'):]
  s=s.replace('(k===0?"52860786763":"52863946075")',json.dumps(campaign))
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
 # Precompute the ten permitted state fingerprints per fixed LAB case.
 # These are consistency checks only. They are public, not authentication.
 sessions={}
 for key,c in cases.items():
  identity=[int(key),c["incident"],c["run"],c["evidence"],c["sha256"]]
  choices=[]
  for origin in ("GLPI","Mattermost"):
   for state in ("pending","accepted","refused"):
    for actor in ([None] if state=="pending" else ["GLPI","Mattermost"]):
     value=[state,origin,actor]
     payload=json.dumps(["gamma.s3.review.v1",identity,value],separators=(",",":"))
     choices.append([hashlib.sha256(payload.encode()).hexdigest(),*value])
  sessions[key]=[identity,choices]
 session_anchor=" const sessionCases=null;"
 if widget.count(session_anchor)!=1:raise ValueError("Session Copilot incompatible")
 widget=widget.replace(session_anchor," const sessionCases="+json.dumps(sessions,separators=(",",":")).replace("<","\\u003c")+";")
 reader=""" readReview=id=>{
  const state=states.get(id);
  if(id!==cid||step!==9||!state?.end||!book.open)return null;
  return {review:reviews[id],events:timeline(id).events.filter(e=>e.kind!=="Interaction locale"),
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
