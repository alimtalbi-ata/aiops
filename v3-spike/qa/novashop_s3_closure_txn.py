"""Only existing caller for the private Core transaction: a disposable CI database."""
from core.v3_novashop_s3_reconcile import SOURCE, _record_closure
from shared.novashop_s3_contract import digest

DATABASE = "aiops_e34_transaction_qa"
FIXTURE_INSTALLATION = digest({"scope":"DISPOSABLE_CI_FIXTURE","database":DATABASE})


def qa_database(conn):
    return (conn.info.host in ("127.0.0.1","localhost") and conn.info.dbname==DATABASE
            and conn.execute("SELECT current_database()").fetchone()==(DATABASE,))


def record_disposable_closure(conn, rid, expected_version, *, read_owner, expected_oci_image):
    return _record_closure(conn,rid,expected_version,read_owner=read_owner,
        expected_oci_image=expected_oci_image,installation_sha256=FIXTURE_INSTALLATION,
        confirm_runtime=lambda:FIXTURE_INSTALLATION,admit_database=qa_database)
