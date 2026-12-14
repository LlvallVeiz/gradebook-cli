# gradebook-cli

A weighted gradebook command-line tool, built from scratch in pure Python
(standard library only — no dependencies). It manages students, assignments
grouped into weighted categories, per-category drop-lowest rules, letter
grades, class statistics, missing-work reports, and CSV import/export, all
backed by a single JSON file written atomically (temp file + `os.replace`,
so a crash never leaves a truncated gradebook).

## Grading rules (the decisions, documented)

- **Category weights must sum to exactly 100.** They are *not* silently
  normalised at configuration time: `Homework:30` + `Exams:60` is a clear
  error (`category weights must sum to 100, got 90`), because rescaling a
  typo to 33.3/66.7 would hide it.
- **Category score** = mean of the student's assignment percentages in that
  category (`points / max_points * 100` per assignment, so a 10-point quiz
  and a 100-point exam count equally within a category), after dropping the
  category's configured number of lowest percentages.
- **Drop-lowest edge case:** if the drop count is greater than or equal to
  the number of graded assignments, the single best score is kept — a
  category with any graded work never becomes empty just because of
  dropping.
- **Final grade** = `sum(category_score * weight) / sum(included weights)`.
  A category with no graded work yet for a student (e.g. no exams taken so
  far) is excluded and the remaining weights are renormalised
  proportionally, so an early-semester grade is not dragged toward zero by
  work that has not happened yet. A student with no grades at all has no
  final grade (`-` in reports) and is excluded from class statistics.
- **Missing work** (no grade recorded, or recorded as `missing`) is
  excluded from averages by default and listed by the `missing` command.
  Pass `--missing-as-zero` to `report`/`stats` to count it as 0 instead.
- **Letter scale** defaults to A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, F < 60,
  with cutoffs inclusive at the lower bound (90.0 is an A, 89.99 is a B).
  The scale is configurable in the JSON file (`letter_scale`).
- **Class statistics** report mean, median, **population** standard
  deviation (dividing by N — the roster is the whole population, not a
  sample), min/max, and the letter distribution.

### Worked example

Homework weighs 30 (drop lowest 1), Exams weigh 70. Alice scores:

| Assignment | Score | Percent |
|---|---|---|
| HW 1 | 8/10 | 80 |
| HW 2 | 9/10 | 90 |
| HW 3 | 5/10 | 50 |
| Midterm | 45/50 | 90 |
| Final | 70/100 | 70 |

Homework: drop the 50 → mean(80, 90) = **85**. Exams: mean(90, 70) = **80**.
Final = 0.30 × 85 + 0.70 × 80 = 25.5 + 56.0 = **81.5 → B**.

This exact case is asserted in `tests/test_grading.py`.

## Quick start

Requires Python 3.10+. From the repository root:

```console
$ python3 -m gradebook --db demo.json demo
Created demo.json (3 categories, 4 students, 7 assignments)
$ python3 -m gradebook --db demo.json report
ID     Name               Homework    Quizzes      Exams   Final  Letter
------------------------------------------------------------------------
s01    Alice                  85.0       85.0       90.0    87.5  B
s02    Bob                   100.0       97.5       96.0    97.5  A
s03    Citra                  70.0       65.0       65.0    66.5  D
s04    Dimas                  55.0       45.0       51.5    51.2  F
$ python3 -m gradebook --db demo.json stats
Students graded : 4 (ungraded: 0)
Mean            : 75.69
Median          : 77.00
Stdev (pop.)    : 18.01
Min / Max       : 51.25 / 97.50
Letters         : A:1  B:1  C:0  D:1  F:1
$ python3 -m gradebook --db demo.json missing
s03    Citra            missing hw3 (Homework 3, Homework)
s03    Citra            missing final (Final Exam, Exams)
```

(Dimas's exact final is 51.25; the report rounds to one decimal. The demo
class is also saved as `examples/sample_gradebook.json`, with its CSV
export in `examples/grades.csv`.)

## Building your own gradebook

