"""Read the same real PostgreSQL peer twice over its private socket."""
from dataclasses import replace
import os
import unittest

import psycopg

from novashop_s3_lab_db_peer import LabDatabasePeer, confirm_peer


class DatabasePeer(unittest.TestCase):
    def setUp(self):
        env = os.environ
        cluster, oid = env["E34_TEST_PEER"].split("|")
        self.peer = LabDatabasePeer(env["E34_TEST_SOCKET"], cluster, int(oid), "aiops", "aiops")
        self.conn = psycopg.connect(host=self.peer.socket_dir, dbname="aiops",
                                   user="aiops", connect_timeout=3, autocommit=True)
        self.addCleanup(self.conn.close)

    def test_match_before_and_inside_transaction(self):
        confirm_peer(self.conn, self.peer)
        with self.conn.transaction():
            confirm_peer(self.conn, self.peer)
        self.assertTrue(self.conn.execute("SELECT inet_client_addr() IS NULL").fetchone()[0])

    def test_reject_substituted_socket_cluster_or_database_oid(self):
        for changed in (
            replace(self.peer, socket_dir=self.peer.socket_dir + "-other"),
            replace(self.peer, system_identifier="1"),
            replace(self.peer, database_oid=self.peer.database_oid + 1),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                confirm_peer(self.conn, changed)

    def test_same_socket_and_cluster_do_not_authorize_another_database(self):
        with psycopg.connect(host=self.peer.socket_dir, dbname="postgres",
                             user="aiops", autocommit=True) as other:
            with self.assertRaises(ValueError):
                confirm_peer(other, self.peer)
