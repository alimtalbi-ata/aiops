"""Recheck immutable Capacity handoffs. No model or Worker invocation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'vertical'))
from learned_decision_projection import digest, verify_capacity_handoff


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
                    ctx['model_reviews']['CRITIC'][ref['citation_id']] = 'UNCERTAIN'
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


if __name__ == '__main__':
    main(Path(sys.argv[1]) / '17068311416.zip')
