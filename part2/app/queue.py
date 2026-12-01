
"""Queue stored as one name per line."""

from __future__ import annotations

from pathlib import Path


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number."""
    if "\n" in name or "\r" in name:
        raise ValueError("Name must not contain a newline")

    clean_name = name.strip()

    if not clean_name or len(clean_name) > 40:
        raise ValueError("Name must contain 1 to 40 characters")

    queue_path = Path(path)

    if queue_path.exists():
        names = queue_path.read_text(encoding="utf-8").splitlines()
    else:
        names = []

    ticket = len(names) + 1

    with queue_path.open("a", encoding="utf-8") as file:
        file.write(clean_name + "\n")

    return ticket


def take(path: str | Path) -> str:
    """Remove and return the first name."""
    queue_path = Path(path)

    try:
        names = queue_path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        raise LookupError("Queue is empty")

    if not names:
        raise LookupError("Queue is empty")

    first_name = names[0]
    remaining_names = names[1:]

    queue_path.write_text(
        "".join(name + "\n" for name in remaining_names),
        encoding="utf-8",
    )

    return first_name
