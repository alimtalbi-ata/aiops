"""Portable replay of E14 public observations. Build offline, without any model."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys

import enterprise_parametric as workload
from gamma_cmdb_blind import SAFETY, require
from gamma_focus_search import shortlist
from gamma_horizon_cases import rules
from gamma_scenario_guides import GUIDES

HERE = Path(__file__).parent
SEEDS = (20270102, 20270103, 20270104)
FROZEN = "dec0ae7264b42593468645a3356cc6d2bef146082524e1f1a1604e4f86de620c"


def campaign(seed, history=False):
    cfg = workload.config(dict(seed=seed+1000 if history else seed, horizon=60 if history else 120, frequency_pct=85, min_duration=2,
                               max_duration=6, max_users=5, catalog_profile=workload.FULL_PROFILE))
    profile = {"configuration": cfg, "version": workload.VERSION, "plan": workload.plan(cfg)}
    start = datetime.strptime(str(seed), "%Y%m%d").replace(hour=9, tzinfo=timezone.utc)
    if history:
        start -= timedelta(minutes=5)
    frames = []
    for tick in range(1, cfg["horizon"]+1):
        stamp = (start + timedelta(seconds=5*(tick-1))).strftime("%Y-%m-%dT%H:%M:%SZ")
        events = workload.materialize(profile, {"tick":tick,"simulated_at":stamp})
        values = [{k: row[k] for k in workload.PUBLIC_OBSERVATION_FIELDS} for row in events]
        require(all(r["production_authorized"] is False for r in values), "unexpected authorization")
        frames.append(dict(at=stamp, values=values))
    if history:
        return frames
    return dict(frames=frames, episodes=len(profile["plan"]),history=campaign(seed,True))


def build(out, rev):
    require(re.fullmatch("[0-9a-f]{40}",rev),"invalid source")
    out.mkdir(exist_ok=True,parents=True)
    corpus = rules()
    data = dict(revision=rev, campaigns=[campaign(seed) for seed in SEEDS], rules=corpus, **SAFETY)
    foreground = [{k:v for k,v in c.items() if k != "history"} for c in data["campaigns"]]
    original = json.dumps(foreground,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    require(hashlib.sha256(original).hexdigest()=="7d27c290c27a4ed8898ddedad1bcdbe6e4efacc60ed9486072ce02f64b900bdd","P0.60 observations changed")
    # The reference key and old ranking are available to tests only.
    raw = (HERE / "gamma_watch_queries.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest()==FROZEN,"changed evaluation set")
    trials = []
    for query, metric in json.loads(raw):
        rule, = [r for r in corpus if r["metric"] == metric]
        old = shortlist(dict(choices=GUIDES,signals={"log":{"message":query}}))
        require(rule["guide"] in GUIDES.values(),"non-comparable reference")
        trials.append(dict(query=query, expected=metric, previous=old))
    def dump(d):
        return json.dumps(d,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":"))
    (out/"evaluation.json").write_text(dump(trials),encoding="utf-8")
    (out/"watch.json").write_text(dump(data),encoding="utf-8")
    html = (HERE/"gamma_watch.html").read_text(encoding="utf-8")
    for marker, file in (("SIGNALS", HERE.parent/"vertical/gamma_signal_review.js"),
                         ("WATCH", HERE/"gamma_watch.js"),("UI",HERE/"gamma_watch_ui.js")):
        html=html.replace("/*"+marker+"*/",file.read_text(encoding="utf-8"))
    html=html.replace("/*DATA*/",dump(data).replace("<","\\u003c"))
    (out/"GAMMA-Supervision-P061.html").write_text(html,encoding="utf-8")


if __name__=="__main__":
    build(Path(sys.argv[1]), sys.argv[2])
