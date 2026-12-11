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
