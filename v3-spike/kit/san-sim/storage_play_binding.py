"""Validate an observed Demo Storage play receipt before any Enterprise publication.

Pure offline preflight: no network, no credentials and no mutation.
"""
import base64
import binascii
import hashlib
import json
import math
import re


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate source packet JSON key")
        result[key] = value
    return result


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite source packet JSON number")
    return number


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
        provenance = request.get('provenance')
        if (not isinstance(provenance, dict)
                or request.get('source') != 'aiops-storage-sim-lab/v1'
                or request.get('external_id') != f'{run}:{instance}:{revision}'
                or provenance.get('source_contract') != 'aiops-storage-mock/v1'
                or provenance.get('synthetic') is not True
                or provenance.get('scope') != 'LAB'
                or 'run_id' in provenance
                or any(provenance.get(k) != payload.get(k) for k in (
                    'sim_run_id', 'simulator_instance', 'revision', 'profile'))):
            raise ValueError('invalid observed provenance')
        encoded = payload.get('source_packet_base64')
        if not isinstance(encoded, str) or not 0 < len(encoded) <= 87384:
            raise ValueError('missing or oversized source packet')
        try:
            raw = base64.b64decode(encoded, validate=True)
            packet = json.loads(raw, object_pairs_hook=_unique_pairs,
                                parse_float=_finite_float, parse_constant=lambda value: (_ for _ in ()).throw(
                                    ValueError("nonfinite source packet JSON")))
        except ValueError as exc:
            # Preserve explicit security-validation diagnostics while keeping
            # generic malformed JSON and base64 errors opaque.
            if str(exc).startswith(("duplicate source packet", "nonfinite source packet")):
                raise
            raise ValueError('invalid source packet') from None
        except (binascii.Error, UnicodeDecodeError, TypeError):
            raise ValueError('invalid source packet') from None
        if not isinstance(packet, dict) or not 0 < len(raw) <= 65536:
            raise ValueError('invalid source packet')
        digest = hashlib.sha256(raw).hexdigest()
        if (digest != payload.get('input_sha256')
                or digest != provenance.get('input_sha256')
                or packet.get('run_id') != run
                or packet.get('simulator_instance') != instance
                or type(packet.get('revision')) is not int
                or packet['revision'] != revision
                or packet.get('profile') != 'ontap'
                or packet.get('scenario') != 'path-loss'
                or packet.get('api_version') != 'aiops-storage-mock/v1'
                or packet.get('resource') != 'bundle'
                or packet.get('vendor_api_compatible') is not False
                or packet.get('simulated') is not True
                or packet.get('physical_io_verified') is not False
                or packet.get('production_authorized') is not False):
            raise ValueError('source packet identity or digest mismatch')
        signals = payload.get('signals')
        if not isinstance(signals, dict):
            raise ValueError('missing observed signals')
        active_paths = signals.get('active_paths')
        if type(active_paths) is not int:
            raise ValueError('invalid observed path count')
        packet_data = packet.get('data')
        packet_paths = packet_data.get('paths') if isinstance(packet_data, dict) else None
        if (not isinstance(packet_paths, dict)
                or type(packet_paths.get('active_paths')) is not int
                or packet_paths['active_paths'] != active_paths
                or type(packet_paths.get('path_a_available')) is not bool
                or type(packet_paths.get('path_b_available')) is not bool
                or active_paths != int(packet_paths['path_a_available']) + int(packet_paths['path_b_available'])):
            raise ValueError('observed path signal differs from source packet')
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