```console
$ python3 -m gradebook --db gradebook.json init \
    --category Homework:30:1 --category Exams:70
Created gradebook.json (2 categories, 0 students, 0 assignments)
$ python3 -m gradebook --db gradebook.json add-student s01 "Alice"
Added student s01: Alice
$ python3 -m gradebook --db gradebook.json add-assignment hw1 "HW 1" Homework 10
Added assignment hw1: HW 1 (Homework, max 10)
$ python3 -m gradebook --db gradebook.json grade s01 hw1 8
Recorded s01 / hw1 = 8
$ python3 -m gradebook --db gradebook.json report
ID     Name               Homework      Exams   Final  Letter
-------------------------------------------------------------
s01    Alice                  80.0        -      80.0  B
```

Category specs are `Name:weight[:drop_lowest]`. Note the report above:
Exams has no grades yet, so it is excluded and Alice's final is her
homework average (80.0), not 0.30 × 80.

### Commands

| Command | What it does |
|---|---|
| `init --category Name:weight[:drop] ... [--force]` | Create a gradebook (weights must sum to 100) |
| `demo [--force]` | Seed the sample class shown above |
| `add-category Name:weight[:drop]` | Add a category (weights must reach 100 before reporting) |
| `add-student <id> <name>` | Add a student |
| `add-assignment <id> <name> <category> <max_points>` | Add an assignment |
| `grade <student_id> <assignment_id> <points\|missing>` | Record or clear a grade |
| `report [--missing-as-zero]` | Per-student category averages, final, letter |
| `stats [--missing-as-zero]` | Class mean/median/stdev/min/max + letter distribution |
| `missing` | Missing-work report |
| `export <path> [--students]` | Export grades (or roster) to CSV |
| `import <path> [--students]` | Import grades (or roster) from CSV |

Validation is strict and errors exit non-zero with a clear message:
unknown student/assignment/category, duplicate IDs, grades outside
`0..max_points`, weights not summing to 100, malformed CSV rows (with line
numbers).

## CSV format

Grades CSV has one row per student × assignment pair; `points`/`percent`
are empty for missing work:

```csv
student_id,student_name,assignment_id,assignment_name,category,max_points,points,percent
s01,Alice,hw1,Homework 1,Homework,10,8,80
s03,Citra,hw3,Homework 3,Homework,10,,
```

Importing recreates students and assignments that don't exist yet (their
categories must already exist, since weights and drop rules live in the
gradebook), so export → import into a fresh gradebook with the same
categories reproduces students, assignments, and grades exactly — this
round-trip is covered by tests. The roster-only format is
`student_id,student_name` (use `--students`).

## Data format

The gradebook is one JSON file:

```json
{
  "version": 1,
  "categories": [{"name": "Homework", "weight": 30.0, "drop_lowest": 1}],
  "letter_scale": [{"letter": "A", "min": 90.0}, {"letter": "F", "min": 0.0}],
  "students": [{"id": "s01", "name": "Alice"}],
  "assignments": [{"id": "hw1", "name": "HW 1", "category": "Homework",
                   "max_points": 10.0}],
  "grades": {"s01": {"hw1": 8.0, "hw2": null}}
}
```

`grades` maps `student_id -> {assignment_id: points}`; a missing key or a
`null` both mean missing work. See `examples/sample_gradebook.json` for a
complete file.

## Project layout

```
gradebook/
  models.py    dataclasses (Category/Student/Assignment/Gradebook) + validation
  grading.py   category averages, drop-lowest, weighted final, letters, missing work
  stats.py     class statistics (population stdev, letter distribution)
  store.py     atomic JSON persistence (temp file + os.replace)
  csv_io.py    grades/roster CSV import & export
  cli.py       argparse CLI + demo seed data
tests/         unittest suite (grading, stats, store/CSV, CLI)
examples/      sample_gradebook.json + grades.csv (the demo class)
```

## Running the tests

```console
$ python3 -m unittest discover -s tests -v
```

33 tests cover: the hand-computed weighted grade above, drop-lowest
(including the keep-best-one edge), letter cutoff boundaries
(90.0 = A, 89.99 = B), statistics against hand-computed values,
missing-work handling with and without `--missing-as-zero`, CSV and JSON
round-trips, validation errors, and an end-to-end CLI session.
