"""D: evidence-only comparison. Never authorize installation or a merge."""
import json
import re
import struct
import sys
import zipfile
from pathlib import Path
from audit import require, sha, validate

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parents[1] / "kit/release-lab"))
from e17_pg_restore import ENTERPRISE_TABLES


def check_restore(pg, cold, ui, image, receiver):
    require(pg["receiver_sha"] == ui["source_sha"] == receiver and pg["run_id"] == ui["run_id"]
            and pg["evidence_count"] == ui["evidence_count"] == 4, "foreign journey")
    require(pg["image_id"] == image and all(pg[k] == cold[k] for k in
            ("source_sha", "receiver_daemon", "archive_sha256", "bom_sha256")), "foreign receiver")
    require(pg["result"] == "PASS" and pg["network"] == "none"
            and pg["source_unchanged"] is pg["overwrite_rejected"] is pg["synthetic"] is True
            and pg["production_authorized"] is pg["runtime_qualified"] is False, "restore scope")
    tables = pg["snapshot"]["tables"]
    require(set(tables) == ENTERPRISE_TABLES and tables["runs"]["rows"] == 2
            and tables["evidence"]["rows"] == 4, "unexpected inventory")
    require(all(type(v["rows"]) is int and v["rows"] >= 0 and
                re.fullmatch("sha256:[a-f0-9]{64}", v["sha256"]) for v in tables.values()), "table digest")
    return sum(t["rows"] for t in tables.values())


def desktop_sources(path, head):
    with zipfile.ZipFile(path) as z:
        require(z.read("commit.txt").decode().strip() == head, "browser SHA")
        files = z.read("SHA256SUMS").decode().splitlines()
        require({line.split()[1] for line in files} == set(z.namelist())-{"SHA256SUMS"}, "missing checksums")
        for line in files:
            h, name = line.split()
            require(sha(z.read(name)) == h, "desktop checksum")
        for w,h in ((1366,768),(1440,900),(1600,1000),(1920,1080)):
            for view in ("catalog-context","file","diagnostic","decision","verification","learn"):
                raw = z.read(f"gamma-{w}x{h}-{view}.png")
                require(raw[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II",raw[16:24]) == (w,h), "viewport")
        sources = {}
        for line in z.read("sources.sha256").decode().splitlines():
            h, name = line.split()
            require(name in ("v3-spike/vertical/operator.html","v3-spike/vertical/operator.css")
                    and sha((BASE.parents[2]/name).read_bytes()) == h, "foreign candidate UI")
            sources[Path(name).name] = h
        require(set(sources) == {"operator.html","operator.css"}, "UI inventory")
    return sources


def audit(folder):
    pins = json.loads((BASE / "journey-pins.json").read_text())
    by_id = {p["id"]: p for p in pins}
    require(len(pins) == len(by_id) == 6, "inventory")
    for p in pins:
        path = folder / (str(p["id"])+".zip")
        require("sha256:"+sha(path.read_bytes()) == p["digest"], "archive digest")
        with zipfile.ZipFile(path) as z:
            require(len(z.namelist()) == len(set(z.namelist())) and not z.testzip(), "zip integrity")
    def archive(i):
        return zipfile.ZipFile(folder / (str(i)+".zip"))
    # Reuse D checks for the packaged overlay, cold receiver and command manifests.
    checks = validate(folder, [by_id[i] for i in (17086659944,17087745606,17087613582,17088225188)])
    require(sum(s["bound_images"] for s in checks["sets"]) == 40, "manifest coverage")
    delivered, = [s["files"] for s in checks["sets"] if "files" in s]
    with archive(17087745606) as z:
        def read(name):
            path, = [n for n in z.namelist() if n.endswith("/full-receiver-proof/"+name+".json")]
            return json.loads(z.read(path))
        cold, ui, pg = map(read, ("receipt","gamma-ux/report","gamma-postgres-restore"))
        image = read("cold-images")["postgres"]["engine_image_id"]
    def verify(value):
        return check_restore(value, cold, ui, image, by_id[17087745606]["head"])
    total = verify(pg)
    probes = dict(run_id="foreign", receiver_sha="0"*40, network="bridge", image_id="foreign",
                  source_unchanged=False, overwrite_rejected=False, production_authorized=True,
                  snapshot=dict(pg["snapshot"], tables={}))
    for k,v in probes.items():
        try:
            verify(dict(pg, **{k:v}))
        except ValueError:
            continue
        raise ValueError("accepted mutation "+k)
    sources = desktop_sources(folder / "17087842621.zip", by_id[17087842621]["head"])
    with archive(17086302492) as z:
        handoff = json.loads(z.read("learn-handoff.json"))
        require(handoff["checked"] == 9 and handoff["rejected"] == 42 and
                handoff["new_inference"] is handoff["production_authorized"] is False
                and handoff["source_sha"] == "5d8e23fca3c87b24f49d637112d7e3d49393f1fe", "B scope")
    differences = sorted(k for k in sources if sources[k] != delivered[k])
    return dict(l4="HOLD", production_authorized=False, runtime_reexecuted=False,
                browser_sha=by_id[17087842621]["head"], receiver_sha=pg["receiver_sha"],
                handoff_sha=by_id[17086302492]["head"], handoff=handoff,
                browser=sources, installed={k:delivered[k] for k in sources}, differences=differences,
                run_id=pg["run_id"], tables=len(pg["snapshot"]["tables"]), rows=total,
                backup_bytes=pg["backup_bytes"], temporal=pg["temporal_restore"], collector=pg["collector_restore"],
                rejected=len(probes), desktop_views=24, command_views=36, installed_views=4)


if __name__ == "__main__":
    result = audit(Path(sys.argv[1]))
    if "--require-installed" in sys.argv:
        require(not result["differences"], "desktop differs from OCI")
    print(json.dumps(result, indent=2, sort_keys=True))
