import io
import sys
import time
import unittest


class SummaryTestResult(unittest.TestResult):
    """TestResult that captures per-test status for formatted reporting."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records: list[tuple[str, str]] = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.records.append((test.id(), "PASS"))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.records.append((test.id(), "FAIL"))

    def addError(self, test, err):
        super().addError(test, err)
        self.records.append((test.id(), "ERROR"))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.records.append((test.id(), f"SKIP ({reason})"))


def main() -> int:
    """Discover and run all tests in tests/, printing a formatted summary."""
    loader = unittest.TestLoader()
    suite = loader.discover("tests")

    result = SummaryTestResult()
    start_time = time.perf_counter()

    # Silence default test output to keep the formatted summary clean
    with io.StringIO():
        suite.run(result)

    elapsed = time.perf_counter() - start_time

    print("=" * 72)
    print("STUDENT MANAGEMENT SYSTEM - AUTOMATED TEST REPORT")
    print("=" * 72)

    for test_id, status in result.records:
        print(f"[{status:<5}] {test_id}")

    if result.failures or result.errors:
        print("-" * 72)
        for test, trace in result.failures:
            print(f"FAILURE: {test.id()}\n{trace}")
        for test, trace in result.errors:
            print(f"ERROR: {test.id()}\n{trace}")

    passed = (
        result.testsRun
        - len(result.failures)
        - len(result.errors)
        - len(result.skipped)
    )

    print("-" * 72)
    print(
        f"Total: {result.testsRun} | Passed: {passed} | "
        f"Failures: {len(result.failures)} | Errors: {len(result.errors)} | "
        f"Time: {elapsed:.4f}s"
    )
    print("=" * 72)

    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
