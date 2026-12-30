"""Run with python -m examples.demo from the repository root."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.providers import CountingFake, UnbilledRejection


class DemoProvider(CountingFake):
    reject_standard = False

    async def complete(self, tier, input_tokens, output_limit):
        if self.reject_standard and tier == "standard":
            self.reject_standard = False
            raise UnbilledRejection()
        return await super().complete(tier, input_tokens, output_limit)


def show(client, label, question):
    response = client.post("/v1/chat/completions", json={
        "model": "auto", "messages": [{"role": "user", "content": question}],
    })
    request_id = response.headers["x-request-id"]
    receipt = client.get("/v1/router/explain", params={"request_id": request_id}).json()
    decision = receipt["decision"]
    print(label, request_id, receipt["status"], "score", decision["score"], "floor", decision["min_tier"],
          "selected", receipt["selected"], "served", receipt["served"])
    print("  Attempts", [(a["tier"], a["status"], a["settled_usd"]) for a in receipt["attempts"]])
    if not receipt["attempts"]:
        print("  Exclusions", decision["excluded"])


def main():
    code = "Explain this Python function. def add(a, b): return a + b"
    with TemporaryDirectory() as tmp, patch.dict(os.environ, {
        "ROUTELEDGER_MODE": "mock", "ROUTELEDGER_CAP_USD": "0.02",
        "ROUTELEDGER_DB_PATH": str(Path(tmp) / "demo.sqlite3"),
    }):
        provider = DemoProvider()
        with TestClient(create_app(provider)) as client:
            show(client, "Fact", "What does CPU stand for?")
            show(client, "Code", code)
            provider.reject_standard = True
            show(client, "Fallback", code)
            for line in client.get("/metrics").text.splitlines():
                if line.startswith(("routeledger_attempts_total{", "routeledger_fallbacks_total ")):
                    print(line)
        os.environ["ROUTELEDGER_CAP_USD"] = "0"
        with TestClient(create_app(provider)) as client:
            show(client, "Zero cap", code)
            print("Ledger totals", client.get("/v1/costs").json())


if __name__ == "__main__":
    main()
