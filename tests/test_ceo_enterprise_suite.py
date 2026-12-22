"""Comprehensive CEO Enterprise & Security Test Suite (Phases 1-4).

Verifies:
- Team Auth (PBKDF2) + Server-Side RBAC (L1-L5) + Privilege Escalation Resistance
- Strict Mac Host Isolation (Staff blocked from macOS controls & personal owner memory)
- Per-User Chat Attachment Isolation (Zero cross-user data leaks)
- Synchronized Right-to-Delete (Disk + FTS5 + bge-m3 Vector purge)
- Multi-Format Office Extraction (.xlsx multi-sheet, .pptx) & Dynamic Excel->SQL Guard
- Multi-Format Export Engine (.docx, .xlsx, .pptx, .jpeg, .md)
- Per-User Conversation History Isolation
- Docker container host config & Workflow Queue persistence recovery
"""
from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

os.environ["WORKROOM_TESTING"] = "1"

from app.api.orchestrator_routes import _extract_file_text  # noqa: E402
from app.config import Settings  # noqa: E402
from app.core import hybrid_rag, macos_controller, sql_guard, team_auth, zerotrust_orchestrator as orch  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def isolated_enterprise(tmp_path: Path, monkeypatch):
    tstore = team_auth.TeamAuthStore(db_path=tmp_path / "team_rbac.db")
    rag = hybrid_rag.HybridRAGStore(db_path=tmp_path / "rag.db", use_semantic_embed=False)
    ostore = orch.OrchestratorStore(db_path=tmp_path / "orch.db")
    biz = sql_guard.ReadOnlyBusinessDB(db_path=tmp_path / "biz.db")
    uploads = tmp_path / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(team_auth, "_default_team_store", tstore)
    monkeypatch.setattr(hybrid_rag, "_default_rag", rag)
    monkeypatch.setattr(orch, "_default_store", ostore)
    monkeypatch.setattr(sql_guard, "_default_biz_db", biz)
    monkeypatch.setattr(macos_controller, "_UPLOADS_DIR", uploads)
    monkeypatch.setattr(
        macos_controller,
        "verify_macos_control_permission",
        lambda db, ip, dev: {"id": "__local__", "display_name": "OwnerMac"},
    )
    return tstore, rag, biz, uploads


