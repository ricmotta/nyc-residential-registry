"""The only module that imports psycopg: database connections come from Settings.

Other modules build SQL with the re-exported `sql` (safe identifiers) and `Jsonb`.
"""

import psycopg
from psycopg import sql
from psycopg.rows import TupleRow
from psycopg.types.json import Jsonb

from nyc_registry.config import Settings

__all__ = ["Connection", "DatabaseError", "Jsonb", "connect", "sql"]

Connection = psycopg.Connection[TupleRow]
DatabaseError = psycopg.Error


def connect(settings: Settings, *, connect_timeout: int, autocommit: bool = False) -> Connection:
    """A connection to the project database (PostgreSQL + PostGIS, ADR 0002).

    With `autocommit=True`, every `conn.transaction()` block is its own committed transaction.
    """
    return psycopg.connect(
        settings.postgres_conninfo(), connect_timeout=connect_timeout, autocommit=autocommit
    )
