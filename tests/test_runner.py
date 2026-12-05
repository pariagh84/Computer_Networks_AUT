"""Ensure CSV evidence cannot omit a failing unittest subtest."""
import io
import unittest

from tests.run_tests import RecordedResult


class RunnerTests(unittest.TestCase):
    def test_subtest_failure_is_recorded(self):
        """Expected: an intentionally failing nested subtest yields one FAIL row."""
        class Example(unittest.TestCase):
            def runTest(self):
                with self.subTest(case="bad"):
                    self.assertEqual(1, 2)
                with self.subTest(case="good"):
                    self.assertEqual(1, 1)

        result = unittest.TextTestRunner(
            stream=io.StringIO(), resultclass=RecordedResult).run(Example())
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(len(result.rows), 1)
        self.assertEqual(result.rows[0][2], "FAIL")
