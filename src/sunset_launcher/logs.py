"""Keep the two most recent launcher job logs."""

import re
import stat
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4


# Logs the launcher wrote: "2026-12-07 09-40-54 CNF (larp) build.log", and before 1.0.1 "20261207-094054-f47f24.log".
_LOG_NAME = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}\.log|[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}-[0-9]{2}-[0-9]{2} [^/\\]*\.log")
# Characters Windows does not allow in a file name.
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _check_directory(directory: Path) -> None:
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError(f"The log directory must be a local folder: {directory}")


def prune_run_logs(directory: Path, *, current: Path | None = None) -> None:
    try:
        _check_directory(directory)
    except FileNotFoundError:
        return

    previous = []
    for path in directory.iterdir():
        if path == current or _LOG_NAME.fullmatch(path.name) is None:
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            previous.append((info.st_mtime_ns, path))
    previous.sort(reverse=True)
    keep = 1 if current is not None else 2
    for _, path in previous[keep:]:
        path.unlink(missing_ok=True)


def log_name(label: str, when: datetime | None = None) -> str:
    """A log's file name: when it started, then what it was for, so a person can tell the logs apart."""
    label = " ".join(_UNSAFE.sub("-", label).split()).strip(" .")[:80].rstrip(" .") or "job"
    return f"{(when or datetime.now()).strftime('%Y-%m-%d %H-%M-%S')} {label}.log"


@contextmanager
def open_run_log(directory: Path, label: str = ""):
    directory.mkdir(parents=True, exist_ok=True)
    _check_directory(directory)
    name = log_name(label)
    path = directory / name
    if path.exists():
        # Two jobs in the same second.
        path = directory / f"{name.removesuffix('.log')} {uuid4().hex[:6]}.log"
    with path.open("x", encoding="utf-8", buffering=1) as stream:
        yield path, stream
