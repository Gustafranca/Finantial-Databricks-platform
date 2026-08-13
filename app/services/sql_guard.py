import sys
from pathlib import Path


def _ensure_src() -> None:
    here = Path(__file__).resolve()
    for candidate in (
        here.parents[2] / "src",
        Path("/app/python/source_code/src"),
        Path("src"),
    ):
        if (candidate / "finance_platform").is_dir():
            path = str(candidate.resolve())
            if path not in sys.path:
                sys.path.insert(0, path)
            return


_ensure_src()

from finance_platform.sql_guard import UnsafeSQLError, sanitize_sql  # noqa: E402

__all__ = ["UnsafeSQLError", "sanitize_sql"]
