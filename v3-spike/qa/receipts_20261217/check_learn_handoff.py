"""Recheck immutable Capacity handoffs. No model or Worker invocation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'vertical'))
from learned_decision_projection import digest, verify_capacity_handoff, verify_capacity_memory


def verify(review):
    verify_capacity_handoff(review['receipt'], review['handoff'], review['learned_context'])


def main(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != '5bdce6ca05959de2b767d63a98e7938011959dd910dcdfa181bd5cb008555ed2':
        raise ValueError('wrong Capacity archive')
    with zipfile.ZipFile(path) as z:
        name, = [n for n in z.namelist() if n.endswith('/capacity-real-ai.json')]
        report = json.loads(z.read(name))
    if report['source_sha'] != '5d8e23fca3c87b24f49d637112d7e3d49393f1fe':
        raise ValueError('wrong source')
    return exercise(report)


def exercise(report):
    checked = rejected = 0
    for group in ('cases', 'negative_cases', 'recurrences'):
        for case in report[group]:
            r = case['review']
            verify(r)
            checked += 1
            if group == 'cases':
                continue
            for probe in ('foreign resource', 'stale context', 'observed history',
                          'wrong role verdict', 'missing projection', 'foreign evidence', 'action'):
                changed = deepcopy(r)
                ctx, hand = changed['learned_context'], changed['handoff']
                ref, = ctx['references']
                decision = hand['decision']
                if probe == 'foreign resource':
                    ref['resource'] = 'NODE-FOREIGN'
                elif probe == 'stale context':
                    ctx['context_sha256'] = '0'*64
                elif probe == 'observed history':
                    ref['observed_evidence'] = True
                elif probe == 'wrong role verdict':
                    verdicts = ctx['model_reviews']['CRITIC']
                    cid = ref['citation_id']
                    verdicts[cid] = 'UNCERTAIN' if verdicts[cid] != 'UNCERTAIN' else 'NOT_APPLICABLE'
                elif probe == 'missing projection':
                    del decision['learned_references']
                elif probe == 'foreign evidence':
                    decision['observed_evidence'][0]['run_id'] = ref['run_id']
                else:
                    decision['action_authorized'] = True
                hand['decision_sha256'] = digest(decision)
                try:
                    verify(changed)
                except ValueError:
                    rejected += 1
                else:
                    raise ValueError('accepted '+probe)
    if (checked, rejected) != (9, 42):
        raise ValueError('incomplete coverage')
    print(json.dumps(dict(source_sha=report['source_sha'], checked=checked, rejected=rejected,
                          new_inference=False, production_authorized=False)))


def verify_current(report, expected):
    if report['source_sha'] != expected or report['production_authorized'] is not False:
        raise ValueError('foreign campaign')
    memories = {c['incident_type']: c['learn']['record'] for c in report['cases']}
    if set(memories) != {'CPU_SATURATION', 'DB_CONNECTION_SATURATION', 'DISK_CAPACITY'}:
        raise ValueError('missing family')
    results = []
    rejected = 0
    for group in ('negative_cases', 'recurrences'):
        if len(report[group]) != 3 or {c['incident_type'] for c in report[group]} != set(memories):
            raise ValueError('incomplete family coverage')
        for c in report[group]:
            family = c['incident_type']
            case = memories[family]
            review = c['review']
            ref, = review['learned_context']['references']
            record = review['receipt']['record']
            verify_capacity_memory(case, ref, family, record)
            if c['worker_submissions'] != 0 or c['action_attempts'] != 0:
                raise ValueError('unexpected action')
            for changed, link, kind, receipt in (
                (dict(case, scope='OTHER'), ref, family, record),
                (case, dict(ref, resource='OTHER'), family, record),
                (case, ref, 'OTHER', record),
                (case, ref, family, dict(record, run_ids=[case['refresh_run_id']])),
                (case, ref, family, dict(record, run_ids=[case['comparison_run_id']])),
                (case, ref, family, dict(record, recorded_at=case['learned_at'])),
            ):
                try:
                    verify_capacity_memory(changed, link, kind, receipt)
                except ValueError:
                    rejected += 1
                else:
                    raise ValueError('invalid Learn reuse')
            results.append(dict(family=family, run=c['original_run_id'], prior=ref['run_id'],
                                outcome=c['status'], state=record['state'],
                                reviews={k:v[ref['citation_id']] for k,v in
                                         review['learned_context']['model_reviews'].items()}))
    return dict(source_sha=expected, memory_rejected=rejected, links=results,
                production_authorized=False, l4_ready=False)


def verify_reread(report, readback):
    """Independently compare both roles with the exact source review after restart."""
    if (readback["source_sha"] != report["source_sha"] or readback["inference_performed"] is not False
            or readback["workflow_submissions"] != 0 or readback["production_authorized"] is not False):
        raise ValueError("foreign or active readback")
    rows = {row["run_id"]: row for row in readback["cases"]}
    if len(rows) != len(readback["cases"]) or len(rows) != 9:
        raise ValueError("ambiguous readback")
    result = {}
    for case in report["negative_cases"] + report["recurrences"]:
        rid = case["original_run_id"]
        row = rows[rid]
        review = case["review"]
        verify(review)
        ref, = review["learned_context"]["references"]
        votes = {role: entries[ref["citation_id"]] for role, entries in review["learned_context"]["model_reviews"].items()}
        assessment = "DISAGREEMENT" if len(set(votes.values())) > 1 else (
            "CHECK_ONLY" if votes["CRITIC"] == "APPLICABLE_CHECK" else "NO_REUSE")
        expected = dict(review_id=review["review_id"], decision_sha256=review["handoff"]["decision_sha256"],
                        source_run_id=ref["run_id"], case_sha256=ref["sha256"], assessment=assessment,
                        model_reviews=votes, action_authorized=False, production_authorized=False,
                        operational_decision="DENY")
        if (row["status"] != case["status"] or row["incident_type"] != case["incident_type"]
                or row["review_id"] != review["review_id"] or row["learned"] is not False
                or digest(row.get("reuse_receipt")) != digest(expected)):
            raise ValueError("changed reuse receipt")
        result[rid] = assessment
    if len(result) != 6:
        raise ValueError("missing reuse receipt")
    return result


def test_reread(report, readback):
    result = verify_reread(report, readback)
    rejected = 0
    for rid in result:
        for field, value in (("assessment", "AUTHORIZED"), ("decision_sha256", "0"*64),
                             ("source_run_id", rid), ("action_authorized", True),
                             ("model_reviews", {"ANALYST":"APPLICABLE_CHECK"})):
            changed = deepcopy(readback)
            row, = [c for c in changed["cases"] if c["run_id"] == rid]
            row["reuse_receipt"][field] = value
            try:
                verify_reread(report, changed)
            except ValueError as exc:
                if str(exc) != "changed reuse receipt":
                    raise
                rejected += 1
            else:
                raise ValueError("accepted changed receipt")
    return dict(assessments=result, rejected=rejected, source_sha=report["source_sha"],
                production_authorized=False, action_authorized=False)


if __name__ == '__main__':
    if len(sys.argv) == 2:
        main(Path(sys.argv[1]) / '17068311416.zip')
    else:
        with zipfile.ZipFile(sys.argv[1]) as z:
            report = json.loads(z.read('capacity-real-ai.json'))
        if len(sys.argv) == 5:
            with zipfile.ZipFile(sys.argv[1]) as z:
                readback = json.loads(z.read('capacity-real-ai-readback.json'))
            result = test_reread(report, readback)
            Path(sys.argv[4]).write_text(json.dumps(result, sort_keys=True, indent=2)+'\n')
        exercise(report)
        proof = verify_current(report, sys.argv[2])
        Path(sys.argv[3]).write_text(json.dumps(proof, sort_keys=True, indent=2)+'\n')
