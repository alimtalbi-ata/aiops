"""Server-owned archived admission and persisted Worker readback composition.

The Worker reader must use the existing authenticated internal endpoint.
Comparison selection is a trusted server callback, never client input.
The caller holds the cooperative maintenance lock for the entire operation.
No route, action execution, retry, or new receipt authority is installed.
"""
from copy import deepcopy
from collector_admission_archive import AdmissionArchive, checked_binding
from collector_admission_fence import identity, require
from collector_receipt import digest
from collector_rearm_verify import rearm_from_verified_measurement


def worker_action(read_worker_receipt, run_id):
    require(identity(run_id, r'RUN-[A-F0-9]{16}'))
    envelope = deepcopy(read_worker_receipt(run_id))
    require(type(envelope) is dict and set(envelope) == {
        'classification', 'run_id', 'action_receipt', 'action_receipt_sha256',
        'history_events', 'activities_completed', 'operational_decision',
        'production_authorized', 'core_business_stages_qualified'})
    action = envelope['action_receipt']
    require(envelope['classification'] == 'V3_E17_WORKER_RECEIPT_READBACK'
            and envelope['run_id'] == run_id
            and envelope['production_authorized'] is False
            and envelope['operational_decision'] == 'DENY'
            and envelope['core_business_stages_qualified'] is False
            and type(envelope['activities_completed']) is int
            and envelope['activities_completed'] == 1
            and type(envelope['history_events']) is int and 5 <= envelope['history_events'] <= 64
            and type(action) is dict and identity(action.get('receipt_id'), r'ACT-[a-f0-9]{32}')
            and action.get('classification') == 'SYNTHETIC_LAB_ACTION_RECEIPT'
            and action.get('status') == 'SIMULATED'
            and action.get('production_authorized') is False
            and action.get('executed_on_host') is False
            and action.get('operational_decision') == 'DENY'
            and action['binding']['run_id'] == action['binding']['workflow_id'] == run_id
            and digest(action) == envelope['action_receipt_sha256'])
    return envelope


def archived_readers(archive, *, select_comparison, read_worker_receipt, maintenance_permitted):
    """Build fresh single-use callbacks for one guarded rearm invocation."""
    require(type(archive) is AdmissionArchive and all(callable(fn) for fn in
            (select_comparison, read_worker_receipt, maintenance_permitted)))
    state = None

    def resolve(binding):
        nonlocal state
        require(state is None and maintenance_permitted() is True)
        binding = checked_binding(binding)
        response = archive.load(binding)
        envelope = worker_action(read_worker_receipt, binding['run_id'])
        comparison = select_comparison(deepcopy(binding), deepcopy(envelope['action_receipt']))
        require(identity(comparison, r'RUN-[A-F0-9]{16}') and comparison != binding['run_id']
                and maintenance_permitted() is True)
        state = (binding, deepcopy(response), envelope)
        return {'admission_response': response, 'comparison_run_id': comparison,
                'action_receipt_id': envelope['action_receipt']['receipt_id'],
                'action_receipt_sha256': envelope['action_receipt_sha256']}

    def read_action(receipt_id):
        require(state is not None and maintenance_permitted() is True)
        binding, original, expected = state
        require(receipt_id == expected['action_receipt']['receipt_id'])
        # Re-read both persisted sources; a changed Worker envelope or replaced
        # admission archive must never turn an earlier result into authority.
        current = worker_action(read_worker_receipt, binding['run_id'])
        require(current == expected and archive.load(binding) == original
                and maintenance_permitted() is True)
        return deepcopy(current['action_receipt'])

    return resolve, read_action


def rearm_archived_measurement(authority, witness, admission, *, archive,
                               select_comparison, read_worker_receipt, read_context,
                               maintenance_permitted):
    require(callable(read_context) and callable(maintenance_permitted)
            and maintenance_permitted() is True)
    resolve, read_action = archived_readers(
        archive, select_comparison=select_comparison,
        read_worker_receipt=read_worker_receipt,
        maintenance_permitted=maintenance_permitted)

    def guarded_context(run_id):
        require(maintenance_permitted() is True)
        result = read_context(run_id)
        require(maintenance_permitted() is True)
        return result

    return rearm_from_verified_measurement(
        authority, witness, admission, resolve_recovery=resolve,
        read_context=guarded_context, read_action_receipt=read_action)
