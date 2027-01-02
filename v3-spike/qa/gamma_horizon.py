"""Reproduce the 16 E10 windows with frozen P0.57 retrieval and single-field contracts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import gamma_focus as focus
from gamma_cmdb_blind import SAFETY, ROLES, read, require, save, canonical, check_wire
from enterprise_context import digest
from gamma_focus_search import shortlist

INPUT = "61ba841027c46fa5f1076f4c8428d2c03914ee8c0e3f1a22b38e4590a58a386e"
FORM = "single"
PAGE = "GAMMA-Triage-LAB.html"
HERE = Path(__file__).parent


def questions(public, role):
    require(digest(public) == INPUT and len(public) == 16 and role in ROLES, "wrong E10 inputs")
    items = {}
    for key, wire in sorted(public.items()):
        check_wire(key, wire)
        candidates = shortlist(wire)
        for mode in focus.MODES:
            items[digest([key,mode])] = focus.project(wire, role, mode, candidates)
    require(len(items)==48, "incomplete set")
    return items


def prepare(folder):
    from gamma_horizon_cases import catalog
    public = {row["key"]:row["wire"] for row in catalog() if row["group"]=="E10"}
    for role in ROLES:
        questions(public, role)
    save(folder/"e10.json",public)


def collect(folder, role, part, revision):
    # This process receives only the frozen public file. It never needs a labelled row.
    public = read(folder/"e10.json")
    batch = focus.segment(questions(public, role),role,part)
    meta = focus.metadata(public,role,part,revision,FORM)
    port = 18134 + ROLES.index(role)
    provider = focus.config(dict(model=meta["model"], endpoint=f"http://127.0.0.1:{port}/v1/chat/completions"))
    start = focus.attest(port, meta["model"], meta["model_sha256"])
    receipts = {}
    path = folder/focus.stamp(role, part, FORM)
    for key, (payload, choices, refs) in batch.items():
        raw, status = focus.transport(provider, payload, FORM)
        item = dict(role=role,key=key,request=digest(payload),status=status,answer=canonical(raw,status,choices,refs))
        receipts[key] = dict(item, sha256=digest(item))
        save(path,dict(meta,attestation=start,receipts=receipts,complete=False))
        print(role, part, len(receipts), "of", len(batch))
    require(start == focus.attest(port,meta["model"],meta["model_sha256"]), "model changed")
    save(path,dict(meta,attestation=start,receipts=receipts,complete=True))


def screen_pair(first, rotated, wire, local):
    """Check normalized answers without the scenario, expected answer, rank or score."""
    required = {key for key, s in wire["signals"].items() if s["phase"] in ("baseline", "incident")}
    if len(required)!=2 or {wire["signals"][k]["phase"] for k in required}!={"baseline","incident"}:
        return "MISSING"
    pair=[]
    for receipt in (first, rotated):
        answer=receipt.get("answer")
        if receipt.get("status")!="RECEIVED" or not isinstance(answer,dict):
            return "INVALID"
        if answer.get("abstain") is True:
            return "ABSTAIN"
        if answer.get("root_cause")!="UNKNOWN":
            return "CAUSE"
        refs=answer.get("signals")
        if not isinstance(refs,list) or len(refs)!=2 or not all(isinstance(k,str) for k in refs) or set(refs)!=required:
            return "CITATIONS"
        guide=wire["choices"].get(answer.get("choice"))
        if not guide:
            return "INVALID"
        pair.append(guide)
    if pair[0]!=pair[1]:
        return "ORDER"
    return "MATCH" if local and pair[0]==local else "SCOPE"


def compare(rows, folder, rev):
    public = read(folder/"e10.json")
    require(digest(public) == INPUT and public == {r["key"]: r["wire"] for r in rows if r["group"]=="E10"},
            "collection and scoring cohorts differ")
    qs = {r:questions(public,r) for r in ROLES}
    replies = {r:focus.verify(folder,public,r,rev,qs[r],FORM) for r in ROLES}
    from gamma_horizon_cases import rules
    controls = {(r["resource"],r["metric"]):r["guide"] for r in rules()}
    results = {}
    for row in rows:
        if row["group"] != "E10":
            continue
        key = row["key"]
        a = row["sample"]["signals"][0]
        local = controls.get((a["resource"],a["metric"]))
        screening = {}
        entry = {}
        for role in ROLES:
            views = {}
            for mode in focus.MODES:
                q = digest([key,mode])
                case = row if mode!="partial" else dict(row, target=None)
                views[mode] = focus.outcome(case,replies[role][q])
            entry[role] = views
            screening[role] = screen_pair(replies[role][digest([key,"full"])],
                                          replies[role][digest([key,"rotation"])],row["wire"],local)
        missing = ["baseline" if "BEFORE" not in qs[r][digest([key,"partial"])][2] else "incident" for r in ROLES]
        require(missing[0]==missing[1],"inconsistent masking")
        results[key] = dict(roles=entry,missing=missing[0],screening=screening)
    scores = {}
    for role in ROLES:
        values = [r["roles"][role] for r in results.values()]
        totals = {m:Counter(v[m]["verdict"] for v in values) for m in focus.MODES}
        def stable(v):
            return v["full"]["verdict"] == v["rotation"]["verdict"] == "ALIGNED"
        scores[role] = dict(totals, stable=sum(map(stable,values)),
            all_three=sum(stable(v) and v["partial"]["verdict"]=="EXPECTED_ABSTENTION" for v in values),
            changed=sum(v["full"]["guide"] != v["rotation"]["guide"] for v in values),
            transport=Counter(r["status"] for r in replies[role].values()))
    return dict(schema="gamma.horizon.v1",revision=rev, protocol=focus.contract(FORM)[2],
                input_sha256=INPUT, results=results,scores=scores, **SAFETY)


def render(folder, rev, with_models, *, collection=None):
    from gamma_cmdb_controls import recommend
    from gamma_horizon_cases import catalog, rules
    require(re.fullmatch(r"[a-f0-9]{40}",rev),"incomplete revision")
    rows = catalog()
    settings = rules()
    notes = read(HERE / "gamma_horizon_messages.json")
    require(set(notes) == {r["label"] for r in rows if r["group"] == "E10"}, "wrong summaries")
    study = compare(rows,folder,collection or rev) if with_models else None
    samples = []
    benchmark = Counter()
    for r in rows:
        sample = dict(key=r["key"],group=r["group"],window=r["sample"],
                      input_sha256=r["input_sha256"],incident_sha256=r["incident_sha256"],
                      source_hashes=r["source_hashes"])
        if r["group"] == "E10":
            sample["summaries"] = dict(zip(("log","event"),notes[r["label"]],strict=True))
            ranked = shortlist(r["wire"])
            target = r["wire"]["choices"][r["target"]]
            rank = ranked.index(target)+1 if target in ranked else None
            previous = recommend(r["sample"]["signals"][0]["resource"],r["wire"]["signals"])
            sample.update(rank=rank,ranked=ranked,reference=target)
            benchmark.update(dict(first=int(rank==1), in_five=int(bool(rank)), previous=int(previous["state"]=="SRE_GUIDE")))
        samples.append(sample)
    manifest = dict(schema="gamma.horizon.lab.v1", revision=rev, benchmark=benchmark, rules=settings,
                    samples=samples, study=study, **SAFETY)
    save(folder/"triage.json", manifest)
    template = (HERE/"gamma_horizon.html").read_text(encoding="utf-8")
    engine = (HERE.parent/"vertical"/"gamma_signal_review.js").read_text(encoding="utf-8")
    ui = (HERE/"gamma_horizon_ui.js").read_text(encoding="utf-8")
    data = json.dumps(manifest,ensure_ascii=False,sort_keys=True,allow_nan=False).replace("<","\\u003c")
    html = template.replace("/*ENGINE*/",engine).replace("/*UI*/",ui).replace("/*MANIFEST*/",data)
    (folder/PAGE).write_text(html,encoding="utf-8")
    print("GAMMA_LAB",len(samples),dict(benchmark),study["scores"] if study else "without inference")


COLLECTION = "3f67a27a3248575209ddde9c7e73f95579c1a5a1"
ARCHIVE = "67eb031d39c57a71b8bd62f4deb44f952ab197b90cabd15d379307d28ba87e02"


def replay(folder, revision):
    """Regenerate inputs and score the first archived responses without inference or a network."""
    archive = read(HERE / "gamma_horizon_replay.json")
    require(digest(archive) == ARCHIVE and archive["revision"] == COLLECTION, "modified LAB archive")
    files = archive["files"]
    require(set(files) == {focus.stamp(role, part, FORM) for role in ROLES
                           for part in range(focus.PARTS[role])}, "unexpected archive members")
    prepare(folder)
    for name, receipt in files.items():
        save(folder / name, receipt)
    render(folder, revision, True, collection=COLLECTION)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("prepare","collect","review","offline","replay"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--role",choices=ROLES)
    parser.add_argument("--part", type=int)
    args = parser.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    if args.step == "prepare":
        prepare(args.folder)
    elif args.step == "collect":
        collect(args.folder,args.role,args.part,args.revision)
    elif args.step == "replay":
        replay(args.folder,args.revision)
    else:
        render(args.folder,args.revision,args.step=="review")


if __name__=="__main__":
    main()
