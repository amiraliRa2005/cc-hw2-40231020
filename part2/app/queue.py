"""File-backed FIFO queue with one name per line."""

from pathlib import Path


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


def join(path: str | Path, name: str) -> int:
    name = validate_name(name)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as file:
        file.seek(0)
        ticket = sum(1 for _ in file) + 1
        file.write(name + "\n")
    return ticket


def take(path: str | Path) -> str:
    path = Path(path)
    try:
        names = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError as error:
        raise LookupError("empty") from error
    if not names:
        raise LookupError("empty")
    path.write_text("".join(name + "\n" for name in names[1:]), encoding="utf-8")
    return names[0]