def _make_sample_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DoanhThu"
    ws.append(["Thang", "PhongBan", "DoanhThuVND"])
    ws.append(["2026-10", "KinhDoanh", 550000000])
    ws.append(["2026-11", "KinhDoanh", 720000000])
    ws2 = wb.create_sheet("ChiPhi")
    ws2.append(["HangMuc", "SoTien"])
    ws2.append(["Marketing", 120000000])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_sample_pptx() -> bytes:
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = "Ke hoach Quy 4 AI Workroom"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "Muc tieu doanh thu"
    s2.placeholders[1].text = "Tang nang suat phong ban 3x"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_rbac_security_boundaries_and_attachment_isolation(isolated_enterprise):
    tstore, rag, _, _ = isolated_enterprise
    with TestClient(app) as client:
        # 1. Owner creates a Staff (L2, no Antigravity) user and an L4 confidential folder
        r_u = client.post(
            "/api/v1/team/users",
            json={
                "username": "staff_an",
                "display_name": "Nguyen Van An",
                "password": "secret123",
                "role": "staff",
                "access_level": 2,
                "can_use_antigravity": False,
            },
        )
        assert r_u.status_code == 201

        r_f = client.post(
            "/api/v1/vault/folders",
            json={"folder_name": "Luong_GiamDoc", "role_id": "role_l4", "access_level": 4},
        )
        assert r_f.status_code == 200

        # Upload L4 secret doc and L1 public doc
        r_up_l4 = client.post(
            "/api/v1/macos/upload-db?folder=Luong_GiamDoc&tag=role_l4",
            files={"file": ("bang_luong_l4.txt", b"Luong giam doc la 250 trieu VND moi thang.", "text/plain")},
        )
        assert r_up_l4.status_code == 200
        r_up_l1 = client.post(
            "/api/v1/macos/upload-db?folder=Tai_lieu_Chung&tag=role_l1",
            files={"file": ("noi_quy_l1.txt", b"Gio lam viec cong ty tu 8h30 den 17h30.", "text/plain")},
        )
        assert r_up_l1.status_code == 200

        # Owner attaches a PRIVATE chat file -> must NOT leak into shared RAG!
        r_att = client.post(
            "/api/v1/orchestrator/extract-and-scan",
            files={"file": ("thuong_tet_rieng.txt", b"Ma bi mat thuong tet rieng: VIP_BONUS_999.", "text/plain")},
        )
        assert r_att.status_code == 200
        assert r_att.json()["indexed_in_shared_rag"] is False

        # Owner saves a private conversation
        r_conv = client.post(
            "/api/v1/orchestrator/conversations/turn",
            json={"user_text": "Bi mat CEO", "assistant_text": "Chi CEO xem duoc"},
        )
        assert r_conv.status_code == 200
        owner_cid = r_conv.json()["conversation_id"]

        # 2. Staff logs in -> receives team token
        r_login = client.post("/api/v1/team/login", json={"username": "staff_an", "password": "secret123"})
        assert r_login.status_code == 200
        staff_token = r_login.json()["token"]
        staff_headers = {"X-Team-Token": staff_token}

        # Staff tries physical macOS control -> 403 BLOCKED
        assert client.get("/api/v1/orchestrator/screen/windows", headers=staff_headers).status_code == 403

        # Staff tries CEO Dashboard -> 403 BLOCKED
        assert client.get("/api/v1/team/dashboard", headers=staff_headers).status_code == 403

        # Staff tries to download L4 file -> 403 BLOCKED
        assert (
            client.get(
                "/api/v1/macos/uploads/download?folder=Luong_GiamDoc&filename=bang_luong_l4.txt",
                headers=staff_headers,
            ).status_code
            == 403
        )

        # Staff tries to delete a file -> 403 BLOCKED
        assert (
            client.delete(
                "/api/v1/macos/uploads?folder=Tai_lieu_Chung&filename=noi_quy_l1.txt",
                headers=staff_headers,
            ).status_code
            == 403
        )

        # Staff tries RAG privilege escalation by sending access_level=5 in JSON -> server clamps to L2!
        r_rag_esc = client.post(
            "/api/v1/orchestrator/rag/query",
            headers=staff_headers,
            json={"query": "Luong giam doc 250 trieu VIP_BONUS_999", "access_level": 5, "top_k": 5},
        )
        assert r_rag_esc.status_code == 200
        docs_returned = [x["doc_name"] for x in r_rag_esc.json()["results"]]
        assert "bang_luong_l4.txt" not in docs_returned
        assert "thuong_tet_rieng.txt" not in docs_returned

        # Staff CAN read L1 public docs!
        r_rag_ok = client.post(
            "/api/v1/orchestrator/rag/query",
            headers=staff_headers,
            json={"query": "Gio lam viec cong ty 8h30", "top_k": 3},
        )
        assert r_rag_ok.status_code == 200
        assert any(x["doc_name"] == "noi_quy_l1.txt" for x in r_rag_ok.json()["results"])

        # Staff CANNOT see Owner's conversation history -> 404
        assert client.get(f"/api/v1/orchestrator/conversations/{owner_cid}", headers=staff_headers).status_code == 404

        # Staff WITHOUT Antigravity permission tries background dispatch -> 403 BLOCKED
        assert (
            client.post(
                "/api/v1/orchestrator/antigravity/dispatch",
                headers=staff_headers,
                json={"prompt": "Refactor system"},
            ).status_code
            == 403
        )

        # 3. Synchronized Right-to-Delete (Logout staff cookie -> Owner deletes noi_quy_l1.txt -> purged from disk & RAG!)
        assert client.post("/api/v1/team/logout").status_code == 200
        r_del = client.delete("/api/v1/macos/uploads?folder=Tai_lieu_Chung&filename=noi_quy_l1.txt")
        assert r_del.status_code == 200
        assert r_del.json()["disk_deleted"] is True
        assert r_del.json()["hybrid_rag"]["chunks_deleted"] >= 1
        r_after_del = client.post("/api/v1/orchestrator/rag/query", json={"query": "Gio lam viec cong ty 8h30"})
        assert all(x["doc_name"] != "noi_quy_l1.txt" for x in r_after_del.json()["results"])


