"""Active 10-Block AI Agent Memory Engine (100% local SQLite + bge-m3 Vector Embeddings).

Powers all 10 live blocks of the 3D 'Anatomy of AI Agent Memory' interface:
  1. Current Task State      (active Vision Agent / Mission step)
  2. Conversation History    (recent chat turns from SQLite messages)
  3. Working Memory          (ephemeral task notes with TTL)
  4. User & Project Prefs    (pinned/preference personal_memories)
  5. Long-Term Memory        (semantic bge-m3 vector + keyword personal_memories)
  6. Retrieved Knowledge     (RAG indexed documents & chunks)
  7. Tool / Environment State(live Mac hardware & active apps snapshot)
  8. Checkpoints             (mission_checkpoints surviving server restarts)
  9. Summaries / Compaction  (memory_summaries deduplication & compaction log)
 10. Memory Policy           (Read · Write · Update · Forget · Verify · Auto-Distill)

Strictly scoped to Administrators (MacBook Pro M4 Pro & iPhone 16 Pro Max).
"""
from __future__ import annotations

import json
import math
import re
import time
import uuid
from datetime import datetime, timezone

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

_VEC_CACHE: dict[str, tuple[float, list[str], object]] = {}

EMBED_MODEL = "bge-m3:latest"

MEMORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS personal_memories (
  id TEXT PRIMARY KEY,
  category TEXT NOT NULL DEFAULT 'fact',
  content TEXT NOT NULL,
  keywords TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'auto',
  pinned INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_personal_memories_updated ON personal_memories(pinned DESC, updated_at DESC);

CREATE TABLE IF NOT EXISTS memory_embeddings (
  memory_id TEXT PRIMARY KEY,
  model TEXT NOT NULL,
  vector_json TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS working_memory (
  id TEXT PRIMARY KEY,
  session_key TEXT NOT NULL DEFAULT 'default',
  content TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_working_memory_exp ON working_memory(expires_at);

CREATE TABLE IF NOT EXISTS mission_checkpoints (
  id TEXT PRIMARY KEY,
  mission_name TEXT NOT NULL,
  step_index INTEGER NOT NULL DEFAULT 0,
  total_steps INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'running',
  state_json TEXT NOT NULL DEFAULT '{}',
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mission_checkpoints_upd ON mission_checkpoints(updated_at DESC);

CREATE TABLE IF NOT EXISTS memory_summaries (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL DEFAULT 'compaction',
  summary TEXT NOT NULL,
  source_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_summaries_created ON memory_summaries(created_at DESC);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z0-9\u00C0-\u1EF9_]{2,}", text.lower())}


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def ensure_table(db) -> None:
    with db.connect() as c:
        c.executescript(MEMORY_SCHEMA)


# ---------- Long-Term & Preferences CRUD ----------
def list_memories(db, limit: int = 50) -> list[dict]:
    ensure_table(db)
    return db.query(
        "SELECT id, category, content, source, pinned, created_at, updated_at "
        "FROM personal_memories ORDER BY pinned DESC, updated_at DESC LIMIT ?",
        (limit,),
    )


def add_memory(db, content: str, category: str = "fact", source: str = "explicit", pinned: bool = False) -> dict:
    ensure_table(db)
    clean = content.strip()[:800]
    if not clean:
        raise ValueError("Memory content cannot be empty.")
    norm = re.sub(r"\s+", " ", clean.lower())
    existing = db.query("SELECT id, content FROM personal_memories")
    for row in existing:
        if re.sub(r"\s+", " ", row["content"].lower()) == norm:
            ts = _now()
            db.execute(
                "UPDATE personal_memories SET updated_at=?, pinned=MAX(pinned, ?) WHERE id=?",
                (ts, 1 if pinned else 0, row["id"]),
            )
            return db.query("SELECT * FROM personal_memories WHERE id=?", (row["id"],))[0]

    mid = str(uuid.uuid4())
    ts = _now()
    kw = " ".join(sorted(_tokenize(clean)))
    db.execute(
        "INSERT INTO personal_memories(id, category, content, keywords, source, pinned, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (mid, category, clean, kw, source, 1 if pinned else 0, ts, ts),
    )
    return {
        "id": mid,
        "category": category,
        "content": clean,
        "source": source,
        "pinned": bool(pinned),
        "created_at": ts,
        "updated_at": ts,
    }


def delete_memory(db, memory_id: str) -> bool:
    ensure_table(db)
    db.execute("DELETE FROM memory_embeddings WHERE memory_id=?", (memory_id,))
    return db.execute("DELETE FROM personal_memories WHERE id=?", (memory_id,)) == 1


def forget_matching(db, query: str) -> int:
    ensure_table(db)
    q_tokens = _tokenize(query)
    if not q_tokens:
        return 0
    rows = db.query("SELECT id, content, keywords FROM personal_memories")
    removed = 0
    for r in rows:
        hay = _tokenize(r["content"] + " " + r["keywords"])
        if q_tokens & hay:
            db.execute("DELETE FROM memory_embeddings WHERE memory_id=?", (r["id"],))
            db.execute("DELETE FROM personal_memories WHERE id=?", (r["id"],))
            removed += 1
    return removed


# ---------- bge-m3 Vector Semantic Retrieval ----------
async def _embed_texts(ollama, texts: list[str]) -> list[list[float]]:
    if not ollama or not texts:
        return []
    try:
        vecs = await ollama.embed(EMBED_MODEL, texts)
        return vecs if isinstance(vecs, list) else []
    except Exception:  # noqa: BLE001
        return []


async def sync_missing_embeddings(db, ollama, max_batch: int = 24) -> int:
    """Compute and cache bge-m3 embeddings for any personal_memories missing a vector."""
    ensure_table(db)
    if not ollama:
        return 0
    missing = db.query(
        "SELECT pm.id, pm.content FROM personal_memories pm "
        "LEFT JOIN memory_embeddings me ON pm.id = me.memory_id "
        "WHERE me.memory_id IS NULL LIMIT ?",
        (max_batch,),
    )
    if not missing:
        return 0
    vecs = await _embed_texts(ollama, [r["content"] for r in missing])
    if len(vecs) != len(missing):
        return 0
    ts = _now()
    for r, vec in zip(missing, vecs):
        db.execute(
            "INSERT OR REPLACE INTO memory_embeddings(memory_id, model, vector_json, updated_at) VALUES (?, ?, ?, ?)",
            (r["id"], EMBED_MODEL, json.dumps(vec), ts),
        )
    return len(missing)


def _vector_matrix(db):
    """Build or reuse an L2-normalised (N, D) float32 numpy matrix of memory embeddings."""
    if np is None:
        return [], None
    key = str(getattr(db, "path", id(db)))
    row = db.query_one("SELECT COUNT(*) AS n, MAX(updated_at) AS mx FROM memory_embeddings")
    sig = f"{row['n']}:{row['mx']}" if row else "0:None"
    cached = _VEC_CACHE.get(key)
    if cached and cached[0] == sig:
        return cached[1], cached[2]

    ids: list[str] = []
    vecs: list[list[float]] = []
    dim: int | None = None
    for er in db.query("SELECT memory_id, vector_json FROM memory_embeddings"):
        try:
            v = json.loads(er["vector_json"])
            if not isinstance(v, list) or not v:
                continue
            if dim is None:
                dim = len(v)
            elif len(v) != dim:
                continue
            ids.append(er["memory_id"])
            vecs.append(v)
        except Exception:  # noqa: BLE001
            continue

    if not vecs:
        _VEC_CACHE[key] = (sig, [], None)
        return [], None

    mat = np.asarray(vecs, dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    mat = mat / norms
    _VEC_CACHE[key] = (sig, ids, mat)
    return ids, mat


async def semantic_search_memories(
    db,
    ollama,
    query: str,
    limit: int = 8,
    *,
    category: str | None = None,
    include_quarantined: bool = False,
) -> list[dict]:
    """Hybrid bge-m3 semantic vector + keyword search across Long-Term Memory."""
    ensure_table(db)
    clauses: list[str] = []
    params: list = []
    if category:
        clauses.append("category = ?")
        params.append(category)
    elif not include_quarantined:
        clauses.append("category != 'quarantine'")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = db.query(
        f"SELECT id, category, content, keywords, source, pinned, created_at, updated_at "
        f"FROM personal_memories {where}",
        tuple(params),
    )
    if not rows:
        return []

    await sync_missing_embeddings(db, ollama)
    q_vecs = await _embed_texts(ollama, [query]) if query.strip() else []
    q_vec = q_vecs[0] if q_vecs else None

    sem_scores: dict[str, float] = {}
    if q_vec:
        if np is not None:
            ids, mat = _vector_matrix(db)
            if mat is not None and len(ids) == mat.shape[0]:
                q_arr = np.asarray(q_vec, dtype=np.float32)
                if q_arr.shape[0] == mat.shape[1]:
                    qn = float(np.linalg.norm(q_arr))
                    if qn > 0:
                        dots = mat @ (q_arr / qn)
                        for mid, sc in zip(ids, dots.tolist()):
                            sem_scores[mid] = float(sc)
        else:
            for er in db.query("SELECT memory_id, vector_json FROM memory_embeddings"):
                try:
                    sem_scores[er["memory_id"]] = _cosine(q_vec, json.loads(er["vector_json"]))
                except Exception:  # noqa: BLE001
                    continue

    q_tokens = _tokenize(query)
    scored: list[tuple[float, str, dict]] = []
    for r in rows:
        r_tokens = _tokenize(r["content"] + " " + r["keywords"])
        kw_score = (len(q_tokens & r_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
        sem_score = sem_scores.get(r["id"], 0.0) if q_vec else 0.0
        pin_bonus = 0.25 if r["pinned"] else 0.0
        total = (0.65 * sem_score + 0.35 * kw_score + pin_bonus) if q_vec else (kw_score + pin_bonus)
        scored.append((total, r["updated_at"], {**r, "score": round(total, 4), "semantic": round(sem_score, 4)}))

    scored.sort(key=lambda it: (it[0], it[1]), reverse=True)
    return [it[2] for it in scored[:limit]]


# ---------- Working Memory (Block 3) & Checkpoints (Blocks 1 & 8) ----------
def add_working_note(db, content: str, session_key: str = "default", ttl_seconds: float = 7200.0) -> dict:
    ensure_table(db)
    now_ts = time.time()
    db.execute("DELETE FROM working_memory WHERE expires_at <= ?", (now_ts,))
    wid = str(uuid.uuid4())
    ts = _now()
    exp = now_ts + ttl_seconds
    clean = content.strip()[:600]
    db.execute(
        "INSERT INTO working_memory(id, session_key, content, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        (wid, session_key, clean, ts, exp),
    )
    return {"id": wid, "session_key": session_key, "content": clean, "created_at": ts}


def list_working_notes(db, limit: int = 12) -> list[dict]:
    ensure_table(db)
    db.execute("DELETE FROM working_memory WHERE expires_at <= ?", (time.time(),))
    return db.query(
        "SELECT id, session_key, content, created_at FROM working_memory ORDER BY created_at DESC LIMIT ?",
        (limit,),
    )


def save_checkpoint(
    db,
    *,
    checkpoint_id: str | None = None,
    mission_name: str,
    step_index: int,
    total_steps: int,
    status: str,
    state: dict,
) -> dict:
    ensure_table(db)
    cid = checkpoint_id or str(uuid.uuid4())
    ts = _now()
    db.execute(
        "INSERT INTO mission_checkpoints(id, mission_name, step_index, total_steps, status, state_json, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET mission_name=excluded.mission_name, step_index=excluded.step_index, "
        "total_steps=excluded.total_steps, status=excluded.status, state_json=excluded.state_json, updated_at=excluded.updated_at",
        (cid, mission_name[:120], step_index, max(1, total_steps), status, json.dumps(state, ensure_ascii=False)[:4000], ts),
    )
    return {
        "id": cid,
        "mission_name": mission_name,
        "step_index": step_index,
        "total_steps": max(1, total_steps),
        "status": status,
        "state": state,
        "updated_at": ts,
    }


def list_checkpoints(db, limit: int = 12) -> list[dict]:
    ensure_table(db)
    rows = db.query("SELECT * FROM mission_checkpoints ORDER BY updated_at DESC LIMIT ?", (limit,))
    out = []
    for r in rows:
        try:
            st = json.loads(r["state_json"]) if r.get("state_json") else {}
        except Exception:  # noqa: BLE001
            st = {}
        out.append({**r, "state": st})
    return out


# ---------- Auto-Distillation & Compaction (Blocks 9 & 10) ----------
def extract_and_store_from_prompt(db, prompt: str) -> list[str]:
    """Detects explicit 'remember / ghi nhớ / quên' or high-signal personal facts and updates SQLite memory."""
    ensure_table(db)
    raw = prompt.strip()
    notes: list[str] = []

    forget_m = re.search(r"(?:quên đi|hãy quên|x[óo][áa] trí nhớ về|forget about|forget that)\s+(.+)$", raw, re.IGNORECASE)
    if forget_m:
        target = forget_m.group(1).strip().strip(".!?")
        count = forget_matching(db, target)
        if count:
            notes.append(f"Removed {count} matching long-term memory item(s) about '{target}'.")
        return notes

    rem_m = re.search(
        r"(?:hãy nhớ rằng|nhớ rằng|hãy ghi nhớ|ghi nhớ giúp tôi|ghi nhớ|remember that|remember my|note that)\s*[:\-]?\s*(.+)$",
        raw,
        re.IGNORECASE,
    )
    if rem_m:
        fact = rem_m.group(1).strip().strip(".!?")
        if len(fact) >= 4:
            add_memory(db, fact, category="preference", source="explicit", pinned=True)
            notes.append(f"Saved to Shared Long-Term Memory: \"{fact}\"")
            return notes

    implicit_patterns = [
        (r"(?:tên tôi là|tôi tên là|my name is)\s+([^\.,!\?\n]{2,60})", "profile"),
        (r"(?:tôi đang làm dự án|dự án hiện tại của tôi là|i am working on|my current project is)\s+([^\.,!\?\n]{3,120})", "project"),
        (r"(?:tôi thích|tôi luôn muốn|tôi chọn|i prefer|always reply in)\s+([^\.,!\?\n]{4,120})", "preference"),
    ]
    for pat, cat in implicit_patterns:
        m = re.search(pat, raw, re.IGNORECASE)
        if m:
            snippet = m.group(0).strip()
            add_memory(db, snippet, category=cat, source="auto", pinned=False)
            notes.append(f"Auto-remembered ({cat}): \"{snippet}\"")
    return notes


def compact_memories(db) -> dict:
    """Deduplicates overlapping unpinned memories, prunes expired working notes, and records a Block 9 summary."""
    ensure_table(db)
    pruned_working = db.execute("DELETE FROM working_memory WHERE expires_at <= ?", (time.time(),))
    rows = db.query("SELECT id, category, content, pinned, updated_at FROM personal_memories ORDER BY pinned DESC, updated_at DESC")
    before = len(rows)
    kept_tokens: list[tuple[str, set[str]]] = []
    removed = 0
    for r in rows:
        toks = _tokenize(r["content"])
        if r["pinned"] or len(toks) < 3:
            kept_tokens.append((r["id"], toks))
            continue
        is_dup = False
        for _, kt in kept_tokens:
            if not kt:
                continue
            overlap = len(toks & kt) / max(1, min(len(toks), len(kt)))
            if overlap >= 0.82:
                is_dup = True
                break
        if is_dup:
            delete_memory(db, r["id"])
            removed += 1
        else:
            kept_tokens.append((r["id"], toks))

    after = before - removed
    sid = str(uuid.uuid4())
    ts = _now()
    summary_text = (
        f"Compacted Long-Term Memory ({before} → {after} active items, deduplicated {removed}, "
        f"pruned {pruned_working} expired working notes)."
    )
    db.execute(
        "INSERT INTO memory_summaries(id, scope, summary, source_count, created_at) VALUES (?, 'compaction', ?, ?, ?)",
        (sid, summary_text, before, ts),
    )
    return {
        "summary_id": sid,
        "before": before,
        "after": after,
        "removed": removed,
        "pruned_working": pruned_working,
        "summary": summary_text,
        "created_at": ts,
    }


def build_memory_context(db, prompt: str, limit: int = 8) -> str:
    """Fast synchronous retrieval of relevant + pinned personal memories + active working notes."""
    ensure_table(db)
    rows = db.query("SELECT id, category, content, keywords, pinned, updated_at FROM personal_memories")
    q_tokens = _tokenize(prompt)
    scored: list[tuple[int, str, dict]] = []
    for r in rows:
        r_tokens = _tokenize(r["content"] + " " + r["keywords"])
        overlap = len(q_tokens & r_tokens) if q_tokens else 0
        score = (10 if r["pinned"] else 0) + overlap * 3
        scored.append((score, r["updated_at"], r))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    top = [item[2] for item in scored[:limit] if item[0] > 0 or len(rows) <= limit]

    working = list_working_notes(db, limit=3)
    blocks: list[str] = []
    if top:
        lines = [f"- [{r['category']}] {r['content']}" for r in top]
        blocks.append("[Shared Long-Term Personal Memory (Private to Admin)]\n" + "\n".join(lines))
    if working:
        wlines = [f"- {w['content']}" for w in working]
        blocks.append("[Active Working Memory]\n" + "\n".join(wlines))
    return "\n\n".join(blocks)


async def build_semantic_memory_context(db, ollama, prompt: str, limit: int = 8) -> str:
    """Async bge-m3 semantic + keyword memory context builder."""
    top = await semantic_search_memories(db, ollama, prompt, limit=limit)
    working = list_working_notes(db, limit=3)
    blocks: list[str] = []
    if top:
        lines = [f"- [{r['category']}] {r['content']}" for r in top]
        blocks.append("[Shared Long-Term Personal Memory · bge-m3 Semantic]\n" + "\n".join(lines))
    if working:
        wlines = [f"- {w['content']}" for w in working]
        blocks.append("[Active Working Memory]\n" + "\n".join(wlines))
    return "\n\n".join(blocks)


def get_ten_block_snapshot(db) -> dict:
    """Live telemetry & items for all 10 blocks of the 3D 'Anatomy of AI Agent Memory' view."""
    ensure_table(db)
    checkpoints = list_checkpoints(db, limit=8)
    running_cp = [c for c in checkpoints if c["status"] == "running"]
    recent_msgs = db.query("SELECT role, content, created_at FROM messages ORDER BY created_at DESC LIMIT 6")
    working = list_working_notes(db, limit=8)
    prefs = db.query(
        "SELECT id, category, content, pinned FROM personal_memories "
        "WHERE category IN ('preference','profile','project') OR pinned=1 ORDER BY pinned DESC, updated_at DESC LIMIT 8"
    )
    ltm = db.query("SELECT id, category, content, pinned FROM personal_memories ORDER BY pinned DESC, updated_at DESC LIMIT 10")
    embed_cnt = db.query("SELECT COUNT(*) AS c FROM memory_embeddings")[0]["c"]
    docs = db.query("SELECT filename, chunk_count, status FROM documents ORDER BY updated_at DESC LIMIT 6")
    summaries = db.query("SELECT id, scope, summary, created_at FROM memory_summaries ORDER BY created_at DESC LIMIT 6")
    audits = db.query("SELECT action, target, ts FROM audit_events ORDER BY id DESC LIMIT 6")

    from . import memory_manager
    mem_info = memory_manager.memory()

    return {
        "embedding_model": EMBED_MODEL,
        "embedded_count": embed_cnt,
        "total_long_term": len(db.query("SELECT id FROM personal_memories")),
        "blocks": [
            {
                "id": 1,
                "title": "Current Task State",
                "subtitle": "What is true now",
                "count": len(running_cp),
                "items": [
                    f"{c['mission_name']} · Step {c['step_index']}/{c['total_steps']} ({c['status']})"
                    for c in (running_cp[:4] or checkpoints[:2])
                ] or ["Idle — Ready for iPhone 16 Pro Max commands"],
            },
            {
                "id": 2,
                "title": "Conversation History",
                "subtitle": "Recent turns and actions",
                "count": len(recent_msgs),
                "items": [f"[{m['role']}] {m['content'][:90]}" for m in recent_msgs[:4]] or ["No recent chat turns stored yet"],
            },
            {
                "id": 3,
                "title": "Working Memory",
                "subtitle": "Temporary task notes",
                "count": len(working),
                "items": [w["content"][:100] for w in working[:4]] or ["Clean scratchpad (TTL 2h)"],
            },
            {
                "id": 4,
                "title": "User & Project Preferences",
                "subtitle": "Stable soft constraints",
                "count": len(prefs),
                "items": [f"[{p['category']}] {p['content'][:95]}" for p in prefs[:5]] or ["Pin preferences to persist across sessions"],
            },
            {
                "id": 5,
                "title": "Long-Term Memory",
                "subtitle": f"bge-m3 Semantic ({embed_cnt} vectors)",
                "count": len(ltm),
                "items": [f"{'📌 ' if m['pinned'] else ''}{m['content'][:95]}" for m in ltm[:5]] or ["No long-term memories yet"],
            },
            {
                "id": 6,
                "title": "Retrieved Knowledge",
                "subtitle": "Loaded when relevant (RAG)",
                "count": len(docs),
                "items": [f"{d['filename']} ({d['chunk_count']} chunks · {d['status']})" for d in docs[:4]] or ["No RAG documents uploaded yet"],
            },
            {
                "id": 7,
                "title": "Tool / Environment State",
                "subtitle": "External live state",
                "count": 3,
                "items": [
                    f"Unified Memory: {mem_info.get('used_gb', '?')}/{mem_info.get('total_gb', 48)} GB ({mem_info.get('percent', '?')}%)",
                    "Admin Lock: MacBook Pro M4 Pro & iPhone 16 Pro Max",
                    f"Recent Audit: {audits[0]['action']}" if audits else "Zero-Trust Risk Gate Active",
                ],
            },
            {
                "id": 8,
                "title": "Checkpoints",
                "subtitle": "Resume long workflows",
                "count": len(checkpoints),
                "items": [
                    f"{c['mission_name']} ({c['step_index']}/{c['total_steps']} · {c['status']})"
                    for c in checkpoints[:4]
                ] or ["No workflow checkpoints recorded yet"],
            },
            {
                "id": 9,
                "title": "Summaries / Compaction",
                "subtitle": "Shrink old context",
                "count": len(summaries),
                "items": [s["summary"][:105] for s in summaries[:4]] or ["Tap Compact Memory to deduplicate & summarize"],
            },
            {
                "id": 10,
                "title": "Memory Policy",
                "subtitle": "Read · Write · Update · Forget · Verify",
                "count": 4,
                "items": [
                    "Read: Hybrid bge-m3 vector (0.65) + keyword (0.35)",
                    "Write: Auto-extract facts + explicit 'ghi nhớ / remember'",
                    "Security: Admin-only SQLite isolation (zero Tailscale leak)",
                    "Forget: Explicit 'quên / forget' deletes text + vector",
                ],
            },
        ],
    }
