import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
from enterprise_demo_runtime import inventory, read_private, operate, PROJECT, SERVICES, VOLUMES, NETWORKS, SQL, expected_catalogs, verify_catalogs


def fixture(state):
    base={'images':{s:{'engine_image_id':'sha256:'+format(i+10,'064x'),'reference':'signed:'+s} for i,s in enumerate(sorted(SERVICES))}}
    c={};v={};n={}
    for i,s in enumerate(sorted(SERVICES)):
        ident=format(i+1,'064x');image=base['images'][s]
        mounts={'postgres':[('volume',PROJECT+'_postgres-data','/var/lib/postgresql/data',True)]+[('bind',str(state/'bundle/sql'/k),'/docker-entrypoint-initdb.d/'+t,False) for k,t in SQL.items()],
                'temporal-postgres':[('volume',PROJECT+'_temporal-data','/var/lib/postgresql/data',True)],
                'gamma':[('volume',PROJECT+'_gamma-audit','/audit',True)],'policy':[('bind',str(state/'policy-capacity'),'/var/lib/aiops-lab-policy',True)]}.get(s,[])
        c[ident]={'Id':ident,'Image':image['engine_image_id'],'Config':{'Image':image['reference'],'User':'1000:1000','Labels':{'com.docker.compose.project':PROJECT,'com.docker.compose.service':s}},'HostConfig':{'Privileged':False,'NetworkMode':PROJECT+'_backend','PortBindings':{'18080/tcp':[{'HostIp':'127.0.0.1','HostPort':'18080'}]} if s=='gamma' else {},'ReadonlyRootfs':True},'NetworkSettings':{'Networks':{PROJECT+'_'+k:{} for k in (NETWORKS if s=='gamma' else {'backend'})}},'Mounts':[{'Type':typ,'Name':src,'Source':src,'Destination':dst,'RW':rw} for typ,src,dst,rw in mounts],'State':{'Running':True,'Health':{'Status':'healthy'}}}
    for s in VOLUMES:
        ident=PROJECT+'_'+s;v[ident]={'Name':ident,'Driver':'local','CreatedAt':'2026-12-04T00:00:00Z','Mountpoint':'/private/'+ident,'Labels':{'com.docker.compose.project':PROJECT,'com.docker.compose.volume':s},'Scope':'local','Options':None}
    for i,s in enumerate(['bridge','host','none']+sorted(NETWORKS)):
        ident=format(i+100,'064x');default=s not in NETWORKS
        n[ident]={'Id':ident,'Name':s if default else PROJECT+'_'+s,'Driver':{'host':'host','none':'null'}.get(s,'bridge'),'Labels':{} if default else {'com.docker.compose.project':PROJECT,'com.docker.compose.network':s},'Internal':s=='backend','Containers':{}}
    def docker(*args):
        rows={'container':c,'volume':v,'network':n}[args[0]]
        return '\n'.join(rows) if args[1]=='ls' else json.dumps([rows[args[-1]]])
    return base,c,v,n,docker


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.state=Path(temp.name).resolve()
        self.base,self.c,self.v,self.n,self.docker=fixture(self.state)
    def check(self):return inventory(self.docker,self.state,self.base)
    def row(self,name):return next(r for r in self.c.values() if r['Config']['Labels']['com.docker.compose.service']==name)
    def test_exact_inventory(self):
        c,v,n=self.check();self.assertEqual((len(c),len(v),len(n)),(9,3,2));self.assertTrue(all(x['healthy'] for x in c.values()))
    def test_stopped_inventory(self):
        for row in self.c.values():row['State']['Running']=False;row['State']['Health']['Status']='unhealthy'
        self.assertTrue(all(not r['running'] for r in self.check()[0].values()))
    def test_foreign_container(self):
        self.row('core')['Config']['Labels']['com.docker.compose.project']='other'
        with self.assertRaisesRegex(ValueError,'foreign container'):self.check()
    def test_wrong_image(self):
        self.row('core')['Image']='other'
        with self.assertRaisesRegex(ValueError,'foreign image'):self.check()
    def test_privileged(self):
        self.row('worker')['HostConfig']['Privileged']=True
        with self.assertRaisesRegex(ValueError,'unsafe container'):self.check()
    def test_public_gamma(self):
        self.row('gamma')['HostConfig']['PortBindings']['18080/tcp'][0]['HostIp']='0.0.0.0'
        with self.assertRaisesRegex(ValueError,'foreign port'):self.check()
    def test_foreign_mount(self):
        self.row('policy')['Mounts'][0]['Source']='/etc'
        with self.assertRaisesRegex(ValueError,'foreign mount'):self.check()
    def test_foreign_endpoint(self):
        row=next(r for r in self.n.values() if r['Internal']);row['Containers']={'f'*64:{}}
        with self.assertRaisesRegex(ValueError,'foreign endpoint'):self.check()
    def test_volume_replacement_detected(self):
        before=self.check()[1];self.v[PROJECT+'_gamma-audit']['CreatedAt']='later';self.assertNotEqual(before,self.check()[1])
    def test_volume_options_refused(self):
        self.v[PROJECT+'_gamma-audit']['Options']={'device':'/etc'}
        with self.assertRaisesRegex(ValueError,'foreign volume'):self.check()
    def test_private_json(self):
        p=self.state/'state.json';p.write_text('{}');p.chmod(0o600);self.assertEqual(read_private(p,os.getuid()),{})
        p.chmod(0o644)
        with self.assertRaisesRegex(ValueError,'unsafe private file'):read_private(p,os.getuid())
    def test_root_refused_before_lease(self):
        with patch('enterprise_demo_runtime.os.getuid',return_value=0),patch('enterprise_demo_runtime._lease') as lease:
            with self.assertRaisesRegex(ValueError,'dedicated nonroot'):operate(self.state,'stop')
            lease.assert_not_called()

    def test_catalogs_from_actual_campaign(self):
        # CI copies the exact original detail report from the qualified artifact.
        p=Path(__file__).parent/'capacity-oci-real-ai.json'
        if not p.is_file():self.skipTest('qualified detail fixture not present')
        detail=json.loads(p.read_bytes());rows=expected_catalogs(detail)
        self.assertEqual(verify_catalogs(detail,rows.__getitem__),{'catalogs_verified':15,'positive':6,'negative':9})
        foreign=copy.deepcopy(rows);foreign[next(iter(foreign))]['cases']=[]
        with self.assertRaisesRegex(ValueError,'historical catalog changed'):verify_catalogs(detail,foreign.__getitem__)
        detail['cases'][0]['learn']['case_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'Learn binding mismatch'):expected_catalogs(detail)

if __name__=='__main__':unittest.main(verbosity=2)
