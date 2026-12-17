"""Audit only immutable GitHub ZIPs. No service, write or inference."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate(folder, pins):
    result = {"l4": "HOLD", "production_authorized": False, "sets": []}
    for pin in pins:
        aid = pin["id"]
        path = folder / f"{aid}.zip"
        require("sha256:"+sha(path.read_bytes())==pin["digest"], "foreign ZIP")
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            require(len(set(names))==len(names) and not z.testzip(), "ZIP integrity")
            def read(name):
                return json.loads(z.read(name))
            item = {"artifact":aid, "png":sum(n.endswith(".png") for n in names),
                    "manifests":0, "bound_images":0}
            for name in names:
                if Path(name).name != "manifest.json":
                    continue
                m=read(name)
                if "captures" not in m:
                    continue
                require(m["source_sha"]==pin["head"] and m["production_authorized"] is False
                        and m["result"]=="PASS" and m["captures"], "incomplete browser proof")
                item["manifests"]+=1
                for c in m["captures"]:
                    raw=z.read(str(Path(name).parent/c["file"]))
                    require(sha(raw)==c["sha256"] and raw.startswith(b"\x89PNG\r\n\x1a\n"),"capture changed")
                    item["bound_images"]+=1
            if "publish.json" in names and "readback.json" in names:
                d=read("publish.json")
                require(d==read("readback.json") and d["source_sha"]==pin["head"]
                        and d["production_authorized"] is False and d["result"]=="PASS","CMDB mismatch")
                item["cmdb"]={k:d[k] for k in ("nodes","edges","asset_types","distinct_runs",
                                           "distinct_evidence","idempotent_replays","worker_executions")}
            if "measurements.json" in names:
                eps=read("measurements.json")["episodes"]
                item["dns"]={}
                for e in eps:
                    samples=[e[phase] for phase in ("baseline","incident","after")]
                    require(all(s["queries"]==len(s["samples"])==5 and s["successes"]+s["failures"]==5
                                for s in samples) and e["production_authorized"] is False
                                and e["ai_invocations"]==e["worker_executions"]==0,"DNS scope")
                    item["dns"][e["verdict"]]=[s["successes"] for s in samples]
                require(len(eps)==2 and item["dns"]=={"RECOVERED":[5,0,5],"NOT_RECOVERED":[5,0,0]},"DNS controls")
            if "poc-restore-post-e17-proof.json" in names:
                post=read("poc-restore-post-e17-proof.json")
                require(post["source_sha"]==pin["head"] and post["result"]=="PASS" and
                        post["tables"]==17 and post["source_snapshot_match"]=="PASS" and
                        post["action_receipt_sha256"]==read("temporal-e17-product.json")["action_receipt_sha256"]
                        and post["schema_comparison"]["logical_schema_equal"] is True
                        and post["source_unchanged"] is True and post["active_database_restored"] is False
                        and post["writers_resumed"] is True and post["production_authorized"] is False,"PG restore")
                item["pg_tables"]=post["tables"]
                item["temporal_restore"]=post["temporal_restore"]
                item["e17"]=[]
                for prefix,state in (("temporal-e17","RECOVERED"),("temporal-e17-not-recovered","NOT_RECOVERED")):
                    evidence=read(prefix+".json")
                    browser=read(prefix+"-gamma-browser.json")
                    v=evidence["verification"]
                    require(evidence["result"]==browser["result"]=="PASS" and
                            evidence["workflow_id"]==browser["original_run_id"] and
                            browser["comparison_run_id"]==v["comparison_run_id"] and
                            browser["verification"]==state and browser["read_only_http"] is True and
                            browser["stale_response_rejected"] is True and
                            evidence["action_receipt_sha256"]==v["action_receipt_sha256"]==browser["action_receipt_sha256"]
                            and evidence["activities_completed"]==1 and evidence["production_authorized"] is False,
                            "unbound E17 evidence")
                    m=v["measurements"]
                    samples=[m[k] for k in ("baseline_ms","incident_ms","recovery_ms")]
                    require((samples[2]<=samples[0]*m["baseline_tolerance_multiplier"])==(state=="RECOVERED")
                            and samples[1]>samples[0],"verdict inconsistent with independent timing")
                    item["e17"].append(dict(run=evidence["workflow_id"],verdict=state,times_ms=samples))
            if "SHA256SUMS" in names:
                files={line[66:]:line[:64] for line in z.read("SHA256SUMS").decode().splitlines()}
                require(set(files)=={"operator.html","operator.css","http_demo.py","compose.gamma-ux.yml","GAMMA-UX.md"}
                        and all(sha(z.read(k))==v for k,v in files.items()), "overlay checksums")
                item["files"]=files
            if any(n.endswith("/gamma-ux/report.json") for n in names):
                prefix="tmp/aiops-v3-rootless-ci/full-receiver-proof/"
                report=read(prefix+"gamma-ux/report.json")
                require(report["source_sha"]==pin["head"] and report["result"]=="PASS" and
                        report["synthetic"] is True and report["production_authorized"] is False
                        and report["foreign_origin_denied"] is True and report["worker_action_requested"] is False
                        and report["non_get"]==["/api/v1/ingest/create"] and report["evidence_count"]==4,
                        "GAMMA scope")
                require(len(report["screenshots"])==4 and all(sha(z.read(prefix+"gamma-ux/"+s["name"]+".png"))
                        ==s["sha256"] for s in report["screenshots"]), "screen digest")
                cold=read(prefix+"receipt.json")
                restart=read(prefix+"technical-restart.json")
                images=read(prefix+"cold-images.json")
                tech=read(prefix+"containers.json")
                biz=read(prefix+"business-startup.json")["services"]
                require(cold["signature_verified"] is True and cold["sbom_verified"] is True
                        and cold["product_build"] is False and cold["restored_manifests"]==len(images)==24
                        and cold["receiver_daemon"]==restart["receiver_daemon"]!=cold["producer_daemon"]
                        and cold["source_sha"]==restart["source_sha"]=="b35854e1bca2193b76a65e4ad06cbcb92ab09750"
                        and cold["archive_sha256"]==restart["archive_sha256"] and restart["receiver_sha"]==pin["head"]
                        and restart["before_sha256"]==restart["after_sha256"]
                        and restart["postgres_before"]!=restart["postgres_after"] and restart["reseeded"] is False,
                        "cold restore and restart")
                require(len(tech)==13 and len(biz)==6 and sorted(tech)==restart["restarted_services"]
                        and len({c["container_id"] for c in (tech|biz).values()})==19
                        and all(c["image_id"]==images[k]["engine_image_id"] for k,c in (tech|biz).items())
                        and report["base_image"]==images["gamma"]["engine_image_id"], "service identities")
                item.update(run_id=report["run_id"], bound_images=4, technical_restart=13, business_start=6,
                            overlay={"operator.html":report["overlay_html_sha256"],"operator.css":report["css_sha256"],
                                     "http_demo.py":report["http_sha256"]})
            result["sets"].append(item)
    overlay, = [s["overlay"] for s in result["sets"] if "overlay" in s]
    files, = [s["files"] for s in result["sets"] if "files" in s]
    require(all(files[k]==v for k,v in overlay.items()),"delivery differs from installed UI")
    return result


if __name__=="__main__":
    print(json.dumps(validate(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())), indent=2))
