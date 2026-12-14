"""Core data model and validation for gradebook-cli.

Design decisions (also documented in README.md)
-------------------------------------------------
* Category weights MUST sum to exactly 100 (within 1e-9).  They are never
  silently normalised at configuration time: a misconfigured gradebook is a
  clear ``ValueError`` at grading/report time, because silently rescaling
  30+60 to 33.3/66.7 would hide a teacher's typo.
* The one place weights *are* renormalised is per-student: if a category has
  no graded work for a student yet (e.g. no exams taken so far), that
  category is excluded and the remaining weights are scaled proportionally,
  so an early-semester grade is not dragged toward zero by work that has
  not happened yet.
* Drop-lowest: each category may drop its N lowest assignment percentages.
  If N >= number of graded assignments, the single best score is kept
  (never drop everything).  See :mod:`gradebook.grading`.
* Missing grades (no entry, or an explicit ``None``) are excluded from
  averages by default and surfaced in the missing-work report.  Callers may
  opt into counting them as zero.
* Letter cutoffs are inclusive at the lower bound: 90.0 is an A, 89.99 a B.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_LETTER_SCALE: list[dict] = [
    {"letter": "A", "min": 90.0},
    {"letter": "B", "min": 80.0},
    {"letter": "C", "min": 70.0},
    {"letter": "D", "min": 60.0},
    {"letter": "F", "min": 0.0},
]

WEIGHT_SUM_TOLERANCE = 1e-9


@dataclass
class Category:
    name: str
    weight: float  # percent of final grade, e.g. 30 means 30%
    drop_lowest: int = 0

    def to_dict(self) -> dict:
        return {"name": self.name, "weight": self.weight,
                "drop_lowest": self.drop_lowest}

    @classmethod
    def from_dict(cls, d: dict) -> "Category":
        return cls(name=d["name"], weight=float(d["weight"]),
                   drop_lowest=int(d.get("drop_lowest", 0)))


@dataclass
class Student:
    id: str
    name: str

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name}

    @classmethod
    def from_dict(cls, d: dict) -> "Student":
        return cls(id=str(d["id"]), name=d["name"])


@dataclass
class Assignment:
    id: str
    name: str
    category: str
    max_points: float

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "category": self.category,
                "max_points": self.max_points}

    @classmethod
    def from_dict(cls, d: dict) -> "Assignment":
        return cls(id=str(d["id"]), name=d["name"], category=d["category"],
                   max_points=float(d["max_points"]))


@dataclass
class Gradebook:
    """In-memory gradebook: categories, students, assignments, grades.

    ``grades`` maps ``student_id -> {assignment_id: points | None}``.
    A missing key or a ``None`` value both mean "not graded / missing".
    """

    categories: list[Category] = field(default_factory=list)
    students: list[Student] = field(default_factory=list)
    assignments: list[Assignment] = field(default_factory=list)
    grades: dict[str, dict[str, float | None]] = field(default_factory=dict)
    letter_scale: list[dict] = field(
        default_factory=lambda: [dict(e) for e in DEFAULT_LETTER_SCALE])

    # ------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------
    def category(self, name: str) -> Category:
        for c in self.categories:
            if c.name == name:
                return c
        raise ValueError(f"unknown category: {name!r}")

    def student(self, student_id: str) -> Student:
        for s in self.students:
            if s.id == student_id:
                return s
        raise ValueError(f"unknown student: {student_id!r}")

    def assignment(self, assignment_id: str) -> Assignment:
        for a in self.assignments:
            if a.id == assignment_id:
                return a
        raise ValueError(f"unknown assignment: {assignment_id!r}")

    def assignments_in(self, category_name: str) -> list[Assignment]:
        return [a for a in self.assignments if a.category == category_name]

    # ------------------------------------------------------------------
    # Mutation with validation
    # ------------------------------------------------------------------
    def add_category(self, name: str, weight: float,
                     drop_lowest: int = 0) -> Category:
        if not name.strip():
            raise ValueError("category name must not be empty")
        if any(c.name == name for c in self.categories):
            raise ValueError(f"duplicate category: {name!r}")
        if weight <= 0:
            raise ValueError(f"category weight must be > 0, got {weight}")
        if drop_lowest < 0:
            raise ValueError(
                f"drop_lowest must be >= 0, got {drop_lowest}")
        cat = Category(name=name, weight=float(weight),
                       drop_lowest=int(drop_lowest))
        self.categories.append(cat)
        return cat

    def add_student(self, student_id: str, name: str) -> Student:
        if not student_id.strip():
            raise ValueError("student id must not be empty")
        if not name.strip():
            raise ValueError("student name must not be empty")
        if any(s.id == student_id for s in self.students):
            raise ValueError(f"duplicate student id: {student_id!r}")
        student = Student(id=student_id, name=name)
        self.students.append(student)
        self.grades.setdefault(student_id, {})
        return student

    def add_assignment(self, assignment_id: str, name: str, category: str,
                       max_points: float) -> Assignment:
        if not assignment_id.strip():
            raise ValueError("assignment id must not be empty")
        if any(a.id == assignment_id for a in self.assignments):
            raise ValueError(f"duplicate assignment id: {assignment_id!r}")
        self.category(category)  # raises if the category does not exist
        if max_points <= 0:
            raise ValueError(f"max_points must be > 0, got {max_points}")
        assignment = Assignment(id=assignment_id, name=name,
                                category=category,
                                max_points=float(max_points))
        self.assignments.append(assignment)
        return assignment

    def set_grade(self, student_id: str, assignment_id: str,
                  points: float | None) -> None:
        """Record a grade. ``points=None`` marks the work missing."""
        self.student(student_id)        # raises on unknown student
        assignment = self.assignment(assignment_id)
        if points is not None:
            if points < 0 or points > assignment.max_points:
                raise ValueError(
                    f"grade {points} out of range for assignment "
                    f"{assignment_id!r} (0..{assignment.max_points})")
            points = float(points)
        self.grades.setdefault(student_id, {})[assignment_id] = points

    def get_grade(self, student_id: str,
                  assignment_id: str) -> float | None:
        return self.grades.get(student_id, {}).get(assignment_id)

    def set_letter_scale(self, scale: list[dict]) -> None:
        validate_letter_scale(scale)
        # Store sorted highest cutoff first so lookup is a linear scan.
        self.letter_scale = sorted(
            ({"letter": str(e["letter"]), "min": float(e["min"])}
             for e in scale),
            key=lambda e: e["min"], reverse=True)

    # ------------------------------------------------------------------
    # Whole-book validation
    # ------------------------------------------------------------------
    def validate_weights(self) -> None:
        """Raise unless category weights sum to exactly 100."""
        total = sum(c.weight for c in self.categories)
        if abs(total - 100.0) > WEIGHT_SUM_TOLERANCE:
            raise ValueError(
                f"category weights must sum to 100, got {total:g} "
                f"({', '.join(f'{c.name}={c.weight:g}' for c in self.categories)})")

    def validate(self) -> None:
        """Validate weights, letter scale, and every stored grade."""
        self.validate_weights()
        validate_letter_scale(self.letter_scale)
        for student_id, per_assignment in self.grades.items():
            self.student(student_id)
            for assignment_id, points in per_assignment.items():
                assignment = self.assignment(assignment_id)
                if points is not None and not (
                        0 <= points <= assignment.max_points):
                    raise ValueError(
                        f"grade {points} out of range for assignment "
                        f"{assignment_id!r} (0..{assignment.max_points})")

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "version": 1,
            "categories": [c.to_dict() for c in self.categories],
            "letter_scale": [dict(e) for e in self.letter_scale],
            "students": [s.to_dict() for s in self.students],
            "assignments": [a.to_dict() for a in self.assignments],
            "grades": {sid: dict(per) for sid, per in self.grades.items()},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Gradebook":
        if d.get("version", 1) != 1:
            raise ValueError(f"unsupported gradebook version: {d.get('version')!r}")
        book = cls(
            categories=[Category.from_dict(c) for c in d.get("categories", [])],
            students=[Student.from_dict(s) for s in d.get("students", [])],
            assignments=[Assignment.from_dict(a)
                         for a in d.get("assignments", [])],
            grades={str(sid): {str(aid): (None if pts is None else float(pts))
                               for aid, pts in per.items()}
                    for sid, per in d.get("grades", {}).items()},
        )
        if "letter_scale" in d:
            book.set_letter_scale(d["letter_scale"])
        # Referential integrity: every grade must point at real records.
        for student_id, per_assignment in book.grades.items():
            book.student(student_id)
            for assignment_id in per_assignment:
                book.assignment(assignment_id)
        for assignment in book.assignments:
            book.category(assignment.category)
        return book


def validate_letter_scale(scale: list[dict]) -> None:
    if not scale:
        raise ValueError("letter scale must not be empty")
    letters = [str(e["letter"]) for e in scale]
    if len(set(letters)) != len(letters):
        raise ValueError(f"duplicate letters in scale: {letters}")
    mins = [float(e["min"]) for e in scale]
    if len(set(mins)) != len(mins):
        raise ValueError(f"duplicate cutoffs in letter scale: {mins}")
    for m in mins:
        if not 0.0 <= m <= 100.0:
            raise ValueError(f"letter cutoff out of range 0..100: {m}")
