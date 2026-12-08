"""Only new trusted recipe pin. No backend, Docker or model inference."""
import json
import unittest
from unittest.mock import Mock, patch
from core.v3_e32_run_source import CanonicalRun
from dependency_cache_native_snapshot import native_cache_provider, reconcile_completed_cache
from dependency_cache_native_job import run_private_job

SHA="a"*40
RID="RUN-"+"A"*16
BATCH="b"*64
INC="INC-CI-INGEST-"+BATCH[:32]
INSTALL="22222222-3333-4444-8888-222222222222"
PIN="11111111-2222-4444-8888-111111111111"
PINS=dict(installation_id=INSTALL,source_sha=SHA,temporal_run_id=PIN)


class ExpectedRecipe(unittest.TestCase):
    def pair(self, expected):
        owner=dict(source_sha=SHA,recipe_expected_verdict=expected,
                   owner_handoff=dict(run_id=RID,incident_id=INC))
        driver=dict(source_sha=SHA,run_id=RID,incident_id=INC,temporal_history=dict(temporal_run_id=PIN))
        return owner,driver

    def test_native_provider_does_not_infer_expected_from_owner(self):
        for declared in ("RECOVERED","NOT_RECOVERED"):
            read=Mock(return_value=self.pair(declared))
            provider=native_cache_provider(**PINS,owner_directory="/state",read_live_completion=read,
                                           env={},expected_verdict="NOT_RECOVERED")
            with patch("dependency_cache_native_snapshot.join",side_effect=ValueError("test stop")) as join:
                with self.assertRaises(ValueError):
                    provider(CanonicalRun(RID,INC,1,BATCH),**PINS)
                if declared=="RECOVERED":
                    join.assert_not_called()
                else:
                    join.assert_called_once_with(*self.pair(declared),SHA,"NOT_RECOVERED")

    def test_partial_non_recovery_cannot_enter_durable_reader(self):
        provider=native_cache_provider(**PINS,owner_directory="/state",
                    read_live_completion=lambda *a:self.pair("NOT_RECOVERED"),env={},expected_verdict="NOT_RECOVERED")
        with patch("dependency_cache_native_snapshot.join",return_value={
                "probe_successes":{"baseline":5,"incident":0,"after":3}}), \
                patch("dependency_cache_native_snapshot.durable_owner_readback") as durable:
            with self.assertRaisesRegex(ValueError,"complete measured unavailability"):
                provider(CanonicalRun(RID,INC,1,BATCH),**PINS)
            durable.assert_not_called()

    def test_job_requires_host_pin_and_forwards_it(self):
        env=dict(AIOPS_V3_E32_NATIVE_RECONCILE_JOB="1",V3_CLIENT_SOURCE_SHA=SHA,
                 V3_E32_INSTALLATION_ID=INSTALL,V3_E32_TEMPORAL_RUN_ID=PIN,V3_E32_RUN_ID=RID,
                 V3_E32_INCIDENT_ID=INC,V3_LAB_TOKEN="c"*64,AIOPS_INTERNAL_TOKEN="c"*64,
                 DATABASE_URL="postgresql://aiops:"+ "d"*64+"@postgres:5432/aiops")
        raw=json.dumps(self.pair("NOT_RECOVERED")).encode()
        rec=Mock(return_value={"status":"BLOCKED"})
        for value in (None,"RECOVERED","BLOCKED"):
            case=env if value is None else env|{"V3_E32_EXPECTED_VERDICT":value}
            with self.assertRaises(ValueError):
                run_private_job(raw,case,SHA,confirm_runtime=Mock(),reconcile=rec)
        rec.assert_not_called()
        result=run_private_job(raw,env|{"V3_E32_EXPECTED_VERDICT":"NOT_RECOVERED"},SHA,
                               confirm_runtime=Mock(),reconcile=rec)
        self.assertEqual(result,{"status":"BLOCKED"})
        self.assertEqual(rec.call_args.kwargs["expected_verdict"],"NOT_RECOVERED")
