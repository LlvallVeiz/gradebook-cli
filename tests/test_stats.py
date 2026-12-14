"""Class statistics against hand-computed values."""

import math
import unittest

from gradebook.cli import build_demo
from gradebook.stats import class_stats, summarise


class SummariseTest(unittest.TestCase):
    def test_known_case(self):
        # Values 70, 80, 90, 100: mean 85, median (80+90)/2 = 85.
        # Population variance = (225+25+25+225)/4 = 125 -> stdev sqrt(125).
        result = summarise([70.0, 80.0, 90.0, 100.0])
        self.assertEqual(result["count"], 4)
        self.assertAlmostEqual(result["mean"], 85.0)
        self.assertAlmostEqual(result["median"], 85.0)
        self.assertAlmostEqual(result["stdev"], math.sqrt(125.0))
        self.assertEqual(result["min"], 70.0)
        self.assertEqual(result["max"], 100.0)

    def test_odd_count_median_and_single_value(self):
        self.assertAlmostEqual(summarise([10.0, 30.0, 20.0])["median"], 20.0)
        single = summarise([42.0])
        self.assertEqual(single["stdev"], 0.0)
        self.assertEqual(single["mean"], 42.0)

    def test_empty(self):
        result = summarise([])
        self.assertEqual(result["count"], 0)
        self.assertIsNone(result["mean"])
        self.assertIsNone(result["stdev"])


class ClassStatsTest(unittest.TestCase):
    def test_demo_class_stats(self):
        # Demo finals (worked in README): Alice 87.5, Bob 97.5,
        # Citra 66.5, Dimas 51.25. Mean = 302.75/4 = 75.6875,
        # median = (66.5+87.5)/2 = 77.0.
        stats = class_stats(build_demo())
        self.assertEqual(stats["count"], 4)
        self.assertEqual(stats["ungraded"], 0)
        self.assertAlmostEqual(stats["mean"], 75.6875)
        self.assertAlmostEqual(stats["median"], 77.0)
        self.assertAlmostEqual(stats["min"], 51.25)
        self.assertAlmostEqual(stats["max"], 97.5)
        self.assertEqual(stats["letter_distribution"],
                         {"A": 1, "B": 1, "C": 0, "D": 1, "F": 1})

    def test_ungraded_students_excluded_but_counted(self):
        book = build_demo()
        book.add_student("s99", "New Kid")  # no grades at all
        stats = class_stats(book)
        self.assertEqual(stats["count"], 4)
        self.assertEqual(stats["ungraded"], 1)
        self.assertAlmostEqual(stats["mean"], 75.6875)


if __name__ == "__main__":
    unittest.main()
