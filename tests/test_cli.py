"""CLI smoke tests driving gradebook.cli.main end to end."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from gradebook.cli import main


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "gradebook.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_session(self):
        code, out, _ = run_cli(
            "--db", self.db, "init",
            "--category", "Homework:30:1", "--category", "Exams:70")
        self.assertEqual(code, 0, out)
        for argv in [
                ("add-student", "s01", "Alice"),
                ("add-assignment", "hw1", "HW 1", "Homework", "10"),
                ("add-assignment", "hw2", "HW 2", "Homework", "10"),
                ("add-assignment", "hw3", "HW 3", "Homework", "10"),
                ("add-assignment", "mid", "Midterm", "Exams", "50"),
                ("add-assignment", "fin", "Final", "Exams", "100"),
                ("grade", "s01", "hw1", "8"),
                ("grade", "s01", "hw2", "9"),
                ("grade", "s01", "hw3", "5"),
                ("grade", "s01", "mid", "45"),
                ("grade", "s01", "fin", "70")]:
            code, out, err = run_cli("--db", self.db, *argv)
            self.assertEqual(code, 0, err)
        # Same hand computation as test_grading: final 81.5, letter B.
        code, out, _ = run_cli("--db", self.db, "report")
        self.assertEqual(code, 0)
        self.assertIn("Alice", out)
        self.assertIn("81.5", out)
        self.assertIn("B", out)
        code, out, _ = run_cli("--db", self.db, "stats")
        self.assertEqual(code, 0)
        self.assertIn("Mean", out)
        self.assertIn("81.50", out)
        code, out, _ = run_cli("--db", self.db, "missing")
        self.assertIn("No missing work.", out)

    def test_demo_missing_and_export_import(self):
        code, _, err = run_cli("--db", self.db, "demo")
        self.assertEqual(code, 0, err)
        code, out, _ = run_cli("--db", self.db, "report")
        self.assertIn("87.5", out)   # Alice
        self.assertIn("97.5", out)   # Bob
        code, out, _ = run_cli("--db", self.db, "missing")
        self.assertIn("Citra", out)
        self.assertIn("hw3", out)
        self.assertIn("final", out)
        csv_path = str(Path(self.tmp.name) / "grades.csv")
        code, _, err = run_cli("--db", self.db, "export", csv_path)
        self.assertEqual(code, 0, err)
        self.assertIn("student_id,student_name",
                      Path(csv_path).read_text(encoding="utf-8"))

    def test_errors_return_nonzero(self):
        code, _, err = run_cli("--db", self.db, "report")  # no file yet
        self.assertEqual(code, 1)
        self.assertIn("not found", err)
        run_cli("--db", self.db, "demo")
        code, _, err = run_cli("--db", self.db, "grade", "s01", "hw1", "99")
        self.assertEqual(code, 1)
        self.assertIn("out of range", err)
        code, _, err = run_cli("--db", self.db, "demo")  # exists, no --force
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)
        code, _, err = run_cli(
            "--db", str(Path(self.tmp.name) / "bad.json"), "init",
            "--category", "Homework:30", "--category", "Exams:60")
        self.assertEqual(code, 1)
        self.assertIn("must sum to 100", err)


if __name__ == "__main__":
    unittest.main()
