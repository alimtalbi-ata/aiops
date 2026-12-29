"""Persist only verified historical Learn references considered by each model.
No raw prompt, excerpt, causal claim, observed Evidence, or action authority.
"""
import re
from enterprise_context import digest

VERDICTS = {'APPLICABLE_CHECK', 'NOT_APPLICABLE', 'UNCERTAIN'}
FIELDS = {'citation_id', 'reference_id', 'run_id', 'resource', 'sha256',
          'version', 'observed_evidence', 'model_reviews'}


def require(ok):
    if not ok:
        raise ValueError('unverified learned decision reference')


def validate_learned_projection(decision):
    # Old handoffs intentionally remain readable without inferred history.
    if 'learned_references' not in decision:
        return
    refs = decision['learned_references']
    require(type(refs) is list and len(refs) <= 6)
    seen = set()
    for ref in refs:
        require(type(ref) is dict and set(ref) == FIELDS)
        cid, ident, sha = (ref[k] for k in ('citation_id', 'reference_id', 'sha256'))
        require(all(isinstance(x, str) for x in (cid, ident, sha, ref['run_id'], ref['resource'])))
        require(re.fullmatch(r'LEARN-[a-f0-9]{64}', ident) and re.fullmatch(r'[a-f0-9]{64}', sha)
                and re.fullmatch(r'RUN-[A-F0-9]{16}', ref['run_id'])
                and ref['run_id'] not in decision['run_ids']
                and re.fullmatch(r'NODE-[A-Z0-9-]{1,120}', ref['resource'])
                and cid == 'REF-' + digest({'learned_case': ident, 'sha256': sha, 'resource': ref['resource']})
                and cid not in seen and ref['observed_evidence'] is False
                and type(ref['version']) is int and ref['version'] == 1)
        seen.add(cid)
        reviews = ref['model_reviews']
        require(type(reviews) is dict and bool(reviews) and set(reviews) <= {'ANALYST', 'CRITIC'})
        for role in ('ANALYST', 'CRITIC'):
            output = decision[role.lower()]
            applicable = output is not None and cid in output['reference_ids']
            if role in reviews:
                require(output is not None and output['candidate_id'] is not None
                        and reviews[role] in VERDICTS
                        and applicable == (reviews[role] == 'APPLICABLE_CHECK'))
            else:
                require(not applicable)


def project_learned_references(record, assessment, context, decision):
    require(digest(context) == record['context_sha256'] == assessment['context_sha256']
            and context['production_authorized'] is False)
    reviews = assessment['reference_reviews']
    require(type(reviews) is dict and set(reviews) <= {'ANALYST', 'CRITIC'})
    learned = {}
    for role in ('ANALYST', 'CRITIC'):
        output = decision[role.lower()]
        if output is None:
            require(role not in reviews)
            continue
        verdicts = reviews[role]
        require(type(verdicts) is dict)
        if output['candidate_id'] is None:
            require(not verdicts and not output['reference_ids'])
            continue
        candidates = [c for c in context['candidates'] if c['candidate_id'] == output['candidate_id']]
        require(len(candidates) == 1)
        raw = candidates[0]['reference_context']
        refs = {r['citation_id']: r for r in raw}
        require(len(refs) == len(raw) and set(verdicts) == set(refs)
                and all(v in VERDICTS for v in verdicts.values())
                and set(output['reference_ids']) == {k for k, v in verdicts.items() if v == 'APPLICABLE_CHECK'})
        for cid, ref in refs.items():
            if not ref['reference_id'].startswith('LEARN-'):
                continue
            item = {k: ref[k] for k in FIELDS - {'model_reviews'}}
            if cid not in learned:
                learned[cid] = {**item, 'model_reviews': {}}
            require({k: learned[cid][k] for k in item} == item)
            learned[cid]['model_reviews'][role] = verdicts[cid]
    result = [learned[k] for k in sorted(learned)]
    validate_learned_projection({**decision, 'learned_references': result})
    return result

def validate_sre_projection(decision):
    refs=decision.get("sre_references",[])
    require(type(refs) is list and len(refs)<=10)
    seen=set()
    for ref in refs:
        require(type(ref) is dict and set(ref)==FIELDS)
        cid,ident,sha=(ref[k] for k in ("citation_id","reference_id","sha256"))
        require(ident=="SRE-K8S-TRIAGE-001" and type(sha) is str and re.fullmatch(r"[a-f0-9]{64}",sha)
                and ref["run_id"] in decision["run_ids"] and ref["resource"] in ("NODE-CI-ENT-K8S-PAR","NODE-CI-ENT-POD-PAY")
                and type(ref["version"]) is int and ref["version"]==1 and ref["observed_evidence"] is False
                and cid=="REF-"+digest({"run_id":ref["run_id"],"reference_id":ident,"sha256":sha}) and cid not in seen)
        from sre_skill_candidate import candidate
        pinned = candidate(ref["resource"])
        require(pinned["id"] == ident and pinned["version"] == ref["version"] and pinned["sha256"] == sha)
        seen.add(cid)
        reviews=ref["model_reviews"]
        require(type(reviews) is dict and bool(reviews) and set(reviews)<={"ANALYST","CRITIC"})
        for role in ("ANALYST","CRITIC"):
            output=decision[role.lower()]
            applicable=output is not None and cid in output["reference_ids"]
            if role in reviews:
                require(output is not None and output["candidate_id"] is not None and reviews[role] in VERDICTS
                        and applicable==(reviews[role]=="APPLICABLE_CHECK"))
            else:
                # A non-citing candidate still owes an explicit review.
                require(not applicable and (output is None or output["candidate_id"] is None))

def project_sre_references(record,assessment,context,decision):
    # Reuse the complete reference-review validation before projecting SRE.
    project_learned_references(record,assessment,context,decision)
    found={}
    for role in ("ANALYST","CRITIC"):
        output=decision[role.lower()]
        if output is None or output["candidate_id"] is None:continue
        candidate=next(c for c in context["candidates"] if c["candidate_id"]==output["candidate_id"])
        for ref in candidate["reference_context"]:
            if not ref["reference_id"].startswith("SRE-"):continue
            item={k:ref[k] for k in FIELDS-{"model_reviews"}}
            cid=item["citation_id"]
            if cid not in found:found[cid]={**item,"model_reviews":{}}
            require(all(found[cid][k]==v for k,v in item.items()))
            found[cid]["model_reviews"][role]=assessment["reference_reviews"][role][cid]
    result=[found[k] for k in sorted(found)]
    validate_sre_projection({**decision,"sre_references":result})
    return result
