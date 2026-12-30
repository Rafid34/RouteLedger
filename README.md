# RouteLedger

RouteLedger is a local LLM gateway that chooses among three simulated model tiers. Each chat response carries a request ID. Use it to see why the gateway picked a tier, which provider attempts ran, and how much simulated spend settled in SQLite.

## Quick start

Clone the repository and open its directory.

```sh
git clone https://github.com/Rafid34/RouteLedger.git
cd RouteLedger
```

Create a Python 3.12 environment and install the dependencies. The mock provider runs without an API key.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m examples.demo
```

**macOS and Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m examples.demo
```

## Two-minute walkthrough

The demo uses a temporary SQLite database. Compare the receipts for a short factual question and a coding question to see how the quality floor changes the selected tier. Then follow a request where standard confirms an unbilled rejection and premium serves the fallback. The final request uses a zero spending cap. Its receipt records the budget decision and zero provider attempts.

## Run the HTTP API

Using the virtual environment's Python, start FastAPI on the loopback interface.

```sh
python -m uvicorn app.main:app --host 127.0.0.1 --no-access-log
```

Open [Swagger UI](http://127.0.0.1:8000/docs) or [ReDoc](http://127.0.0.1:8000/redoc). In a second terminal, run `python examples/chat.py` with the same environment to submit a question, retrieve its receipt, and print cumulative spend.

| Endpoint | What it returns |
|---|---|
| `POST /v1/router/preview` | A simulated choice with exclusions and cost estimates |
| `POST /v1/chat/completions` | A mock completion with the serving tier and an `X-Request-ID` header |
| `GET /v1/router/explain?request_id=…` | The stored routing decision and attempt history |
| `GET /v1/costs` | Request counts, settled spend, and outstanding reservations |
| `GET /metrics` | Prometheus metrics for the running process |
| `GET /health` and `GET /ready` | Process liveness and application readiness |

The default per-request cap is USD 0.02. Set `ROUTELEDGER_CAP_USD` before startup to change it. Set `ROUTELEDGER_DB_PATH` to choose where receipts persist (default `routeledger.sqlite3`). A timeout keeps the reservation outstanding because the provider's charge is uncertain.

## Evaluation

Across 12 synthetic requests, the router served all 12 for USD 0.006860800 in simulated spend. Premium alone served all 12 for USD 0.026792000. Economy alone spent USD 0.000017800 and served five. These figures use fictional prices and a deterministic provider. Answer quality and real provider latency were outside the evaluation. [Methodology](evals/README.md) · [Per-request results](evals/results.csv)

Run the test suite and reproduce the comparison with the environment's Python.

```sh
python -m pytest -q
python evals/run.py --output results-local.csv
```

[Routing policy](app/routing.py) · [Architecture and planned extensions](docs/architecture.md) · [Contributing](CONTRIBUTING.md)
