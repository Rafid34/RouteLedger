from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.ledger import Ledger
from app.main import create_app
from app.providers import Completion, CountingFake, Usage


def test_receipt_and_costs_survive_restart(tmp_path, monkeypatch):
    path = tmp_path / "ledger.sqlite3"
    monkeypatch.setenv("ROUTELEDGER_DB_PATH", str(path))
    provider = CountingFake()
    marker = "private_fixture"
    body = {"model": "auto", "messages": [{"role": "user", "content": marker}]}
    with TestClient(create_app(provider)) as client:
        response = client.post("/v1/chat/completions", json=body,
                               headers={"Authorization": "Bearer " + marker})
        assert response.status_code == 200
        params = {"request_id": response.headers["x-request-id"]}
    with TestClient(create_app(provider)) as restarted:
        receipt = restarted.get("/v1/router/explain", params=params).json()
        report = restarted.get("/v1/costs").json()
        assert restarted.get("/v1/router/explain", params={"request_id": "unknown"}).status_code == 404
    attempt, = receipt["attempts"]
    assert receipt["selected"] == receipt["served"] == attempt["tier"] == "economy"
    assert receipt["status"] == "succeeded"
    assert attempt["sequence"] == 1
    assert attempt["pricing_version"] and attempt["token_source"] == "simulated"
    assert Decimal(attempt["settled_usd"]) == Decimal(report["settled_usd"]) == Decimal("0.0000022")
    assert report["estimated_usd"] == attempt["estimated_usd"]
    assert Decimal(report["outstanding_usd"]) == 0
    assert provider.calls == 1
    assert marker.encode() not in path.read_bytes()


def test_exact_settlement_applied_once(tmp_path):
    class StandardFixture:
        async def complete(self, tier, input_tokens, output_limit):
            assert (tier, input_tokens, output_limit) == ("standard", 1210, 240)
            return Completion(tier, "synthetic", Usage(input_tokens, output_limit))

    content = "Explain this function def add():".ljust(4824, " ")
    with TestClient(create_app(StandardFixture())) as client:
        response = client.post("/v1/chat/completions", json={
            "model": "auto", "messages": [{"role": "user", "content": content}],
            "max_completion_tokens": 240,
        })
        assert response.status_code == 200
        request_id = response.headers["x-request-id"]
        ledger = Ledger(tmp_path / "ledger.sqlite3")
        with pytest.raises(ValueError, match="already finalized"):
            ledger.finish(request_id, 1, 1, served="standard", usage=Usage(1210, 240))
        report = client.get("/v1/costs").json()
        assert report["attempts"] == 1
        assert Decimal(report["settled_usd"]) == Decimal("0.00193")


@pytest.mark.parametrize(("cap", "calls"), [("0.000002199", 0), ("0.000002200", 1)])
def test_server_cap_boundary(monkeypatch, cap, calls):
    monkeypatch.setenv("ROUTELEDGER_CAP_USD", cap)
    provider = CountingFake()
    with TestClient(create_app(provider)) as client:
        response = client.post("/v1/chat/completions", json={
            "model": "auto", "messages": [{"role": "user", "content": "private_fixture"}],
            "max_completion_tokens": 1,
        })
        receipt = client.get("/v1/router/explain", params={"request_id": response.headers["x-request-id"]}).json()
        assert response.status_code == (200 if calls else 503)
        assert provider.calls == len(receipt["attempts"]) == calls
        assert Decimal(receipt["cap_usd"]) == Decimal(cap)
        if not calls:
            assert receipt["status"] == "denied"
            assert receipt["decision"]["excluded"]["economy"] == ["budget"]
            report = client.get("/v1/costs").json()
            assert report["requests"] == 1 and report["attempts"] == 0
            assert Decimal(report["outstanding_usd"]) == Decimal(report["settled_usd"]) == 0
