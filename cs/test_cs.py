"""Unit tests for cs. Run: python3 -m unittest discover -s cs"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cs  # noqa: E402


class Summarize(unittest.TestCase):
    def test_strips_ansi(self):
        self.assertEqual(cs.clean("\x1b[1m\x1b[31mred\x1b[0m"), "red")

    def test_detects_formats(self):
        self.assertEqual(cs.detect("test result: ok. 1 passed; 0 failed; 0 ignored"), "cargo")
        self.assertEqual(cs.detect("===== test session starts ====="), "pytest")
        self.assertEqual(cs.detect("make: *** [all] Error 2"), "generic")

    def test_cargo_counts_add_up(self):
        log = "test result: ok. 3 passed; 0 failed; 1 ignored\ntest result: FAILED. 2 passed; 1 failed; 0 ignored\n"
        self.assertIn("tests: FAILED, 5 passed, 1 failed, 1 ignored", cs.summarize(log))

    def test_exit_code_and_log_path(self):
        out = cs.summarize("hello\n", exit_code=3, log_path="/tmp/x.log")
        self.assertTrue(out.startswith("exit: 3"))
        self.assertTrue(out.endswith("full log: /tmp/x.log"))

    def test_generic_keeps_errors_and_tail(self):
        log = "\n".join(["noise"] * 50 + ["fatal: not a git repository", "done"])
        out = cs.summarize(log)
        self.assertIn("fatal: not a git repository", out)
        self.assertIn("done", out)

    def test_budget(self):
        log = "\n".join(f"error: problem number {i} " + "x" * 80 for i in range(200))
        out = cs.summarize(log, max_tokens=100)
        self.assertLessEqual(cs.tokens(out), 100)
        self.assertIn("cut to fit", out)


class Run(unittest.TestCase):
    def test_run_returns_exit_code(self):
        code = cs.main(["run", "--", sys.executable, "-c", "import sys; print('boom'); sys.exit(4)"])
        self.assertEqual(code, 4)

    def test_run_without_command(self):
        self.assertEqual(cs.main(["run", "--"]), 2)


if __name__ == "__main__":
    unittest.main()
