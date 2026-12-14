"""Weighted grades, drop-lowest, letter cutoffs, missing work."""

import unittest

from gradebook.grading import (apply_drop_lowest, category_average,
                               final_grade, letter_grade, missing_work)
from gradebook.models import Gradebook


def make_book() -> Gradebook:
    """Homework 30 (drop 1), Exams 70. One student, Alice."""
    book = Gradebook()
    book.add_category("Homework", 30, drop_lowest=1)
    book.add_category("Exams", 70)
    book.add_student("s01", "Alice")
    book.add_assignment("hw1", "HW 1", "Homework", 10)
    book.add_assignment("hw2", "HW 2", "Homework", 10)
    book.add_assignment("hw3", "HW 3", "Homework", 10)
    book.add_assignment("mid", "Midterm", "Exams", 50)
    book.add_assignment("fin", "Final", "Exams", 100)
    return book


class WeightedGradeTest(unittest.TestCase):
    def test_weighted_final_known_case(self):
        # Hand computation:
        #   Homework percentages 80, 90, 50 -> drop 50 -> mean 85
        #   Exams percentages 45/50=90, 70/100=70 -> mean 80
        #   Final = 0.30*85 + 0.70*80 = 25.5 + 56.0 = 81.5 -> B
        book = make_book()
        book.set_grade("s01", "hw1", 8)
        book.set_grade("s01", "hw2", 9)
        book.set_grade("s01", "hw3", 5)
        book.set_grade("s01", "mid", 45)
        book.set_grade("s01", "fin", 70)
        self.assertAlmostEqual(category_average(book, "s01", "Homework"), 85.0)
        self.assertAlmostEqual(category_average(book, "s01", "Exams"), 80.0)
        self.assertAlmostEqual(final_grade(book, "s01"), 81.5)
        self.assertEqual(letter_grade(book, final_grade(book, "s01")), "B")

    def test_percentages_use_each_assignments_max_points(self):
        # 1/2 = 50% and 90/100 = 90% average to 70, not (1+90)/(2+100).
        book = Gradebook()
        book.add_category("All", 100)
        book.add_student("s01", "Alice")
        book.add_assignment("a", "Tiny", "All", 2)
        book.add_assignment("b", "Big", "All", 100)
        book.set_grade("s01", "a", 1)
        book.set_grade("s01", "b", 90)
        self.assertAlmostEqual(final_grade(book, "s01"), 70.0)

    def test_weights_must_sum_to_100(self):
        book = Gradebook()
        book.add_category("Homework", 30)
        book.add_category("Exams", 60)  # sums to 90: a typo, not normalised
        book.add_student("s01", "Alice")
        with self.assertRaisesRegex(ValueError, "must sum to 100"):
            final_grade(book, "s01")

    def test_unstarted_category_is_excluded_and_renormalised(self):
        # No exam grades yet: final is just the homework average (85),
        # not 0.30*85 = 25.5.
        book = make_book()
        book.set_grade("s01", "hw1", 8)
        book.set_grade("s01", "hw2", 9)
        book.set_grade("s01", "hw3", 5)
        self.assertAlmostEqual(final_grade(book, "s01"), 85.0)

    def test_no_grades_at_all_is_none(self):
        book = make_book()
        self.assertIsNone(final_grade(book, "s01"))
        self.assertIsNone(letter_grade(book, None))


class DropLowestTest(unittest.TestCase):
    def test_drop_lowest_effect(self):
        # 50, 80, 90: without dropping mean = 73.33; drop 1 -> 85.
        self.assertEqual(apply_drop_lowest([50.0, 80.0, 90.0], 0),
                         [50.0, 80.0, 90.0])
        kept = apply_drop_lowest([90.0, 50.0, 80.0], 1)
        self.assertEqual(kept, [80.0, 90.0])
        self.assertAlmostEqual(sum(kept) / len(kept), 85.0)

    def test_drop_more_than_available_keeps_best_one(self):
        # Documented edge: drop >= count keeps the single best score.
        self.assertEqual(apply_drop_lowest([40.0, 70.0], 5), [70.0])
        self.assertEqual(apply_drop_lowest([40.0, 70.0], 2), [70.0])
        self.assertEqual(apply_drop_lowest([], 3), [])

    def test_drop_lowest_via_category_average(self):
        book = make_book()  # Homework drops 1
        book.set_grade("s01", "hw1", 5)   # 50%
        book.set_grade("s01", "hw2", 8)   # 80%
        book.set_grade("s01", "hw3", 9)   # 90%
        self.assertAlmostEqual(category_average(book, "s01", "Homework"), 85.0)


