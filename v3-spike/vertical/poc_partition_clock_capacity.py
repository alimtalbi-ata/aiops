"""Durable partitioned LAB qualification using the existing EnterpriseClock.

Independent private SQLite worlds, not a deployed multi-tenant database.
The E2 publication adapter is a fixture; no Core/Evidence/Worker calls.
"""
import argparse
from contextlib import closing
import json
import os
import sqlite3
from pathlib import Path
import time
from enterprise_clock import EnterpriseClock
from enterprise_context import digest
from enterprise_parametric import EXPANDED_PROFILE
from enterprise_partition_capacity import PROFILES,measure,require
from poc_real_modeled_twin import publish_fixture
from test_enterprise_datacenter_scenarios import graph

WINDOWS=(4,8,12,16)
def namespace(i):return "PART-%04d"%i
def configuration(i):
    return {"seed":42+i,"horizon":16,"frequency_pct":100,"min_duration":1,
            "max_duration":3,"max_users":5,"catalog_profile":EXPANDED_PROFILE}

def prepare(root,count):
    require(type(count) is int and 1<=count<=max(PROFILES.values()),"invalid partition count")
    root.mkdir(mode=0o700)
    g=graph(include_facilities=False,include_storage=False)
    calls=0
    def fixture(rows):
        nonlocal calls
        calls+=1
        return publish_fixture(rows)
    start=time.perf_counter()
    for i in range(count):
        folder=root/namespace(i)
        folder.mkdir(mode=0o700)
        clock=EnterpriseClock(folder)
        clock.configure_parametric(configuration(i),g)
        for tick in range(1,17):clock.advance(tick,fixture)
    return {"worlds":count,"committed_ticks":16*count,"fixture_publications":calls,
            "materialization_seconds":time.perf_counter()-start}

def measure_worlds(root,count):
    g=graph(include_facilities=False,include_storage=False)
    require(root.is_dir() and {p.name for p in root.iterdir()}=={namespace(i) for i in range(count)},"world inventory mismatch")
    receipts=[]
    for tick in WINDOWS:
        def rows():
            for i in range(count):
                folder=root/namespace(i)
                require(not folder.is_symlink() and (folder/"enterprise-e2"/"world.sqlite3").is_file(),"missing world")
                clock=EnterpriseClock(folder)
                with closing(clock.connect()) as db:
                    require(db.execute("SELECT COUNT(*) FROM journal").fetchone()[0]==16
                        and db.execute("SELECT COUNT(*) FROM parametric_ticks").fetchone()[0]==16,"incomplete clock")
                public=clock.parametric_observations()
                yield namespace(i),g,[r for r in public if r["tick"]<=tick]
        result=measure(rows(),through_tick=tick,allow_legacy_unsupported=True)
        require(result["totals"]["partitions"]==count,"partition count mismatch")
        performance=result.pop("performance")
        receipts.append({"through_tick":tick,"content_sha256":digest(result),
            "totals":result["totals"],"review_counts":result["review_counts"],"duplicates":result["duplicates"],
            "scope_sha256":result["scope_sha256"],"unsupported_observations":result["unsupported_observations"],
            "unsupported_by_metric":result["unsupported_by_metric"],"legacy_review":result["legacy_review"],"performance":performance})
    return receipts

def snapshot_worlds(root,count):
    """Fingerprint all persisted SQL rows and schema, independently of projections.
    Only logical content is compared (not file layout or SQLite page metadata).
    """
    require(root.is_dir() and {p.name for p in root.iterdir()}=={namespace(i) for i in range(count)},"world inventory mismatch")
    fingerprints=[]
    publications=0
    for i in range(count):
        name=namespace(i)
        path=root/name/"enterprise-e2"/"world.sqlite3"
        require(path.is_file() and path.resolve()==path and not path.is_symlink(),"missing or unsafe world")
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            rows=db.execute("SELECT tick,step,step_hash,receipt FROM journal ORDER BY tick").fetchall()
            require([r[0] for r in rows]==list(range(1,17)),"journal ticks mismatch")
            for row in rows:
                step=EnterpriseClock.decode(row)
                receipt=step["publication"]
                expected="PUBLISHED" if step["phase"]=="DEGRADED" else "MODEL_ONLY"
                require(isinstance(receipt,dict) and receipt.get("state")==expected,"journal publication mismatch")
                publications+=int(expected=="PUBLISHED")
            fingerprints.append([name,digest(sorted(db.iterdump()))])
    return {"world_state_sha256":digest(fingerprints),"journal_publications":publications,
            "worlds":count,"snapshot_kind":"READ_ONLY_LOGICAL_SQLITE_CONTENT"}

