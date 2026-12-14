"""JSON store persistence and CSV round-trips."""

import tempfile
import unittest
from pathlib import Path

from gradebook import csv_io, store
from gradebook.cli import build_demo
from gradebook.grading import final_grade
from gradebook.models import Gradebook


class StoreTest(unittest.TestCase):
    def test_persistence_round_trip(self):
        book = build_demo()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "gradebook.json"
            store.save(book, path)
            loaded = store.load(path)
        self.assertEqual(loaded.to_dict(), book.to_dict())
        self.assertAlmostEqual(final_grade(loaded, "s01"), 87.5)

    def test_save_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gradebook.json"
            store.save(build_demo(), path)
            store.save(build_demo(), path)  # overwrite existing file
            self.assertEqual([p.name for p in Path(tmp).iterdir()],
                             ["gradebook.json"])

    def test_load_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                store.load(Path(tmp) / "nope.json")

    def test_from_dict_rejects_dangling_references(self):
        data = build_demo().to_dict()
        data["grades"]["ghost"] = {"hw1": 5}
        with self.assertRaisesRegex(ValueError, "unknown student"):
            Gradebook.from_dict(data)


class CsvTest(unittest.TestCase):
    def test_grades_csv_round_trip(self):
        original = build_demo()
        text = csv_io.export_grades_csv(original)
        # Fresh book with only the same categories (weights/drop rules).
        fresh = Gradebook()
        fresh.add_category("Homework", 30, drop_lowest=1)
        fresh.add_category("Quizzes", 20)
        fresh.add_category("Exams", 50)
        counts = csv_io.import_grades_csv(fresh, text)
        self.assertEqual(counts["students_added"], 4)
        self.assertEqual(counts["assignments_added"], 7)
        # 4 students x 7 assignments = 28 rows; Citra misses 2.
        self.assertEqual(counts["grades_set"], 26)
        self.assertEqual(counts["missing"], 2)
        # Grades match semantically: import records missing work as an
        # explicit None, the original simply has no key -- both mean
        # "missing" (see models.Gradebook), so compare via get_grade.
        for student in original.students:
            for assignment in original.assignments:
                self.assertEqual(
                    fresh.get_grade(student.id, assignment.id),
                    original.get_grade(student.id, assignment.id),
                    f"{student.id}/{assignment.id}")
        for sid in ("s01", "s02", "s03", "s04"):
            self.assertAlmostEqual(final_grade(fresh, sid),
                                   final_grade(original, sid))
        # Re-exporting the imported book yields identical CSV.
        self.assertEqual(csv_io.export_grades_csv(fresh), text)

    def test_students_csv_round_trip(self):
        original = build_demo()
        fresh = Gradebook()
        counts = csv_io.import_students_csv(
            fresh, csv_io.export_students_csv(original))
        self.assertEqual(counts, {"students_added": 4})
        self.assertEqual([s.to_dict() for s in fresh.students],
                         [s.to_dict() for s in original.students])

    def test_import_rejects_bad_rows_with_line_numbers(self):
        book = Gradebook()
        book.add_category("Homework", 100)
        bad_grade = (
            "student_id,student_name,assignment_id,assignment_name,"
            "category,max_points,points,percent\n"
            "s01,Alice,hw1,HW 1,Homework,10,99,990\n")
        with self.assertRaisesRegex(ValueError, "line 2.*out of range"):
            csv_io.import_grades_csv(book, bad_grade)
        unknown_cat = bad_grade.replace("Homework,10,99", "Nope,10,5")
        with self.assertRaisesRegex(ValueError, "unknown category"):
            csv_io.import_grades_csv(Gradebook(), unknown_cat)
        with self.assertRaisesRegex(ValueError, "must have columns"):
            csv_io.import_grades_csv(book, "a,b,c\n1,2,3\n")


if __name__ == "__main__":
    unittest.main()
