import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK (role IN ('system','user','assistant')),
  content TEXT NOT NULL,
  provider TEXT,
  model TEXT,
  request_id TEXT,
  finish_reason TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        conn = self._conn()
        conn.executescript(SCHEMA)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
        conn.close()

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=5)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA journal_mode = WAL")
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    def ping(self) -> bool:
        with self._conn() as c:
            return c.execute("SELECT 1").fetchone()[0] == 1

    # conversations
    def create_conversation(self, title: str = "New chat") -> dict:
        cid, ts = str(uuid.uuid4()), now()
        with self._conn() as c:
            c.execute("INSERT INTO conversations VALUES (?,?,?,?)", (cid, title, ts, ts))
        return {"id": cid, "title": title, "created_at": ts, "updated_at": ts}

    def list_conversations(self, q: str | None = None, limit: int = 100) -> list[dict]:
        sql, args = "SELECT * FROM conversations", []
        if q:
            sql += " WHERE title LIKE ?"
            args.append(f"%{q}%")
        sql += " ORDER BY updated_at DESC LIMIT ?"
        args.append(limit)
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def get_conversation(self, cid: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
            if not r:
                return None
            msgs = [dict(m) for m in c.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at, rowid", (cid,))]
        return {**dict(r), "messages": msgs}

    def rename_conversation(self, cid: str, title: str) -> bool:
        with self._conn() as c:
            return c.execute("UPDATE conversations SET title=?, updated_at=? WHERE id=?",
                             (title, now(), cid)).rowcount == 1

    def delete_conversation(self, cid: str) -> bool:
        with self._conn() as c:
            return c.execute("DELETE FROM conversations WHERE id=?", (cid,)).rowcount == 1

    def add_message(self, cid: str, role: str, content: str, **meta) -> str:
        mid, ts = str(uuid.uuid4()), now()
        with self._conn() as c:
            c.execute(
                "INSERT INTO messages (id,conversation_id,role,content,provider,model,request_id,finish_reason,created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (mid, cid, role, content, meta.get("provider"), meta.get("model"),
                 meta.get("request_id"), meta.get("finish_reason"), ts))
            c.execute("UPDATE conversations SET updated_at=? WHERE id=?", (ts, cid))
        return mid