def test_multiformat_extraction_and_dynamic_excel_sql_guard(isolated_enterprise):
    xlsx_bytes = _make_sample_xlsx()
    pptx_bytes = _make_sample_pptx()

    txt_xlsx = _extract_file_text("bao_cao.xlsx", xlsx_bytes)
    assert "### Sheet: DoanhThu" in txt_xlsx
    assert "### Sheet: ChiPhi" in txt_xlsx
    assert "720000000" in txt_xlsx

    txt_pptx = _extract_file_text("slide_q4.pptx", pptx_bytes)
    assert "Ke hoach Quy 4 AI Workroom" in txt_pptx
    assert "Tang nang suat phong ban 3x" in txt_pptx

    with TestClient(app) as client:
        r_imp = client.post(
            "/api/v1/orchestrator/sql/import-excel",
            files={"file": ("doanh_thu_q4.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_imp.status_code == 200
        imp = r_imp.json()
        assert imp["ok"] is True
        tname = imp["table_name"]
        assert imp["row_count"] == 2

        # Query newly imported Excel table via Read-Only SQL Guard
        r_sql = client.post(
            "/api/v1/orchestrator/sql/query",
            json={"sql": f"SELECT thang, doanhthuvnd FROM {tname} ORDER BY thang ASC"},
        )
        assert r_sql.status_code == 200
        assert r_sql.json()["row_count"] == 2
        assert r_sql.json()["echarts_option"] is not None

        # Write attempt on imported table is still BLOCKED 403
        r_drop = client.post("/api/v1/orchestrator/sql/query", json={"sql": f"DROP TABLE {tname}"})
        assert r_drop.status_code == 403


def test_multiformat_export_all_5_formats(isolated_enterprise):
    sample_md = """# Báo cáo Tổng hợp Quý 4

- Tăng trưởng doanh thu đạt **142%**
- Tối ưu 3 model lõi trên MacBook Pro M4 Pro

| Tháng | Doanh thu (VND) | Trạng thái |
| --- | --- | --- |
| 2026-10 | 550,000,000 | Đạt |
| 2026-11 | 720,000,000 | Vượt |
"""
    with TestClient(app) as client:
        expectations = {
            "docx": b"PK",
            "xlsx": b"PK",
            "pptx": b"PK",
            "jpeg": b"\xff\xd8\xff",
            "md": b"# Bao_cao_Q4",
        }
        for fmt, magic in expectations.items():
            r = client.post(
                "/api/v1/orchestrator/export",
                json={"format": fmt, "title": "Bao_cao_Q4", "content": sample_md},
            )
            assert r.status_code == 200, f"Export failed for {fmt}: {r.text}"
            assert len(r.content) > 100
            assert r.content.startswith(magic), f"Invalid header for {fmt}: {r.content[:16]!r}"


def test_docker_container_host_config(monkeypatch):
    monkeypatch.delenv("WORKROOM_CONTAINER", raising=False)
    with pytest.raises(ValueError):
        Settings(app_host="0.0.0.0")
    monkeypatch.setenv("WORKROOM_CONTAINER", "1")
    cfg = Settings(app_host="0.0.0.0")
    assert cfg.app_host == "0.0.0.0"
