"""Class statistics over final grades.

Standard deviation is the *population* stdev (dividing by N, not N-1):
the class roster is the whole population of interest, not a sample drawn
from a larger one.  Students with no grades at all (final is None) are
excluded from every statistic and reported separately as ``ungraded``.
"""

from __future__ import annotations

import statistics

from .grading import final_grade, letter_grade
from .models import Gradebook


def summarise(values: list[float]) -> dict:
    """count/mean/median/population-stdev/min/max for a list of numbers."""
    if not values:
        return {"count": 0, "mean": None, "median": None, "stdev": None,
                "min": None, "max": None}
    return {
        "count": len(values),
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        # pstdev of a single value is 0.0, which is the honest answer.
        "stdev": statistics.pstdev(values),
        "min": min(values),
        "max": max(values),
    }


def class_stats(book: Gradebook, missing_as_zero: bool = False) -> dict:
    """Summary statistics + letter distribution for the whole class."""
    finals: list[float] = []
    ungraded = 0
    # Seed every letter in the scale so zero-count letters still appear.
    distribution = {entry["letter"]: 0 for entry in
                    sorted(book.letter_scale,
                           key=lambda e: e["min"], reverse=True)}
    for student in book.students:
        final = final_grade(book, student.id,
                            missing_as_zero=missing_as_zero)
        if final is None:
            ungraded += 1
            continue
        finals.append(final)
        distribution[letter_grade(book, final)] += 1
    result = summarise(finals)
    result["ungraded"] = ungraded
    result["letter_distribution"] = distribution
    return result
