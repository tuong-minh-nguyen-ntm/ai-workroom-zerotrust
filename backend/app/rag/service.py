"""RAG: parse -> chunk -> embed (Ollama bge-m3) -> SQLite FTS5 + sqlite-vec -> hybrid RRF retrieval -> citations."""
from __future__ import annotations

import asyncio
import hashlib
import re
import shutil
import struct
import uuid
from pathlib import Path

from ..db import now

MAX_UPLOAD = 50 * 1024 * 1024
SIGNATURES = {".pdf": b"%PDF", ".docx": b"PK\x03\x04", ".xlsx": b"PK\x03\x04"}
TEXT_EXT = {".txt", ".md", ".csv"}
ALLOWED = set(SIGNATURES) | TEXT_EXT
_parse_sem = asyncio.Semaphore(1)
_embed_sem = asyncio.Semaphore(1)


class RagError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def validate(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise RagError(f"Unsupported type {ext}. Allowed: {', '.join(sorted(ALLOWED))}")
    if len(data) > MAX_UPLOAD:
        raise RagError("File exceeds 50 MB", 413)
    if ext in SIGNATURES and not data.startswith(SIGNATURES[ext]):
        raise RagError("File content does not match its extension")
    if ext in TEXT_EXT:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise RagError("Text file must be UTF-8")
    return ext


# ---------- parsing: yields (page, heading, text) blocks ----------
def parse(path: Path) -> list[tuple[int | None, str | None, str]]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        import fitz
        with fitz.open(path) as doc:
            blocks = [(i + 1, None, p.get_text("text")) for i, p in enumerate(doc)]
        if not any(t.strip() for _, _, t in blocks):
            raise RagError("PDF has no extractable text (scanned PDF/OCR is not supported yet)")
        return blocks
    if ext == ".docx":
        import docx
        out, heading, buf = [], None, []
        for p in docx.Document(path).paragraphs:
            if p.style.name.lower().startswith("heading") and p.text.strip():
                if buf:
                    out.append((None, heading, "\n".join(buf)))
                heading, buf = p.text.strip(), []
            elif p.text.strip():
                buf.append(p.text)
        if buf:
            out.append((None, heading, "\n".join(buf)))
        return out
    if ext == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets:
            rows = ["\t".join("" if c is None else str(c) for c in r) for r in ws.iter_rows(values_only=True)]
            out.append((None, f"Sheet: {ws.title}", "\n".join(rows)))
        return out
    text = path.read_text("utf-8")
    if ext == ".md":  # split by markdown headings
        out, heading, buf = [], None, []
        for line in text.splitlines():
            m = re.match(r"^#{1,6}\s+(.*)", line)
            if m:
                if buf:
                    out.append((None, heading, "\n".join(buf)))
                heading, buf = m.group(1).strip(), []
            else:
                buf.append(line)
        if buf:
            out.append((None, heading, "\n".join(buf)))
        return out
    return [(None, None, text)]


def chunk(blocks, size: int, overlap: int) -> list[dict]:
    """Paragraph-aware chunking with overlap; keeps page/heading metadata; code fences are not split mid-block when possible."""
    chunks = []
    for page, heading, text in blocks:
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        buf = ""
        for p in paras:
            while len(p) > size:  # very long paragraph: hard split
                if buf:
                    chunks.append((page, heading, buf))
                    buf = ""
                chunks.append((page, heading, p[:size]))
                p = p[size - overlap:]
            if len(buf) + len(p) + 2 > size and buf:
                chunks.append((page, heading, buf))
                buf = buf[-overlap:] + "\n\n" + p if overlap else p
            else:
                buf = f"{buf}\n\n{p}" if buf else p
        if buf.strip():
            chunks.append((page, heading, buf))
    return [{"chunk_index": i, "page": pg, "heading": h, "text": t} for i, (pg, h, t) in enumerate(chunks)]


def _vec(v: list[float]) -> bytes:
    return struct.pack(f"{len(v)}f", *v)


class RagService:
    def __init__(self, db, ollama, data_dir: Path):
        self.db, self.ollama = db, ollama
        self.orig = data_dir / "documents" / "original"
        self.orig.mkdir(parents=True, exist_ok=True)
        self.dim = None

    def _conn(self):
        import sqlite_vec
        c = self.db.connect()
        c.enable_load_extension(True)
        sqlite_vec.load(c)
        c.enable_load_extension(False)
        return c

    def _ensure_vec_table(self, c, model: str, dim: int):
        """One vec table per embedding model+dim: never mix vectors from different models (spec K4)."""
        t = "vec_" + re.sub(r"\W", "_", model) + f"_{dim}"
        c.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS {t} USING vec0(embedding float[{dim}] distance_metric=cosine)")
        return t

    def save_upload(self, filename: str, data: bytes) -> dict:
        ext = validate(filename, data)
        safe = re.sub(r"[^\w.\- ]", "_", Path(filename).name)[:120]
        did = str(uuid.uuid4())
        path = self.orig / f"{did}{ext}"
        path.write_bytes(data)
        ts = now()
        self.db.execute("INSERT INTO documents(id,filename,mime,size_bytes,sha256,path,status,created_at,updated_at)"
                        " VALUES(?,?,?,?,?,?,?,?,?)",
                        (did, safe, ext, len(data), hashlib.sha256(data).hexdigest(), str(path), "queued", ts, ts))
        return self.get(did)

    def get(self, did: str):
        r = self.db.query("SELECT id,filename,mime,size_bytes,status,error,embedding_model,chunk_count,created_at,updated_at"
                          " FROM documents WHERE id=?", (did,))
        return r[0] if r else None

    def list(self, q: str | None = None):
        sql = "SELECT id,filename,mime,size_bytes,status,error,embedding_model,chunk_count,created_at FROM documents"
        args = ()
        if q:
            sql, args = sql + " WHERE filename LIKE ?", (f"%{q}%",)
        return self.db.query(sql + " ORDER BY created_at DESC", args)

    def _status(self, did, status, **kw):
        sets = ", ".join(["status=?", "updated_at=?"] + [f"{k}=?" for k in kw])
        self.db.execute(f"UPDATE documents SET {sets} WHERE id=?", (status, now(), *kw.values(), did))

    async def index(self, did: str, settings) -> None:
        doc = self.db.query("SELECT * FROM documents WHERE id=?", (did,))[0]
        model = settings.roles.embedding
        try:
            async with _parse_sem:
                self._status(did, "parsing")
                blocks = await asyncio.to_thread(parse, Path(doc["path"]))
                chunks = chunk(blocks, settings.rag_chunk_chars, settings.rag_chunk_overlap)
            if not chunks:
                raise RagError("No text found in document")
            self._status(did, "embedding")
            vectors = []
            async with _embed_sem:
                for i in range(0, len(chunks), 16):  # small batches
                    vectors += await self.ollama.embed(model, [c["text"] for c in chunks[i:i + 16]])
            c = self._conn()
            try:
                self._delete_chunks(c, did)
                t = self._ensure_vec_table(c, model, len(vectors[0]))
                for ch, v in zip(chunks, vectors):
                    cur = c.execute("INSERT INTO chunks(document_id,chunk_index,page,heading,text) VALUES(?,?,?,?,?)",
                                    (did, ch["chunk_index"], ch["page"], ch["heading"], ch["text"]))
                    c.execute(f"INSERT INTO {t}(rowid, embedding) VALUES(?,?)", (cur.lastrowid, _vec(v)))
                c.commit()
            finally:
                c.close()
            self._status(did, "indexed", embedding_model=model, chunk_count=len(chunks), error=None)
        except Exception as e:  # noqa: BLE001
            self._status(did, "error", error=str(e)[:500])

    def _vec_tables(self, c) -> list[str]:
        return [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'vec\\_%' ESCAPE '\\' "
                                        "AND sql LIKE '%vec0%'")]

    def _delete_chunks(self, c, did):
        ids = [r[0] for r in c.execute("SELECT id FROM chunks WHERE document_id=?", (did,))]
        for t in self._vec_tables(c):
            c.executemany(f"DELETE FROM {t} WHERE rowid=?", [(i,) for i in ids])
        c.execute("DELETE FROM chunks WHERE document_id=?", (did,))

    def delete(self, did: str) -> bool:
        doc = self.db.query("SELECT path FROM documents WHERE id=?", (did,))
        if not doc:
            return False
        c = self._conn()
        try:
            self._delete_chunks(c, did)
            c.execute("DELETE FROM documents WHERE id=?", (did,))
            c.commit()
        finally:
            c.close()
        # Original file is moved to trash folder rather than destroyed (spec: never silently remove user data).
        trash = self.orig.parent / "trash"
        trash.mkdir(exist_ok=True)
        p = Path(doc[0]["path"])
        if p.exists():
            shutil.move(str(p), trash / p.name)
        return True

    async def search(self, query: str, settings, top_k: int | None = None) -> list[dict]:
        k = top_k or settings.rag_top_k
        model = settings.roles.embedding
        qv = (await self.ollama.embed(model, [query]))[0]
        c = self._conn()
        try:
            t = self._ensure_vec_table(c, model, len(qv))
            vec_hits = [r[0] for r in c.execute(
                f"SELECT rowid FROM {t} WHERE embedding MATCH ? AND k = ? ORDER BY distance", (_vec(qv), k * 4))]
            terms = " OR ".join('"' + w.replace('"', "") + '"' for w in re.findall(r"\w+", query) if len(w) > 1)
            fts_hits = [r[0] for r in c.execute(
                "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY rank LIMIT ?", (terms, k * 4))] if terms else []
            scores: dict[int, float] = {}
            for lst in (vec_hits, fts_hits):  # reciprocal rank fusion
                for rank, rid in enumerate(lst):
                    scores[rid] = scores.get(rid, 0) + 1 / (60 + rank)
            best = sorted(scores, key=scores.get, reverse=True)[:k]
            if not best:
                return []
            rows = {r["id"]: r for r in map(dict, c.execute(
                f"SELECT ch.id, ch.document_id, ch.chunk_index, ch.page, ch.heading, ch.text, d.filename FROM chunks ch "
                f"JOIN documents d ON d.id=ch.document_id WHERE ch.id IN ({','.join('?' * len(best))})", best).fetchall()
                and [dict(zip(["id", "document_id", "chunk_index", "page", "heading", "text", "filename"], x)) for x in c.execute(
                    f"SELECT ch.id, ch.document_id, ch.chunk_index, ch.page, ch.heading, ch.text, d.filename FROM chunks ch "
                    f"JOIN documents d ON d.id=ch.document_id WHERE ch.id IN ({','.join('?' * len(best))})", best)])}
            return [{**rows[i], "score": round(scores[i], 4), "match": ("vector" if i in vec_hits else "") + ("+keyword" if i in fts_hits else "")}
                    for i in best if i in rows]
        finally:
            c.close()


def citations(hits: list[dict]) -> list[dict]:
    return [{"n": i + 1, "filename": h["filename"], "document_id": h["document_id"], "page": h["page"],
             "chunk": h["chunk_index"], "heading": h["heading"], "excerpt": h["text"][:240]} for i, h in enumerate(hits)]


def build_context(hits: list[dict]) -> str:
    parts = []
    for i, h in enumerate(hits):
        loc = f"{h['filename']}" + (f", page {h['page']}" if h["page"] else "") + (f", section {h['heading']}" if h["heading"] else "")
        parts.append(f"[{i + 1}] ({loc})\n{h['text']}")
    return ("Use only the following document excerpts to answer. Cite sources as [number]. If the documents do not contain "
            "the answer, state clearly that no evidence was found in the local document repository.\n\n" + "\n\n".join(parts))
