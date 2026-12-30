from decimal import Decimal

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.routing import Preview, decide, score_tier

CODE = "Explain this Python function. def add(a, b): return a + b"


def payload(text):
    return {"model": "auto", "messages": [{"role": "user", "content": text}]}


def route(text, **limits):
    return decide(Preview(chat=payload(text), **limits))


@pytest.mark.parametrize("number,tier", [
    (29, "economy"), (30, "standard"), (69, "standard"), (70, "premium"),
])
def test_thresholds(number, tier):
    assert score_tier(number) == tier


@pytest.mark.parametrize("prompt,tier", [
    ("What is a CPU?", "economy"),
    ("বাংলাদেশের রাজধানীর নাম কী?", "economy"),
    (CODE, "standard"),
    ("Prove that two odd numbers add up to an even number.", "premium"),
    ("Debug a race between threads.", "premium"),
])
def test_selection(prompt, tier):
    assert route(prompt)["selected"] == tier


def test_deadline_never_weakens_quality():
    plan = route(CODE, deadline_ms=900)
    assert plan["selected"] is None
    assert "quality_floor" in plan["excluded"]["economy"]
    assert "deadline" in plan["excluded"]["standard"]
    just_short = route(CODE, deadline_ms=949)
    assert just_short["selected"] is None
    assert "deadline" in just_short["excluded"]["standard"]
    assert route(CODE, deadline_ms=950)["selected"] == "standard"


def test_available_alternative():
    assert route(CODE, unavailable=["standard"])["selected"] == "premium"
    assert route("Prove that 2 is prime.", unavailable=["premium"])["selected"] is None


def test_budget_uses_max_output():
    plan = route(CODE)
    expected = Decimal(plan["estimated_usd"])
    bound = Decimal(plan["simulated_hold_usd"])
    assert expected < bound
    assert route(CODE, budget_usd=expected)["selected"] is None
    assert route(CODE, budget_usd=bound)["selected"] == "standard"


def test_no_silent_downgrade_when_explicit_floor_is_set():
    assert route("Hello", min_tier="premium")["selected"] == "premium"
    assert route("Hello", min_tier="premium", budget_usd="0")["selected"] is None


@pytest.mark.anyio
async def test_optional_preview_endpoint():
    async with LifespanManager(create_app()) as manager:
        async with AsyncClient(transport=ASGITransport(app=manager.app), base_url="http://test") as c:
            body = {"chat": payload(CODE)}
            r = await c.post("/v1/router/preview", json=body)
            assert r.status_code == 200
            assert r.json()["selected"] == "standard"
            assert "x-request-id" in r.headers
            assert CODE not in r.text
            bad = await c.post("/v1/router/preview", json=body | {"budget_usd": "-1"})
            assert bad.status_code == 400
