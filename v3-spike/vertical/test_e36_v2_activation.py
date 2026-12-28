import inspect
import unittest

from rag_model_advisory import review_with_rag


class E36V2ActivationTests(unittest.TestCase):

    def test_default_disabled(self):
        parameter = inspect.signature(
            review_with_rag
        ).parameters["e36_technical"]

        self.assertIs(parameter.default, False)

    def test_invalid_activation_refused(self):
        for value in (1, "true", None, [], {}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(
                    ValueError, "invalid E36 technical mode"
                ):
                    review_with_rag(
                        {}, None, None, None,
                        e36_technical=value
                    )

    def test_retrieval_required(self):
        with self.assertRaisesRegex(
            ValueError, "requires retrieval"
        ):
            review_with_rag(
                {}, None, None, None,
                e36_technical=True
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
