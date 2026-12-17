"""Compare immutable installed GAMMA and desktop runs. No live calls or merge authority."""
import json
import struct
import sys
import zipfile
from pathlib import Path
from audit import require, sha, validate
from audit_journey import BASE, check_restore, desktop_sources

HEAD = "4eebac4902c82f55daf48148df9f13d1cffe03ad"
STUDIO = 17088228618
RECEIVER = 17089601905
STEPS = ["file", "diagnostic", "decision", "verification", "learn"]


def verify(ui, shots, sources, delivery):
    require(ui["source_sha"] == HEAD, "wrong receiver")
    require(ui["selection_cleared"] is True and type(ui["sidebar_requests"]) is int
            and ui["sidebar_requests"] == 0, "selection or network")
    require(sources == {"operator.html": ui["overlay_html_sha256"], "operator.css": ui["css_sha256"]}
            and all(delivery[k] == h for k,h in sources.items()), "desktop differs from OCI")
    require([s["name"] for s in ui["sidebar_screenshots"]] == STEPS, "keyboard steps")
    for item in ui["sidebar_screenshots"]:
        raw = shots[item["name"]]
        require(sha(raw) == item["sha256"] and raw.startswith(b"\x89PNG\r\n\x1a\n")
                and struct.unpack(">II", raw[16:24]) == (1920,1080), "installed capture")


def main(folder):
    pins = json.loads((BASE / "installed-pins.json").read_text())
    require(len(pins) == 5 and {p["head"] for p in pins} == {HEAD}
            and {p["id"] for p in pins} == {STUDIO, RECEIVER, 17089378816, 17088183738, 17088044105},
            "mixed candidates")
    desktop, = [p for p in pins if p["id"] == STUDIO]
    path = folder / f"{STUDIO}.zip"
    require("sha256:"+sha(path.read_bytes()) == desktop["digest"], "desktop digest")
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist()) == len(set(z.namelist())) and not z.testzip(), "desktop integrity")
    sources = desktop_sources(path, HEAD)
    checks = validate(folder, [p for p in pins if p["id"] != STUDIO])
    delivery, = [s["files"] for s in checks["sets"] if "files" in s]
    require(sum(s["bound_images"] for s in checks["sets"]) == 40, "command and browser manifests")
    for name, h in delivery.items():
        area = "vertical" if name in (*sources, "http_demo.py") else "kit/release-lab"
        require(sha((BASE.parents[1] / area / name).read_bytes()) == h, "delivery drift "+name)
    with zipfile.ZipFile(folder / f"{RECEIVER}.zip") as z:
        prefix = "tmp/aiops-v3-rootless-ci/full-receiver-proof/"
        def read(name):
            return json.loads(z.read(prefix+name+".json"))
        ui = read("gamma-ux/report")
        pg = read("gamma-postgres-restore")
        rows = check_restore(pg, read("receipt"), ui, read("cold-images")["postgres"]["engine_image_id"], HEAD)
        shots = {k:z.read(prefix+"gamma-ux/sidebar-"+k+".png") for k in STEPS}
    verify(ui, shots, sources, delivery)
    probes = [
        (dict(ui, source_sha="0"*40), shots, sources, "wrong receiver"),
        (dict(ui, selection_cleared=False), shots, sources, "selection or network"),
        (dict(ui, sidebar_requests=1), shots, sources, "selection or network"),
        (ui, shots, {**sources, "operator.css":"0"*64}, "desktop differs from OCI"),
        (dict(ui, sidebar_screenshots=ui["sidebar_screenshots"][::-1]), shots, sources, "keyboard steps"),
        (ui, dict(shots, learn=shots["learn"]+b"x"), sources, "installed capture"),
    ]
    for report, images, files, expected in probes:
        try:
            verify(report, images, files, delivery)
        except ValueError as exc:
            require(str(exc) == expected, "wrong rejection")
        else:
            raise ValueError("accepted mutation "+expected)
    print(json.dumps(dict(candidate=HEAD, run_id=pg["run_id"], parity=True, files=delivery,
                          rows=rows, tables=len(pg["snapshot"]["tables"]), rejected=len(probes),
                          sidebar_requests=ui["sidebar_requests"], selection_cleared=True,
                          temporal_restore=pg["temporal_restore"], collector_restore=pg["collector_restore"],
                          runtime_reexecuted=False, l4="HOLD", production_authorized=False), indent=2, sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
