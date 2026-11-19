"""Comprehensive tests for Phases 1–6 against a fake Ollama (httpx MockTransport)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import importlib
    import app.config as cfg
    importlib.reload(cfg)
    import app.api.legacy, app.api.v1, app.main  # noqa: E401
    for m in (app.api.legacy, app.api.v1, app.main):
        importlib.reload(m)

    loaded_models: list[dict] = []

    def handler(req: httpx.Request):
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.16"})
        if req.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "nemotron-3.5-lightning:latest", "size": 19_000_000_000, "details": {"quantization_level": "nvfp4", "parameter_size": "32.9B", "family": "nemotron_h"}},
                        {"name": "deepseek-r1:32b", "size": 19_000_000_000, "details": {"quantization_level": "Q4_K_M", "parameter_size": "32.8B", "family": "qwen2"}},
                        {"name": "gemma3:27b", "size": 17_000_000_000, "details": {"quantization_level": "Q4_K_M", "parameter_size": "27.0B", "family": "gemma3"}},
                        {"name": "qwen3-coder:30b", "size": 18_000_000_000, "details": {"quantization_level": "Q4_K_M", "parameter_size": "30.5B", "family": "qwen3moe"}},
                        {"name": "qwen3:14b", "size": 9_300_000_000, "details": {"quantization_level": "Q4_K_M", "parameter_size": "14.8B", "family": "qwen3"}},
                        {"name": "bge-m3:latest", "size": 1_200_000_000, "details": {"quantization_level": "F16", "parameter_size": "567M", "family": "bert"}},
                    ]
                },
            )
        if req.url.path == "/api/ps":
            return httpx.Response(200, json={"models": loaded_models})
        if req.url.path == "/api/show":
            body = json.loads(req.content)
            return httpx.Response(
                200,
                json={
                    "model_info": {"general.architecture": "qwen3", "qwen3.context_length": 40960},
                    "capabilities": ["completion", "tools"],
                    "details": {"quantization_level": "Q4_K_M", "parameter_size": "14.8B", "family": "qwen3"},
                },
            )
        if req.url.path == "/api/generate":
            body = json.loads(req.content)
            m = body["model"]
            if body.get("keep_alive") == 0:
                loaded_models[:] = [x for x in loaded_models if x["name"] != m]
            else:
                if not any(x["name"] == m for x in loaded_models):
                    loaded_models.append({"name": m, "size_vram": 9_000_000_000, "context_length": 16384})
            return httpx.Response(200, json={"done": True})
        if req.url.path == "/api/embed":
            body = json.loads(req.content)
            inputs = body["input"]
            vecs = []
            for text in inputs:
                v = [0.0] * 16
                for idx, ch in enumerate(text.lower()[:64]):
                    v[idx % 16] += (ord(ch) % 13) / 13.0
                norm = sum(x * x for x in v) ** 0.5 or 1.0
                vecs.append([x / norm for x in v])
            return httpx.Response(200, json={"embeddings": vecs})
        if req.url.path == "/api/chat":
            body = json.loads(req.content)
            if body["model"] == "missing:tag":
                return httpx.Response(404, json={"error": "model not found"})
            if not body["stream"]:
                return httpx.Response(200, json={"message": {"content": f"pong ({body['model']})"}, "done": True})
            lines = [
                {"message": {"content": "Xin "}},
                {"message": {"content": "chào"}},
                {"done": True, "done_reason": "stop", "eval_count": 2, "eval_duration": 1_000_000_000},
            ]
            return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines))
        return httpx.Response(404)

    with TestClient(app.main.app) as c:
        c.app.state.ollama.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        yield c


def test_frontend_served_unchanged(client):
    from app.config import FRONTEND_DIR
    r = client.get("/")
    assert r.status_code == 200 and r.content == (FRONTEND_DIR / "index.html").read_bytes()
    assert client.get("/workroom.js").status_code == 200


def test_static_blocks_secrets_and_traversal(client):
    for p in ["/server.mjs", "/.workroom-server.log", "/keychain-gemini-read.swift", "/..%2F..%2Fetc%2Fpasswd"]:
        assert client.get(p).status_code == 404


def test_foreign_origin_rejected(client):
    assert client.get("/api/v1/health", headers={"origin": "http://evil.com"}).status_code == 403


def test_v1_health(client):
    d = client.get("/api/v1/health").json()
    assert d["providers"]["ollama"] == "reachable" and d["database"] == "ok"


def test_legacy_health_and_run(client):
    d = client.get("/api/health").json()
    assert d["ollama"]["connected"] and "qwen3:14b" in d["ollama"]["models"]
    r = client.post("/api/run", json={"provider": "ollama", "model": "qwen3:14b", "prompt": "ping"})
    assert r.status_code == 200 and "pong" in r.json()["text"]


def test_model_registry_load_unload_pin_and_roles(client):
    reg = client.get("/api/v1/models").json()
    names = [m["name"] for m in reg["models"]]
    for tag in ("nemotron-3.5-lightning:latest", "deepseek-r1:32b", "gemma3:27b", "qwen3-coder:30b", "qwen3:14b"):
        assert tag in names
    assert client.post("/api/v1/models/load", json={"model": "qwen3:14b", "pin": True}).status_code == 200
    # Loading a second large model while qwen3:14b is pinned in conservative mode must return 409 MODEL_PINNED
    r_conflict = client.post("/api/v1/models/load", json={"model": "gemma3:27b"})
    assert r_conflict.status_code == 409
    # Unpin and switch safely
    client.post("/api/v1/models/pin", json={"model": "qwen3:14b", "pin": False})
    assert client.post("/api/v1/models/load", json={"model": "gemma3:27b"}).status_code == 200
    st = client.get("/api/v1/models/status").json()
    assert [m["name"] for m in st["loaded"]] == ["gemma3:27b"]
    # Roles update validation
    assert client.patch("/api/v1/models/roles", json={"chat": "nemotron-3.5-lightning:latest"}).status_code == 200
    assert client.patch("/api/v1/models/roles", json={"chat": "nonexistent:model"}).status_code == 400


def test_auto_router_and_stream_chat(client):
    # Coding prompt auto-routes to qwen3-coder:30b
    r = client.post("/api/v1/chat/completions", json={"message": "def foo(): fix this python traceback bug", "model": "auto", "stream": False})
    assert r.status_code == 200
    assert r.json()["model"] == "qwen3-coder:30b"

    with client.stream("POST", "/api/v1/chat/completions", json={"message": "hi", "model": "qwen3:14b"}) as r:
        body = "".join(r.iter_text())
    assert "event: message_start" in body and '"text": "Xin "' in body and "event: message_end" in body


def test_rag_ingest_search_and_chat_citations(client):
    md = b"# Kien truc M4 Pro\n\nMacBook Pro M4 Pro co 48GB Unified Memory va SSD 512GB.\n\n## Quy tac\nChi chay 1 LLM lon tai mot thoi diem."
    r = client.post("/api/v1/documents?sync=true", files={"file": ("spec.md", md, "text/markdown")})
    assert r.status_code == 201 and r.json()["status"] == "indexed"
    did = r.json()["id"]

    sr = client.post("/api/v1/search", json={"query": "Unified Memory 48GB"}).json()
    assert len(sr["items"]) >= 1 and sr["citations"][0]["filename"] == "spec.md"

    cr = client.post("/api/v1/chat/completions", json={"message": "Unified Memory bao nhieu GB?", "model": "qwen3:14b", "use_rag": True, "stream": False})
    assert cr.status_code == 200 and len(cr.json()["citations"]) >= 1

    assert client.delete(f"/api/v1/documents/{did}").status_code == 200


def test_coding_research_automation_agents_and_security(client, tmp_path):
    from pathlib import Path
    ws = Path.home() / "Project" / "Workroom" / "01_Workroom" / "docs"
    assert client.patch("/api/v1/settings", json={"workspaces": [str(ws)]}).status_code == 200

    # Read-only list_files works
    t1 = client.post("/api/v1/agents/coding/run", json={"action": "list_files"}).json()
    assert t1["status"] == "completed" and "INITIAL_AUDIT.md" in t1["result"]

    # Outside workspace is blocked
    t_out = client.post("/api/v1/agents/coding/run", json={"path": "/etc/passwd"}).json()
    assert t_out["status"] == "failed" and "outside the authorized workspace" in t_out["error"]

    # Secret file .env is blocked
    t_env = client.post("/api/v1/agents/coding/run", json={"path": ".env"}).json()
    assert t_env["status"] == "failed" and "sensitive/credential" in t_env["error"]

    # Patch proposal requires approval
    target_file = ws / "_agent_test_note.md"
    try:
        tp = client.post("/api/v1/agents/coding/run", json={"action": "propose_patch", "path": "_agent_test_note.md", "new_content": "hello world\n"}).json()
        assert tp["status"] == "awaiting_approval" and "+hello world" in tp["result"]
        assert not target_file.exists()
        approved = client.post(f"/api/v1/tasks/{tp['id']}/approve").json()
        assert approved["status"] == "completed" and target_file.read_text() == "hello world\n"
    finally:
        target_file.unlink(missing_ok=True)

    # Disallowed shell command is rejected
    t_cmd = client.post("/api/v1/agents/coding/run", json={"action": "run_command", "command": "rm -rf /"}).json()
    assert t_cmd["status"] == "failed" and "allowlist" in t_cmd["error"]

    # Research agent clearly states local-only mode
    tr = client.post("/api/v1/agents/research/run", json={"prompt": "Summarize system architecture"}).json()
    assert tr["status"] == "completed" and "Local Research Mode" in tr["result"]


def test_system_dashboard_and_diagnostics(client):
    assert client.get("/api/v1/system/memory").status_code == 200
    assert client.get("/api/v1/system/storage").status_code == 200
    m = client.get("/api/v1/system/metrics").json()
    assert "used_gb" in m["memory"] and "used_gb" in m["storage"] and "temperature" in m
    diag = client.get("/api/v1/system/diagnostics").json()
    assert diag["app_version"] == "1.0.0" and "memory" in diag


def test_tailscale_two_admin_policy(client, monkeypatch):
    import subprocess
    from app.core import tailscale_manager
    monkeypatch.setattr(tailscale_manager, "find_cli", lambda: None)
    st = client.get("/api/v1/tailscale/status").json()
    admins = {d["id"] for d in st["devices"] if d["is_admin"]}
    # Strictly only MacBook Pro M4 Pro and iPhone 16 Pro Max (n2dVtrEv6s11CNTRL) are admins
    assert admins == {"macbook-pro-m4-pro", "n2dVtrEv6s11CNTRL"}

    # MacBook Pro M4 Pro can toggle Tailscale ON/OFF
    r_mac = client.post("/api/v1/tailscale/toggle", json={"enabled": True, "caller_device_id": "macbook-pro-m4-pro"})
    assert r_mac.status_code == 200 and r_mac.json()["manual_state"] is True

    # iPhone 16 Pro Max can toggle Tailscale ON/OFF
    r_ip = client.post("/api/v1/tailscale/toggle", json={"enabled": False, "caller_device_id": "n2dVtrEv6s11CNTRL"})
    assert r_ip.status_code == 200 and r_ip.json()["manual_state"] is False

    # Other users (e.g., Thịnh, Huy) are strictly blocked (403 Forbidden) from toggling Tailscale
    r_mem = client.post("/api/v1/tailscale/toggle", json={"enabled": True, "caller_device_id": "nuz49r8KVR11CNTRL"})
    assert r_mem.status_code == 403

    # Non-admins are blocked from running automation agent (403 Forbidden)
    r_auto = client.post("/api/v1/agents/automation/run", json={"prompt": "test", "caller_device_id": "nuz49r8KVR11CNTRL"})
    assert r_auto.status_code == 403

    # Non-admins are blocked from providers other than Gemini and AI Local (Ollama)
    assert client.post("/api/run", json={"provider": "codex", "prompt": "hi", "caller_device_id": "nuz49r8KVR11CNTRL"}).status_code == 403
    assert client.post("/api/desktop/handoffs", json={"provider": "claude-desktop", "prompt": "hi", "caller_device_id": "nuz49r8KVR11CNTRL"}).status_code == 403

    # Admins retain full original access to all providers (e.g., claude-desktop handoff) and macOS remote control
    assert client.post("/api/desktop/handoffs", json={"provider": "claude-desktop", "prompt": "hi", "caller_device_id": "macbook-pro-m4-pro"}).status_code == 201
    assert client.get("/api/v1/macos/status?caller_device_id=n2dVtrEv6s11CNTRL").status_code == 200
    assert client.get("/api/v1/macos/status?caller_device_id=nuz49r8KVR11CNTRL").status_code == 403
