"""Weighted grade computation.

Formula
-------
For each category, a student's category score is the mean of their
assignment percentages in that category (``points / max_points * 100``),
after dropping the category's configured number of lowest percentages.

    final = sum(category_score * weight) / sum(weight of included categories)

Categories with no graded work for the student are excluded and the
remaining weights renormalised proportionally (see models.py).  Category
weights themselves must sum to 100 or :class:`ValueError` is raised.

Drop-lowest edge case: if ``drop_lowest >= number of graded assignments``,
only the single best percentage is kept -- a category with any graded work
never becomes empty just because of dropping.
"""

from __future__ import annotations

from .models import Gradebook


def category_percentages(book: Gradebook, student_id: str,
                         category_name: str,
                         missing_as_zero: bool = False) -> list[float]:
    """Assignment percentages for one student in one category.

    Missing work is excluded unless ``missing_as_zero`` is set, in which
    case each missing assignment contributes 0.0.
    """
    book.student(student_id)
    book.category(category_name)
    percentages: list[float] = []
    for assignment in book.assignments_in(category_name):
        points = book.get_grade(student_id, assignment.id)
        if points is None:
            if missing_as_zero:
                percentages.append(0.0)
        else:
            percentages.append(points / assignment.max_points * 100.0)
    return percentages


def apply_drop_lowest(percentages: list[float], drop_lowest: int) -> list[float]:
    """Return percentages with the lowest ``drop_lowest`` removed.

    Keeps at least the single best score when the list is non-empty, even
    if ``drop_lowest >= len(percentages)``.
    """
    if drop_lowest < 0:
        raise ValueError(f"drop_lowest must be >= 0, got {drop_lowest}")
    if not percentages:
        return []
    ordered = sorted(percentages)
    # Cap the drop so at least one (the best) score always remains.
    effective_drop = min(drop_lowest, len(ordered) - 1)
    return ordered[effective_drop:]


def category_average(book: Gradebook, student_id: str, category_name: str,
                     missing_as_zero: bool = False) -> float | None:
    """Mean percentage in a category, or None if no graded work counts."""
    category = book.category(category_name)
    percentages = category_percentages(
        book, student_id, category_name, missing_as_zero=missing_as_zero)
    kept = apply_drop_lowest(percentages, category.drop_lowest)
    if not kept:
        return None
    return sum(kept) / len(kept)


def final_grade(book: Gradebook, student_id: str,
                missing_as_zero: bool = False) -> float | None:
    """Weighted final percentage, or None if the student has no grades.

    Raises ValueError if category weights do not sum to 100.
    """
    book.validate_weights()
    book.student(student_id)
    weighted_total = 0.0
    included_weight = 0.0
    for category in book.categories:
        average = category_average(
            book, student_id, category.name,
            missing_as_zero=missing_as_zero)
        if average is None:
            continue  # not started yet: exclude + renormalise the rest
        weighted_total += average * category.weight
        included_weight += category.weight
    if included_weight == 0:
        return None
    return weighted_total / included_weight


def letter_grade(book: Gradebook, percent: float | None) -> str | None:
    """Letter for a percentage; cutoffs are inclusive at the lower bound.

    90.0 -> "A", 89.99 -> "B" on the default scale.  Returns None for a
    missing (None) percentage.  A percentage below every cutoff (only
    possible with a custom scale whose lowest cutoff is above it) gets the
    lowest letter in the scale.
    """
    if percent is None:
        return None
    scale = sorted(book.letter_scale, key=lambda e: e["min"], reverse=True)
    for entry in scale:
        if percent >= entry["min"]:
            return entry["letter"]
    return scale[-1]["letter"]


def student_report(book: Gradebook, student_id: str,
                   missing_as_zero: bool = False) -> dict:
    """Per-category averages + final grade + letter for one student."""
    student = book.student(student_id)
    categories = {}
    for category in book.categories:
        categories[category.name] = category_average(
            book, student_id, category.name,
            missing_as_zero=missing_as_zero)
    final = final_grade(book, student_id, missing_as_zero=missing_as_zero)
    return {
        "student_id": student.id,
        "student_name": student.name,
        "categories": categories,
        "final": final,
        "letter": letter_grade(book, final),
    }


def missing_work(book: Gradebook) -> list[dict]:
    """Every (student, assignment) pair with no grade recorded."""
    missing = []
    for student in book.students:
        for assignment in book.assignments:
            if book.get_grade(student.id, assignment.id) is None:
                missing.append({
                    "student_id": student.id,
                    "student_name": student.name,
                    "assignment_id": assignment.id,
                    "assignment_name": assignment.name,
                    "category": assignment.category,
                })
    return missing
