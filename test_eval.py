import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from eval import SCORERS, evaluate, main

HERE = Path(__file__).parent


class Tests(unittest.TestCase):
    def write(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "cases.jsonl"
        path.write_text(text, encoding="utf-8")
        return path

    def test_sample_file(self):
        report = evaluate(HERE / "test.jsonl")
        self.assertEqual((report["passed"], report["total"]), (4, 10))
        self.assertEqual(report["malformed_lines"], [])
        self.assertTrue(any("q1, q3, q7" in a for a in report["anomalies"]))

    def test_scorers(self):
        self.assertFalse(SCORERS["exact"]("14 days annual leave", "14 days"))
        self.assertTrue(SCORERS["contains"]("14 days annual leave", "14 days"))
        self.assertFalse(SCORERS["contains"]("14 days", "4 days"))
        self.assertFalse(SCORERS["contains"]("Unknown", ""))
        self.assertTrue(SCORERS["f1"]("Direct manager.", "direct manager"))

    def test_malformed_lines(self):
        good = '{"id": "a", "input": "leave", "expected": "14 days annual leave"}\n'
        report = evaluate(self.write(good + "\nnot json\n[1]\n{\"id\": \"b\"}\n" + good))
        self.assertEqual((report["passed"], report["total"]), (1, 1))
        self.assertEqual([p["line"] for p in report["malformed_lines"]], [3, 4, 5, 6])

    def test_endpoint_failures(self):
        calls = []

        def flaky(prompt):
            calls.append(prompt)
            if prompt == "down":
                raise TimeoutError("no reply")
            if len(calls) == 1:
                raise ConnectionError("reset")
            return "ok"

        path = self.write('{"id": "a", "input": "up", "expected": "ok"}\n'
                          '{"id": "b", "input": "down", "expected": "ok"}\n')
        report = evaluate(path, model=flaky, wait=0)
        self.assertEqual((report["passed"], report["total"], report["endpoint_errors"]), (1, 2, 1))
        self.assertEqual(report["pass_rate"], 0.5)
        self.assertIn("TimeoutError", report["failures"][0]["reason"])
        self.assertEqual(calls.count("down"), 3)

    def test_missing_and_empty_files(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["no-such-file.jsonl"]), 2)
            self.assertEqual(main([str(self.write(""))]), 2)


if __name__ == "__main__":
    unittest.main()
