"""Allow ``python3 -m gradebook ...``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
