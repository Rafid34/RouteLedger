# Contributing to RouteLedger

Read the [design](docs/architecture.md) and run the [local lab](docs/lab-01.md). Keep each pull request focused on one learning phase.

1. Create a branch and state which behavior will change.
2. Add a failing test for that behavior. Use synthetic inputs and a fake provider by default.
3. Make the smallest implementation that passes. Keep routing free from network and storage I/O.
4. Run `python -m pytest -q` and `python evals/check_costs.py` inside the virtual environment.
5. Document how to reproduce the outcome, limitations and anything you chose not to implement. Update the public contract when it changes.

Do not commit credentials, chat transcripts, private endpoint names or real customer data. Report sensitive security issues privately to the repository owner. Keep simulated evidence separate from measured results. Benchmark changes should record the dataset version, pricing, run conditions and quality criteria.
