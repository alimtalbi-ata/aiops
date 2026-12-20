"""Summarize exported E17 current LAB receipts without Docker or credentials.

This checks receipt consistency, not signatures or CI provenance. Supply files
from the same trusted GitHub Actions artifact and the exact run checkout SHA.
"""
import argparse
import json
from pathlib import Path
import re

SOURCE = 'e4e006cff5cd36828135a31c550b767aaad444d3'
PRODUCER = 50549280079
PROFILE = 'sha256:ff4cbc53183f5ca2c141def907fbd40dbfa59341a3f1ceac5134048b95b39d58'
BOM = 'sha256:9ec41497f75002481cbc22dd99b2810cdfbf572fd25320cf1ce008bfdcf37b6c'
PRODUCER_DAEMON = '34380013-f13f-430d-91ad-f6c6201ccfce'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def summarize(cold, sealed, installed=None, functional=None, *, receiver_sha):
    require(isinstance(receiver_sha, str) and re.fullmatch(r'[0-9a-f]{40}', receiver_sha), 'receiver SHA')
    require(cold['classification'] == 'V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY'
            and cold['result'] == 'PASS' and cold['source_sha'] == SOURCE
            and cold['producer_run'] == PRODUCER and cold['bom_sha256'] == BOM
            and cold['producer_daemon'] == PRODUCER_DAEMON
            and isinstance(cold['receiver_daemon'], str) and bool(cold['receiver_daemon'])
            and cold['receiver_daemon'] != PRODUCER_DAEMON
            and cold['images'] == cold['restored_manifests'] == 24
            and cold['application_containers_started'] == 0
            and cold['signature_verified'] is cold['support_verified'] is cold['sbom_verified'] is True
            and cold['runtime_qualified'] is cold['cold_install_qualified'] is cold['product_build'] is cold['production_authorized'] is False,
            'cold receipt mismatch')
    require(sealed['classification'] == 'V3_E17_SIGNED_NAMED_RENDER_ONLY'
            and sealed['result'] == 'PASS' and sealed['source_sha'] == SOURCE
            and sealed['bom_sha256'] == BOM and sealed['profile_sha256'] == PROFILE
            and sealed['runtime_qualified'] is sealed['cold_install_qualified'] is sealed['production_authorized'] is False,
            'sealed receipt mismatch')
    result = {'classification': 'E17_CURRENT_LAB_RECEIPT_SUMMARY',
              'source_sha': SOURCE, 'producer_run': PRODUCER, 'receiver_sha': receiver_sha,
              'images_restored': 24, 'sealed_profile': 'PASS',
              'functional_episode': 'NOT_PROVEN', 'browser': 'NOT_PROVEN',
              'companion_consoles': 'NOT_PROVEN', 'learn': 'NOT_PROVEN',
              'l4': 'HOLD', 'production_authorized': False,
              'evidence_scope': 'RECEIPT_CONSISTENCY_ONLY',
              'next_step': 'OBTAIN_COMPLETE_FUNCTIONAL_RECEIPTS'}
    if installed is not None:
        require(installed['classification'] == 'V3_E17_NAMED_INSTALLED_LAB'
                and installed['source_sha'] == SOURCE and installed['result'] == 'PASS'
                and installed['verification'] == 'RECOVERED'
                and isinstance(installed['run_id'], str) and bool(installed['run_id'])
                and installed['learn_qualified'] is installed['browser_qualified'] is installed['production_authorized'] is False,
                'installed receipt mismatch')
    if functional is None:
        return result
    require(installed is not None, 'installed receipt missing')
    require(functional['classification'] == 'V3_E17_SIGNED_COLD_FUNCTIONAL_LAB'
            and functional['source_sha'] == SOURCE and functional['producer_run'] == PRODUCER
            and functional['receiver_sha'] == receiver_sha
            and functional['receiver_daemon'] == cold['receiver_daemon']
            and functional['bom_sha256'] == BOM and functional['profile_sha256'] == PROFILE
            and functional['run_id'] == installed['run_id']
            and functional['result'] == 'PASS' and functional['verification'] == 'RECOVERED'
            and functional['product_build'] is functional['external_idp_in_signed_bom'] is False
            and functional['companion_consoles_replayed'] is functional['production_authorized'] is False,
            'functional receipt mismatch')
    result.update(functional_episode='RECOVERED', next_step='QUALIFY_DESKTOP_BROWSER_AND_COMPANIONS')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('cold', 'sealed', 'installed', 'functional'):
        parser.add_argument('--' + name, type=Path, required=name in ('cold', 'sealed'))
    parser.add_argument('--receiver-sha', required=True)
    args = parser.parse_args()
    def read(path):
        if path is None:
            return None
        value = json.loads(path.read_text())
        require(isinstance(value, dict), "receipt object required")
        return value
    try:
        result = summarize(*(read(getattr(args, name)) for name in ('cold', 'sealed', 'installed', 'functional')),
                           receiver_sha=args.receiver_sha)
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit('E17_CURRENT_LAB_RECEIPTS_REJECTED') from None
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
