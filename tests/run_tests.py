"""Run unittest and preserve measured results, expected outcomes, and logs."""
import csv
import logging
import platform
import sys
import time
import unittest
from pathlib import Path


class RecordedResult(unittest.TextTestResult):
    def startTest(self, test):
        self.started = time.perf_counter()
        self.outcome = "PASS"
        super().startTest(test)

    def _record(self, test, outcome):
        self.rows.append((test.id(), test.shortDescription() or '', outcome,
                          f'{time.perf_counter() - self.started:.6f}'))

    def addSuccess(self, test):
        self.outcome = 'PASS'
        super().addSuccess(test)

    def addFailure(self, test, err):
        self.outcome = 'FAIL'
        super().addFailure(test, err)

    def addError(self, test, err):
        self.outcome = 'ERROR'
        super().addError(test, err)

    def addSkip(self, test, reason):
        self.outcome = 'SKIP: ' + reason
        super().addSkip(test, reason)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.outcome = ('FAIL' if issubclass(err[0], test.failureException)
                            else 'ERROR')
        super().addSubTest(test, subtest, err)

    def stopTest(self, test):
        self._record(test, self.outcome)
        super().stopTest(test)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rows = []


def main():
    directory = Path('results/part1')
    directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=directory / 'server.log', filemode='w',
                        level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s', force=True)
    with (directory / 'tests.txt').open('w', encoding='utf-8') as output:
        output.write(f'Python {platform.python_version()} | {platform.platform()}\n')
        suite = unittest.defaultTestLoader.discover('tests', pattern='test_*.py')
        result = unittest.TextTestRunner(stream=output, verbosity=2,
                                        resultclass=RecordedResult).run(suite)
    with (directory / 'results.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['test', 'expected_result', 'result', 'duration_seconds'])
        writer.writerows(result.rows)
    print((directory / 'tests.txt').read_text())
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
