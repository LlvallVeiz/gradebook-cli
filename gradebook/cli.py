"""Command-line interface for gradebook-cli.

Usage (from the repository root)::

    python3 -m gradebook --db gradebook.json init --category Homework:30:1 --category Exams:70
    python3 -m gradebook --db gradebook.json add-student s01 "Alice"
    python3 -m gradebook --db gradebook.json add-assignment hw1 "HW 1" Homework 10
    python3 -m gradebook --db gradebook.json grade s01 hw1 8
    python3 -m gradebook --db gradebook.json report
    python3 -m gradebook --db gradebook.json stats
    python3 -m gradebook --db gradebook.json missing
    python3 -m gradebook --db gradebook.json export grades.csv
    python3 -m gradebook --db gradebook.json import grades.csv
    python3 -m gradebook --db demo.json demo          # seed a sample class

Category spec for ``init``/``add-category`` is ``Name:weight[:drop_lowest]``.
Weights across all categories must sum to 100 before grades can be
reported (see models.py for the rationale).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import csv_io, store
from .grading import missing_work, student_report
from .models import Gradebook
from .stats import class_stats


def parse_category_spec(spec: str) -> tuple[str, float, int]:
    parts = spec.split(":")
    if len(parts) not in (2, 3) or not parts[0].strip():
        raise ValueError(
            f"invalid category spec {spec!r}, expected Name:weight[:drop_lowest]")
    try:
        weight = float(parts[1])
        drop = int(parts[2]) if len(parts) == 3 else 0
    except ValueError:
        raise ValueError(
            f"invalid category spec {spec!r}, weight/drop must be numbers"
        ) from None
    return parts[0].strip(), weight, drop


def build_demo() -> Gradebook:
    """A small sample class; the numbers are worked through in README.md."""
    book = Gradebook()
    book.add_category("Homework", 30, drop_lowest=1)
    book.add_category("Quizzes", 20)
    book.add_category("Exams", 50)
    for sid, name in [("s01", "Alice"), ("s02", "Bob"),
                      ("s03", "Citra"), ("s04", "Dimas")]:
        book.add_student(sid, name)
    for aid, name, cat, max_pts in [
            ("hw1", "Homework 1", "Homework", 10),
            ("hw2", "Homework 2", "Homework", 10),
            ("hw3", "Homework 3", "Homework", 10),
            ("q1", "Quiz 1", "Quizzes", 20),
            ("q2", "Quiz 2", "Quizzes", 20),
            ("midterm", "Midterm", "Exams", 100),
            ("final", "Final Exam", "Exams", 100)]:
        book.add_assignment(aid, name, cat, max_pts)
    grades = {
        # Alice: HW 80/90/50 -> drop 50 -> 85; Quizzes 90/80 -> 85;
        # Exams 88/92 -> 90; final = .3*85 + .2*85 + .5*90 = 87.5 (B)
        "s01": {"hw1": 8, "hw2": 9, "hw3": 5, "q1": 18, "q2": 16,
                "midterm": 88, "final": 92},
        "s02": {"hw1": 10, "hw2": 10, "hw3": 9, "q1": 20, "q2": 19,
                "midterm": 95, "final": 97},
        # Citra is missing hw3 and the final exam.
        "s03": {"hw1": 6, "hw2": 7, "q1": 12, "q2": 14, "midterm": 65},
        "s04": {"hw1": 4, "hw2": 5, "hw3": 6, "q1": 10, "q2": 8,
                "midterm": 55, "final": 48},
    }
    for sid, per_assignment in grades.items():
        for aid, points in per_assignment.items():
            book.set_grade(sid, aid, points)
    return book


def _fmt(value: float | None) -> str:
    return "  -  " if value is None else f"{value:5.1f}"


def cmd_report(book: Gradebook, missing_as_zero: bool) -> str:
    book.validate_weights()
    cat_names = [c.name for c in book.categories]
    header = f"{'ID':<6} {'Name':<16}" + "".join(
        f" {name:>10}" for name in cat_names) + f" {'Final':>7}  Letter"
    lines = [header, "-" * len(header)]
    for student in book.students:
        report = student_report(book, student.id,
                                missing_as_zero=missing_as_zero)
        row = f"{student.id:<6} {student.name:<16}" + "".join(
            f" {_fmt(report['categories'][name]):>10}" for name in cat_names)
        row += f" {_fmt(report['final']):>7}  {report['letter'] or '-'}"
        lines.append(row)
    if missing_as_zero:
        lines.append("(missing work counted as zero)")
    return "\n".join(lines)


def cmd_stats(book: Gradebook, missing_as_zero: bool) -> str:
    stats = class_stats(book, missing_as_zero=missing_as_zero)
    if stats["count"] == 0:
        return "No graded students yet."
    dist = "  ".join(f"{letter}:{n}" for letter, n
                      in stats["letter_distribution"].items())
    return "\n".join([
        f"Students graded : {stats['count']} "
        f"(ungraded: {stats['ungraded']})",
        f"Mean            : {stats['mean']:.2f}",
        f"Median          : {stats['median']:.2f}",
        f"Stdev (pop.)    : {stats['stdev']:.2f}",
        f"Min / Max       : {stats['min']:.2f} / {stats['max']:.2f}",
        f"Letters         : {dist}",
    ])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gradebook",
        description="Weighted gradebook CLI (JSON store, CSV import/export)")
    parser.add_argument("--db", default="gradebook.json",
                        help="gradebook JSON file (default: gradebook.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create a new gradebook with categories")
    p.add_argument("--category", action="append", required=True,
                   metavar="Name:weight[:drop]",
                   help="repeatable; weights must sum to 100")
    p.add_argument("--force", action="store_true",
                   help="overwrite an existing gradebook file")

    p = sub.add_parser("demo", help="seed a sample class into --db")
    p.add_argument("--force", action="store_true",
                   help="overwrite an existing gradebook file")

    p = sub.add_parser("add-category", help="add a category (Name:weight[:drop])")
    p.add_argument("spec")

    p = sub.add_parser("add-student", help="add a student")
    p.add_argument("student_id")
    p.add_argument("name")

    p = sub.add_parser("add-assignment", help="add an assignment")
    p.add_argument("assignment_id")
    p.add_argument("name")
    p.add_argument("category")
    p.add_argument("max_points", type=float)

    p = sub.add_parser("grade", help="record a grade (or 'missing')")
    p.add_argument("student_id")
    p.add_argument("assignment_id")
    p.add_argument("points", help="points earned, or 'missing'")

    for name, help_text in [("report", "per-student weighted grades"),
                            ("stats", "class statistics"),
                            ("missing", "missing-work report")]:
        p = sub.add_parser(name, help=help_text)
        if name in ("report", "stats"):
            p.add_argument("--missing-as-zero", action="store_true",
                           help="count missing work as 0 instead of excluding it")

    p = sub.add_parser("export", help="export grades (or students) to CSV")
    p.add_argument("path")
    p.add_argument("--students", action="store_true",
                   help="export the student roster instead of grades")

    p = sub.add_parser("import", help="import grades (or students) from CSV")
    p.add_argument("path")
    p.add_argument("--students", action="store_true",
                   help="import a student roster CSV instead of grades")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    db_path = Path(args.db)
    try:
        if args.command in ("init", "demo"):
            if db_path.exists() and not args.force:
                raise ValueError(
                    f"{db_path} already exists (use --force to overwrite)")
            if args.command == "demo":
                book = build_demo()
            else:
                book = Gradebook()
                for spec in args.category:
                    book.add_category(*parse_category_spec(spec))
                book.validate_weights()
            store.save(book, db_path)
            print(f"Created {db_path} "
                  f"({len(book.categories)} categories, "
                  f"{len(book.students)} students, "
                  f"{len(book.assignments)} assignments)")
            return 0

        book = store.load(db_path)

        if args.command == "add-category":
            cat = book.add_category(*parse_category_spec(args.spec))
            store.save(book, db_path)
            total = sum(c.weight for c in book.categories)
            print(f"Added category {cat.name} (weight {cat.weight:g}, "
                  f"drop_lowest {cat.drop_lowest}); weights now sum to "
                  f"{total:g}" + ("" if total == 100 else " (must reach 100)"))
        elif args.command == "add-student":
            student = book.add_student(args.student_id, args.name)
            store.save(book, db_path)
            print(f"Added student {student.id}: {student.name}")
        elif args.command == "add-assignment":
            a = book.add_assignment(args.assignment_id, args.name,
                                    args.category, args.max_points)
            store.save(book, db_path)
            print(f"Added assignment {a.id}: {a.name} "
                  f"({a.category}, max {a.max_points:g})")
        elif args.command == "grade":
            points = None if args.points.lower() == "missing" \
                else float(args.points)
            book.set_grade(args.student_id, args.assignment_id, points)
            store.save(book, db_path)
            shown = "missing" if points is None else f"{points:g}"
            print(f"Recorded {args.student_id} / {args.assignment_id} = {shown}")
        elif args.command == "report":
            print(cmd_report(book, args.missing_as_zero))
        elif args.command == "stats":
            print(cmd_stats(book, args.missing_as_zero))
        elif args.command == "missing":
            rows = missing_work(book)
            if not rows:
                print("No missing work.")
            for row in rows:
                print(f"{row['student_id']:<6} {row['student_name']:<16} "
                      f"missing {row['assignment_id']} "
                      f"({row['assignment_name']}, {row['category']})")
        elif args.command == "export":
            text = (csv_io.export_students_csv(book) if args.students
                    else csv_io.export_grades_csv(book))
            csv_io.write_text(args.path, text)
            print(f"Wrote {args.path}")
        elif args.command == "import":
            text = csv_io.read_text(args.path)
            counts = (csv_io.import_students_csv(book, text) if args.students
                      else csv_io.import_grades_csv(book, text))
            store.save(book, db_path)
            print("Imported: " + ", ".join(f"{k}={v}"
                                           for k, v in counts.items()))
        return 0
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
