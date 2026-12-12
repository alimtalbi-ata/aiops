"""Native UI/Chromium fixture renderer using the existing no-write capture."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

from e32_native_receiver_reconcile import capture_temporal_ui, docker, inspect_one, require
from e32_temporal_capture_diagnostics import CaptureFailure


def main():
    ui,browser=sys.argv[1:]
    artifact=Path(os.environ["RUNNER_TEMP"])/"e32-ui-echo"
    proof=json.loads((artifact/"witness.json").read_bytes())
    require(proof.get("fixture_only") is True and proof["source_sha"]==os.environ["GITHUB_SHA"])
    refs={"temporal-ui":ui,"enterprise-browser":browser}
    sealed={}
    for role,ref in refs.items():
        info,=json.loads(docker("image","inspect",ref))
        require(ref in info["RepoDigests"])
        sealed[role]={"engine_image_id":info["Id"]}
    try:
        receipt=capture_temporal_ui(SimpleNamespace(source_sha=proof["source_sha"]),
            {"images":{role:{"reference":ref} for role,ref in refs.items()}},sealed,proof,artifact)
    except CaptureFailure as exc:
        receipt={"classification":"E32_NATIVE_TEMPORAL_UI_ECHO_TEST_ONLY","result":"FAIL","capture_phase":exc.phase}
    receipt.update(qualification_scope="ECHO_ONLY_NOT_SIGNED_E32",product_actions=0)
    (artifact/"capture-receipt.json").write_text(json.dumps(receipt,sort_keys=True)+"\n")
    print(json.dumps(receipt,sort_keys=True))
    require(receipt["result"]=="PASS")


if __name__=="__main__":
    main()
