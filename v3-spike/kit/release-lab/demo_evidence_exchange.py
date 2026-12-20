"""Synthetic exchange contract. No network client or destination is configured."""
from demo_evidence import build_observation, verify_readback


def exchange(transport, module, run_id, metric, value, phase):
    """Use a caller-supplied isolated LAB transport; never retry a write."""
    expected = build_observation(module, run_id, metric, value, phase)
    return _exchange_observation(transport, expected)


def exchange_datacenter(transport, document, run_id):
    from demo_datacenter_evidence import build_campaign_observation
    return _exchange_observation(transport, build_campaign_observation(document, run_id))


def _exchange_observation(transport, expected):
    receipt = transport.submit(expected)
    evidence_id = receipt.get("evidence_id")
    if not isinstance(evidence_id, str) or not evidence_id or len(evidence_id) > 128:
        raise ValueError("Invalid receipt identity")
    if not all(c.isascii() and (c.isalnum() or c == "-") for c in evidence_id):
        raise ValueError("Invalid receipt identity")
    item = transport.read(evidence_id)
    return verify_readback(expected, receipt, item)
