"""JSON persistence with atomic writes.

Writes go to a temporary file in the same directory and are then moved over
the target with :func:`os.replace`, which is atomic on POSIX and Windows.
A crash mid-write therefore leaves either the old file or the new file,
never a truncated half-written gradebook.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .models import Gradebook


def save(book: Gradebook, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(book.to_dict(), indent=2, ensure_ascii=False) + "\n"
    # Same-directory temp file so os.replace stays on one filesystem.
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        # Never leave the temp file behind on failure.
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path


def load(path: str | Path) -> Gradebook:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"gradebook file not found: {path} "
            f"(create one with `init` or `demo`)")
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return Gradebook.from_dict(data)


def load_or_new(path: str | Path) -> Gradebook:
    """Load if the file exists, otherwise return an empty gradebook."""
    if Path(path).exists():
        return load(path)
    return Gradebook()
