"""Validate an observed Demo Storage play receipt before any Enterprise publication.

Pure offline preflight: no network, no credentials and no mutation.
"""
import hashlib
import json
import re


def bind_play_receipt(receipt, scenario_id):
    if not isinstance(receipt, dict) or receipt.get('schema') != 'aiops.demo.storage-play-receipt.v1':
        raise ValueError('unsupported Storage play receipt')
    if receipt.get('scenario_id') != scenario_id or not isinstance(scenario_id, str):
        raise ValueError('scenario mismatch')
    # Only the observed ONTAP path-loss symptom is qualified for binding.
    # Other profiles must supply their own phase-specific evidence contract.
    if scenario_id != 'storage.block.ontap.path-loss':
        raise ValueError('Storage scenario not qualified for observed binding')
    run = receipt.get('sim_run_id')
    if not isinstance(run, str) or not re.fullmatch(r'RUN-[A-F0-9]{16}', run):
        raise ValueError('invalid simulator run')
    if receipt.get('complete') is not True or receipt.get('final_phase') != 'RESTORED':
        raise ValueError('incomplete or unrestored play')
    phases = receipt.get('phases')
    if (not isinstance(phases, list) or len(phases) != 3
            or not all(isinstance(p, dict) for p in phases)
            or [p.get('phase') for p in phases] != ['BASELINE', 'DEGRADED', 'RESTORED']):
        raise ValueError('unexpected phase sequence')
    if any(type(p.get('revision')) is not int or p['revision'] != expected
           for expected, p in enumerate(phases, 1)):
        raise ValueError('unexpected revision sequence')
    if receipt.get('enterprise_ingested') is not False or receipt.get('canonical_incident_admitted') is not False:
        raise ValueError('receipt already claims Enterprise ingestion')
    if receipt.get('physical_io_verified') is not False or receipt.get('production_authorized') is not False:
        raise ValueError('unsafe synthetic receipt classification')
    instance = receipt.get('simulator_instance')
    if not isinstance(instance, str) or not re.fullmatch(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', instance):
        raise ValueError('invalid simulator instance')
    profile = receipt.get('simulator_scenario')
    if not isinstance(profile, str) or not re.fullmatch(r'[a-z0-9-]{1,64}', profile):
        raise ValueError('invalid simulator scenario')
    if profile != 'path-loss':
        raise ValueError('simulator profile does not match ONTAP path-loss selection')
    paths = []
    for revision, phase in enumerate(phases, 1):
        draft = phase.get('draft')
        if not isinstance(draft, dict) or draft.get('result') != 'STORAGE_EVIDENCE_DRAFT_ONLY':
            raise ValueError('missing observed Evidence draft')
        if any(draft.get(flag) is not False for flag in (
                'submitted', 'core_written', 'evidence_written', 'action_authorized',
                'physical_io_verified', 'production_authorized')):
            raise ValueError('draft claims an unauthorized write or action')
        request = draft.get('evidence_request')
        payload = request.get('payload') if isinstance(request, dict) else None
        if not isinstance(payload, dict) or payload.get('schema') != 'aiops-storage-evidence-draft/v1':
            raise ValueError('invalid observed payload')
        if payload.get('profile') != 'ontap':
            raise ValueError('foreign observed Storage vendor profile')
        if (payload.get('sim_run_id') != run or payload.get('simulator_instance') != instance
                or type(payload.get('revision')) is not int or payload['revision'] != revision
                or payload.get('scenario') != profile
                or payload.get('production_authorized') is not False
                or payload.get('physical_io_verified') is not False):
            raise ValueError('foreign or inconsistent observed payload')
        signals = payload.get('signals')
        if not isinstance(signals, dict):
            raise ValueError('missing observed signals')
        active_paths = signals.get('active_paths')
        if type(active_paths) is not int:
            raise ValueError('invalid observed path count')
        paths.append(active_paths)
    # The first integrated candidate is ONTAP block path loss. Other Storage
    # profiles require scenario-specific symptom validation before admission.
    if scenario_id == 'storage.block.ontap.path-loss' and paths != [2, 1, 2]:
        raise ValueError('ONTAP path-loss symptom not observed')
    canonical = json.dumps(receipt, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    return {'schema': 'aiops.demo.storage-play-binding.v1', 'scenario_id': scenario_id,
            'sim_run_id': run, 'play_receipt_sha256': hashlib.sha256(canonical).hexdigest(),
            'phases': ['BASELINE', 'DEGRADED', 'RESTORED'],
            'enterprise_publication_performed': False, 'enterprise_readback_qualified': False}
