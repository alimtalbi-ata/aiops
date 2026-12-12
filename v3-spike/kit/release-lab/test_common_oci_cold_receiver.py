from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from common_oci_cold_receiver import (
    IDENTITY, LINEAGE, NAMES, REPOSITORY_ID, WORKFLOW, PRODUCER_TREE, SOURCE_PARENT, checked_lineage, exact_pins, verify,
)
from full_enterprise_producer_pins import REPOSITORY


class ProducerScope(unittest.TestCase):
    def fixture(self):
        source,rid,branch=IDENTITY
        repo=dict(id=REPOSITORY_ID,full_name=REPOSITORY)
        run=dict(id=rid,head_sha=source,head_branch=branch,path=WORKFLOW,event="push",run_attempt=1,
                 status="completed",conclusion="success",repository=repo,head_repository=repo)
        def record(i):
            return dict(id=30+i,size_in_bytes=100+i,digest="sha256:"+str(i)*64,expires_at="2030-01-01T00:00:00Z")
        p=dict(source_sha=source,producer_checkout_sha=source,producer_run=rid,public_der_sha256="sha256:"+"a"*64,
               producer_daemon_id="12345678-9abc-4def-8abc-123456789abc",bom_sha256="sha256:"+"b"*64,
               content_tar_sha256="sha256:"+"c"*64,artifacts={name:record(i) for i,name in enumerate(NAMES)})
        aux=record(2)
        origin=dict(id=rid,head_sha=source,head_branch=branch,head_repository_id=REPOSITORY_ID,repository_id=REPOSITORY_ID)
        listing=dict(total_count=3,artifacts=[
            dict(name=name,expired=False,workflow_run=origin,**r)
            for name,r in {**p["artifacts"],LINEAGE:aux}.items()])
        return p,aux,run,listing

    def test_exact_metadata_and_drift(self):
        p,aux,run,listing=self.fixture()
        now=datetime(2026,12,11,tzinfo=timezone.utc)
        self.assertEqual(verify(p,aux,run,listing,now=now)["stage"],"METADATA_VERIFIED_ONLY")
        for fld in ("head_sha","path","head_branch"):
            bad=deepcopy(run);bad[fld]="unreviewed"
            with self.assertRaises(ValueError): verify(p,aux,bad,listing,now=now)
        for fld in ("name","digest","id"):
            bad=deepcopy(listing);bad["artifacts"][-1][fld]="unreviewed"
            with self.assertRaises(ValueError): verify(p,aux,run,bad,now=now)

    def test_exact_pin_file(self):
        p,aux,_,_=self.fixture()
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"pins.json"
            raw=json.dumps({**p,"lineage":aux}).encode()
            f.write_bytes(raw)
            self.assertEqual(exact_pins(f,hashlib.sha256(raw).hexdigest()),(p,aux))
            f.write_bytes(raw+b"\n")
            with self.assertRaises(ValueError): exact_pins(f,hashlib.sha256(raw).hexdigest())

    def test_lineage_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            f=root/(LINEAGE+".zip")
            data={"classification":"V3_COMMON_CANDIDATE_PRODUCER_ONLY","checkout":IDENTITY[0],
                  "tree":PRODUCER_TREE,"source_qualified_parent":SOURCE_PARENT,
                  "old_artifact_reused":False,"cold_install_qualified":False,
                  "operator_approval_qualified":False,"runtime_qualified":False,
                  "production_authorized":False}
            def write(doc):
                with ZipFile(f,"w") as z:
                    z.writestr("common-oci-build-lineage.json",json.dumps(doc))
                raw=f.read_bytes()
                return {"size_in_bytes":len(raw),"digest":"sha256:"+hashlib.sha256(raw).hexdigest()}
            good=write(data)
            self.assertEqual(checked_lineage(root,good),data)
            old=dict(data); old["packaging_tested_parent"]=old.pop("source_qualified_parent")
            foreign=write(old)
            with self.assertRaises(ValueError): checked_lineage(root,foreign)
            foreign=write({**data,"tree":"0"*40})
            with self.assertRaises(ValueError): checked_lineage(root,foreign)
            bad=write({**data,"old_artifact_reused":True})
            with self.assertRaises(ValueError): checked_lineage(root,bad)
            with self.assertRaises(ValueError): checked_lineage(root,good)
