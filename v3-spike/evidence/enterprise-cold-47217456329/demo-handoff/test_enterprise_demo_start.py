import json
import subprocess
import unittest
from unittest.mock import Mock
from enterprise_demo_start import start_existing, StartFailure, ORDER, categories

class StartTests(unittest.TestCase):
    def fixture(self,fail=None,unhealthy=None,exited=None):
        rows={s:{'id':format(i+1,'064x'),'running':False,'healthy':False} for i,s in enumerate(ORDER)}
        started=[]
        def docker(*args):
            row=next(v for v in rows.values() if v['id']==args[-1]);name=next(k for k,v in rows.items() if v is row)
            if args[:2]==('container','start'):
                if name==fail:raise subprocess.CalledProcessError(1,args,stderr=b'OCI runtime: permission denied; secret=private')
                started.append(name);row.update(running=name!=exited,healthy=name not in (unhealthy,exited));return row['id']
            if args[:2]==('container','inspect'):return json.dumps([{'Id':row['id'],'State':{'Running':row['running'],'Health':{'Status':'healthy' if row['healthy'] else 'starting'},'ExitCode':17}}])
            self.fail('unexpected Docker command')
        return rows,started,docker
    def test_exact_order(self):
        rows,started,docker=self.fixture();start_existing(docker,lambda:rows,Mock());self.assertEqual(started,list(ORDER))
    def test_start_failure_no_later_mutation(self):
        rows,started,docker=self.fixture(fail='temporal')
        with self.assertRaises(StartFailure) as err:start_existing(docker,lambda:rows,Mock())
        self.assertEqual((err.exception.service,err.exception.phase,err.exception.code),('temporal','container_start',1));self.assertEqual(err.exception.categories,['OCI_RUNTIME','PERMISSION']);self.assertNotIn('private',str(err.exception));self.assertNotIn('worker',started)
    def test_health_timeout(self):
        rows,started,docker=self.fixture(unhealthy='postgres')
        with self.assertRaises(StartFailure) as err:start_existing(docker,lambda:rows,Mock(),timeout=0)
        self.assertEqual(err.exception.phase,'health_timeout');self.assertEqual(started,['postgres'])
    def test_exit(self):
        rows,started,docker=self.fixture(exited='postgres')
        with self.assertRaises(StartFailure) as err:start_existing(docker,lambda:rows,Mock())
        self.assertEqual((err.exception.phase,err.exception.code),('container_exited',17));self.assertEqual(started,['postgres'])
    def test_running_refused(self):
        rows,started,docker=self.fixture();rows['core']['running']=True
        with self.assertRaisesRegex(ValueError,'stopped containers'):start_existing(docker,lambda:rows,Mock())
        self.assertEqual(started,[])
    def test_changed_identity_refused(self):
        rows,started,docker=self.fixture();first={k:dict(v) for k,v in rows.items()};rows['core']['id']='f'*64
        with self.assertRaisesRegex(ValueError,'identity changed'):start_existing(docker,Mock(side_effect=[first,rows]),Mock())
        self.assertEqual(started,[])
    def test_guard_refusal(self):
        rows,started,docker=self.fixture()
        with self.assertRaises(ValueError):start_existing(docker,lambda:rows,Mock(side_effect=ValueError('foreign')))
        self.assertEqual(started,[])
    def test_unknown_category(self):self.assertEqual(categories(b'secret=private'),['UNCLASSIFIED'])

if __name__=='__main__':unittest.main(verbosity=2)
