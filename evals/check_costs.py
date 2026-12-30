"""Check a pricing worksheet with synthetic inputs. No inference or routing runs."""

import csv
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Fictional input and output rates per million tokens, in USD.
RATES = {
    "economy": (Decimal("0.20"), Decimal("0.60")),
    "standard": (Decimal("1"), Decimal("3")),
    "premium": (Decimal("4"), Decimal("12")),
}


def rows(name):
    with (HERE / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def main():
    cases = rows("cases.csv")
    worksheet = rows("illustration.csv")
    totals = {arm: Decimal(0) for arm in ("economy", "premium", "planned")}
    for case, entry in zip(cases, worksheet, strict=True):
        if case["id"] != entry["case"]:
            raise ValueError("Mismatched case order")
        for arm in totals:
            tier = case["planned_tier"] if arm == "planned" else arm
            rate_in, rate_out = RATES[tier]
            cost = (int(case["sim_input"]) * rate_in +
                    int(case["sim_output"]) * rate_out) / 1_000_000
            if cost != Decimal(entry[arm + "_usd"]):
                raise ValueError(f"Check {arm} for {case['id']}")
            totals[arm] += cost

    print(f"{len(cases)} hypothetical cases. No model calls.")
    for arm, total in totals.items():
        print(f"{arm:8}  total USD {total:.7f}  mean USD {total / len(cases):.8f}")
    if totals["premium"] > 0:
        difference = 1 - totals["planned"] / totals["premium"]
        print(f"Illustrative difference from premium {difference:.2%}")


if __name__ == "__main__":
    main()
