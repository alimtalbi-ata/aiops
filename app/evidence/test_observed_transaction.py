import unittest
from unittest.mock import patch
from observed_transaction import commit_observed_once, read_observed_independently

PARAMS = dict(token="signed", server_secret=b"s"*32, tenant_id="tenant-a",
              run_id="RUN-1234567890ABCDEF", external_id="baseline")


class Tx:
    def __init__(self, fail_commit=False):
        self.fail_commit = fail_commit
        self.exited = False
        self.entered = False

    def __enter__(self):
        self.entered = True
        return self

    def __exit__(self, kind, value, tb):
        self.exited = True
        if kind is None and self.fail_commit:
            raise OSError("commit outcome unknown")
        return False


class TransactionTests(unittest.TestCase):
    def write(self, factory):
        return commit_observed_once(
            connection_factory=factory, **PARAMS,
            source_base64="YQ==", source_sha256="a"*64,
            idempotency_key="b"*64, evidence_id="EVD-1")

    def test_ack_after_transaction_exit(self):
        tx = Tx()
        with patch("observed_transaction.admit_observed", return_value={"inserted": True}) as writer:
            self.assertEqual(self.write(lambda: tx), {"inserted": True})
            self.assertTrue(tx.exited)
            self.assertEqual(writer.call_count, 1)

    def test_commit_unknown_never_acknowledges_or_retries(self):
        tx = Tx(fail_commit=True)
        count = []
        def factory():
            count.append(1)
            return tx
        with patch("observed_transaction.admit_observed", return_value={"inserted": True}) as writer:
            with self.assertRaises(OSError):
                self.write(factory)
            self.assertTrue(tx.exited)
            self.assertEqual(len(count), 1)
            writer.assert_called_once()

    def test_independent_read_uses_own_connection(self):
        tx = Tx()
        with patch("observed_transaction.read_observed", return_value={"source_bytes": b"a"}) as reader:
            self.assertEqual(read_observed_independently(connection_factory=lambda: tx,
                                                         **PARAMS), {"source_bytes": b"a"})
            self.assertTrue(tx.exited)
            reader.assert_called_once()


if __name__ == "__main__":
    unittest.main()
