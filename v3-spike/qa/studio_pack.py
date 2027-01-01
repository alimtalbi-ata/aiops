"""Assemble the isolated replay run without modifying its video or JSON receipts."""
from pathlib import Path
from datetime import datetime
import re
import hashlib, json, subprocess, sys, zipfile

artifacts=[[18413675427,"a14e909d5c6ffeaeaab13ef5001cba4353fe5425f987ee21d3fd0eefe3d26570","proof-53167709105"],[18413365392,"70812708db9f95632edbfd4ad6186c0d0c8b8a4e7260255c031cf10f6d8e12f1","s3-2-unanswered"],[18413157315,"f31baf2524971cc237d95e0232c792e588f8894e7b4b2c9e20eb92426c799635","s3-4-standard"],[18412831690,"6c408476fef25afe9b0efc560934333b57921c26abcba1950ee7a69642341ca1","s3-4-precheck"],[18412454779,"5b7cff219132a48d2cd4eadada9c4bbb06125235dc759efc282f76937a909b85","s3-3-standard"],[18412438321,"e1063153deed6fa08872dd382eecfb01cea40436fb9deb9786f4c8951e3f76e0","s3-2-standard"]]
names={"s3-2-standard":"Panne S3 · Simulation validée","s3-3-standard":"Image absente · Refus",
       "s3-4-standard":"Latence · Simulation validée","s3-2-unanswered":"Panne S3 · Sans réponse",
       "s3-4-precheck":"Latence · Échec du précontrôle"}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def synchronize(ticket, marks, events, report):
    prefix = f"Démo GLPI nº {ticket} · "
    roles = ["Analyst", "Critic", "Politique", "HITL proposé", "Mattermost · Coordination",
             "Mattermost · Analyst", "Mattermost · Critic", "Mattermost · Astreinte SRE",
             "Mattermost · Coordination"]
    labels = ["Avis Analyst", "Avis Critic", "Politique", "Question HITL",
              "Mattermost · Rattachement", "Mattermost · Analyst", "Mattermost · Critic",
              "Mattermost · Question SRE", "Mattermost · Décision attendue"]
    assert [e["source"] for e in events] == roles
    assert events[4]["title"].startswith(f"Ticket GLPI #{ticket} · ")
    assert events[8]["title"].startswith("Décision humaine requise")
    mapping = {prefix + label: i for i, label in enumerate(labels)}
    mapping[prefix + "Rapport"] = "report"
    links = [mapping.get(m["label"]) for m in marks]
    assert [i for i in links if i is not None] == [*range(9), "report", 0]
    lines = report.splitlines()
    def field(name):
        value, = [line for line in lines if line.startswith(name + " · ")]
        return value
    reason = [line for line in lines if line.startswith(("Accord de simulation · ", "Refus · "))]
    decision = field("Décision sur le plan")
    assert len(reason) == (0 if decision.endswith("Aucune autorisation") else 1)
    return links, dict(source="Rapport GLPI · Simulation", title=field("État local"),
                       why="\n".join([decision, *reason, field("Suite")]))


def glpi_steps(d, journal, report):
    ticket = journal["ticket"]
    lines = report.splitlines()
    assert lines[1].startswith(f"GLPI nº {ticket} · ")
    assert lines[3] == d["incident_id"]
    assert lines[4] == journal["run_id"] + " · " + journal["evidence_id"]
    start = datetime.fromisoformat(d["started_at"].replace("Z", "+00:00"))
    events = [e for e in journal["events"] if e["kind"] == "Interaction locale"]
    headers = [e["utc"] + "  " + e["title"] for e in events]
    positions = []
    for header in headers:
        assert lines.count(header) == 1
        positions.append(lines.index(header))
    positions.append(next(i for i, line in enumerate(lines) if line.startswith("Suite · ")))
    steps = []
    for e, first, last in zip(events, positions, positions[1:]):
        assert e["source"] == "GLPI" and first < last
        elapsed = datetime.fromisoformat(e["utc"].replace("Z", "+00:00")) - start
        ms = round(elapsed.total_seconds() * 1000)
        index, = [i for i, m in enumerate(d["markers"]) if abs(m["offset_ms"] - ms) <= 1]
        assert d["markers"][index]["label"].startswith(f"Démo GLPI nº {ticket} · ")
        assert not steps or index > steps[-1]["index"]
        detail = "\n".join(lines[first+1:last]).strip()
        assert detail
        steps.append(dict(index=index, utc=e["utc"], title=e["title"], detail=detail))
    assert len(steps) >= 6 and d["markers"][steps[-1]["index"]]["label"].endswith(" · Rapport")
    return steps


