"""Build a receiver-side campaign script from the admitted signed recipe.
The original bundle is never modified. No Docker mutation is performed here.
"""
import hashlib
from pathlib import Path
from oci_transport import require

def render_campaign(recipe: Path, expected_sha: str) -> str:
    raw = recipe.read_bytes()
    require(not recipe.is_symlink() and hashlib.sha256(raw).hexdigest() == expected_sha,
            "signed campaign recipe identity")
    text = raw.decode("utf-8")
    marker = "export V3_DB_PASSWORD="
    require(text.count(marker) == 1, "unexpected campaign recipe")
    body = text[text.index(marker):]
    old = '"V3_ENTERPRISE_CONSOLE_BUSINESS_LAB" if os.environ.get("V3_CONSOLE_BUSINESS")=="1" else "V3_ENTERPRISE_COLD_RUNTIME_LAB"'
    require(body.count(old) == 1, "unexpected campaign classification")
    body = body.replace(old, '"V3_FULL_ENTERPRISE_APPLIANCE_LAB"')
    old = 'if os.environ.get("V3_CONSOLE_BUSINESS")=="1":'
    require(body.count(old) == 1, "unexpected receipt binding")
    body = body.replace(old, 'if True:')
    for old, new in (("V3_EXPECTED_CONSOLE_RECEIPT","V3_FULL_RECEIPT_SHA"),
                     ("V3_EXPECTED_CONSOLE_ARCHIVE","V3_FULL_ARCHIVE_SHA"),
                     ("V3_EXPECTED_CONSOLE_DAEMON","V3_FULL_RECEIVER_DAEMON")):
        require(body.count(old) == 1, "unexpected receipt field")
        body = body.replace(old, new)
    return body
