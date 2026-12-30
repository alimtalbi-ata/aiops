"""Read-only admission of the PostgreSQL peer for the disposable E34 recipe.

The boot controller must supply the identity read inside its selected database
container; this module never turns a first connection into a trusted peer.
It opens no connections and grants no database privileges.
"""
from dataclasses import dataclass
import re


_QUERY = """
SELECT system_identifier::text, d.oid::bigint, current_database()::text,
       session_user::text, inet_client_addr() IS NULL, pg_is_in_recovery()
FROM pg_catalog.pg_control_system()
JOIN pg_catalog.pg_database AS d ON d.datname = current_database()
"""


@dataclass(frozen=True)
class LabDatabasePeer:
    socket_dir: str
    system_identifier: str
    database_oid: int
    database_name: str
    session_role: str


def confirm_peer(conn, expected: LabDatabasePeer) -> None:
    if (type(expected) is not LabDatabasePeer
            or not re.fullmatch(r"/[0-9A-Za-z_./-]+", expected.socket_dir)
            or any(seg in ("", ".", "..") for seg in expected.socket_dir.split("/")[1:])
            or not re.fullmatch(r"[1-9][0-9]{0,19}", expected.system_identifier)
            or type(expected.database_oid) is not int
            or not 0 < expected.database_oid < 2**32
            or expected.database_name != "aiops"
            or expected.session_role != "aiops"):
        raise ValueError("invalid pinned E34 database peer")
    if conn.info.host != expected.socket_dir:
        raise ValueError("E34 database requires the pinned Unix socket")
    row = conn.execute(_QUERY).fetchone()
    if row != (expected.system_identifier, expected.database_oid,
               expected.database_name, expected.session_role, True, False):
        raise ValueError("E34 database peer identity differs from the boot receipt")
