"""Real SQLite authority/witness protocol and local probes; product/model fixtures."""
from contextlib import closing,ExitStack
from copy import deepcopy
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_preaction import EnterprisePreactionOwner
from enterprise_proxy_archive import ROOTS
from enterprise_context import Graph
from collector_admission_fence import initialize,provision
from authority_restore_guard_candidate import provision_witness
from ai_invocation_ledger import InvocationLedger
from lab_enterprise_component_proxies import EnterpriseProxy,KINDS,digest
from ingestion_demo import ingest
from test_enterprise_proxy_preaction_binding import context
from test_enterprise_proxy_preaction_review import answer
from test_enterprise_proxy_ai_review import A,C,RID


def graph():
    types={"NODE-CI-ROOT":"service","NODE-CI-CHILD":"service","NODE-CI-ENT-COMPANY":"enterprise",
           ROOTS["NETWORK_PACKET_LOSS"]:"network",ROOTS["VCENTER_API_DOWN"]:"esxi_host",
           ROOTS["NAS_PROTOCOL_UNAVAILABLE"]:"nas_share"}
    return Graph({"nodes":[{"node_id":k,"type":v,"name":k,"site":"LAB"} for k,v in types.items()],"edges":[]})


class GuardedProxyTests(unittest.TestCase):
    def exercise(self,kind,mode):
        with tempfile.TemporaryDirectory() as root,ExitStack() as stack:
            authority=stack.enter_context(closing(sqlite3.connect(Path(root)/"authority.db")))
            witness=stack.enter_context(closing(sqlite3.connect(Path(root)/"witness.db")))
            scope=("synthetic-demo",ROOTS[kind],"COLLECTOR-enterprise-proxy")
            key="a"*64
            initialize(authority);provision(authority,scope,key);provision_witness(authority,witness)
            guard=GuardedEnterpriseProxyPublisher(authority,witness,scope,key,0,graph())
            ledger=InvocationLedger(root)
            target=stack.enter_context(EnterpriseProxy(kind))
            owner=EnterprisePreactionOwner(target);target.inject();observation=owner.observe()
            ctx=None
            def load(rid):
                if rid!=RID or ctx is None:raise ValueError("unavailable")
                return deepcopy(ctx)
            def write(rows,*args):
                nonlocal ctx
                ctx=context(rows)
                ctx[0]["run"]["incident_id"]="INC-CI-INGEST-"+digest(ingest(rows)["incidents"][0])[:32]
                if mode=="partial":raise ValueError("partial product publication")
                return {"core":ctx[0],"production_authorized":False,"stored_evidence":ctx[1]["evidence"]}
            def execute():
                return ledger.execute_enterprise_preaction(owner,observation,18110,"fixture",18112,load,A,C,publication_guard=guard)
            with patch("enterprise_proxy_preaction_review.call",side_effect=answer) as calls,patch("core_ingest.create_and_persist",side_effect=write) as create:
                if mode=="partial":
                    with self.assertRaises(ValueError):execute()
                    with self.assertRaises(ValueError):execute()
                    self.assertEqual(witness.execute("SELECT state FROM guard WHERE id=1").fetchone()[0],"BUSY")
                    self.assertEqual(calls.call_count,2);create.assert_called_once()
                    return
                result=execute()
                self.assertEqual(calls.call_count,2);create.assert_called_once()
                self.assertEqual(guard.verify_committed(result,load)["state"],"COMMITTED")
                self.assertFalse(result["action_authorized"])
                with self.assertRaises(ValueError):execute()
                create.assert_called_once()
            target.restore(target_id=target.target_id)
            historical=InvocationLedger.enterprise_preaction_snapshot(ledger.clock,load,RID)
            self.assertEqual(guard.verify_committed(historical,load)["state"],"COMMITTED")
            if mode=="tamper":
                witness.execute("UPDATE guard SET digest=?",("0"*64,));witness.commit()
                with self.assertRaises(Exception):guard.verify_committed(historical,load)

    def test_three_family_guarded_publication(self):
        for kind in KINDS:
            with self.subTest(kind=kind):self.exercise(kind,"normal")

    def test_partial_write_stays_busy_no_retry(self):
        self.exercise("NAS_PROTOCOL_UNAVAILABLE","partial")

    def test_witness_tamper_fails_closed(self):
        self.exercise("VCENTER_API_DOWN","tamper")


if __name__=="__main__":
    unittest.main()
