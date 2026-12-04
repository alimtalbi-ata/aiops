import copy
import json
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile
from recover_originals import recover,sha,SOURCE,PRESERVATION_SHA


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.archive=self.root/'retained.zip';self.dest=self.root/'out'
        self.originals=[];self.members={};rows=[]
        for ident in (1,2,3):
            p=self.root/f'{ident}.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('payload',f'original {ident}')
            label=f'artifact-{ident}';name=f'{ident}-{label}.zip';size=p.stat().st_size;digest=sha(p)
            self.originals.append((ident,label,size,digest));self.members[name]=p.read_bytes()
            rows.append({'artifact_id':ident,'name':label,'file':name,'size_bytes':size,'sha256':digest,'crc_ok':True,'members':1})
        self.report={'classification':'ORIGINAL_ENTERPRISE_CI_EVIDENCE_RETENTION_ONLY','result':'PASS_ORIGINAL_BYTES_VERIFIED','source_run':47217456329,'source_sha':SOURCE,'source_producer_job':144650606778,'preservation_run':'47219789084','preservation_sha':PRESERVATION_SHA,'production_authorized':False,'qualification_transferred':False,'archives':rows}
    def pack(self,extra=None):
        with zipfile.ZipFile(self.archive,'w') as z:
            for name,raw in self.members.items():z.writestr(name,raw)
            z.writestr('retention-report.json',json.dumps(self.report))
            if extra:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore');z.writestr(*extra)
    def run_recovery(self,digest=None):
        return recover(self.archive,self.dest,self.archive.stat().st_size,digest or sha(self.archive),self.originals)
    def refuse(self,pattern):
        self.pack()
        with self.assertRaisesRegex(ValueError,pattern):self.run_recovery()
        self.assertFalse(self.dest.exists())
    def test_exact_bytes(self):
        self.pack();r=self.run_recovery();self.assertEqual(r['result'],'PASS_ORIGINAL_BYTES_RECOVERED');self.assertFalse(r['runtime_qualified'])
        for i,name,_,digest in self.originals:self.assertEqual(sha(self.dest/f'github-actions-artifact-{i}.zip'),digest)
    def test_wrong_outer_digest(self):
        self.pack()
        with self.assertRaisesRegex(ValueError,'preservation ZIP trust mismatch'):self.run_recovery('0'*64)
        self.assertFalse(self.dest.exists())
    def test_foreign_source(self):
        self.report['source_sha']='0'*40;self.refuse('retention identity mismatch')
    def test_changed_inner_same_size(self):
        key=next(iter(self.members));raw=self.members[key];self.members[key]=raw[:-1]+bytes([raw[-1]^1]);self.refuse('inner ZIP trust mismatch')
    def test_missing_member(self):
        self.members.pop(next(iter(self.members)));self.refuse('preservation inventory mismatch')
    def test_duplicate_member(self):
        self.pack(extra=(next(iter(self.members)),b'x'))
        with self.assertRaisesRegex(ValueError,'preservation inventory mismatch'):self.run_recovery()
        self.assertFalse(self.dest.exists())
    def test_foreign_path(self):
        self.pack(extra=('../escape',b'x'))
        with self.assertRaisesRegex(ValueError,'preservation inventory mismatch'):self.run_recovery()
        self.assertFalse((self.root/'escape').exists())
    def test_existing_destination_untouched(self):
        self.pack();self.dest.mkdir();p=self.dest/'keep';p.write_text('keep')
        with self.assertRaisesRegex(ValueError,'new destination required'):self.run_recovery()
        self.assertEqual(p.read_text(),'keep')
    def test_retention_row_digest(self):
        self.report['archives'][0]['sha256']='0'*64;self.refuse('retained row mismatch')


if __name__=='__main__': unittest.main(verbosity=2)
