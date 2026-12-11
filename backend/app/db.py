"""Raw SQL layer: PyMySQL + parameterised queries, no ORM.

Rules that keep it safe and fast:
  * Values ALWAYS travel as parameters (`%s`). Never format user input into SQL.
  * Dynamic identifiers (sort column, direction) only come from whitelists in code.
  * Writes use `executemany` (PyMySQL rewrites it into multi-row INSERTs) and `INSERT ... ON DUPLICATE KEY UPDATE`.
  * A small connection pool; every checkout starts a fresh READ COMMITTED transaction.
"""
import json
import queue
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from typing import Any

import pymysql
from pymysql.cursors import DictCursor, SSDictCursor

from .config import settings

Row = dict[str, Any]
_pool: queue.LifoQueue = queue.LifoQueue(maxsize=settings.db_pool_size)


def _connect(cursor=DictCursor) -> pymysql.Connection:
    return pymysql.connect(
        host=settings.mysql_host, port=settings.mysql_port, user=settings.mysql_user, password=settings.mysql_password,
        database=settings.mysql_database, charset="utf8mb4", autocommit=False, cursorclass=cursor, connect_timeout=10,
        init_command="SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")


def _checkout() -> pymysql.Connection:
    while True:
        try:
            conn = _pool.get_nowait()
        except queue.Empty:
            return _connect()
        try:
            conn.ping(reconnect=False)
            return conn
        except Exception:
            try:
                conn.close()
            except Exception:
                pass


def _checkin(conn: pymysql.Connection) -> None:
    try:
        conn.rollback()  # ends any open snapshot so the next user sees fresh data
        _pool.put_nowait(conn)
    except Exception:
        try:
            conn.close()
        except Exception:
            pass


def in_list(values: Sequence) -> tuple[str, list]:
    """('%s,%s,%s', values) for `col IN (...)`. An empty list yields NULL so the predicate is simply false."""
    vals = list(values)
    return (",".join(["%s"] * len(vals)) if vals else "NULL"), vals


def j(v: Any) -> str | None:
    """Python value -> JSON text parameter."""
    return None if v is None else json.dumps(v, default=str)


def unj(v: Any) -> Any:
    """JSON column value (str from PyMySQL) -> Python."""
    if v is None or isinstance(v, (dict, list)):
        return v
    return json.loads(v)


def iso(v: Any) -> str | None:
    return v.isoformat() if isinstance(v, datetime) else v


class DB:
    """One connection (one transaction). Use `with db_session() as db:` in jobs; FastAPI gets one per request."""

    def __init__(self) -> None:
        self._c = _checkout()

    def all(self, sql: str, args: Sequence | None = None) -> list[Row]:
        with self._c.cursor() as cur:
            cur.execute(sql, args)
            return list(cur.fetchall())

    def one(self, sql: str, args: Sequence | None = None) -> Row | None:
        with self._c.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone()

    def val(self, sql: str, args: Sequence | None = None, default: Any = None) -> Any:
        with self._c.cursor() as cur:
            cur.execute(sql, args)
            r = cur.fetchone()
        return default if not r else (next(iter(r.values())) if next(iter(r.values())) is not None else default)

    def col(self, sql: str, args: Sequence | None = None) -> list:
        with self._c.cursor() as cur:
            cur.execute(sql, args)
            return [next(iter(r.values())) for r in cur.fetchall()]

    def run(self, sql: str, args: Sequence | None = None) -> int:
        """Execute one statement; returns the affected row count."""
        with self._c.cursor() as cur:
            return cur.execute(sql, args)

    def insert(self, sql: str, args: Sequence | None = None) -> int:
        """Execute an INSERT; returns the new auto-increment id."""
        with self._c.cursor() as cur:
            cur.execute(sql, args)
            return cur.lastrowid

    def many(self, sql: str, rows: Sequence[Sequence], chunk: int = 500) -> int:
        """executemany in chunks (PyMySQL turns INSERT ... VALUES into multi-row inserts)."""
        n = 0
        with self._c.cursor() as cur:
            for i in range(0, len(rows), chunk):
                n += cur.executemany(sql, rows[i:i + chunk]) or 0
        return n

    def commit(self) -> None:
        self._c.commit()

    def rollback(self) -> None:
        self._c.rollback()

    def close(self) -> None:
        _checkin(self._c)


def get_db() -> Iterator[DB]:
    """FastAPI dependency. Endpoints that write call db.commit(); anything uncommitted is rolled back on exit."""
    db = DB()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session() -> Iterator[DB]:
    """Commit on success, roll back on error. For background jobs, seeds and scripts."""
    db = DB()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def stream(sql: str, args: Sequence | None = None) -> Iterator[Row]:
    """Server-side cursor on its own connection: constant memory for big exports."""
    conn = _connect(SSDictCursor)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            yield from cur
    finally:
        conn.close()
