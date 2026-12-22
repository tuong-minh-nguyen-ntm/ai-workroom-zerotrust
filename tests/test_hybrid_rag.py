"""Pytest suite for Hybrid RAG (SQLite FTS5 + Vector RRF) & Conversation Summarizer."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

os.environ["WORKROOM_TESTING"] = "1"

from app.core import hybrid_rag, macos_controller, zerotrust_orchestrator as orch  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def isolated_rag(tmp_path: Path, monkeypatch):
    rag = hybrid_rag.HybridRAGStore(db_path=tmp_path / "rag_test.db")
    store = orch.OrchestratorStore(db_path=tmp_path / "orch_test.db")
    uploads = tmp_path / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(hybrid_rag, "_default_rag", rag)
    monkeypatch.setattr(orch, "_default_store", store)
    monkeypatch.setattr(macos_controller, "_UPLOADS_DIR", uploads)
    monkeypatch.setattr(
        macos_controller,
        "verify_macos_control_permission",
        lambda db, ip, dev: {"id": "test", "display_name": "TestMac"},
    )
    return rag, uploads


def test_hybrid_rag_upload_and_rrf_retrieval(isolated_rag):
    with TestClient(app) as client:
        r_up = client.post(
            "/api/v1/macos/upload-db?folder=Research&tag=role_l4",
            files={
                "file": (
                    "zero_trust_paper.txt",
                    b"Kien truc Zero-Trust 4 tang tren MacBook Pro M4 Pro su dung Apple Secure Enclave ECDSA P-256 va nonce 90 giay.",
                    "text/plain",
                )
            },
        )
        assert r_up.status_code == 200
        assert r_up.json()["hybrid_rag"]["chunks_indexed"] >= 1

        r_q = client.post(
            "/api/v1/orchestrator/rag/query",
            json={"query": "Secure Enclave ECDSA P-256 nonce 90 giay", "top_k": 3},
        )
        assert r_q.status_code == 200
        data = r_q.json()
        assert len(data["results"]) >= 1
        assert data["results"][0]["doc_name"] == "zero_trust_paper.txt"
        assert "<untrusted_data" in data["context_block"]


def test_conversation_summarizer_compresses_old_turns_and_builds_context(isolated_rag):
    with TestClient(app) as client:
        sess = "sess_demo_1"
        for i in range(6):
            r = client.post(
                "/api/v1/orchestrator/memory/turn",
                json={
                    "session_id": sess,
                    "user_text": f"Cau hoi so {i+1} ve du an AI Workroom",
                    "assistant_text": f"Tra loi chi tiet cho luot {i+1}.",
                },
            )
            assert r.status_code == 200
        last = r.json()
        assert len(last["recent_turns"]) == 4
        assert "Cau hoi so 1" in last["summary"]
        assert "Cau hoi so 2" in last["summary"]

        ctx = client.post(
            "/api/v1/orchestrator/rag/context",
            json={"session_id": sess, "prompt": "Nhac lai noi dung luot 1", "include_rag": True},
        )
        assert ctx.status_code == 200
        c_data = ctx.json()
        assert c_data["has_summary"] is True
        assert c_data["recent_turn_count"] == 4
        assert "Tóm tắt hội thoại trước đó:" in c_data["prompt"]


def test_bge_m3_semantic_embedding_fallback_and_reindex(tmp_path: Path, monkeypatch):
    # 1. Start with offline hash-256 index
    rag = hybrid_rag.HybridRAGStore(db_path=tmp_path / "rag_bge.db", use_semantic_embed=False)
    r1 = rag.index_document(
        doc_name="quy_dinh_cong_tac.txt",
        folder="HR",
        text="Nhân viên đi công tác được thanh toán công tác phí và lưu trú tối đa 1,5 triệu/ngày.",
    )
    assert r1["embed_model"] == "hash-256"
    assert r1["embed_dim"] == 256

    # 2. Mock Ollama bge-m3:latest returning 1024-dim vectors where synonym query aligns with policy doc
    def _fake_bge(texts, *, model="bge-m3:latest", timeout=12.0):
        out = []
        for t in texts:
            low = t.lower()
            if "lưu trú" in low or "khách sạn" in low:
                vec = [1.0, 0.0] + [0.0] * 1022
            else:
                vec = [0.0, 1.0] + [0.0] * 1022
            out.append(vec)
        return out

    monkeypatch.setattr(hybrid_rag, "_embed_texts_ollama", _fake_bge)
    rag.use_semantic_embed = True

    # Upgrade legacy hash-256 chunk via reindex_all_embeddings
    reidx = rag.reindex_all_embeddings()
    assert reidx["ok"] is True
    assert reidx["upgraded"] == 1
    assert reidx["embed_model"] == "bge-m3:latest"

    # Index a distractor doc directly with bge-m3
    r2 = rag.index_document(
        doc_name="quy_dinh_may_in.txt",
        folder="IT",
        text="Hướng dẫn thay mực máy in văn phòng tầng 3.",
    )
    assert r2["embed_model"] == "bge-m3:latest"
    assert r2["embed_dim"] == 1024

    # Query with Vietnamese synonyms (zero overlapping keywords!)
    res = rag.query("Đi gặp khách ở tỉnh công ty hỗ trợ tiền khách sạn bao nhiêu?", top_k=2)
    assert res["embed_model"] == "bge-m3:latest"
    assert len(res["results"]) >= 1
    assert res["results"][0]["doc_name"] == "quy_dinh_cong_tac.txt"
    assert res["results"][0]["vec_similarity"] > 0.9

    # 3. Graceful fallback when Ollama is unreachable
    monkeypatch.setattr(hybrid_rag, "_embed_texts_ollama", lambda texts, **kw: None)
    r3 = rag.index_document(doc_name="fallback.txt", folder="IT", text="Du lieu offline")
    assert r3["embed_model"] == "hash-256"
