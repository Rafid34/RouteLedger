"""Run the offline comparison from the repository root with python evals/run.py."""

import argparse
import csv
from decimal import Decimal
from math import ceil
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import create_app
from app.providers import CountingFake
from app.routing import TIERS, decide
from preview import DATA, case_options

STRATEGIES = ("economy", "premium", "router")
CAP = "0.04"


def run_case(client, case_id, category, options, strategy):
    def select(live):
        unavailable = set(live.unavailable)
        if strategy != "router":
            unavailable.update(tier for tier in TIERS if tier != strategy)
        return decide(live.model_copy(update={
            "min_tier": options.min_tier, "unavailable": sorted(unavailable),
        }))

    body = options.chat.model_dump()
    with patch("app.main.decide", select):
        started = perf_counter()
        response = client.post("/v1/chat/completions", json=body)
        latency = (perf_counter() - started) * 1000
    receipt = client.get("/v1/router/explain", params={"request_id": response.headers["x-request-id"]})
    receipt.raise_for_status()
    record = receipt.json()
    attempts = record["attempts"]
    pending = [a for a in attempts if a["settled_usd"] is None]
    return dict(case_id=case_id, category=category, strategy=strategy,
                cap_usd=record["cap_usd"], deadline_ms=options.deadline_ms,
                output_limit=body["max_completion_tokens"], input_estimate=record["decision"]["input_tokens_estimate"],
                selected=record["selected"], served=record["served"], status=record["status"],
                code="" if response.is_success else response.json()["error"]["code"],
                attempts=len(attempts), attempted_tiers="|".join(a["tier"] for a in attempts),
                input_tokens=sum(a["prompt_tokens"] for a in attempts if a["prompt_tokens"] is not None),
                output_tokens=sum(a["completion_tokens"] for a in attempts if a["completion_tokens"] is not None),
                pending=len(pending), outstanding_usd=sum((Decimal(a["maximum_usd"]) for a in pending), Decimal(0)),
                settled_usd=sum((Decimal(a["settled_usd"]) for a in attempts if a["settled_usd"] is not None), Decimal(0)),
                local_ms=round(latency, 3))


def compare():
    with (DATA / "cases.csv").open(encoding="utf-8", newline="") as file:
        cases = [(r["id"], r["category"], case_options(r["category"], r["prompt"])) for r in csv.DictReader(file)]
    if len(cases) != 12 or len({case[0] for case in cases}) != 12:
        raise ValueError("Expected twelve unique fixture IDs")
    with TemporaryDirectory() as tmp, patch.dict(os.environ, {
        "ROUTELEDGER_DB_PATH": str(Path(tmp) / "evaluation.sqlite3"),
        "ROUTELEDGER_CAP_USD": CAP, "ROUTELEDGER_MODE": "mock",
    }), TestClient(create_app(CountingFake())) as client:
        rows = [run_case(client, *case, strategy) for case in cases for strategy in STRATEGIES]
        totals = client.get("/v1/costs").json()
        if totals["requests"] != len(rows) or any(
            Decimal(totals[key]) != sum(r[column] for r in rows)
            for key, column in (("attempts", "attempts"), ("settled_usd", "settled_usd"),
                                ("pending_attempts", "pending"), ("outstanding_usd", "outstanding_usd"))
        ):
            raise ValueError("Comparison does not reconcile with ledger")
    return rows


def timing(rows):
    if not rows:
        return "n/a"
    times = sorted(r["local_ms"] for r in rows)
    return f"{sum(times)/len(times):.2f} / {times[ceil(.95*len(times))-1]:.2f}"


def report(rows):
    pairs = {(r["case_id"], r["strategy"]) for r in rows}
    expected = {(f"q{i:02}", strategy) for i in range(1, 13) for strategy in STRATEGIES}
    if pairs != expected or len(rows) != len(expected):
        raise ValueError("Incomplete comparison")
    totals = {}
    print("| Strategy | Total / mean USD | Tokens in / out | Errors / offered | Denials / offered | Fallbacks / dispatched | Pending / exposure USD | Mean / p95 ms (all) | Mean / p95 ms (success) |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for strategy in STRATEGIES:
        arm = [r for r in rows if r["strategy"] == strategy]
        n = len(arm)
        total = totals[strategy] = sum(r["settled_usd"] for r in arm)
        def count(key):
            return sum(r[key] for r in arm)
        success = [r for r in arm if r["status"] == "succeeded"]
        denied = sum(r["status"] == "denied" for r in arm)
        dispatched = sum(r["attempts"] > 0 for r in arm)
        fallbacks = sum(r["attempts"] > 1 for r in arm)
        print(f"| {strategy} | {total:.9f} / {total/n:.9f} | {count('input_tokens')} / {count('output_tokens')} "
              f"| {n-denied-len(success)}/{n} | {denied}/{n} | {fallbacks}/{dispatched} "
              f"| {count('pending')} / {count('outstanding_usd'):.9f} | {timing(arm)} | {timing(success)} |")
    if totals["premium"] > 0 and all(r["status"] == "succeeded" and r["pending"] == 0
                                      for r in rows if r["strategy"] in ("router", "premium")):
        print(f"\nRouted simulated savings versus premium: {100*(1-totals['router']/totals['premium']):.2f}%")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA / "results.csv")
    args = parser.parse_args()
    rows = compare()
    with args.output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    report(rows)


if __name__ == "__main__":
    main()