def noc_metrics(ticket, steps, report):
    def reads(step, phase):
        lines = step["detail"].splitlines()
        assert lines[0] == f"python incident_cli.py {ticket} {phase}"
        rows = []
        for line in lines[1:]:
            if line.startswith("products/"):
                match = re.fullmatch(r"products/1/(\S+) +HTTP (\d{3}) +(\d+\.\d{3}) ms", line)
                assert match
                name, code, ms = match.groups()
                rows.append(dict(name=name, code=int(code), ms=float(ms)))
        assert [row["name"] for row in rows] == ["image.png", "description.txt", "demo.mp4"]
        return rows

    cli, = [s for s in steps if s["title"].startswith("Collecte CLI · ")]
    during = reads(cli, "during")
    errors = sum(r["code"] != 200 for r in during)
    peak = max(r["ms"] for r in during)
    assert f"Erreurs HTTP · {errors}/3    Maximum · {peak:.3f} ms" in cli["detail"].splitlines()
    status, = [line for line in report.splitlines() if line.startswith("Contrôle de santé historique · ")]
    health = [s for s in steps if s["title"] == "Santé · PASS"]
    assert status == "Contrôle de santé historique · " + ("PASS" if health else "Non effectué")
    after = None
    limit = None
    if ticket == 4:
        assert "seuil de 500 ms" in report
        limit = 500
    if health:
        final, = health
        assert final == steps[-1] and "Contrôle historique uniquement." in final["detail"]
        after = reads(final, "after")
        assert all(r["code"] == 200 and (not limit or r["ms"] < limit) for r in after)
    return dict(during=during, after=after, limit=limit, cli=cli["index"], final=steps[-1]["index"])


def capture_frames(folder, marks, video_hash):
    video = str(folder / "lecture.webm")
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "frame=pts_time", "-of", "csv=p=0", video], text=True)
    times = [round(float(t)*1000) for t in raw.splitlines()]
    assert times == sorted(times) and times[0] == 0
    shots = []
    for i, (mark, following) in enumerate(zip(marks, marks[1:])):
        start = mark["offset_ms"]
        end = min(times[-1], following["offset_ms"])
        if end - start < 500:
            continue
        frames = [n for n, t in enumerate(times) if start+20 <= t <= end-100]
        if not frames:
            continue
        n = min(frames, key=lambda n: abs(times[n] - (start + (end-start)*0.7)))
        # This pinned recording briefly returns to the report during the last Analyst marker.
        if folder.name == "s3-2-standard" and i == 27:
            assert mark["label"].endswith(" · Avis Analyst")
            n = times.index(54544)
            assert n in frames
        shots.append(dict(index=i, label=mark["label"], frame=n, ms=times[n],
                          file=f"capture-{len(shots)+1:02}.webp"))
    assert shots
    select = "+".join(f"eq(n\\,{shot['frame']})" for shot in shots)
    subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf", "select="+select,
        "-vsync", "0", "-c:v", "libwebp", "-quality", "91", "-f", "image2",
        str(folder / "capture-%02d.webp")], check=True)
    assert len(list(folder.glob("capture-*.webp"))) == len(shots)
    for shot in shots:
        shot["sha256"] = digest(folder / shot["file"])
    (folder / "captures.json").write_text(json.dumps(dict(video_sha256=video_hash,
        playback_sha256=digest(Path(video)), captures=shots), ensure_ascii=False, indent=2))
    return shots


