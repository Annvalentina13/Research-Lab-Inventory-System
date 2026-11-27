"""
db.py - the "phone line" between Flask and MySQL.

Every route uses these helpers instead of talking to MySQL directly.
All queries use %s placeholders (parameterized queries) so nobody
can sneak harmful SQL in (SQL injection protection).
"""
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor
from flask import current_app


def _connect():
    """Open a fresh connection to MySQL. Rows come back as dictionaries."""
    cfg = current_app.config
    return pymysql.connect(
        host=cfg["DB_HOST"],
        port=cfg["DB_PORT"],
        user=cfg["DB_USER"],
        password=cfg["DB_PASSWORD"],
        database=cfg["DB_NAME"],
        cursorclass=DictCursor,
        autocommit=False,  # we commit ourselves, so transactions work
    )


def fetch_all(sql, params=None):
    """Run a SELECT and return ALL matching rows (a list)."""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    finally:
        conn.close()


def fetch_one(sql, params=None):
    """Run a SELECT and return only the FIRST row (or None)."""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchone()
    finally:
        conn.close()


def execute(sql, params=None):
    """Run an INSERT / UPDATE / DELETE. Returns the new row's id (if any)."""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            new_id = cur.lastrowid
        conn.commit()
        return new_id
    except Exception:
        conn.rollback()  # something failed -> undo everything
        raise
    finally:
        conn.close()


@contextmanager
def transaction():
    """
    ALL-OR-NOTHING block for multi-step jobs. Usage later:

        with transaction() as cur:
            cur.execute("INSERT ...", (...))
            cur.execute("UPDATE ...", (...))
        # if no error -> both saved. If any error -> both undone.
    """
    conn = _connect()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
