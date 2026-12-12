"""Offline smoke test of the actual E32 writer import in the LAB Owner."""
import os
from pathlib import Path
import sys


def require(ok):
    if not ok:
        raise ValueError("unexpected E32 Owner import context")


# -I ignores image PYTHONPATH. Import only from the fixed packaged directories.
sys.path.extend(("/app", "/lab/vertical", "/lab/qa"))
require(len(sys.argv) == 2 and os.getuid() == 1000
        and not any(os.environ.get(k) for k in ("DATABASE_URL", "ADMIN_TOKEN", "AIOPS_INTERNAL_TOKEN"))
        and Path("/lab/source-sha").read_text().strip() == sys.argv[1])
os.environ["AIOPS_INTERNAL_TOKEN"] = "synthetic-import-check-only-never-production"
from core.main import persist_e32_reconciliation
import core.v3_n8n_admission as admission

require(callable(persist_e32_reconciliation)
        and Path(admission.__file__).resolve() == Path("/app/core/v3_n8n_admission.py"))
print("PASS_E32_OWNER_WRITER_IMPORT_NO_EXECUTION")
