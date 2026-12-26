from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import full_enterprise_producer_pins as gate


class ProducerTransport(unittest.TestCase):
    def test_exact_identity_bytes_and_refusals(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            sid,ref,rid=gate.GAMMA_STATUS_SOURCE,gate.GAMMA_STATUS_PRODUCER,20261
            stamp=datetime(2026,12,11,0,0,tzinfo=timezone.utc)
            repo={"id":gate.REPOSITORY_ID,"full_name":gate.REPOSITORY}
            run={"id":rid,"head_sha":sid,"head_branch":ref,"path":gate.WORKFLOW,
                 "event":"push","run_attempt":1,"status":"completed","conclusion":"success",
                 "repository":repo,"head_repository":repo}
            pins={"source_sha":sid,"producer_checkout_sha":sid,"producer_run":rid,
                  "public_der_sha256":"sha256:"+"a"*64,"bom_sha256":"sha256:"+"b"*64,
                  "content_tar_sha256":"sha256:"+"c"*64,
                  "producer_daemon_id":"12345678-9abc-4def-8abc-123456789abc","artifacts":{}}
            listing={"total_count":2,"artifacts":[]}
            for i,n in enumerate(gate.NAMES):
                with ZipFile(path/(n+".zip"),"w") as archive:
                    archive.writestr("fixture.txt",str(i))
                raw=(path/(n+".zip")).read_bytes()
                pin={"id":100+i,"size_in_bytes":len(raw),"digest":"sha256:"+sha256(raw).hexdigest(),
                     "expires_at":"2026-12-24T05:35:00Z"}
                pins["artifacts"][n]=pin
                listing["artifacts"].append(dict(pin,name=n,expired=False,workflow_run={"id":rid,
                    "repository_id":gate.REPOSITORY_ID,"head_repository_id":gate.REPOSITORY_ID,
                    "head_branch":ref,"head_sha":sid}))
            def inspect(receipt=run, rows=listing, reviewed=rid, with_zip=True, now=stamp):
                return gate.verify_gamma_status_producer(pins,receipt,rows,reviewed_run=reviewed,
                    zip_dir=path if with_zip else None,now=now)
            self.assertEqual(inspect(with_zip=False)["stage"],"METADATA_VERIFIED_ONLY")
            result=inspect()
            self.assertEqual(result["stage"],"ZIP_BYTES_VERIFIED")
            self.assertFalse(result["signature_verified"])
            for altered in ({"head_sha":gate.NAMED_SOURCE},{"head_branch":gate.NAMED_PRODUCER},
                            {"run_attempt":2},{"conclusion":"failure"}):
                with self.subTest(altered=altered), self.assertRaises(ValueError):
                    inspect(receipt={**run,**altered})
            foreign=deepcopy(listing)
            foreign["artifacts"][1]["workflow_run"]["id"]=1
            with self.assertRaises(ValueError): inspect(rows=foreign)
            with self.assertRaises(ValueError): inspect(reviewed=1)
            with self.assertRaises(ValueError): inspect(now=datetime(2026,12,25,tzinfo=timezone.utc))
            with self.assertRaises(ValueError):
                gate.verify(pins,run,listing,named_e17=True,now=stamp)
            p=path/(gate.NAMES[1]+".zip")
            raw=p.read_bytes()
            p.write_bytes(bytes((raw[0]^1,))+raw[1:])
            with self.assertRaises(ValueError): inspect()


    def test_exact_manual_keep_producer_only(self):
        sid = "742b4a6b16f1b7cdc6b20917cc6c34f11d4664f1"
        rid = 51978332106
        ref = "integration/v3-enterprise-keep-learn-20261223"
        stamp = datetime(2026, 12, 26, tzinfo=timezone.utc)
        repo = {"id": gate.REPOSITORY_ID, "full_name": gate.REPOSITORY}
        def inspect(source=sid, number=rid, branch=ref, event="workflow_dispatch", **changes):
            pins = {"source_sha": source, "producer_checkout_sha": source,
                    "producer_run": number, "public_der_sha256": "sha256:"+"a"*64,
                    "bom_sha256": "sha256:"+"b"*64, "content_tar_sha256": "sha256:"+"c"*64,
                    "producer_daemon_id": "12345678-9abc-4def-8abc-123456789abc", "artifacts": {}}
            run = {"id": number, "head_sha": source, "head_branch": branch,
                   "path": gate.WORKFLOW, "event": event, "run_attempt": 1,
                   "status": "completed", "conclusion": "success",
                   "repository": repo, "head_repository": repo}
            run.update(changes)
            rows = []
            for i, name in enumerate(gate.NAMES):
                pin = {"id": 100+i, "size_in_bytes": 100,
                       "digest": "sha256:"+"d"*64, "expires_at": "2027-01-09T00:00:00Z"}
                pins["artifacts"][name] = pin
                rows.append(dict(pin, name=name, expired=False, workflow_run={
                    "id": number, "repository_id": gate.REPOSITORY_ID,
                    "head_repository_id": gate.REPOSITORY_ID,
                    "head_branch": branch, "head_sha": source}))
            return gate.verify_expanded_keep_producer(pins, run,
                {"total_count": 2, "artifacts": rows}, reviewed_source=source,
                reviewed_run=number, reviewed_branch=branch, now=stamp)
        result = inspect()
        self.assertEqual(result["stage"], "METADATA_VERIFIED_ONLY")
        self.assertFalse(result["signature_verified"])
        self.assertFalse(result["production_authorized"])
        for changes in ({"number": rid+1}, {"source": "e"*40},
                        {"branch": "lab/keep-gamma-oci-convergence-20261223"},
                        {"event": "push"}, {"run_attempt": 2},
                        {"conclusion": "failure"}, {"path": "foreign.yml"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                inspect(**changes)
        self.assertEqual(inspect(number=rid+1, event="push")["stage"],
                         "METADATA_VERIFIED_ONLY")
