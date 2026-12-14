"""CSV import/export.

Grades CSV columns (one row per student x assignment pair)::

    student_id,student_name,assignment_id,assignment_name,category,max_points,points,percent

``points``/``percent`` are empty for missing work.  Importing this format
recreates students and assignments that do not exist yet (their categories
must already exist in the gradebook, since weights/drop rules live there),
so an export -> import round-trip into a fresh gradebook with the same
categories reproduces students, assignments, and grades exactly.

Students CSV columns: ``student_id,student_name``.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from .models import Gradebook

GRADE_FIELDS = ["student_id", "student_name", "assignment_id",
                "assignment_name", "category", "max_points", "points",
                "percent"]
STUDENT_FIELDS = ["student_id", "student_name"]


def _fmt(value: float) -> str:
    """Compact number formatting: 90.0 -> '90', 87.5 -> '87.5'."""
    return f"{value:g}"


def export_grades_csv(book: Gradebook) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=GRADE_FIELDS)
    writer.writeheader()
    for student in book.students:
        for assignment in book.assignments:
            points = book.get_grade(student.id, assignment.id)
            writer.writerow({
                "student_id": student.id,
                "student_name": student.name,
                "assignment_id": assignment.id,
                "assignment_name": assignment.name,
                "category": assignment.category,
                "max_points": _fmt(assignment.max_points),
                "points": "" if points is None else _fmt(points),
                "percent": "" if points is None else _fmt(
                    round(points / assignment.max_points * 100.0, 2)),
            })
    return out.getvalue()


def import_grades_csv(book: Gradebook, text: str) -> dict:
    """Import grades CSV text into ``book``; returns row counts.

    Raises ValueError with the offending line number on malformed rows,
    unknown categories, inconsistent assignment definitions, or grades
    outside 0..max_points.
    """
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or not set(GRADE_FIELDS[:7]).issubset(
            {f.strip() for f in reader.fieldnames}):
        raise ValueError(
            f"grades CSV must have columns: {','.join(GRADE_FIELDS)}")
    counts = {"students_added": 0, "assignments_added": 0, "grades_set": 0,
              "missing": 0}
    for line_no, row in enumerate(reader, start=2):  # line 1 is the header
        try:
            student_id = (row["student_id"] or "").strip()
            assignment_id = (row["assignment_id"] or "").strip()
            if not student_id or not assignment_id:
                raise ValueError("student_id and assignment_id are required")
            if not any(s.id == student_id for s in book.students):
                book.add_student(student_id,
                                 (row["student_name"] or student_id).strip())
                counts["students_added"] += 1
            max_points = float(row["max_points"])
            existing = [a for a in book.assignments if a.id == assignment_id]
            if not existing:
                book.add_assignment(
                    assignment_id,
                    (row["assignment_name"] or assignment_id).strip(),
                    (row["category"] or "").strip(), max_points)
                counts["assignments_added"] += 1
            elif (existing[0].max_points != max_points
                  or existing[0].category != (row["category"] or "").strip()):
                raise ValueError(
                    f"assignment {assignment_id!r} already exists with "
                    f"category={existing[0].category!r} "
                    f"max_points={existing[0].max_points:g}")
            raw_points = (row.get("points") or "").strip()
            if raw_points == "":
                book.set_grade(student_id, assignment_id, None)
                counts["missing"] += 1
            else:
                book.set_grade(student_id, assignment_id, float(raw_points))
                counts["grades_set"] += 1
        except ValueError as exc:
            raise ValueError(f"line {line_no}: {exc}") from exc
    return counts


def export_students_csv(book: Gradebook) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=STUDENT_FIELDS)
    writer.writeheader()
    for student in book.students:
        writer.writerow({"student_id": student.id,
                         "student_name": student.name})
    return out.getvalue()


def import_students_csv(book: Gradebook, text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or not set(STUDENT_FIELDS).issubset(
            {f.strip() for f in reader.fieldnames}):
        raise ValueError(
            f"students CSV must have columns: {','.join(STUDENT_FIELDS)}")
    added = 0
    for line_no, row in enumerate(reader, start=2):
        try:
            book.add_student((row["student_id"] or "").strip(),
                             (row["student_name"] or "").strip())
            added += 1
        except ValueError as exc:
            raise ValueError(f"line {line_no}: {exc}") from exc
    return {"students_added": added}


def write_text(path: str | Path, text: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def read_text(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8-sig")
