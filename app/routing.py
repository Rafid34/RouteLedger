"""Day 1. A pure routing decision with fictional prices, counts and timings."""

from dataclasses import dataclass
from decimal import Decimal
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.contracts import ChatRequest

Tier = Literal["economy", "standard", "premium"]
TIERS = ("economy", "standard", "premium")
Budget = Annotated[Decimal, Field(ge=0, le=100, decimal_places=9)]


class Preview(BaseModel):
    """All options are simulation inputs. Real limits must come from the server."""

    model_config = ConfigDict(extra="forbid")
    chat: ChatRequest
    min_tier: Tier = "economy"
    deadline_ms: int = Field(default=2000, ge=1, le=60000, strict=True)
    budget_usd: Budget = Decimal("0.02")
    unavailable: list[Tier] = Field(default_factory=list, max_length=3)


@dataclass(frozen=True)
class Deployment:
    tier: Tier
    context: int
    p95_ms: int
    input_rate: Decimal  # USD per million tokens
    output_rate: Decimal

    def cost(self, tokens_in: int, tokens_out: int) -> Decimal:
        return (tokens_in * self.input_rate + tokens_out * self.output_rate) / 1_000_000


MODELS = (
    Deployment("economy", 4096, 350, Decimal("0.20"), Decimal("0.60")),
    Deployment("standard", 16384, 850, Decimal("1"), Decimal("3")),
    Deployment("premium", 65536, 1500, Decimal("4"), Decimal("12")),
)


def analyze(chat: ChatRequest):
    question = next(m.content for m in reversed(chat.messages) if m.role == "user").lower()
    chars = sum(len(m.content) for m in chat.messages)
    # Toy tokenizer. Replace with per-model counting before any real billing.
    tokens = (chars + 3) // 4 + 4 * len(chat.messages)
    proof = bool(re.search(r"\b(prove|proof)\b", question))
    debugging = bool(re.search(r"\b(debug|diagnose)\b", question))
    concurrency = bool(re.search(r"\b(thread|threads|concurrent|race|deadlock)\b", question))
    hard = proof or debugging or bool(re.search(r"\bdesign\b", question))
    moderate = bool(re.search(r"\b(compare|explain|solve|contrast)\b", question))
    points = {
        "length": 10 if tokens >= 500 else 0,
        "characters": 4 if chars >= 1800 else 0,
        "history": 5 if len(chat.messages) >= 4 else 0,
        "code": 15 if re.search(r"```|\bdef\s+\w+\s*\(|\bclass\s+\w+:", question) else 0,
        "math": 12 if re.search(r"\d\s*[-+*/=]|=\s*\d|\bcalculate\b", question) else 0,
        "long_context": 16 if tokens >= 4096 else 0,
        "structure": 8 if re.search(r"\b(json|schema|table)\b", question) else 0,
        "reasoning": 30 if hard else (20 if moderate else 0),
    }
    override = "proof" if proof else ("concurrent_debug" if debugging and concurrency else None)
    return tokens, points, override


def score_tier(points: int) -> Tier:
    return "premium" if points >= 70 else ("standard" if points >= 30 else "economy")


def decide(options: Preview) -> dict:
    """Filter first, then sort eligible models by expected cost, delay and ID."""
    tokens, points, override = analyze(options.chat)
    score = sum(points.values())
    policy_floor = "premium" if override else score_tier(score)
    floor = max(TIERS.index(policy_floor), TIERS.index(options.min_tier))
    output_limit = options.chat.max_completion_tokens
    candidates, excluded = [], {}
    for model in MODELS:
        hold = model.cost(tokens, output_limit)
        reasons = []
        if TIERS.index(model.tier) < floor:
            reasons.append("quality_floor")
        if model.tier in options.unavailable:
            reasons.append("unavailable")
        if tokens + output_limit > model.context:
            reasons.append("context_limit")
        if model.p95_ms + 100 > options.deadline_ms:
            reasons.append("deadline")
        if hold > options.budget_usd:
            reasons.append("budget")
        if reasons:
            excluded[model.tier] = reasons
        else:
            estimate = model.cost(tokens, min(64, output_limit))
            candidates.append((estimate, model.p95_ms, model.tier, hold))
    candidates.sort()
    first = candidates[0] if candidates else None
    return {
        "simulation": True,
        "score": score / 100,
        "points": points,
        "override": override,
        "min_tier": TIERS[floor],
        "input_tokens_estimate": tokens,
        "selected": first[2] if first else None,
        "reason": "lowest_eligible_cost" if first else "no_eligible_model",
        "estimated_usd": format(first[0], ".8f") if first else None,
        "simulated_hold_usd": format(first[3], ".8f") if first else None,
        "alternatives": [row[2] for row in candidates[1:]],
        "excluded": excluded,
    }
