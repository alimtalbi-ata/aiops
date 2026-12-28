import hmac
import json
import unittest
from unittest.mock import patch

import e36_lab_identity as lab


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.key = 'ab' * 32
        self.reference, self.core, self.target = 'a'*64, 'b'*64, 'c'*64
        self.ids = dict(zip((lab.REFERENCE, lab.CORE, lab.TARGET),
                            (self.reference, self.core, self.target)))
        self.env = ['AIOPS_V3_GAMMA_CONTAINER_LAB=1', 'AIOPS_INTERNAL_TOKEN='+self.key]
        self.links = {self.reference:{lab.BACKEND:{'NetworkID':'net'}},
                      self.core:{lab.BACKEND:{'NetworkID':'net','Aliases':['core']}},
                      self.target:{'aiops-e36-llm':{}, 'v3-lab-enterprise_edge':{}}}
        self.members = {cid:{'Name':name} for name,cid in self.ids.items() if cid != self.target}
        self.core_key = self.key
        self.calls = []

    def fake(self, *args, source=None):
        self.calls.append(args)
        if args[0] == 'exec':
            key = self.core_key if args[2] == self.core else self.key
            return hmac.digest(key.encode(), source.encode(), 'sha256').hex()
        if args[0] == 'network':
            return json.dumps(self.members)
        fmt, identity = args[2:]
        if fmt == '{{.Id}}': return self.ids[identity]
        if fmt == '{{.Name}}': return '/' + next(k for k,v in self.ids.items() if v == identity)
        if fmt == '{{.State.Running}}': return 'true'
        if fmt == '{{json .Config.Env}}': return json.dumps(self.env)
        self.fail('unexpected Docker operation')

    def run_provision(self):
        with patch.object(lab,'docker',side_effect=self.fake), \
             patch.object(lab,'networks',side_effect=self.links.__getitem__), \
             patch.object(lab,'probe',return_value={'dns':'OK','tcp':'OK','gamma':200,
                'relay':200,'items':2,'relay_items':2}), patch('builtins.print') as log:
            value = lab.provision()
            self.assertNotIn(self.key, str(log.call_args_list))
            self.assertNotIn(self.key, str(self.calls))
            return value

    def test_existing_identity_reused(self):
        self.assertEqual(self.run_provision(), self.key)

    def test_incompatible_core_denied(self):
        self.core_key = 'cd'*32
        with self.assertRaisesRegex(ValueError, 'compatibility'):
            self.run_provision()

    def test_reject_other_profile(self):
        self.env[0] = 'AIOPS_V3_GAMMA_CONTAINER_LAB=0'
        with self.assertRaisesRegex(ValueError, 'synthetic LAB'):
            self.run_provision()

    def test_reject_alias_conflict(self):
        self.links[self.reference][lab.BACKEND]['Aliases'] = ['core']
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            self.run_provision()

    def test_reject_wrong_network(self):
        self.links[self.core][lab.BACKEND]['NetworkID'] = 'another'
        with self.assertRaisesRegex(ValueError, 'backend mismatch'):
            self.run_provision()
