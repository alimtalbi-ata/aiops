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


if __name__ == '__main__':
    if len(sys.argv) == 2:
        main(Path(sys.argv[1]) / '17068311416.zip')
    else:
        with zipfile.ZipFile(sys.argv[1]) as z:
            report = json.loads(z.read('capacity-real-ai.json'))
        exercise(report)
        proof = verify_current(report, sys.argv[2])
        Path(sys.argv[3]).write_text(json.dumps(proof, sort_keys=True, indent=2)+'\n')
