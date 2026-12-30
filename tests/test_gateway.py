"""Run with python -m pytest -q from the repository root."""

import json
import logging
from uuid import UUID, uuid4

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app.main import MAX_BYTES, create_app
from app.providers import Completion, CountingFake

pytestmark = pytest.mark.anyio
CHAT = "/v1/chat/completions"
VALID = {"model": "auto", "messages": [{"role": "user", "content": "What is a cache?"}]}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def provider():
    return CountingFake()


@pytest.fixture
async def client(provider):
    async with LifespanManager(create_app(provider)) as manager:
        async with AsyncClient(
            transport=ASGITransport(app=manager.app), base_url="http://test"
        ) as session:
            yield session


async def test_readiness_tracks_startup_and_shutdown():
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get("/health")).json() == {"status": "ok"}
        assert (await c.get("/ready")).status_code == 503
        async with LifespanManager(app):
            response = await c.get("/ready")
            assert response.status_code == 200
            assert response.json() == {"status": "ready"}
        assert (await c.get("/ready")).status_code == 503


async def test_routed_completion_and_unique_ids(client, provider):
    correlation = uuid4()
    headers = {"X-Correlation-ID": str(correlation)}
    a = await client.post(CHAT, json=VALID, headers=headers)
    b = await client.post(CHAT, json=VALID, headers=headers)
    assert a.status_code == b.status_code == 200
    assert a.headers["x-request-id"] != b.headers["x-request-id"]
    assert a.headers["x-correlation-id"] == b.headers["x-correlation-id"] == correlation.hex
    body = a.json()
    assert body["object"] == "chat.completion"
    assert body["id"] == "chatcmpl-" + a.headers["x-request-id"]
    assert body["model"] == "economy"
    assert body["choices"][0]["message"] == {"role": "assistant", "content": "OK"}
    assert body["usage_source"] == "simulated"
    assert body["usage"] == {"prompt_tokens": 8, "completion_tokens": 1, "total_tokens": 9}
    assert provider.calls == 2


@pytest.mark.parametrize(("content", "tier"), [
    ("Explain def add(a, b)", "standard"),
    ("Prove the claim", "premium"),
])
async def test_chat_tiers(client, provider, content, tier):
    chat = VALID | {"messages": [{"role": "user", "content": content}]}
    preview = await client.post("/v1/router/preview", json={"chat": chat})
    assert preview.json()["selected"] == tier
    assert provider.calls == 0
    result = await client.post(CHAT, json=chat)
    assert result.json()["model"] == tier
    assert provider.calls == 1


async def test_denial_before_dispatch(client, provider):
    chat = VALID | {"messages": [{"role": "user", "content": "Prove " + "x" * 15990}],
                    "max_completion_tokens": 1024}
    result = await client.post(CHAT, json=chat)
    assert result.status_code == 503
    assert result.json()["error"]["code"] == "no_eligible_model"
    assert provider.calls == 0


@pytest.mark.parametrize(("failure", "status", "code"), [
    (TimeoutError, 504, "provider_timeout"),
    (RuntimeError, 502, "provider_error"),
    (None, 502, "missing_usage"),
])
async def test_provider_error_once(client, provider, monkeypatch, caplog, failure, status, code):
    calls = []

    async def fail(tier, input_tokens, output_limit):
        calls.append(tier)
        if failure:
            raise failure("private_exception_marker")
        return Completion(tier, "private_exception_marker", None)

    monkeypatch.setattr(provider, "complete", fail)
    result = await client.post(CHAT, json=VALID)
    assert calls == ["economy"]
    assert result.status_code == status
    assert result.json()["error"]["code"] == code
    assert "private_exception_marker" not in result.text + caplog.text
    assert "usage" not in result.json()
    assert UUID(result.headers["x-request-id"]).version == 4
    receipt = (await client.get("/v1/router/explain", params={
        "request_id": result.headers["x-request-id"]
    })).json()
    attempt, = receipt["attempts"]
    assert attempt["error_code"] == code and attempt["status"] == "unresolved"
    assert attempt["settled_usd"] is None and attempt["prompt_tokens"] is None
    report = (await client.get("/v1/costs")).json()
    assert report["pending_attempts"] == 1
    assert report["outstanding_usd"] == attempt["maximum_usd"] == "0.000078400"
    assert "private_exception_marker" not in json.dumps(receipt)


@pytest.mark.parametrize("change", [
    {"messages": []},
    {"messages": [{"role": "user", "content": " "}]},
    {"messages": [{"role": "tool", "content": "tool"}]},
    {"messages": [{"role": "user", "content": "a" * 16_001}]},
    {"model": "premium"},
    {"stream": True},
    {"max_completion_tokens": 0},
    {"max_completion_tokens": 1025},
    {"max_completion_tokens": "50"},
    {"provider_url": "invalid"},
    {"budget_usd": "100"},
    {"unavailable": ["economy"]},
    {"deadline_ms": 60000},
    {"min_tier": "premium"},
])
async def test_invalid_request(client, provider, change):
    result = await client.post(CHAT, json=VALID | change)
    assert result.status_code == 400
    assert result.json()["error"]["code"] == "invalid_request"
    assert UUID(result.headers["x-request-id"]).version == 4
    assert provider.calls == 0


async def test_bangla_text_and_explicit_limits(client):
    body = {
        "model": "auto", "stream": False, "max_completion_tokens": 1,
        "messages": [{"role": "user", "content": "বাংলাদেশের রাজধানী কী?"}],
    }
    assert (await client.post(CHAT, json=body)).status_code == 200


async def test_unsafe_input_is_absent_from_result_and_logs(client, caplog):
    secret = "sensitive_marker_never_log"
    with caplog.at_level(logging.INFO, logger="routeledger"):
        for role in ("user", "invalid"):
            response = await client.post(
                CHAT, json={"model": "auto", "messages": [{"role": role, "content": secret}]},
                headers={"Authorization": "Bearer " + secret, "X-Correlation-ID": secret},
            )
            assert response.headers["x-correlation-id"] == response.headers["x-request-id"]
            assert secret not in response.text
    logs = [json.loads(r.message) for r in caplog.records if r.name == "routeledger"]
    assert [row["status"] for row in logs] == [200, 400]
    assert secret not in caplog.text


async def test_json_and_size_guards(client):
    headers = {"Content-Type": "application/json"}
    assert (await client.post(CHAT, content="hello")).status_code == 415
    assert (await client.post(CHAT, headers=headers, content=b"{")).status_code == 400
    big = await client.post(CHAT, headers=headers, content=b"x" * (MAX_BYTES + 1))
    assert big.status_code == 413

    async def chunks():
        yield b"{}"

    result = await client.post(CHAT, headers=headers, content=chunks())
    assert result.status_code == 411


async def test_paid_mode_cannot_be_enabled(monkeypatch):
    monkeypatch.setenv("ROUTELEDGER_MODE", "paid")
    with pytest.raises(RuntimeError, match="only supports"):
        async with LifespanManager(create_app()):
            pytest.fail("Paid mode unexpectedly started")
