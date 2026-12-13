"""Admit the private E34 reader to the signed Compose application database.

The pin comes from the boot controller's independent local PostgreSQL read,
never from the connection being admitted, an HTTP payload or an archive.
"""
from dataclasses import dataclass
import ipaddress

from core.v3_novashop_s3_installed_read import _prepare_installed
from shared.novashop_s3_contract import match, require


_IDENTITY = """
SELECT system_identifier::text, d.oid::bigint, current_database()::text,
       session_user::text, pg_is_in_recovery(), host(inet_server_addr()),
       current_setting('transaction_read_only')::boolean
FROM pg_catalog.pg_control_system()
JOIN pg_catalog.pg_database AS d ON d.datname=current_database()
"""


@dataclass(frozen=True)
class _InstalledPostgresPin:
    installation_sha256: str
    system_identifier: str
    database_oid: int
    address: str


def _check_database(conn, pin):
    return _check_database_mode(conn,pin,read_only=True)


def _check_database_mode(conn,pin,*,read_only):
    require(type(read_only) is bool)
    require(type(pin) is _InstalledPostgresPin
            and match(pin.installation_sha256, r"[a-f0-9]{64}")
            and match(pin.system_identifier, r"[1-9][0-9]{0,19}")
            and type(pin.database_oid) is int and 0 < pin.database_oid < 2**32
            and type(pin.address) is str)
    expected = ipaddress.IPv4Address(pin.address)
    require(expected.is_private and not expected.is_loopback and not expected.is_link_local
            and not expected.is_unspecified and not expected.is_multicast and not expected.is_reserved
            and str(expected) == pin.address)
    info = conn.info
    require(info.host == "postgres" and info.port == 5432
            and info.dbname == "aiops" and info.user == "aiops")
    row = conn.execute(_IDENTITY).fetchone()
    require(row == (pin.system_identifier, pin.database_oid, "aiops", "aiops", False, pin.address, read_only))
    return True


def _prepare_with_installed_peer(conn, rid, version, *, pin, read_owner,
                                 expected_oci_image, confirm_runtime):
    """Private adapter only; static pins and live owner readers are boot-owned."""
    require(type(pin) is _InstalledPostgresPin)
    def admit(candidate):
        require(candidate is conn)
        return _check_database(candidate, pin)

    return _prepare_installed(conn, rid, version, read_owner=read_owner,
                              expected_oci_image=expected_oci_image,
                              installation_sha256=pin.installation_sha256,
                              confirm_runtime=confirm_runtime, admit_database=admit)
