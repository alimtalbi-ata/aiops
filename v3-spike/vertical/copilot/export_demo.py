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
s+="\n;"+Path("copilot/copilot.js").read_text()
html='''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>GAMMA · Parcours NOC</title><style>body{margin:0;background:#07111f}#wall{min-width:1150px}</style></head><body><script>'''+s+'''</script></body></html>'''
p=Path(sys.argv[1])
assert "/demo-shots/" not in s and "/noc/" not in s
p.write_text(html)
for name,encoded in re.findall('download="([^"]+)" href="data:application/json;base64,([^"]+)"',html):
 assert base64.b64decode(encoded)==(Path('noc')/name).read_bytes()
print(p,p.stat().st_size)
