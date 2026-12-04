"""Adversarial offline crosswalk tests on externally provided LAB artifacts."""
import io
import json
import os
import unittest
from contextlib import ExitStack
from pathlib import Path
from zipfile import ZipFile
from product_topology_candidate import audit

class Override:
    def __init__(self, base, member, change):
        self.base, self.member, self.change = base, member, change
    def infolist(self):
        return self.base.infolist()
    def read(self, info):
        raw = self.base.read(info)
        if info.filename != self.member:
            return raw
        doc = json.loads(raw)
        self.change(doc)
        return json.dumps(doc).encode()

class CrosswalkTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.archives = [self.stack.enter_context(ZipFile(os.environ[k])) for k in ('V3_PRODUCER_ZIP','V3_SIGNED_ZIP','V3_COLD_ZIP')]
        self.source = os.environ['V3_EXPECTED_SOURCE']
    def test_exact_artifacts(self):
        r = audit(*self.archives,self.source)
        self.assertEqual((r['runtime_image_count'],r['qualification_image_count'],r['hitl_restore_episodes']),(9,2,2))
        self.assertEqual(r['capabilities']['hitl'],'gamma')
        self.assertFalse(r['production_authorized'])
        self.assertFalse(r['contract_migration_approved'])
        self.assertEqual(r['product_bom'],'NOT_QUALIFIED')
    def test_wrong_source(self):
        with self.assertRaises(ValueError):
            audit(*self.archives,'0'*40)
    def test_mutations(self):
        cases = [
            (0,'distribution-bom/image-bom.json',lambda d:d['images'].pop('twin')),
            (0,'distribution-bom/image-bom.json',lambda d:d['images'].update(hitl=d['images']['gamma'])),
            (0,'distribution-bom/image-bom.json',lambda d:d.update(production_authorized=True)),
            (1,'sbom/index.json',lambda d:d['images']['core'].update(packages=0)),
            (1,'sbom/core.spdx.json',lambda d:d['packages'].append(d['packages'][0])),
            (1,'auth/manifest.json',lambda d:d.update(bom_sha256='sha256:'+'0'*64)),
            (2,'e17-bom/image-bom.json',lambda d:d['images'].pop('e17-target')),
            (2,'e17-bom/image-bom.json',lambda d:d['images']['core'].update(reference='fixture/core')),
            (2,'lab-release-status.json',lambda d:d.update(hitl_topology='SEPARATE')),
            (2,'lab-release-status.json',lambda d:d.update(product_bom='PASS')),
            (2,'e17-hitl-sqlite-restore.json',lambda d:d['episodes'][0].update(reservation_replay_blocked=False)),
            (2,'e17-hitl-sqlite-restore.json',lambda d:d.update(atomic_multistore_recovery=True)),
            (2,'e17-hitl-sqlite-restore.json',lambda d:d['episodes'][1].update(run_id=d['episodes'][0]['run_id'])),
        ]
        for i,member,change in cases:
            with self.subTest(member=member,mutation=change):
                inputs=list(self.archives)
                inputs[i]=Override(inputs[i],member,change)
                with self.assertRaises(ValueError):
                    audit(*inputs,self.source)

if __name__=='__main__':
    unittest.main()
