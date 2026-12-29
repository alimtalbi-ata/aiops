import unittest
from unittest.mock import patch
import e36_catalog_trial as lab


@patch("e36_catalog_trial.time.sleep")
@patch("e36_catalog_trial.networks", return_value={lab.BACKEND:{"NetworkID":"backend"},
                                                  "aiops-e36-llm":{"NetworkID":"llm"}})
@patch("e36_catalog_trial.create", return_value="trial-id")
@patch("e36_catalog_trial.docker")
@patch("e36_catalog_trial.probe")
class Trial(unittest.TestCase):
    good = dict(dns="OK", tcp="OK", gamma=200, relay=200, items=2, relay_items=2,
                runtime=True, dgx=True, qwen=True)

    def test_denial(self, probe, docker, create, *_):
        docker.side_effect = ["sha256:467ab2a2c1c6", "", "", "", "true", ""]
        probe.side_effect = [self.good, {"relay":401}]
        with self.assertRaisesRegex(SystemExit, "denied"):
            lab.trial("a"*64)
        docker.assert_called_with("rm", "-f", "-v", "trial-id")
        self.assertEqual(probe.call_count, 2)

    def test_gamma_denial(self, probe, docker, create, *_):
        for status in (401, 403):
            with self.subTest(status=status):
                docker.side_effect = ["sha256:467ab2a2c1c6", "", "", "", "true", ""]
                probe.side_effect = [self.good, dict(self.good, gamma=status)]
                with self.assertRaisesRegex(SystemExit, "denied"):
                    lab.trial("a"*64)
                docker.assert_called_with("rm", "-f", "-v", "trial-id")

    def test_pass(self, probe, docker, create, *_):
        docker.side_effect = ["sha256:467ab2a2c1c6", "", "", "", "true", ""]
        probe.return_value = self.good
        lab.trial("b"*64)
        docker.assert_called_with("rm", "-f", "-v", "trial-id")
        probe.assert_called_with(lab.REFERENCE)

    def test_no_identity(self, probe, docker, create, *_):
        with self.assertRaises(SystemExit):
            lab.trial("")
        docker.assert_not_called()
        create.assert_not_called()

class Credential(unittest.TestCase):
    def test_formats(self):
        token = "ab"*32
        for value in (token, "Bearer "+token, "AIOPS_INTERNAL_TOKEN='"+token+"'\n",
                      'E36_LAB_TOKEN="'+token+'"'):
            self.assertEqual(lab.credential(value), token)

    def test_no_secret_in_error(self):
        for value in ("", "A"*64, "x"*63, "a"*64+"\nOTHER=1"):
            with self.assertRaises(SystemExit) as exc:
                lab.credential(value)
            if value:
                self.assertNotIn(value, str(exc.exception))


    @patch("sys.argv", ["e36_catalog_trial.py"])
    @patch.dict("os.environ", {}, clear=True)
    @patch("e36_catalog_trial.trial")
    @patch("e36_lab_identity.provision")
    def test_auto(self, provision, trial):
        provision.return_value = "ab"*32
        lab.main()
        provision.assert_called_once_with()
        trial.assert_called_once_with(provision.return_value)

    @patch("sys.argv", ["e36_catalog_trial.py"])
    @patch.dict("os.environ", {}, clear=True)
    @patch("e36_catalog_trial.trial")
    @patch("e36_lab_identity.provision", side_effect=ValueError("private"))
    def test_failed_provision(self, provision, trial):
        with self.assertRaisesRegex(SystemExit, "^E36_LAB_PROVISION_FAILED: ValueError$"):
            lab.main()
        trial.assert_not_called()
