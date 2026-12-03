"""Queue stored as one name per line."""

from __future__ import annotations

import fcntl
import os
import tempfile
from pathlib import Path


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number."""
    if "\n" in name or "\r" in name:
        raise ValueError("Name must not contain a newline")

    clean_name = name.strip()

    if not clean_name or len(clean_name) > 40:
        raise ValueError("Name must contain 1 to 40 characters")

    queue_path = Path(path)
    lock_path = queue_path.parent / "queue.lock"

    with lock_path.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)

        try:
            if queue_path.exists():
                names = queue_path.read_text(encoding="utf-8").splitlines()
            else:
                names = []

            ticket = len(names) + 1

            with queue_path.open("a", encoding="utf-8") as queue_file:
                queue_file.write(clean_name + "\n")

            return ticket
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def take(path: str | Path) -> str:
    """Remove and return the first name."""
    queue_path = Path(path)
    lock_path = queue_path.parent / "queue.lock"

    with lock_path.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)

        try:
            try:
                names = queue_path.read_text(encoding="utf-8").splitlines()
            except FileNotFoundError as error:
                raise LookupError("Queue is empty") from error

            if not names:
                raise LookupError("Queue is empty")

            first_name = names[0]
            remaining_names = names[1:]
            temp_path = None

            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=queue_path.parent,
                    prefix=f".{queue_path.name}.",
                    suffix=".tmp",
                    delete=False,
                ) as temp_file:
                    temp_path = Path(temp_file.name)
                    temp_file.writelines(
                        name + "\n" for name in remaining_names
                    )

                os.replace(temp_path, queue_path)
                temp_path = None
            finally:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)

            return first_name
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
def length(path: str | Path) -> int:
    """Return the current number of people in the queue."""
    queue_path = Path(path)
    lock_path = queue_path.parent / "queue.lock"

    with lock_path.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)

        try:
            if not queue_path.exists():
                return 0

            return len(queue_path.read_text(encoding="utf-8").splitlines())
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
