"""The LAB target owner accepts only independently persisted consumption."""
import unittest

from policy import test_e32_cache_admission as journal_tests
from policy.e32_cache_transport import read_cache_admission
from policy.lab_autonomy import digest
from dependency_owner_policy_read import owner_policy_reader, verified_owner_consumption, READER


class OwnerPolicyReadTest(unittest.TestCase):
    setUp = journal_tests.E32CacheJournalTest.setUp
    connect = journal_tests.E32CacheJournalTest.connect
    owner = journal_tests.E32CacheJournalTest.owner
    journal = journal_tests.E32CacheJournalTest.journal

    def test_owner_refuses_issued_only_and_accepts_reloaded_consumption(self):
        journal = self.journal()
        grant = journal.issue(self.review)
        p = self.packet["prepared"]
        args = dict(grant, review_id=self.review, plan_sha256=digest(p))
        env = {"E32_OWNER_INTERNAL_LAB":"1", "AIOPS_V3_E32_CACHE_POLICY_OWNER":"1",
               READER:"d"*64}
        attempts=[]
        def read(id_,token):
            attempts.append((id_,token))
            return read_cache_admission(id_,connect=self.connect)
        reader=owner_policy_reader(env=env,transport=read)
        with self.assertRaises(ValueError):
            verified_owner_consumption(reader,self.run,args,p)
        used=journal.consume(**grant,workflow_id=self.rid)
        self.assertEqual(verified_owner_consumption(reader,self.run,args,p),used)
        self.assertEqual(len(attempts),2)
        with self.assertRaises(ValueError):
            owner_policy_reader(env=env|{"V3_E32_CACHE_CONSUMER_TOKEN":env[READER]},transport=read)
        self.assertEqual(len(attempts),2)
