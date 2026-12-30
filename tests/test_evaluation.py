from decimal import Decimal

import pytest

from evals.run import STRATEGIES, compare, report
from preview import DATA, case_options


def test_case_construction_keeps_entire_document():
    options = case_options("summary", "Synthetic instruction")
    *chunks, instruction = options.chat.messages
    assert "".join(m.content for m in chunks) == (DATA / "minutes.txt").read_text(encoding="utf-8")
    assert all(len(m.content) <= 15000 for m in chunks)
    assert instruction.content == "Synthetic instruction"


def test_comparison_and_savings_guard(capsys):
    rows = compare()
    for number in range(1, 13):
        case = [r for r in rows if r["case_id"] == f"q{number:02}"]
        assert [r["strategy"] for r in case] == list(STRATEGIES)
        assert len({(r["input_estimate"], r["output_limit"], r["cap_usd"], r["deadline_ms"]) for r in case}) == 1
    assert len(rows) == 36
    for r in rows:
        if r["status"] == "denied":
            assert r["strategy"] == "economy" and r["attempts"] == 0
        else:
            assert r["status"] == "succeeded" and r["attempts"] == 1
            assert r["strategy"] in ("router", r["served"])
    routed = [r for r in rows if r["strategy"] == "router"]
    assert [r["served"] for r in routed] == ["economy"] * 5 + ["standard"] * 4 + ["premium"] * 3
    assert sum(r["settled_usd"] for r in routed) == Decimal("0.006860800")
    report(rows)
    assert "74.39%" in capsys.readouterr().out
    routed[0]["pending"] = 1
    report(rows)
    assert "savings" not in capsys.readouterr().out
    with pytest.raises(ValueError, match="Incomplete comparison"):
        report(rows[:-1])
