"""Run from the repo root with python preview.py. No server or key needed."""

import csv
from pathlib import Path

from app.routing import Preview, decide

DATA = Path(__file__).parent / "evals"


def case_options(category: str, prompt: str) -> Preview:
    messages = []
    if category == "summary":
        minutes = (DATA / "minutes.txt").read_text(encoding="utf-8")
        for pos in range(0, len(minutes), 15_000):
            messages.append({"role": "user", "content": minutes[pos:pos + 15_000]})
    messages.append({"role": "user", "content": prompt})
    floor = {"comparison": "standard", "design": "premium"}.get(category, "economy")
    return Preview(chat={"model": "auto", "messages": messages}, min_tier=floor)


def main():
    print("Simulation only. No provider calls.\n")
    with (DATA / "cases.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            options = case_options(row["category"], row["prompt"])
            plan = decide(options)
            print(f"{row['id']}  {row['category']:13}  score {plan['score']:.2f}  "
                  f"floor {plan['min_tier']:9}  selected {plan['selected']}")
    print("\nTry the same question under three conditions.")
    question = "Explain this Python function. def add(a, b): return a + b"
    for label, limits in [
        ("Default", {}),
        ("Standard down", {"unavailable": ["standard"]}),
        ("Only 900 ms", {"deadline_ms": 900}),
    ]:
        plan = decide(Preview(
            chat={"model": "auto", "messages": [{"role": "user", "content": question}]},
            **limits,
        ))
        print(label, "=>", plan["selected"], plan["excluded"])


if __name__ == "__main__":
    main()
