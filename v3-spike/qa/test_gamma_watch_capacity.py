"""Reproduce the lengths of the three disk alert bursts with fresh isolated targets."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from gamma_watch_capacity import HERE, RESOURCE, binding, observe, read_folder, require, submit
from lab_capacity_fixtures import CapacityFixture


def check_inputs():
    def refused(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError("unverified reading accepted")
    with TemporaryDirectory() as d:
        path = Path(d)/RESOURCE
        path.mkdir()
        source = binding(path)
        require(read_folder(path, source)["values"][0]["value"] == 0, "empty quota")
        item = path/"sample"
        item.write_bytes(bytes(61440))
        require(read_folder(path, source)["values"][0]["value"] == 93.75, "quota")
        refused(lambda: read_folder(path, "LAB-OTHER"))
        item.write_bytes(bytes(65537))
        refused(lambda: read_folder(path, source))
        item.unlink()
        item.mkdir()
        refused(lambda: read_folder(path, source))
        for bad in [{"load_process_active":False},{"active_connections":0,"query_ok":True},
                    {"used_bytes":0,"free_bytes":0,"quota_bytes":65536}]:
            refused(lambda: observe(source,bad))


def run(root, length):
    with TemporaryDirectory() as d, CapacityFixture("DISK_CAPACITY") as target:
        require(target.classification == "LAB_LOGICAL_QUOTA", "wrong fixture")
        source = "LAB-DISK-"+target.target_id
        state = Path(d)/"local.sqlite"
        cold = Path(d)/"cold.sqlite"
        rows = []
        for i in range(length+1):
            if i:
                time.sleep(5.05)
            if i == 1:
                target.inject()
            raw = target.probe()
            sample = observe(source, raw)
            result = submit(root, state, sample)
            current = result["rows"][0]
            other = submit(root, cold, sample)["rows"][0] if i else None
            if i:
                require(other["state"] == "MISSING_BEFORE" and other["guide"] is None, "unexpected cold advice")
                require(current["state"] == "GUIDE" and current["citations"] == ["t1","t"+str(i+1)]
                        and current["reference_at"] == rows[0]["at"] and current["baseline"] == 0
                        and current["values"] == [93.75], "unbound advice")
            else:
                require(current["state"] == "NORMAL" and current["values"] == [0], "no baseline")
            rows.append(dict(at=sample["at"], raw=raw, measured=current, cold=other and other["state"]))
        require(target.attempts == 0, "unexpected remediation")
        return dict(source=source, records=rows)


def main(root):
    check_inputs()
    doc = (root/"GAMMA-Supervision-P061.html").read_text(encoding="utf-8")
    revision = json.loads(doc.split('id="data">')[1].split('</script>')[0])["revision"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        trials = list(pool.map(lambda length: run(root, length), [2,5,3]))
    require(len({t["source"] for t in trials}) == 3, "target collision")
    report = dict(revision=revision, environment="LAB", trials=trials, worker_submissions=0,
                  action_authorized=False, production_authorized=False, root_cause="UNKNOWN")
    if len(sys.argv)>1:
        raw = json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)
        (root/"capacity.json").write_text(raw,encoding="utf-8")
        page = (HERE/"gamma_watch_capacity.html").read_text(encoding="utf-8")
        (root/"GAMMA-Collecte-P063.html").write_text(page.replace("/*DATA*/",raw.replace("<","\\u003c")),encoding="utf-8")
    print("COLLECTE_OK · 3 quotas isolés · 10 relevés en alerte · 10 conseils avec référence · 0 à froid")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else HERE)
