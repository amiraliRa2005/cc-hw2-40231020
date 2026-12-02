"""File-backed FIFO queue with one name per line."""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


class DatabaseUnavailable(RuntimeError):
    """The database could not complete a queue operation."""


def validate_name(name: str) -> str:
    line_breaks = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"
    if not isinstance(name, str) or any(char in name for char in line_breaks):
        raise ValueError("invalid name")
    name = name.strip()
    if not name or len(name) > 40:
        raise ValueError("invalid name")
    try:
        name.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError("invalid name") from error
    return name


@contextmanager
def locked(path: Path):
    # This file must retain its inode even when the queue is replaced.
    with path.with_suffix(".lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def join(path: str | Path, name: str) -> int:
    name = validate_name(name)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with locked(path), path.open("a+", encoding="utf-8") as file:
        file.seek(0)
        ticket = sum(1 for _ in file) + 1
        file.write(name + "\n")
    return ticket


def take(path: str | Path) -> str:
    path = Path(path)
    if not path.parent.exists():
        raise LookupError("empty")
    with locked(path):
        try:
            names = path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError as error:
            raise LookupError("empty") from error
        if not names:
            raise LookupError("empty")
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as file:
            temporary_path = Path(file.name)
            try:
                file.writelines(name + "\n" for name in names[1:])
                file.close()
                os.replace(temporary_path, path)
            finally:
                temporary_path.unlink(missing_ok=True)
        return names[0]
