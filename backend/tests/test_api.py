"""Tests run against a fake Ollama (httpx MockTransport) so they never load real 20GB models."""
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

    def handler(req: httpx.Request):
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "test"})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:14b", "size": 1, "details": {}}]})
        if req.url.path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        if req.url.path == "/api/chat":
            body = json.loads(req.content)
            if body["model"] == "missing:tag":
                return httpx.Response(404, json={"error": "model not found"})
            if not body["stream"]:
                return httpx.Response(200, json={"message": {"content": "pong"}, "done": True})
            lines = [{"message": {"content": "Xin "}}, {"message": {"content": "chào"}},
                     {"done": True, "done_reason": "stop", "eval_count": 2, "eval_duration": 1_000_000_000}]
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


def test_legacy_health_lists_models(client):
    d = client.get("/api/health").json()
    assert d["ollama"]["connected"] and d["ollama"]["models"] == ["qwen3:14b"]


def test_legacy_run_ollama(client):
    r = client.post("/api/run", json={"provider": "ollama", "model": "qwen3:14b", "prompt": "ping"})
    assert r.status_code == 200 and r.json()["text"] == "pong"


def test_legacy_run_validation(client):
    assert client.post("/api/run", json={"provider": "ollama", "prompt": ""}).status_code == 400
    assert client.post("/api/run", json={"provider": "x", "prompt": "a"}).status_code == 400


def test_stream_chat_persists_conversation(client):
    with client.stream("POST", "/api/v1/chat/completions", json={"message": "hi", "model": "qwen3:14b"}) as r:
        body = "".join(r.iter_text())
    assert "event: message_start" in body and '"text": "Xin "' in body and "event: message_end" in body
    cid = json.loads(body.split("data: ", 1)[1].split("\n")[0])["conversation_id"]
    conv = client.get(f"/api/v1/conversations/{cid}").json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["messages"][1]["content"] == "Xin chào"


def test_stream_provider_error_event(client):
    with client.stream("POST", "/api/v1/chat/completions", json={"message": "hi", "model": "missing:tag"}) as r:
        body = "".join(r.iter_text())
    assert "event: error" in body and "model not found" in body


def test_auto_and_rag_not_faked(client):
    assert client.post("/api/v1/chat/completions", json={"message": "a", "model": "auto"}).status_code == 400
    assert client.post("/api/v1/chat/completions", json={"message": "a", "model": "x", "use_rag": True}).status_code == 400


def test_conversation_crud(client):
    c = client.post("/api/v1/conversations", json={"title": "t"}).json()
    assert client.patch(f"/api/v1/conversations/{c['id']}", json={"title": "t2"}).status_code == 200
    assert client.get("/api/v1/conversations", params={"q": "t2"}).json()["items"][0]["id"] == c["id"]
    assert client.delete(f"/api/v1/conversations/{c['id']}").status_code == 200
    assert client.get(f"/api/v1/conversations/{c['id']}").status_code == 404


def test_queue_limit():
    import asyncio
    from app.core.queue import GenerationQueue
    from app.providers.ollama_provider import ProviderError

    async def go():
        q = GenerationQueue(1, 2)
        hold = asyncio.Event()

        async def job():
            async with q.slot():
                await hold.wait()
        tasks = [asyncio.create_task(job()) for _ in range(3)]
        await asyncio.sleep(0.01)
        with pytest.raises(ProviderError):
            async with q.slot():
                pass
        hold.set()
        await asyncio.gather(*tasks)
    asyncio.run(go())
