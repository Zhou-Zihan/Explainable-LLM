"""A small persistent key-value cache for external lookups (UMLS, Serper, LLM structuring).

Caching makes precomputed study materials reproducible and avoids repeated paid calls."""
import json
import sqlite3
import threading
import time

from .config import CACHE_DB

_lock = threading.Lock()
_conn = None


def _db():
    global _conn
    if _conn is None:
        CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(CACHE_DB, check_same_thread=False)
        _conn.execute("CREATE TABLE IF NOT EXISTS cache (ns TEXT, key TEXT, value TEXT, ts REAL, PRIMARY KEY (ns, key))")
    return _conn


def cached(ns, key, compute):
    """Return the cached value for (ns, key), computing and storing it on a miss. None results are not cached."""
    key = key if isinstance(key, str) else json.dumps(key, sort_keys=True)
    with _lock:
        row = _db().execute("SELECT value FROM cache WHERE ns=? AND key=?", (ns, key)).fetchone()
    if row is not None:
        return json.loads(row[0])
    value = compute()
    if value is not None:
        with _lock:
            _db().execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?, ?)", (ns, key, json.dumps(value), time.time()))
            _db().commit()
    return value