class LetterGradeTest(unittest.TestCase):
    def test_cutoff_boundaries_inclusive_lower_bound(self):
        book = make_book()
        cases = [(100.0, "A"), (90.0, "A"), (89.99, "B"), (80.0, "B"),
                 (79.99, "C"), (70.0, "C"), (60.0, "D"), (59.99, "F"),
                 (0.0, "F")]
        for percent, expected in cases:
            with self.subTest(percent=percent):
                self.assertEqual(letter_grade(book, percent), expected)

    def test_custom_scale(self):
        book = make_book()
        book.set_letter_scale([{"letter": "Pass", "min": 50},
                               {"letter": "Fail", "min": 0}])
        self.assertEqual(letter_grade(book, 50.0), "Pass")
        self.assertEqual(letter_grade(book, 49.99), "Fail")

    def test_invalid_scale_rejected(self):
        book = make_book()
        with self.assertRaises(ValueError):
            book.set_letter_scale([{"letter": "A", "min": 90},
                                   {"letter": "A", "min": 80}])
        with self.assertRaises(ValueError):
            book.set_letter_scale([{"letter": "A", "min": 101}])


class MissingWorkTest(unittest.TestCase):
    def test_missing_excluded_by_default_and_reported(self):
        book = make_book()
        book.set_grade("s01", "hw1", 10)
        book.set_grade("s01", "hw2", 10)
        # hw3, mid, fin missing. Homework: 100, 100 -> drop 1 -> 100.
        self.assertAlmostEqual(category_average(book, "s01", "Homework"), 100.0)
        missing = {(m["student_id"], m["assignment_id"])
                   for m in missing_work(book)}
        self.assertEqual(missing, {("s01", "hw3"), ("s01", "mid"),
                                   ("s01", "fin")})

    def test_missing_as_zero(self):
        book = make_book()
        book.set_grade("s01", "hw1", 10)
        book.set_grade("s01", "hw2", 10)
        # With zeros: Homework 100, 100, 0 -> drop 0 -> 100.
        # Exams 0, 0 -> 0. Final = 0.3*100 + 0.7*0 = 30.
        self.assertAlmostEqual(
            final_grade(book, "s01", missing_as_zero=True), 30.0)
        # Default (excluded): Exams unstarted, final = homework only.
        self.assertAlmostEqual(final_grade(book, "s01"), 100.0)

    def test_explicit_missing_mark(self):
        book = make_book()
        book.set_grade("s01", "hw1", 8)
        book.set_grade("s01", "hw1", None)  # un-grade it again
        self.assertIsNone(book.get_grade("s01", "hw1"))
        self.assertIn("hw1", {m["assignment_id"] for m in missing_work(book)})


class ValidationTest(unittest.TestCase):
    def test_unknown_student_and_assignment(self):
        book = make_book()
        with self.assertRaisesRegex(ValueError, "unknown student"):
            book.set_grade("nobody", "hw1", 5)
        with self.assertRaisesRegex(ValueError, "unknown assignment"):
            book.set_grade("s01", "nope", 5)
        with self.assertRaisesRegex(ValueError, "unknown category"):
            book.add_assignment("x", "X", "Nope", 10)

    def test_grade_out_of_range(self):
        book = make_book()
        with self.assertRaisesRegex(ValueError, "out of range"):
            book.set_grade("s01", "hw1", 11)   # max is 10
        with self.assertRaisesRegex(ValueError, "out of range"):
            book.set_grade("s01", "hw1", -1)

    def test_duplicates_rejected(self):
        book = make_book()
        with self.assertRaisesRegex(ValueError, "duplicate student"):
            book.add_student("s01", "Alice Again")
        with self.assertRaisesRegex(ValueError, "duplicate assignment"):
            book.add_assignment("hw1", "HW again", "Homework", 10)
        with self.assertRaisesRegex(ValueError, "duplicate category"):
            book.add_category("Homework", 10)

    def test_invalid_category_and_assignment_values(self):
        book = Gradebook()
        with self.assertRaises(ValueError):
            book.add_category("Bad", 0)
        with self.assertRaises(ValueError):
            book.add_category("Bad", 50, drop_lowest=-1)
        book.add_category("Ok", 100)
        with self.assertRaises(ValueError):
            book.add_assignment("a", "A", "Ok", 0)


if __name__ == "__main__":
    unittest.main()