def pair_paths(a, b, expected):
    for field in ("ticket", "run", "proof", "incident", "scenario", "evidence_hash", "events"):
        assert a[field] and a[field] == b[field], field
    assert a["metrics"]["during"] == b["metrics"]["during"]
    assert a["video"] != b["video"]
    split = next((i for i, (x, y) in enumerate(zip(a["steps"], b["steps"]))
                  if (x["title"], x["detail"]) != (y["title"], y["detail"])), None)
    assert split == expected
    a.update(peer=b["folder"], split=split)


def build(src, dest, demo):
    dest.mkdir(parents=True,exist_ok=False)
    assert digest(demo)=="c42fa82c5e0d7cc54f22480088d5d261e491c51a64267f3561fb77fa0a4ff046"
    (dest/"GAMMA-Preuves-S3.html").write_bytes(demo.read_bytes())
    views={}
    for aid,sha,key in artifacts:
        archive=src/f"{aid}.zip"
        assert digest(archive)==sha
        folder=dest/(key if key in names else "twin")
        folder.mkdir()
        with zipfile.ZipFile(archive) as z:
            for filename in z.namelist():
                assert Path(filename).name==filename
                (folder/filename).write_bytes(z.read(filename))
        if key not in names:
            assert (folder/"source.txt").read_text().strip()=="archive"
            assert (folder/"GAMMA-43-incidents.html").is_file()
            continue
        def read(name):
            return json.loads((folder/name).read_text())
        video,=folder.glob("*.webm")
        meta=video.with_suffix(".json")
        d=read(meta.name)
        journal=read("journal.json")
        review=read("bilan.json")
        ticket=int(key.split("-")[1])
        assert d["video"]==video.name and digest(video)==d["video_sha256"]==review["video"]["video_sha256"]
        assert journal["ticket"]==ticket and review["operational_decision"]=="DENY"
        assert review["scenario_id"]==journal["scenario_id"] and journal["evidence_id"]==review["evidence"][0]["evidence_id"]
        assert all(obj["production_authorized"] is False for obj in [review,journal,d])
        for attr in ("run_id","incident_id"):
            assert d[attr]==review[attr]==journal[attr]
        marks=d["markers"]
        assert len(marks)==review["video"]["marker_count"]
        assert all(0<=a["offset_ms"]<=b["offset_ms"] for a,b in zip(marks,marks[1:]))
        events=[e for e in journal["events"] if e["kind"] in ("Lecture guidée","Scénario LAB")]
        assert len(events)==9 and sum(e["source"].startswith("Mattermost") for e in events)==5
        subprocess.run(["ffmpeg","-v","error","-i",str(video),"-map","0:v:0","-c","copy","-bitexact",str(folder/"lecture.webm")],check=True)
        assert digest(video)==d["video_sha256"]
        links, outcome = synchronize(ticket, marks, events, (folder/f"GLPI-{ticket}-rapport.txt").read_text())
        steps = glpi_steps(d, journal, (folder/f"GLPI-{ticket}-rapport.txt").read_text())
        metrics = noc_metrics(ticket, steps, (folder/f"GLPI-{ticket}-rapport.txt").read_text())
        views[key]=dict(metrics=metrics, shots=capture_frames(folder, marks, d["video_sha256"]), steps=steps,links=links,outcome=outcome,name=names[key],ticket=ticket,run=d["run_id"],proof=journal["evidence_id"],
                       incident=d["incident_id"],scenario=review["scenario_id"],evidence_hash=review["evidence"][0]["payload_hash"],
                       marks=marks,events=events,video=video.name,meta=meta.name,folder=key)
    pair_paths(views["s3-2-standard"], views["s3-2-unanswered"], 5)
    pair_paths(views["s3-4-standard"], views["s3-4-precheck"], 8)
    payload=json.dumps([views[k] for k in names],ensure_ascii=False).replace("<",r"\u003c")
    html=Path(__file__).with_name("studio_pack.html").read_text().replace("/*DATA*/",payload)
    (dest/"index.html").write_text(html)
    (dest/"SHA256SUMS").write_text("".join(f"{digest(p)}  {p.relative_to(dest)}\n" for p in sorted(dest.rglob("*")) if p.is_file()))

if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
