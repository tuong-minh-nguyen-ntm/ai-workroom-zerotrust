import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 2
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
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY, filename TEXT NOT NULL, mime TEXT, size_bytes INTEGER, sha256 TEXT,
  path TEXT NOT NULL, status TEXT NOT NULL, error TEXT, embedding_model TEXT, chunk_count INTEGER DEFAULT 0,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL, page INTEGER, heading TEXT, text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, content='chunks', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
  INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
  INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text); END;
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY, agent TEXT NOT NULL, status TEXT NOT NULL, input TEXT NOT NULL,
  steps TEXT NOT NULL DEFAULT '[]', result TEXT, error TEXT, pending_action TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  target TEXT, detail TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _ClosingConnection(sqlite3.Connection):
    """sqlite3.Connection subclass that commits/rolls back AND closes the FD on context exit."""

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            return super().__exit__(exc_type, exc_val, exc_tb)
        finally:
            self.close()


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        conn = self._conn()
        old = conn.execute("PRAGMA user_version").fetchone()[0]
        if path.exists() and 0 < old < SCHEMA_VERSION:  # backup before migration (spec S1)
            bdir = path.parent.parent / "backups"
            bdir.mkdir(parents=True, exist_ok=True)
            dst = sqlite3.connect(bdir / f"localai-v{old}-{datetime.now():%Y%m%d-%H%M%S}.db")
            conn.backup(dst)
            dst.close()
        conn.executescript(SCHEMA)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(conversations)").fetchall()}
        if "user_id" not in cols:
            conn.execute("ALTER TABLE conversations ADD COLUMN user_id TEXT NOT NULL DEFAULT '__local__'")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_conv_user ON conversations(user_id, updated_at DESC)")
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
        conn.close()

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=5, factory=_ClosingConnection)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA journal_mode = WAL")
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    def ping(self) -> bool:
        with self._conn() as c:
            return c.execute("SELECT 1").fetchone()[0] == 1

    # conversations (user-scoped for 5-10 department users)
    def create_conversation(self, title: str = "New chat", user_id: str = "__local__") -> dict:
        cid, ts = str(uuid.uuid4()), now()
        with self._conn() as c:
            c.execute("INSERT INTO conversations (id, title, created_at, updated_at, user_id) VALUES (?,?,?,?,?)", (cid, title, ts, ts, user_id))
        return {"id": cid, "title": title, "created_at": ts, "updated_at": ts, "user_id": user_id}

    def list_conversations(self, q: str | None = None, limit: int = 100, user_id: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM conversations WHERE 1=1", []
        if user_id:
            sql += " AND user_id = ?"
            args.append(user_id)
        if q:
            sql += " AND title LIKE ?"
            args.append(f"%{q}%")
        sql += " ORDER BY updated_at DESC LIMIT ?"
        args.append(limit)
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def get_conversation(self, cid: str, user_id: str | None = None) -> dict | None:
        with self._conn() as c:
            if user_id:
                r = c.execute("SELECT * FROM conversations WHERE id=? AND user_id=?", (cid, user_id)).fetchone()
            else:
                r = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
            if not r:
                return None
            msgs = [dict(m) for m in c.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at, rowid", (cid,))]
        return {**dict(r), "messages": msgs}

    def rename_conversation(self, cid: str, title: str, user_id: str | None = None) -> bool:
        with self._conn() as c:
            if user_id:
                return c.execute("UPDATE conversations SET title=?, updated_at=? WHERE id=? AND user_id=?",
                                 (title, now(), cid, user_id)).rowcount == 1
            return c.execute("UPDATE conversations SET title=?, updated_at=? WHERE id=?",
                             (title, now(), cid)).rowcount == 1

    def delete_conversation(self, cid: str, user_id: str | None = None) -> bool:
        with self._conn() as c:
            if user_id:
                return c.execute("DELETE FROM conversations WHERE id=? AND user_id=?", (cid, user_id)).rowcount == 1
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

    # generic helpers
    def query(self, sql: str, args=()) -> list[dict]:
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def execute(self, sql: str, args=()) -> int:
        with self._conn() as c:
            return c.execute(sql, args).rowcount

    def connect(self) -> sqlite3.Connection:
        return self._conn()

    # settings (JSON values)
    def get_setting(self, key: str, default=None):
        import json
        r = self.query("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(r[0]["value"]) if r else default

    def set_setting(self, key: str, value) -> None:
        import json
        self.execute("INSERT INTO settings(key,value,updated_at) VALUES(?,?,?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                     (key, json.dumps(value, ensure_ascii=False), now()))

    def delete_setting(self, key: str) -> None:
        self.execute("DELETE FROM settings WHERE key=?", (key,))

    def audit(self, actor: str, action: str, target: str = "", detail: str = "") -> None:
        self.execute("INSERT INTO audit_events(ts,actor,action,target,detail) VALUES(?,?,?,?,?)",
                     (now(), actor, action, target, detail[:2000]))
