"""Relecture locale des extraits de la campagne NovaShop 49044515561."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def check(ticket, phase, archive=None):
    item = json.loads(Path(__file__).with_name("incidents.json").read_text())[str(ticket)]
    if archive:
        with zipfile.ZipFile(archive) as source:
            raw = source.read(item["file"])
            if hashlib.sha256(raw).hexdigest() != item["sha256"]:
                raise ValueError("Empreinte de la source incorrecte")
            d = json.loads(raw)
            rows = ([d["missing"][k] for k in ("image", "description", "video")]
                    if ticket == 3 else d["during"]["media"])
            post = [d["restored_image"]] if ticket == 3 else d["after"]["media"]
            signal = {2: lambda: d["after"]["observation"]["value"],
                      3: lambda: d["restored_image"]["sha256"] == d["before"]["media"][0]["sha256"],
                      4: lambda: round(d["after"]["s3_latency"]["value"] * 1000, 3)}[ticket]()
            if type(signal)!=type(item["signal"]) or signal!=item["signal"]:
                raise ValueError("Signal incohérent")
            for key, media in (("during", rows), ("after", post)):
                if [[m["key"], m["status"], m["latency_ms"]] for m in media]!=item[key]:
                    raise ValueError("Mesures incohérentes")
            t, = [v for v in json.loads(source.read("glpi-readback.json"))["tickets"] if v["ticket_id"]==ticket]
            if any(t["binding"][k]!=item[k] for k in ("scenario","run","incident","evidence")):
                raise ValueError("Liaison GLPI incohérente")
    rows=item[phase]
    print(f'LAB #{ticket} | {item["run"]} | {item["evidence"]} | {item["file"]} | {phase}')
    for name,status,ms in rows:
        print(f'{name:30} HTTP {status}   {ms:.3f} ms')
    if phase=="after":
        signal=item["signal"]
        ok=len(rows)==(1 if ticket==3 else 3) and all(v[1]==200 for v in rows)
        ok=ok and {2:signal==1,3:signal is True,4:signal<500 and all(v[2]<500 for v in rows)}[ticket]
        print(item["criteria"], "PASS" if ok else "FAIL", signal)
        return ok
    return True


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ticket", type=int, choices=[2,3,4])
    parser.add_argument("phase",choices=["during","after"])
    parser.add_argument("--archive",type=Path,help="ZIP original de l’artefact 16647206897")
    args=parser.parse_args()
    raise SystemExit(0 if check(args.ticket,args.phase,args.archive) else 1)
