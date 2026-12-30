"""File-backed accounting for one local mock gateway."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from app.providers import Usage
from app.routing import MODELS, Tier

NANOS = 1_000_000_000
PRICES = {model.tier: model for model in MODELS}
PRICE_VERSION = "mock-v1"


def nanos(amount: Decimal | str) -> int:
    units = Decimal(amount) * NANOS
    if units != units.to_integral_value():
        raise ValueError("Amount exceeds nano-USD precision")
    return int(units)


def usd(amount: int) -> str:
    return format(Decimal(amount) / NANOS, ".9f")


def now() -> str:
    return datetime.now(UTC).isoformat()


class Ledger:
    def __init__(self, path: Path):
        self.path = path
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS requests (
                request_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                selected TEXT, served TEXT, status TEXT NOT NULL,
                decision TEXT NOT NULL, cap INTEGER NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                request_id TEXT NOT NULL REFERENCES requests, sequence INTEGER NOT NULL,
                tier TEXT NOT NULL, status TEXT NOT NULL, started_at TEXT NOT NULL,
                finished_at TEXT, elapsed_ms INTEGER, pricing_version TEXT NOT NULL,
                estimated INTEGER NOT NULL, maximum INTEGER NOT NULL, settled INTEGER,
                token_source TEXT, prompt_tokens INTEGER, completion_tokens INTEGER,
                error_code TEXT, PRIMARY KEY(request_id, sequence))""")

    @contextmanager
    def transaction(self, *, write: bool = True):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def start(self, request_id: str, select: Callable[[Decimal], dict], cap: Decimal) -> dict:
        """Atomically record the decision and reserve the first attempt before dispatch."""
        with self.transaction() as db:
            decision = select(cap)
            tier = decision["selected"]
            details = {key: decision[key] for key in (
                "points", "override", "min_tier", "reason", "excluded", "alternatives",
                "score", "input_tokens_estimate",
            )}
            db.execute("""INSERT INTO requests
                (request_id, created_at, selected, status, decision, cap)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (request_id, now(), tier, "denied" if tier is None else "pending",
                 json.dumps(details), nanos(cap)))
            if tier is not None:
                self._reserve(db, request_id, 1, decision, nanos(cap))
            return decision

    @staticmethod
    def _reserve(db, request_id, sequence, decision, available):
        maximum = nanos(decision["simulated_hold_usd"])
        if maximum > available:
            raise ValueError("Selection exceeds request cap")
        db.execute("""INSERT INTO attempts (request_id, sequence, tier, status,
            started_at, pricing_version, estimated, maximum)
            VALUES (?, ?, ?, 'pending', ?, ?, ?, ?)""",
            (request_id, sequence, decision["selected"], now(), PRICE_VERSION,
             nanos(decision["estimated_usd"]), maximum))

    def plan_fallback(self, request_id: str, select: Callable[[Decimal], dict]) -> dict:
        """Recheck and reserve under one write lock, after proven zero billing."""
        with self.transaction() as db:
            request = db.execute("SELECT cap, decision FROM requests WHERE request_id=?",
                                 (request_id,)).fetchone()
            attempts = db.execute("SELECT status, tier, settled, maximum FROM attempts WHERE request_id=?",
                                  (request_id,)).fetchall()
            if len(attempts) != 1 or attempts[0]["status"] != "unbilled":
                raise ValueError("Fallback requires one confirmed unbilled attempt")
            available = request["cap"] - sum(
                a["maximum"] if a["settled"] is None else a["settled"] for a in attempts
            )
            decision = select(Decimal(usd(available)))
            details = json.loads(request["decision"])
            details["fallback"] = decision
            status = "failed"
            if decision["selected"] is not None:
                if decision["selected"] == attempts[0]["tier"]:
                    raise ValueError("Fallback must use another tier")
                self._reserve(db, request_id, 2, decision, available)
                status = "pending"
            db.execute("UPDATE requests SET status=?, decision=? WHERE request_id=?",
                       (status, json.dumps(details), request_id))
            return decision

    def finish(self, request_id: str, sequence: int, elapsed_ms: int, *,
               served: Tier | None = None, usage: Usage | None = None,
               error_code: Literal["provider_timeout", "provider_error", "missing_usage",
                                   "unbilled_rejection"] | None = None) -> int | None:
        """Finalize an attempt once. Uncertain billing retains the entire reservation."""
        success = error_code is None
        if success and (served is None or usage is None):
            raise ValueError("Settlement requires a serving tier and usage")
        settled = nanos(PRICES[served].cost(usage.prompt_tokens, usage.completion_tokens)) if success else None
        status = "settled" if success else "unresolved"
        if error_code == "unbilled_rejection":
            status, settled = "unbilled", 0
        with self.transaction() as db:
            changed = db.execute("""UPDATE attempts SET status=?, finished_at=?, elapsed_ms=?,
                settled=?, token_source=?, prompt_tokens=?, completion_tokens=?, error_code=?
                WHERE request_id=? AND sequence=? AND status='pending'""",
                (status, now(), elapsed_ms, settled,
                 "simulated" if usage else None, usage.prompt_tokens if usage else None,
                 usage.completion_tokens if usage else None, error_code, request_id, sequence))
            if changed.rowcount != 1:
                raise ValueError("Attempt missing or already finalized")
            db.execute("UPDATE requests SET status=?, served=? WHERE request_id=?",
                       ("succeeded" if success else "failed", served, request_id))
        return settled

    def receipt(self, request_id: str) -> dict | None:
        with self.transaction(write=False) as db:
            row = db.execute("SELECT * FROM requests WHERE request_id=?", (request_id,)).fetchone()
            if row is None:
                return None
            receipt = dict(row)
            receipt["cap_usd"] = usd(receipt.pop("cap"))
            receipt["decision"] = json.loads(receipt["decision"])
            attempts = []
            for row in db.execute("SELECT * FROM attempts WHERE request_id=? ORDER BY sequence", (request_id,)):
                attempt = dict(row)
                for key in ("estimated", "maximum", "settled"):
                    amount = attempt.pop(key)
                    attempt[key + "_usd"] = usd(amount) if amount is not None else None
                attempts.append(attempt)
            receipt["attempts"] = attempts
            return receipt

    def costs(self) -> dict:
        with self.transaction(write=False) as db:
            totals = db.execute("""SELECT COUNT(*) AS attempts, SUM(estimated) AS estimated,
                SUM(settled) AS settled, COUNT(*) - COUNT(settled) AS pending,
                SUM(CASE WHEN settled IS NULL THEN maximum ELSE 0 END) AS outstanding
                FROM attempts""").fetchone()
            return {
                "requests": db.execute("SELECT COUNT(*) FROM requests").fetchone()[0],
                "attempts": totals["attempts"], "pending_attempts": totals["pending"],
                **{key + "_usd": usd(totals[key] or 0) for key in ("estimated", "settled", "outstanding")},
            }
