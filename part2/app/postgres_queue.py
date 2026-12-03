
"""Queue implementation backed by PostgreSQL."""

from __future__ import annotations


from psycopg_pool import ConnectionPool

LOCK_KEY = 40231017

_pool: ConnectionPool | None = None


def _get_pool() -> ConnectionPool:
    """Return the shared PostgreSQL connection pool."""
    global _pool

    if _pool is None:
        _pool = ConnectionPool(
            conninfo="",
            min_size=1,
            max_size=10,
            timeout=30,
            open=False,
        )
        _pool.open()

    return _pool


def _validate_name(name: str) -> str:
    if "\n" in name or "\r" in name:
        raise ValueError("Name must not contain a newline")

    clean_name = name.strip()

    if not clean_name or len(clean_name) > 40:
        raise ValueError("Name must contain 1 to 40 characters")

    return clean_name


def initialize() -> None:
    """Create the queue table if it does not exist."""
    with _get_pool().connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS queue_entries (
                id BIGSERIAL PRIMARY KEY,
                name VARCHAR(40) NOT NULL
            )
            """
        )


def health() -> bool:
    """Check whether PostgreSQL is reachable."""
    with _get_pool().connection() as connection:
        connection.execute("SELECT 1")

    return True


def join(name: str) -> int:
    """Add one person and return the current queue position."""
    clean_name = _validate_name(name)

    with _get_pool().connection() as connection:
        connection.execute(
            "SELECT pg_advisory_xact_lock(%s)",
            (LOCK_KEY,),
        )

        result = connection.execute(
            "SELECT COUNT(*) FROM queue_entries"
        ).fetchone()

        ticket = result[0] + 1

        connection.execute(
            "INSERT INTO queue_entries (name) VALUES (%s)",
            (clean_name,),
        )

        return ticket


def take() -> str:
    """Remove and return the first person in the queue."""
    with _get_pool().connection() as connection:
        connection.execute(
            "SELECT pg_advisory_xact_lock(%s)",
            (LOCK_KEY,),
        )

        row = connection.execute(
            """
            SELECT id, name
            FROM queue_entries
            ORDER BY id
            LIMIT 1
            """
        ).fetchone()

        if row is None:
            raise LookupError("Queue is empty")

        connection.execute(
            "DELETE FROM queue_entries WHERE id = %s",
            (row[0],),
        )

        return row[1]


def length() -> int:
    """Return the current number of people in the queue."""
    with _get_pool().connection() as connection:
        result = connection.execute(
            "SELECT COUNT(*) FROM queue_entries"
        ).fetchone()

        return result[0]
