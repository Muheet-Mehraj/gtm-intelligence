import hashlib
import json
import sqlite3
import time
from contextlib import closing


class SessionMemory:
    def __init__(self, directory, version, ttl=900):
        self.path = directory / "queries.sqlite"
        self.version = version
        self.ttl = ttl
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, expiry REAL, value TEXT)")

    def key(self, query):
        return hashlib.sha256((self.version + "\0" + query).encode()).hexdigest()

    def get(self, query):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT value FROM cache WHERE key=? AND expiry>?",
                             (self.key(query), time.time())).fetchone()
            return json.loads(row[0]) if row else None

    def set(self, query, value):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM cache WHERE expiry<=?", (time.time(),))
            db.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)",
                       (self.key(query), time.time()+self.ttl, json.dumps(value)))
            db.execute("DELETE FROM cache WHERE key IN (SELECT key FROM cache ORDER BY expiry DESC LIMIT -1 OFFSET 500)")
