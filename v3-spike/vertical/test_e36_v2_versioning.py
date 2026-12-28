import unittest

from rag_model_advisory import prompt_version


class E36V2VersioningTests(unittest.TestCase):

    def test_legacy_prompt(self):
        self.assertEqual(
            prompt_version({}),
            "E25_V5"
        )

    def test_metadata_prompt(self):
        self.assertEqual(
            prompt_version({
                "e36_projection_version":
                    "E36_METADATA_V1"
            }),
            "E36_V1"
        )

    def test_technical_prompt(self):
        self.assertEqual(
            prompt_version({
                "e36_projection_version":
                    "E36_TECHNICAL_V2"
            }),
            "E36_V2"
        )

    def test_unknown_version_refused(self):
        with self.assertRaises(ValueError):
            prompt_version({
                "e36_projection_version":
                    "E36_UNKNOWN"
            })


if __name__ == "__main__":
    unittest.main(verbosity=2)
