import os
import unittest
from contextlib import ExitStack
from zipfile import ZipFile
import yaml
from product_topology_candidate import audit, read
from product_topology_compose import qualify, render, validate

class ComposeCrosswalkTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.archives = [stack.enter_context(ZipFile(os.environ[k])) for k in ('V3_PRODUCER_ZIP','V3_SIGNED_ZIP','V3_COLD_ZIP','V3_SUPPORT_ZIP')]
        self.source = os.environ['V3_EXPECTED_SOURCE']
        self.images = audit(*self.archives[:3],self.source)['images']
        self.rendered = render(read(self.archives[3],'v3-spike/kit/release-lab/compose.template.yml'),self.images)
    def test_exact_template(self):
        r = qualify(*self.archives,self.source)
        self.assertEqual(len(r['runtime_services']),9)
        self.assertEqual(r['hitl_host'],'gamma')
        self.assertFalse(r['docker_config_executed'])
        self.assertFalse(r['production_authorized'])
    def test_mutations(self):
        for mutate in (
            lambda d:d['services'].update(hitl=d['services']['gamma']),
            lambda d:d['services'].update({'e17-target':d['services']['gamma']}),
            lambda d:d['services']['gamma'].update(ports=['0.0.0.0:18080:18080']),
            lambda d:d['services']['core'].update(ports=['810:810']),
            lambda d:d['services']['gamma'].update(volumes=['/var/run/docker.sock:/var/run/docker.sock']),
            lambda d:d['services']['gamma'].update(read_only=False),
            lambda d:d['services']['gamma'].update(user='0:0'),
            lambda d:d['services']['worker'].update(privileged=True),
            lambda d:d['services']['worker'].update(cap_drop=[]),
            lambda d:d['services']['core'].update(build='.'),
            lambda d:d['services']['postgres'].update(volumes=['temporal-data:/var/lib/postgresql/data']),
            lambda d:d['networks']['backend'].update(internal=False),
            lambda d:d['services']['evidence'].update(image=d['services']['core']['image']),
        ):
            with self.subTest(mutation=mutate):
                doc = yaml.safe_load(self.rendered)
                mutate(doc)
                with self.assertRaises(ValueError):
                    validate(yaml.safe_dump(doc),self.images)
    def test_duplicate_yaml_key(self):
        with self.assertRaises(ValueError):
            validate(self.rendered+'\nnetworks: {}\n',self.images)

if __name__=='__main__':
    unittest.main()
