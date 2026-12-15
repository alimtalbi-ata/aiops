"""Offline contract for a two-episode AIOPS LAB rehearsal.

Does not start Docker, contact a network, validate OCI signatures, authorize an
action or qualify the package. Integrate only before the fixture loop; filtering
a completed six-case report is not this contract.
"""
from itertools import product
from unittest import TestCase, main

FAMILIES = ("VCENTER_API_DOWN", "NAS_PROTOCOL_UNAVAILABLE", "NETWORK_PACKET_LOSS")
VERDICTS = ("RECOVERED", "NOT_RECOVERED")
HISTORICAL = tuple(product(FAMILIES, VERDICTS))
PAIR = (("VCENTER_API_DOWN", "RECOVERED"),
        ("NAS_PROTOCOL_UNAVAILABLE", "NOT_RECOVERED"))


def select_cases(profile, supported_cases):
    """Return the exact ordered plan, never falling back to the full suite."""
    if profile == "historical-six":
        plan = HISTORICAL
    elif profile == "unified-two":
        plan = PAIR
    else:
        raise ValueError("explicit known rehearsal profile required")
    supported = tuple(supported_cases)
    if len(set(supported)) != len(supported) or set(supported) - set(HISTORICAL):
        raise ValueError("unexpected or duplicate fixture capability")
    if set(plan) - set(supported):
        raise ValueError("fixture cannot run the requested profile")
    return plan


def pick_readbacks(plan, receipts):
    """Reject missing/foreign episodes; preserve plan order, not result order.

    Keys are (incident family, measured verdict), not expected values copied
    from the plan. Call only after upstream receipt and run identity checks.
    """
    if not isinstance(plan, tuple) or plan not in (PAIR, HISTORICAL):
        raise ValueError("invalid rehearsal plan")
    by_case, run_ids = {}, set()
    for case, run_id in receipts:
        if case not in plan or case in by_case:
            raise ValueError("foreign or repeated episode")
        if not isinstance(run_id, str) or not run_id or run_id in run_ids:
            raise ValueError("missing or reused Run ID")
        by_case[case] = run_id
        run_ids.add(run_id)
    if set(by_case) != set(plan):
        raise ValueError("required episode missing")
    return tuple((key, by_case[key]) for key in plan)


class OfflineContract(TestCase):
    def test_selects_two_before_work(self):
        self.assertEqual(select_cases("unified-two", HISTORICAL), PAIR)

    def test_historical_shape_unchanged(self):
        self.assertEqual(select_cases("historical-six", HISTORICAL), HISTORICAL)
        self.assertEqual(len(HISTORICAL), 6)

    def test_unknown_profile_rejected(self):
        with self.assertRaises(ValueError):
            select_cases(None, HISTORICAL)

    def test_missing_capability_does_not_fall_back(self):
        with self.assertRaises(ValueError):
            select_cases("unified-two", PAIR[:1])

    def test_duplicate_capability_rejected(self):
        with self.assertRaises(ValueError):
            select_cases("unified-two", PAIR + PAIR[:1])

    def test_readback_keyed_to_two_distinct_runs(self):
        rows = ((PAIR[1], "nas-fixture"), (PAIR[0], "vcenter-fixture"))
        self.assertEqual(pick_readbacks(PAIR, rows), rows[::-1])

    def test_extra_case_rejected_not_filtered(self):
        rows = ((PAIR[0], "v"), (PAIR[1], "n"), (HISTORICAL[-1], "x"))
        with self.assertRaises(ValueError):
            pick_readbacks(PAIR, rows)

    def test_wrong_verdict_rejected(self):
        rows = ((PAIR[0], "v"), (("NAS_PROTOCOL_UNAVAILABLE", "RECOVERED"), "n"))
        with self.assertRaises(ValueError):
            pick_readbacks(PAIR, rows)

    def test_wrong_count_or_reused_run_rejected(self):
        for rows in (((PAIR[0], "v"),), ((PAIR[0], "v"), (PAIR[1], "v"))):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                pick_readbacks(PAIR, rows)


if __name__ == "__main__":
    main()
