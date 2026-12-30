from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from app.main import create_app
from app.providers import Completion, UnbilledRejection, Usage


class RejectFirst:
    def __init__(self, second_failure=None):
        self.tiers = []
        self.second_failure = second_failure
        self.clock = 0.0
        self.delay = 0.0

    async def complete(self, tier, input_tokens, output_limit):
        self.tiers.append(tier)
        if len(self.tiers) == 1:
            self.clock += self.delay
            raise UnbilledRejection("private_marker")
        if self.second_failure:
            raise self.second_failure
        return Completion(tier, "OK", Usage(input_tokens, 1))


def submit(client, question="Design a table"):
    response = client.post("/v1/chat/completions", json={
        "model": "auto", "messages": [{"role": "user", "content": question}],
        "max_completion_tokens": 1,
    })
    receipt = client.get("/v1/router/explain", params={"request_id": response.headers["x-request-id"]})
    return response, receipt.json(), client.get("/v1/costs").json()


def test_successful_fallback_and_metrics(monkeypatch):
    monkeypatch.setenv("ROUTELEDGER_CAP_USD", "0.000044000")
    provider = RejectFirst()
    with TestClient(create_app(provider)) as client:
        response, receipt, costs = submit(client)
        scrape = client.get("/metrics")
    first, second = receipt["attempts"]
    assert response.status_code == 200
    assert provider.tiers == ["standard", "premium"]
    assert receipt["selected"] == first["tier"] == "standard"
    assert receipt["served"] == second["tier"] == response.json()["model"] == "premium"
    assert receipt["status"] == "succeeded"
    assert (first["sequence"], first["status"], first["settled_usd"]) == (1, "unbilled", "0.000000000")
    assert (second["sequence"], second["status"], second["settled_usd"]) == (2, "settled", "0.000044000")
    assert costs["requests"] == 1 and costs["attempts"] == 2
    assert costs["pending_attempts"] == 0 and Decimal(costs["outstanding_usd"]) == 0
    assert costs["settled_usd"] == second["settled_usd"]
    assert scrape.is_success and scrape.headers["content-type"].startswith("text/plain")
    assert all(marker not in scrape.text for marker in ("Design a table", "private_marker", receipt["request_id"]))
    samples = {}
    for family in text_string_to_metric_families(scrape.text):
        for sample in family.samples:
            assert sample.labels.keys() <= {"status", "tier", "direction", "le"}
            samples[sample.name, tuple(sample.labels.values())] = sample.value
    for name, labels, value in [
        ("requests_total", ("200",), 1), ("attempts_total", ("standard",), 1),
        ("attempts_total", ("premium",), 1), ("fallbacks_total", (), 1),
        ("tokens_total", ("input",), 8), ("tokens_total", ("output",), 1),
        ("cost_nano_usd_total", (), 44000), ("chat_duration_seconds_count", (), 1),
    ]:
        assert samples["routeledger_" + name, labels] == value


@pytest.mark.parametrize(("question", "cap", "delay", "excluded", "reason"), [
    ("Design a table", "0.000043999", 0, "premium", "budget"),
    ("Design a table", "0.02", 0.401, "premium", "deadline"),
    ("Design a table", "0.02", 2.5, "premium", "deadline"),
    ("Prove it", "0.02", 0, "standard", "quality_floor"),
])
def test_fallback_ineligible(monkeypatch, question, cap, delay, excluded, reason):
    provider = RejectFirst()
    provider.delay = delay
    monkeypatch.setattr("app.main.perf_counter", lambda: provider.clock)
    monkeypatch.setenv("ROUTELEDGER_CAP_USD", cap)
    with TestClient(create_app(provider)) as client:
        response, receipt, costs = submit(client, question)
    assert response.status_code == 503 and receipt["status"] == "failed"
    assert provider.tiers == [receipt["selected"]]
    assert receipt["served"] is None
    assert reason in receipt["decision"]["fallback"]["excluded"][excluded]
    assert costs["attempts"] == 1 and costs["pending_attempts"] == 0
    assert Decimal(costs["settled_usd"]) == Decimal(costs["outstanding_usd"]) == 0


@pytest.mark.parametrize(("failure", "status", "pending"), [(UnbilledRejection, 503, 0), (TimeoutError, 504, 1)])
def test_second_failure_is_final(failure, status, pending):
    provider = RejectFirst(failure)
    with TestClient(create_app(provider)) as client:
        response, receipt, costs = submit(client, "Hello")
    assert provider.tiers == ["economy", "standard"]
    assert response.status_code == status and receipt["status"] == "failed"
    assert costs["attempts"] == 2 and costs["pending_attempts"] == pending
    assert Decimal(costs["settled_usd"]) == 0
    assert (Decimal(costs["outstanding_usd"]) > 0) == bool(pending)
