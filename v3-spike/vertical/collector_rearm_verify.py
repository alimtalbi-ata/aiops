"""Compose the existing admission receipt, measured Verify and durable rearm.

Server-only contract. The resolver must retrieve the exact original admission
response and comparison/action references from trusted durable storage, not
request JSON. Context and action readers must authenticate their backing
services. No HTTP route, measurement publisher or automatic retry is installed.
"""
from copy import deepcopy
from authority_guard_operations_candidate import AdmissionIdentity, lookup_receipt
from collector_admission_fence import require, FenceRejected
from collector_receipt import digest, validate_receipt
from evidence_retrieval import index_references
from guarded_collector_rearm import rearm_guarded
from recovery_verify import verify_recovery


class ArchivedAdmissionRejected(FenceRejected):
    """An exact authenticated historical receipt cannot rearm again."""


def rearm_from_verified_measurement(authority, witness, admission, *,
                                    resolve_recovery, read_context, read_action_receipt):
    require(type(admission) is AdmissionIdentity and all(callable(fn) for fn in
            (resolve_recovery, read_context, read_action_receipt)))
    reference = lookup_receipt(authority, witness, admission)
    require(reference['state'] == 'COMMITTED')
    if 'verify_sha256' in reference:
        raise ArchivedAdmissionRejected('archived admission cannot rearm')
    run_id, receipt_hash = reference['run_id'], reference['receipt_sha256']

    def reader(scope, generation, episode, batch, run, receipt):
        # This callback is entered only after rearm_guarded has committed BUSY.
        binding = {'scope': list(scope), 'generation': generation,
                   'episode': episode, 'batch': batch, 'run_id': run,
                   'receipt_sha256': receipt}
        resolved = deepcopy(resolve_recovery(deepcopy(binding)))
        require(type(resolved) is dict and set(resolved) == {
            'admission_response', 'comparison_run_id', 'action_receipt_id',
            'action_receipt_sha256'})
        response = resolved['admission_response']
        correlation = response['publication']['correlation']
        require(digest(response) == receipt and validate_receipt(correlation, response) == run)
        incident = correlation['incidents'][0]
        require(incident['tenant'] == scope[0] and incident['resource'] == scope[1]
                and digest(incident) == batch)
        signals = incident['evidence']
        require({signal['event_id'] for signal in signals} ==
                {episode + '-' + phase for phase in ('baseline', 'incident', 'log')})
        measured_scope = [scope[1], signals[0]['enterprise']['asset_id'],
                          signals[0]['enterprise']['application_id']]
        require(all([signal['enterprise']['asset_id'], signal['enterprise']['application_id']]
                    == measured_scope[1:] for signal in signals))
        original_refs = list(index_references(response['publication']['stored_evidence']).values())
        # Rebind each original signal to the exact admitted payload and Evidence
        # identity, not merely to a set of reader-supplied reference hashes.
        expected_by_hash = {
            digest({'run_id': run, 'incident_id': response['publication']['core']['run']['incident_id'],
                    'signal': signal, 'correlation_id': incident['id'],
                    'resource': incident['resource']}): signal for signal in signals}
        expected_rows = {
            ref['evidence_id']: {**ref, 'signal': expected_by_hash[ref['payload_hash']]}
            for ref in original_refs}
        require(len(expected_rows) == len(signals))

        def bound_context(rid):
            core, context = deepcopy(read_context(rid))
            if rid == run:
                rows = context['verified_signals']
                require(len(rows) == len(expected_rows)
                        and {row['evidence_id']: row for row in rows} == expected_rows)
            return core, context

        comparison = resolved['comparison_run_id']
        require(isinstance(comparison, str) and comparison != run)
        # Comparison references come from the independent persisted reader.
        _, context = deepcopy(read_context(comparison))
        comparison_refs = list(index_references(context['evidence']).values())
        proof = verify_recovery(
            read_context=bound_context, read_action_receipt=read_action_receipt,
            original_run_id=run, comparison_run_id=comparison, scope=measured_scope,
            original_refs=original_refs, comparison_refs=comparison_refs,
            action_receipt_id=resolved['action_receipt_id'],
            action_receipt_sha256=resolved['action_receipt_sha256'])
        require('admission_binding' not in proof)
        return {**proof, 'admission_binding': binding}

    return rearm_guarded(authority, witness, admission, expected_run_id=run_id,
                         expected_receipt_sha256=receipt_hash, read_verified_recovery=reader)
