"""Offline tie between the E34 producer content report and signed LAB BOM.

The report is not itself signed. Pin its bytes from the verified CI artifact
and authenticate the distribution using a separately expected Ed25519 key.
No OCI import, container, install or original incident is accessed.
"""
import re

from distribution_manifest import read_regular, require, sha, verify
from novashop_e34_core_package import _source_blobs
from oci_transport import parse, read_bom


def review_core_receipt(checkout, *, report_path, bom_path, statement_path,
                        signature_path, public_key_path, expected_source,
                        expected_producer, expected_key_sha, expected_report_sha):
    require(type(expected_report_sha) is str and re.fullmatch(r"sha256:[a-f0-9]{64}",expected_report_sha),
            "missing independently pinned Core report")
    authenticated=verify(statement_path,signature_path,public_key_path,
                         expected_key_sha,expected_source,expected_producer)
    statement=authenticated["statement"]
    raw_bom=read_regular(bom_path,1024**2)
    require(sha(raw_bom)==statement["bom_sha256"],"Core BOM is not the signed BOM")
    bom=read_bom(raw_bom)
    require(bom["source_sha"]==expected_source and bom["classification"]=="DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM",
            "different signed LAB source or topology")
    raw=read_regular(report_path,256*1024)
    require(sha(raw)==expected_report_sha,"unbound Core report bytes")
    report=parse(raw)
    require(type(report) is dict and set(report)=={
        "classification","result","source_sha","manifest_digest","engine_image_id",
        "files","container_started","runtime_qualified","production_authorized","distribution_bom_sha256"}
        and report["classification"]=="V3_E34_CORE_PACKAGE_CONTENT_ONLY"
        and report["result"]=="PASS" and report["source_sha"]==expected_source
        and report["distribution_bom_sha256"]==statement["bom_sha256"]
        and all(report[key] is False for key in ("container_started","runtime_qualified","production_authorized")),
        "foreign or overstated Core report")
    core=bom["images"]["core"]
    require(report["manifest_digest"]==core["manifest_digest"]
            and report["engine_image_id"]==core["engine_image_id"],"report refers to a different producer Core")
    from hashlib import sha256
    expected={name:sha256(data).hexdigest() for name,data in _source_blobs(checkout,expected_source).items()}
    require(report["files"]==expected,"Core report does not match the reviewed Git files")
    return dict(classification="V3_E34_CORE_PRODUCER_REPORT_BOUND_ONLY",result="PASS",
                source_sha=expected_source,bom_sha256=statement["bom_sha256"],
                report_sha256=expected_report_sha,manifest_digest=core["manifest_digest"],
                statement_sha256=authenticated["statement_sha256"],
                files=expected,receipt_of_live_install=False,runtime_qualified=False,
                production_authorized=False)
