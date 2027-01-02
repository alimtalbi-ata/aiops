"""LAB stream adapter. The live reader only counts regular files, never their contents."""
import argparse
import hashlib
import json
import stat
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESOURCE = "NODE-CI-ENT-STORAGE-PAR"
QUOTA = 65536


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def observe(source, probe):
    require(set(probe) == {"used_bytes", "free_bytes", "quota_bytes"} and
            all(type(n) is int for n in probe.values()), "invalid quota probe")
    used, free, quota = (probe[k] for k in ("used_bytes", "free_bytes", "quota_bytes"))
    require(quota == QUOTA and 0 <= used <= quota and used + free == quota, "inconsistent quota")
    return dict(environment="LAB", source=source,
                at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                values=[dict(resource=RESOURCE, metric="capacity_used", unit="percent",
                             value=100 * used / quota, production_authorized=False)])


def submit(root, state, sample, *, resource=RESOURCE, metric="capacity_used"):
    script = HERE / "gamma_watch_stream.cjs"
    if not script.is_file():
        script = HERE / "suivre.cjs"
    args = ["node", str(script)]
    if state is not None:
        args += ["--etat", str(state.resolve())]
    proc = subprocess.run(args, cwd=root, input=json.dumps(sample)+"\n",
                          capture_output=True, text=True, timeout=15)
    require(proc.returncode == 0, "flux refusé, vérifier le catalogue, les dates et la base locale")
    result = json.loads(proc.stdout)
    require(result["source"] == sample["source"] and result["at"] == sample["at"] and
            result["production_authorized"] is False and result["action_authorized"] is False and
            result["worker_submissions"] == 0 and result["root_cause"] == "UNKNOWN", "unsafe reply")
    row, = result["rows"]
    require(row["resource"] == resource and row["metric"] == metric and
            row["unit"] == "percent" and row["values"] == [sample["values"][0]["value"]], "wrong series")
    return result


def binding(folder):
    st = folder.lstat()
    require(folder.name == RESOURCE and stat.S_ISDIR(st.st_mode), "dossier de quota LAB attendu")
    identity = [str(folder.resolve()), st.st_dev, st.st_ino, QUOTA]
    return "LAB-QUOTA-" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:32]


def read_folder(folder, expected):
    require(binding(folder) == expected, "source remplacée")
    before = folder.stat().st_mtime_ns
    used = 0
    for i, item in enumerate(folder.iterdir()):
        st = item.lstat()
        require(i < 4096 and stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "fichier LAB non admissible")
        used += st.st_size
    require(binding(folder) == expected and before == folder.stat().st_mtime_ns, "dossier en modification")
    return observe(expected, dict(used_bytes=used, free_bytes=QUOTA-used, quota_bytes=QUOTA))


def follow(folder, state, count, root=HERE):
    require(1 <= count <= 720 and state.suffix == ".sqlite" and not state.is_symlink()
            and folder.resolve() not in state.resolve().parents, "paramètres LAB invalides")
    source = binding(folder)
    for i in range(count):
        if i:
            time.sleep(5.05)
        sample = read_folder(folder, source)
        print(json.dumps(submit(root, state, sample), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lecture locale du quota logique LAB de 65 536 octets")
    parser.add_argument("--dossier-lab", type=Path, required=True)
    parser.add_argument("--etat", type=Path, required=True)
    parser.add_argument("--nombre", type=int, default=12)
    args = parser.parse_args()
    follow(args.dossier_lab, args.etat, args.nombre, HERE if (HERE/"suivre.cjs").exists() else Path.cwd())
