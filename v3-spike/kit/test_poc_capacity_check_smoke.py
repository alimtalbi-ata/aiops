import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from pocctl import BASE
from poc_capacity_check_smoke import snapshot,TABLES,ProofError

class Fake:
    project="aiops-test"
    def __init__(self,root):
        self.root=Path(root);self.bad=None;self.calls=[]
        self.ids={str(i+1)*64:name for i,name in enumerate(BASE)}
    def compose(self,args,**kw):
        self.calls.append(args)
        if args[0]=="ps":return SimpleNamespace(stdout="\n".join(self.ids))
        assert args[2:4]==["-e","PGOPTIONS=-c default_transaction_read_only=on"]
        table=args[-1].split("from aiops.")[1].split()[0]
        return SimpleNamespace(stdout="bad" if self.bad==table else "2|"+"a"*32+"\n")
    def command(self,args,**kw):
        cid=args[-1]
        return SimpleNamespace(stdout=json.dumps([cid,0,"running",self.ids[cid],self.project if self.bad!="foreign" else "wrong"]))

class ProofTest(unittest.TestCase):
    def test_exact_snapshot(self):
        with tempfile.TemporaryDirectory() as root:
            ctl=Fake(root);proof=snapshot(ctl)
            self.assertEqual(set(proof["containers"]),set(BASE))
            self.assertEqual(set(proof["database"]),set(TABLES))
            self.assertEqual(len(ctl.calls),8)
    def test_fixed_safe_error_codes(self):
        with tempfile.TemporaryDirectory() as root:
            ctl=Fake(root)
            for bad,code in (("foreign","CONTAINER_IDENTITY"),("runs","DATABASE_PROJECTION_RUNS")):
                ctl.bad=bad
                with self.assertRaisesRegex(ProofError,code):snapshot(ctl)

if __name__=="__main__":unittest.main()
