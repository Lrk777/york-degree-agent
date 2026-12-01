"""Postgres access: one small connection pool per process (psycopg 3). The API only reads reference data,
and only when a calendar year is (re)loaded into memory, so a handful of connections serves many users."""
from __future__ import annotations

from contextlib import contextmanager

from psycopg_pool import ConnectionPool


class Database:
    def __init__(self, url: str, min_size: int = 1, max_size: int = 5):
        self.pool = ConnectionPool(url, min_size=min_size, max_size=max_size, open=False,
                                   kwargs={"autocommit": True, "options": "-c default_transaction_read_only=on"})

    def open(self):
        self.pool.open(wait=True, timeout=30)

    def close(self):
        self.pool.close()

    @contextmanager
    def connection(self):
        with self.pool.connection() as conn:
            yield conn

    def ping(self):
        with self.connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
