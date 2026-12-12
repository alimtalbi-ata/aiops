"""Isolate the installed Evidence companion boundary; no service or socket."""
import base64
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

import storage_p2b_installed_probe as probe

RUN = "RUN-1111111111111111"
SIM = "RUN-2222222222222222"
EVD = "EVD-3333333333333333"
HASH = "0"*64


def doc():
    raw = b'{"synthetic":true}'
    bind = dict(run_id=RUN, sim_run_id=SIM, incident_id="INC-CI-STORAGE",
                target="lab-array-01", profile="powermax", revision=2,
                simulator_instance="11111111-2222-4444-8888-111111111111",
                input_sha256=hashlib.sha256(raw).hexdigest())
    return dict(source=probe.SOURCE, external_id="synthetic", observed_at="2026-12-12T02:20:00Z",
                claim="Synthetic storage evidence", confidence=1,
                payload=dict(bind, production_authorized=False, physical_io_verified=False,
                             source_packet_base64=base64.b64encode(raw).decode()),
                provenance=dict(bind, synthetic=True))


class InstalledTransport(unittest.TestCase):
    def test_append_and_read_preserve_fixed_route_and_reference(self):
        calls = []
        stored = dict(doc(), evidence_id=EVD, payload_hash=HASH)
        def http(*args):
            calls.append(args)
            return dict(evidence_id=EVD, payload_hash=HASH, deduplicated=True) if args[0]=="POST" else stored
        ack = probe.serve(dict(op="append", run_id=RUN, document=doc()), http)
        self.assertEqual(ack["evidence_id"], EVD)
        self.assertEqual(probe.serve(dict(op="read", run_id=RUN, evidence_id=EVD), http), stored)
        self.assertEqual(calls, [("POST","/api/evidence",json.dumps(doc(),separators=(",",":")).encode()),
                                 ("GET","/api/evidence/"+EVD)])

    def test_reject_foreign_mutated_or_action_without_http(self):
        def never(*args):
            self.fail("unexpected request")
        valid = dict(op="append", run_id=RUN, document=doc())
        for delta in [dict(run_id=SIM),dict(op="execute"),dict(url="http://example.test")]:
            with self.assertRaises(probe.Refused):
                probe.serve(dict(valid, **delta), never)
        wrong=copy.deepcopy(valid)
        wrong["document"]["payload"]["source_packet_base64"]="e30="
        with self.assertRaisesRegex(probe.Refused, "evidence_packet_refused"):
            probe.serve(wrong, never)
        with self.assertRaises(probe.Refused):
            probe.serve(dict(op="read", run_id=RUN, evidence_id=EVD+"/../execute"), never)

    def test_foreign_read_and_inconsistent_append_reference_fail_once(self):
        foreign = dict(doc(), evidence_id=EVD, payload_hash=HASH)
        foreign["provenance"]["run_id"]=SIM
        with self.assertRaisesRegex(probe.Refused,"evidence_run_binding_refused"):
            probe.serve(dict(op="read",run_id=RUN,evidence_id=EVD), lambda *a:foreign)
        with patch.object(probe, "HTTPConnection") as connector:
            response=connector.return_value.getresponse.return_value
            response.status=307
            with self.assertRaisesRegex(probe.Refused,"evidence_http_refused"):
                probe.request("GET","/api/evidence/"+EVD)
            connector.assert_called_once_with("127.0.0.1",812,timeout=3)
            connector.return_value.request.assert_called_once()

    def test_limits_and_duplicate_keys(self):
        for raw in [b"{}",b'{"op":"read","op":"append"}',b'{"x":"' + b"x"*probe.LIMIT + b'"}']:
            with self.assertRaises(probe.Refused):
                probe.serve(probe._json(raw))


if __name__=="__main__":
    unittest.main()
