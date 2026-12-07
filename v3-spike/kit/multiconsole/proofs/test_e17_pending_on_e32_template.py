import ast, json, os, re, subprocess
from pathlib import Path
from types import SimpleNamespace
import yaml

new='qa/v3-e17-pending-on-e32-lab-20261207'
old='qa/v3-e32-cache-action-installed-20261207'
pending='v3-spike/kit/multiconsole/run_e17_signed_pending_ci.sh'
helper='v3-spike/kit/multiconsole/e17_pending_e32_signed_input.py'
artifact_paths=['/tmp/aiops-v3-rootless-ci/receiver-proof/',
                '/tmp/aiops-v3-rootless-ci/e17-proof/preapproval.json']

def check(ok, label):
    if not ok: raise ValueError(label)

def verify(s):
    d=yaml.load(s,Loader=yaml.BaseLoader)
    check(d['on']=={'push':{'branches':[new],'paths':['.github/workflows/v3-e17-pending-on-e32-lab.yml']}},'trigger')
    check(d['permissions']=={'contents':'read','actions':'read'},'token')
    check(len(d['jobs'])==1 and d['jobs']['receiver']['if']=='github.run_attempt == 1','one first attempt')
    steps=d['jobs']['receiver']['steps']
    check(len(steps)==7,'bounded steps')
    check(steps[0]['with']['persist-credentials']=='false'
          and steps[0]['with']['sparse-checkout'].split()[-2:]==[pending,helper],'checkout')
    check(steps[5]['run'].splitlines()==['set -euo pipefail','bash '+pending],'pending only')
    check(steps[6]['with']['path'].split()==artifact_paths and steps[6]['if']=='always()','sanitized output')
    joined='\n'.join(x.get('run','') for x in steps)
    check('run_e32_signed_cache_action_ci' not in joined and '--business' not in joined
          and joined.count('--expected-tuple')==1 and joined.count('e32_cache_producer_pins.py')==2,'receiver scope')
    check(steps[1]['run'].count('test "$GITHUB_REF_NAME" = '+new)==1
          and steps[4]['run'].count('cmp "$inbox/bytes.json" "$inbox/staged.json"')==1,'binds source')
    for step in steps:
        if 'run' in step:
            script=step['run'].replace('${{ github.token }}','')
            subprocess.run(['bash','-n'],input=script,text=True,check=True)
            for block in re.findall("<<'PY'\n(.*?)\nPY(?:\n|$)",script,re.S):
                compile(block,'inline-ci','exec')

s=Path('e17-pending-on-e32.yml.in').read_text()
verify(s)
for a,b in [(new,old),('contents: read','contents: write'),('bash '+pending,'bash other.sh'),
            ('e17-proof/preapproval.json','e17-pending-full.json'),
            ('if: github.run_attempt == 1','if: github.run_attempt >= 1'),
            ('"--enterprise", "--expected-tuple"','"--enterprise", "--business", "--expected-tuple"')]:
    check(a in s,'mutation not applied')
    try: verify(s.replace(a,b))
    except ValueError: pass
    else: raise RuntimeError('invalid template accepted: '+a)

orig=Path('original.py').read_text()
candidate=Path('candidate.py').read_text()
check(orig.count(old)==1 and candidate==orig.replace(old,new),'only cold guard change')
main=next(f for f in ast.parse(candidate).body if isinstance(f,ast.FunctionDef) and f.name=='main')
guard=next(n.value.args[0] for n in main.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
           and any(isinstance(a,ast.Constant) and a.value=='isolated CI only' for a in n.value.args))
gate=compile(ast.Expression(guard),'cold guard','eval')
for ref,e,b,uid,want in [(new,1,0,1001,True),(old,1,0,1001,False),(new,1,1,1001,False),
                          (new,0,0,1001,False),(new,1,0,0,False)]:
    env=dict(GITHUB_ACTIONS='true',RUNNER_ENVIRONMENT='github-hosted',GITHUB_REF_NAME=ref,
             DOCKER_HOST=f'unix:///run/user/{uid}/docker.sock')
    check(bool(eval(gate,dict(os=SimpleNamespace(environ=env,getuid=lambda:uid),enterprise=e,business=b)))==want,'negative cold gate')
pins=json.loads(Path('producer-pins.json').read_text())
check(pins['producer_run']==47780479679 and pins['source_sha']=='559d6863cefb941b1b184ed08600509214844cbf','exact pins')
print('stock/pending YAML and shell PASS; 6 negatives, 5 cold guard cases, existing producer pins')