def stable(receipts):
    return [{k:v for k,v in row.items() if k!="performance"} for row in receipts]

def restore_worlds(source,destination,count):
    destination.mkdir(mode=0o700)
    start=time.perf_counter()
    for i in range(count):
        source_world=source/namespace(i)
        require((source_world/"enterprise-e2"/"world.sqlite3").is_file(),"missing source")
        folder=destination/namespace(i)
        folder.mkdir(mode=0o700)
        original=EnterpriseClock(source_world)
        restored=EnterpriseClock(folder)
        with closing(original.connect()) as src,closing(restored.connect()) as dst:
            src.backup(dst)
            require(dst.execute("PRAGMA integrity_check").fetchone()==("ok",),"restored integrity failure")
    return time.perf_counter()-start

def write(path,report):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x") as f:json.dump(report,f,indent=2,sort_keys=True);f.write("\n")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("prepare","replay"))
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--restore",type=Path)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--baseline",type=Path)
    p.add_argument("--profile",choices=PROFILES,default="GLOBAL")
    a=p.parse_args()
    count=PROFILES[a.profile]
    report={"classification":"V3_PARTITIONED_CLOCK_LAB_QUALIFICATION","profile":a.profile,
        "source_sha":os.environ.get("GITHUB_SHA"),"production_authorized":False,
        "operational_decision":"DENY","tenant_acl_qualified":False,
        "real_publication_performed":False,"inference_performed":False,
        "atomic_multistore_recovery":False,"result":"FAIL"}
    if a.mode=="prepare":
        report.update(prepare(a.root,count))
        before=snapshot_worlds(a.root,count)
        require(before["journal_publications"]==report["fixture_publications"],"fixture/journal count mismatch")
        report["windows"]=measure_worlds(a.root,count)
        require(snapshot_worlds(a.root,count)==before,"prepare measurement mutated world")
        report["state_snapshot"]=before
    else:
        require(a.baseline is not None and a.restore is not None,"baseline and restore required")
        base=json.loads(a.baseline.read_text())
        require(base["source_sha"]==report["source_sha"] and base["profile"]==a.profile
            and base["result"]=="PASS" and base["production_authorized"] is False,"wrong baseline")
        before=snapshot_worlds(a.root,count)
        require(before==base["state_snapshot"],"reopened full state mismatch")
        report["windows"]=measure_worlds(a.root,count)
        require(stable(report["windows"])==stable(base["windows"]),"reopen mismatch")
        require(snapshot_worlds(a.root,count)==before,"reopen measurement mutated world")
        report["restore_seconds"]=restore_worlds(a.root,a.restore,count)
        restored=measure_worlds(a.restore,count)
        require(stable(restored)==stable(base["windows"]),"restored projection mismatch")
        source_after=snapshot_worlds(a.root,count)
        restored_after=snapshot_worlds(a.restore,count)
        require(source_after==restored_after==before,"full state changed during restore/replay")
        report["restored_windows"]=restored
        report.update(reopened_worlds=count,restored_worlds=count,verified_windows=count*len(WINDOWS),
                      replay_new_publications=source_after["journal_publications"]-before["journal_publications"],
                      replay_counter_kind="PERSISTED_JOURNAL_DELTA_NOT_REMOTE_CALLS",
                      state_snapshot_before=before,state_snapshot_after=source_after,
                      restored_state_snapshot=restored_after,restored_integrity="PASS")
    report["result"]="PASS"
    write(a.report,report)
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
