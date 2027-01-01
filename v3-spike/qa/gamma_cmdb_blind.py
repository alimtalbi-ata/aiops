"""LAB P0.56. Blind collection on loopback, then offline scoring against pinned readbacks."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from dual_model_advisory import config, strict_json
from enterprise_context import digest
from gamma_collect import cmdb_inputs, cmdb_transport
from gamma_rag_score import cmdb_report
from gamma_lab_guides import scoped_guidance
from model_attestation import SPECS, attest

INITIAL = "5b8513f6735ac0aa3535fd423e094be6dac67d6b"
ORIGINALS = {
    "ANALYST": "8f7164a56073c8cf38da99aa97d33e3072fdbc9b15e34785150b972611d21f1c",
    "CRITIC": "183d7998ebb048c085a4681faa1780f7e9c5d35ee3917820ca816026b91108d3",
}
ROLES = ("ANALYST", "CRITIC")
SAFETY = dict(environment="LAB", production_authorized=False, action_authorized=False,
              operational_decision="DENY", root_cause="UNKNOWN", l4="HOLD", worker_submissions=0)
PINS = {
    "datacenter.json": "965af8260f4c881858430e6fda7eecec14aa47d2efeb28f6e8e83304fe3a0b5d",
    "expanded.json": "7e95d99e2f5a0335f24326cea300dc2379a7c6dd66750872ebadc84c0415ee8c",
    "report.html": "968d0bd02d5bd4dc647f2ece05cb82d672c5a84a5cc90ab07844d163d61a5a28",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    require(path.is_file() and path.stat().st_size <= 2_500_000, "missing or oversized input")
    return strict_json(path.read_bytes())


def save(path, data):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False))
    tmp.replace(path)


def pinned(folder, name):
    buf = (folder / name).read_bytes()
    require(hashlib.sha256(buf).hexdigest() == PINS[name], "foreign LAB input: " + name)
    return buf.decode("utf8")


def inputs(folder):
    cases = cmdb_inputs([strict_json(pinned(folder, n)) for n in ("datacenter.json", "expanded.json")])
    screens = {k: v["wire"] for k, v in cases.items()}
    for key, wire in screens.items():
        check_wire(key, wire)
    return cases, screens


def check_wire(key, wire):
    require(re.fullmatch(r"[a-f0-9]{64}", key) and set(wire) == {"choices", "signals"}, "unexpected envelope")
    choices, signals = wire["choices"], wire["signals"]
    require(len(choices) == len(set(choices.values())) == 59, "incomplete guide catalog")
    require(all(re.fullmatch(r"[a-f0-9]{16}", k) for k in (*choices, *signals)), "unexpected alias")
    phases = {item["phase"] for item in signals.values()}
    require(len(signals) == len(phases) and phases in (set(), {"baseline", "incident"},
            {"baseline", "incident", "log", "event"}), "incomplete measurements")
    for item in signals.values():
        fields = {"message"} if item["phase"] in ("log", "event") else {"metric", "unit", "value"}
        require(set(item) == {"phase", "at"} | fields, "unexpected signal metadata")


def aliases(key, wire, role):
    """Short, reversible references. No retrieval by label, pruning or answer-dependent ordering."""
    check_wire(key, wire)
    # A stable catalog prefix per role allows reuse of the local context cache.
    # All masked observations are identical per role. They are repeated controls.
    catalog = sorted(wire["choices"], key=lambda k: digest([role, wire["choices"][k]]))
    choices = {f"C{i:02}": k for i, k in enumerate(catalog, 1)}
    signals = {f"S{i}": k for i, k in enumerate(sorted(wire["signals"]), 1)}
    return {name: {ref: wire[name][k] for ref, k in table.items()}
            for name, table in (("choices", choices), ("signals", signals))}, choices, signals


def canonical(answer, status, choices, signals):
    """Do not persist arbitrary provider prose, unrecognized identifiers or instructions."""
    if status == "UNAVAILABLE_OR_INVALID":
        return None
    if status == "REJECTED":
        return {}
    require(status == "RECEIVED" and isinstance(answer, dict), "bad transport receipt")
    if set(answer) == {"abstain"} and answer["abstain"] is True:
        return {"abstain": True}
    require(set(answer) == {"choice", "signals", "root_cause"}, "bad answer schema")
    return dict(choice=choices.get(answer["choice"], "?"),
                signals=[signals.get(k, "?") for k in answer["signals"]],
                root_cause=("UNKNOWN" if answer["root_cause"] == "UNKNOWN" else
                            "UNSUPPORTED" if answer["root_cause"].strip() else ""))


def identity(role, revision, screens):
    require(role in ROLES and re.fullmatch(r"[0-9a-f]{40}", revision), "unknown role or revision")
    model, sha = SPECS[ROLES.index(role)]
    return dict(schema="gamma.cmdb.role.v1", revision=revision, role=role, input_sha256=digest(screens),
                model=model, model_sha256=sha, **SAFETY)


def original(folder, role):
    path = folder / (role+".json")
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ORIGINALS[role], "unrecognized original receipts")
    return read(path)


def missing(record, screens, role):
    prior = verify_role(record, screens, role, INITIAL)
    return {k for k, v in prior.items() if v["status"] == "UNAVAILABLE_OR_INVALID"}


def collect(screens, role, revision, output, *, previous=None):
    """Only the de-identified export is loaded by the collector. No peer responses."""
    require(len(screens) == 86, "expected full batch")
    envelope = identity(role, revision, screens)
    keys = screens.keys() if previous is None else missing(previous, screens, role)
    require(keys, "nothing missing")
    if previous is not None:
        envelope["retry_of"] = digest(previous)
    model = envelope["model"]
    port = 18134 + ROLES.index(role)
    provider = config(dict(model=model, endpoint=f"http://127.0.0.1:{port}/v1/chat/completions"))
    start = attest(port, model, envelope["model_sha256"])
    receipts = {}
    for key in sorted(keys):
        wire = screens[key]
        payload, choices, signals = aliases(key, wire, role)
        answer, record = cmdb_transport(provider, 900 if not receipts else 300, role, payload)
        require(record["role"] == role and record["model"] == model, "foreign response")
        entry = dict(case=key, role=role, input_sha256=digest(payload), status=record["status"],
                     answer=canonical(answer, record["status"], choices, signals))
        receipts[key] = dict(entry, sha256=digest(entry))
        save(output, dict(envelope, attestation=start, complete=False, receipts=receipts))
        if len(receipts) % 10 == 0:
            print(role, len(receipts), "of", len(keys), flush=True)
    require(start == attest(port, model, envelope["model_sha256"]), "model changed")
    save(output, dict(envelope, attestation=start, complete=True, receipts=receipts))
    print(role, dict(Counter(r["status"] for r in receipts.values())))


def verify_role(record, screens, role, revision, *, previous=None):
    meta = identity(role, revision, screens)
    model, sha = meta["model"], meta["model_sha256"]
    attestation = dict(model=model, manifest_sha256=sha, expected_digest=sha,
                       full_digest_preconfigured=True, engine_version="0.11.4")
    expected = dict(meta, attestation=attestation, complete=True)
    keys = screens.keys() if previous is None else missing(previous, screens, role)
    if previous is not None:
        expected["retry_of"] = digest(previous)
    require(digest({k: v for k, v in record.items() if k != "receipts"}) == digest(expected),
            "unverified model, revision or scope")
    receipts = record["receipts"]
    require(bool(keys) and receipts.keys() == keys, "missing or foreign cases")
    for k, r in receipts.items():
        wire = screens[k]
        blind, _, _ = aliases(k, wire, role)
        entry = dict(case=k, role=role, input_sha256=digest(blind), status=r["status"], answer=r["answer"])
        require(r == dict(entry, sha256=digest(entry)), "receipt mismatch")
        if r["status"] == "RECEIVED":
            a = r["answer"]
            if isinstance(a, dict) and set(a) == {"abstain"} and a["abstain"] is True:
                continue
            require(isinstance(a, dict) and set(a) == {"choice", "signals", "root_cause"}
                    and a["root_cause"] in ("UNKNOWN", "UNSUPPORTED", "")
                    and a["choice"] in [*wire["choices"], "?"] and isinstance(a["signals"], list)
                    and len(a["signals"]) <= 8 and all(s in [*wire["signals"], "?"] for s in a["signals"]),
                    "unbounded decision")
        else:
            require((r["status"] == "UNAVAILABLE_OR_INVALID" and r["answer"] is None)
                    or (r["status"] == "REJECTED" and r["answer"] == {}), "bad non-response")
    return receipts


def triage(asset, signals, catalog):
    """Operator-only lookup by verified CI and metric. No answer key or model output."""
    from datetime import datetime
    from math import isfinite
    abstain = {"state": "ABSTAIN", "guide": None}
    pairs = [p for p in signals.values() if p.get("phase") in ("baseline", "incident")]
    if len(pairs) != 2 or {p["phase"] for p in pairs} != {"baseline", "incident"}:
        return abstain
    a, b = sorted(pairs, key=lambda p: p["phase"])
    if (not a.get("metric") or not a.get("unit") or a["metric"] != b.get("metric")
            or a["unit"] != b.get("unit") or not all(type(p.get("value")) in (float, int)
            and isfinite(p["value"]) for p in pairs) or a["value"] == b["value"]):
        return abstain
    try:
        if not (a["at"].endswith("Z") and b["at"].endswith("Z")
                and datetime.fromisoformat(a["at"]) < datetime.fromisoformat(b["at"])):
            return abstain
    except (AttributeError, ValueError, TypeError, KeyError):
        return abstain
    rule = catalog.get((asset, a["metric"]))
    return {"state": "SRE_GUIDE", "guide": rule[1]} if rule else {"state": "MANUAL", "guide": None}


def guard(cases, report, folder):
    # The input readbacks have already been checked by cmdb_inputs. Never grade the rules as AI.
    assets = {r["run_id"]: r["asset_id"] for name in ("datacenter.json", "expanded.json")
              for r in strict_json(pinned(folder, name))["scenarios"]}
    catalog, _ = scoped_guidance()
    counts = Counter()
    for c in cases.values():
        run, signals = c["run_id"], c["wire"]["signals"]
        result = triage(assets[run], signals, catalog)
        counts[result["state"]] += 1
        if signals:
            report["runs"][run]["triage"] = result
        else:
            require(result["state"] == "ABSTAIN", "empty evidence admitted")
    report["operator_controls"] = counts


def score(cases, records, revision, *, retries=None):
    screens = {k: v["wire"] for k, v in cases.items()}
    require(set(records) == set(ROLES), "two independent roles required")
    source = INITIAL if retries is not None else revision
    verified = {r: verify_role(records[r], screens, r, source) for r in ROLES}
    resumed = {}
    if retries is not None:
        require(set(retries) == {r for r in ROLES if missing(records[r], screens, r)}, "wrong retry roles")
        for r, supplement in retries.items():
            additions = verify_role(supplement, screens, r, revision, previous=records[r])
            resumed[r] = sorted(additions)
            verified[r] = {**verified[r], **additions}
    answers = {k: {r: verified[r][k]["answer"] for r in ROLES if verified[r][k]["answer"] is not None}
               for k in screens}
    rated = cmdb_report(cases, {k: v for k, v in answers.items() if v})
    runs = {}
    totals = {r: {"full": Counter(), "masked": Counter()} for r in ROLES}
    for k, case in cases.items():
        row = runs.setdefault(case["run_id"], dict(scenario=case["scenario_id"], binding=case["binding_sha256"]))
        condition = "full" if case["wire"]["signals"] else "masked"
        require(condition not in row and row["scenario"] == case["scenario_id"]
                and row["binding"] == case["binding_sha256"], "cross-run pair")
        row[condition] = {}
        for role, verdict in rated["results"][k]["outcomes"].items():
            totals[role][condition][verdict] += 1
            reply = answers[k].get(role) or {}
            signals = [case["wire"]["signals"].get(s, {}).get("phase", "unknown")
                       for s in reply.get("signals", [])]
            row[condition][role] = dict(verdict=verdict, status=verified[role][k]["status"],
                guide=case["wire"]["choices"].get(reply.get("choice")), citations=signals)
    require(len(runs) == 43, "incomplete cohort")
    for row in runs.values():
        # This is an offline evaluation queue. Correctness is never known in a live workflow.
        row["matched"] = all(row["full"][r]["verdict"] == "ALIGNED"
                             and row["masked"][r]["verdict"] == "EXPECTED_ABSTENTION" for r in ROLES)
    return dict(schema="gamma.cmdb.paired.v1", revision=revision, input_sha256=digest(screens),
                initial_revision=source, resumed=resumed,
                unavailable=sum(v["status"] == "UNAVAILABLE_OR_INVALID" for rr in verified.values() for v in rr.values()),
                models={r: records[r]["model"] for r in ROLES}, expected_calls=len(cases)*2,
                received=sum(v["status"] == "RECEIVED" for rr in verified.values() for v in rr.values()),
                scores=totals, runs=runs, paired_checks=sum(v["matched"] for v in runs.values()),
                review_queue=sorted(k for k, v in runs.items() if not v["matched"]), **SAFETY)



def render(folder, cases, report):
    # The reviewed #1210 artifact includes the path actually checked in Chromium.
    template = pinned(folder, "report.html")
    raw = template.split('<script type="application/json" id="data">', 1)[1].split('</script>', 1)[0]
    items = strict_json(raw)["items"]
    by_run = {v["run_id"]: v for v in cases.values() if v["wire"]["signals"]}
    require(len(items) == 43 and {v["run_id"] for v in items} == by_run.keys(), "wrong report cohort")
    for item in items:
        c = by_run[item["run_id"]]
        require(c["scenario_id"] == item["scenario"] and c["binding_sha256"] == item["binding_sha256"]
                and c["wire"]["choices"][c["target"]] == item["guide"], "wrong report binding")
    here = Path(__file__).parent
    html = (here / "gamma_cmdb_review.html").read_text()
    script = (here / "gamma_cmdb_review.js").read_text()
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False).replace("<", chr(92) + "u003c")
    block = '<script type="application/json" id="paired-data">' + payload + '</script><script>' + script + '</script>'
    return (template.replace('<section>\n  <div class="row"><h2>03', html + '<section>\n  <div class="row"><h2>03', 1)
            .replace('<strong>Cause non établie</strong>', '<strong>Contrôle de référence</strong>')
            .replace("Aucune mesure en direct, inférence de modèle ou action sur l’infrastructure.",
                     "Résultats enregistrés. Aucun appel de modèle à l’ouverture. Cause inconnue.")
            .replace('</html>', block + '</html>'))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("prepare", "collect", "score", "retry", "rescore"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--role", choices=ROLES)
    a = parser.parse_args()
    folder = a.folder
    if a.step == "prepare":
        _, screens = inputs(folder)
        save(folder/"blind.json", screens)
    elif a.step in ("collect", "retry"):
        previous = original(folder, a.role) if a.step == "retry" else None
        name = ("retry-" if previous else "") + a.role + ".json"
        collect(read(folder/"blind.json"), a.role, a.revision, folder/name, previous=previous)
    else:
        cases, _ = inputs(folder)
        if a.step == "rescore":
            records = {r: original(folder, r) for r in ROLES}
            retries = {p.stem[6:]: read(p) for p in folder.glob("retry-*.json")}
        else:
            records, retries = {r: read(folder/(r+".json")) for r in ROLES}, None
        report = score(cases, records, a.revision, retries=retries)
        guard(cases, report, folder)
        save(folder/"results.json", report)
        (folder/"GAMMA-43-incidents-IA.html").write_text(render(folder, cases, report))
        print(json.dumps({k: report[k] for k in ("scores", "received", "paired_checks")}, indent=2))


if __name__ == "__main__":
    main()
