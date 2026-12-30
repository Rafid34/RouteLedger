# RouteLedger

**Working with a coding agent?** Open [projectbrief.md](projectbrief.md), copy the start or resume prompt, and use [progress.md](progress.md) to check the current task and test evidence.

A cost-optimized LLM gateway that explains each model choice and accounts for every provider attempt.

**Five-day edition · Completed local demo.** Chat routes through a local LiteLLM mock. A confirmed unbilled rejection allows one fallback within the remaining time and budget. SQLite saves the initial choice, each attempt, the serving tier and simulated spend. Use Python 3.12. See [the five-day plan](FIVE-DAY-PLAN.md).

[Architecture workbook](docs/architecture.md) · [First task](docs/lab-01.md) · [Decision receipt](docs/decision-example.md) · [Data model](docs/data-model.md) · [Evaluation](evals/README.md) · [Contributing](CONTRIBUTING.md)

## Why build it?

An expensive model might solve a difficult concurrency bug brilliantly. It is also an expensive way to expand the acronym CPU. The interesting question is how often a cheaper deployment meets an application's quality and latency requirements. RouteLedger is designed to make that question measurable.

The original design workbook is a longer reference. Use the five-day plan for the schedule. Read sections 6-8 of the workbook for a worked decision and the difference between a forecast and a spending hold.

## Quick start

From this directory use a clean virtual environment. Internet access is needed for the initial package installation. Start the service on loopback only. The local lab has no authentication and does not call a model.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe preview.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --no-access-log
```

If your Python 3.12 installation is managed by uv and the Windows launcher cannot find it, use `uv venv --python 3.12 .venv` and `uv pip install --python .\.venv\Scripts\python.exe -r requirements-dev.txt` for the first two steps.

In another PowerShell terminal in the same folder, try the following commands.

```powershell
curl.exe -i http://127.0.0.1:8000/ready
.\.venv\Scripts\python.exe examples/chat.py
.\.venv\Scripts\python.exe evals/check_costs.py
```

### Linux or macOS

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python preview.py
.venv/bin/python -m uvicorn app.main:app --no-access-log
```

From a second terminal use the same directory.

```bash
curl -i http://127.0.0.1:8000/ready
.venv/bin/python examples/chat.py
.venv/bin/python evals/check_costs.py
```

The sample client returns the serving alias `economy`, assistant text `OK`, a unique request ID and token counts labeled `usage_source: simulated`. Chat uses the server's routing defaults. A request that exceeds the limits of every eligible tier receives HTTP 503 with code `no_eligible_model` before dispatch. Missing usage returns 502 and a timeout returns 504. Each ends the attempt. Stop the server with Ctrl+C. [Local interactive API](http://127.0.0.1:8000/docs)

## Try the Day 1 decision preview

Open [Swagger UI](http://127.0.0.1:8000/docs) and try `POST /v1/router/preview`. The body is an exercise only. In the eventual gateway a trusted server supplies the budget, health and quality policy.

```json
{
  "chat": {
    "model": "auto",
    "messages": [{"role": "user", "content": "Explain this Python function. def add(a, b): return a + b"}],
    "max_completion_tokens": 128
  },
  "deadline_ms": 2000,
  "budget_usd": "0.02",
  "unavailable": []
}
```

| Try one change from the initial body | Expected decision |
|---|---|
| Original request | Standard, score 0.35 |
| Mark standard unavailable with `["standard"]` | Premium, within the simulated budget |
| Set deadline to 900 ms | No eligible tier. Standard needs 850 ms plus 100 ms overhead. |
| Set budget to "0.0003" | No eligible tier. The standard estimate fits but the modeled maximum exceeds the cap. |

The preview returns HTTP 200 for successful simulation, including a simulated rejection with `selected` equal to `null`. It does not dispatch requests or persist receipts. Read `app/routing.py` to see why each candidate was excluded. To test your understanding, write a case at 949 ms, then change only the deadline to 950 ms.

The analyzer estimates one token per four characters plus message overhead. English cue words and simple patterns miss subtle tasks and can misclassify multilingual requests. The price and latency figures are fictional. The included offline preview uses the prompt and stated quality profiles. It never reads the expected tier to choose a model. For long documents, the preview splits the input into separate messages before the final instruction.

## Current API

| Method | Route | Behavior |
|---|---|---|
| POST | `/v1/router/preview` | Day 1 simulated decision with exclusions and cost estimates |
| GET | `/health` | Process liveness |
| GET | `/ready` | 200 when the application lifespan is running, otherwise 503 |
| POST | `/v1/chat/completions` | Text-only mock, one non-streaming completion |
| GET | `/v1/router/explain?request_id=…` | Persisted receipt for the chat response's `X-Request-ID`, or 404 for an unknown ID |
| GET | `/v1/costs` | Ledger-wide request and attempt counts, forecast, settled spend and outstanding exposure |
| GET | `/metrics` | Process-local Prometheus counters and a histogram of local chat latency |

```json
{
  "model": "auto",
  "messages": [{"role": "user", "content": "What does CPU stand for?"}],
  "max_completion_tokens": 128,
  "stream": false
}
```

The sample client prints the receipt and cumulative cost report after the completion. With an empty ledger, its 8 input tokens and 1 output token settle for USD 0.000002200. The reservation covers up to 128 output tokens, or USD 0.000078400 including input. A timeout or missing usage leaves the full reservation outstanding and the attempt's charge null.

The server reads `ROUTELEDGER_DB_PATH` (default `routeledger.sqlite3` in the working directory) and `ROUTELEDGER_CAP_USD` (default `0.02`) at startup. To practice, set `$env:ROUTELEDGER_CAP_USD = '0'` in PowerShell, restart the server and submit the chat above in Swagger UI. Look up the response's request ID to see the budget exclusions and empty attempts list. Remove the environment override and restart to restore the default cap.

See [the first lab](docs/lab-01.md) for validation examples and [the target contract](docs/architecture.md#the-http-contract) for planned endpoints.

### Reproduce a safe fallback

Run `python -m pytest -q tests/test_recovery.py` in the project environment. The test adapter explicitly confirms that standard rejected the request without charging. That releases its reservation. Premium then fits exactly within the USD 0.000044000 cap. The receipt keeps standard as the first selection and records premium as the serving tier. A timeout keeps the full reservation outstanding because billing is uncertain.

The [sanitized metrics sample](examples/fallback.prom) shows one HTTP 200, two dispatches, one fallback, eight input tokens, one output token and 44,000 nano-USD settled. Each gateway process starts its metrics at zero. SQLite retains the receipts across restarts.

## Target architecture

![RouteLedger architecture](docs/architecture.svg)

FastAPI validates and identifies each request. A pure Python policy filters candidates by quality, capabilities, context, health, deadline and maximum affordable cost. The cheapest remaining candidate usually wins. Urgent work may choose a faster option within a bounded premium. A single LiteLLM SDK adapter will execute one attempt at a time. PostgreSQL will hold the accounting ledger, while Redis will share counters, provider health and optional cache entries.

![Sequence for one request](docs/request-flow.svg)

If an attempt fails, identify whether the provider might have charged for it. Only retry when safe. Recheck the budget and time left before fallback. An unresolved charge keeps its hold. The gateway will expose request and attempt metrics to Prometheus. Grafana views will cover cost, model mix, failures, budget denials and latency.

## Two-minute walkthrough

With the project environment active, run `python -m examples.demo`. The script sends four chat requests through the local application and looks up each receipt by its response ID. It uses a temporary SQLite file and a deterministic provider.

| Time | What to show |
|---|---|
| 0:00–0:30 | Compare the factual and coding requests. The coding request earns 35 points and raises the minimum tier to standard. |
| 0:30–1:00 | Follow the fallback receipt. Standard confirms zero billing, then premium serves. The dispatch counters count both attempts. |
| 1:00–1:30 | The demo restarts with the same ledger and a zero cap. Read the budget exclusions and empty attempt list. Compare the four requests with the cumulative spend. |
| 1:30–2:00 | Show the comparison below. Explain why seven economy denials matter when comparing total spend. |

## Offline comparison

Run `python evals/run.py` to regenerate the [36 case-strategy rows](evals/results.csv) and the full timing report. Each strategy receives the same 12 synthetic inputs, application floors, 128-token output ceiling, USD 0.04 cap and 2,000 ms deadline. Fixed strategies restrict which tiers are available. All strategies use the gateway's eligibility checks, deterministic fake and SQLite settlement. The larger evaluation cap admits the complete minutes fixture on premium.

| Strategy | Served / offered | Total simulated USD | Mean USD per offered request | Tokens in / out | Local mean / p95 ms, all requests |
|---|---:|---:|---:|---:|---:|
| Economy only | 5/12 | 0.000017800 | 0.000001483 | 74 / 5 | 8.96 / 15.13 |
| Premium only | 12/12 | 0.026792000 | 0.002232667 | 6662 / 12 | 12.50 / 21.83 |
| Router | 12/12 | 0.006860800 | 0.000571733 | 6662 / 12 | 11.56 / 13.32 |

The router used 74.39% less simulated spend than premium across the same 12 completions. Economy denied seven requests before dispatch. Every arm had zero provider errors, fallbacks and pending charges. Timings cover the in-process HTTP chat call through completion, including SQLite writes. The fake returns one output token. Answer quality, real provider speed and real savings remain unmeasured. The separate [pricing worksheet](evals/README.md) uses assigned tiers and hypothetical token counts for its 59.13% illustration.

### Local release checklist

- Install the pinned requirements in a fresh Python 3.12 environment and run `python -m pytest -q`.
- Run `python preview.py` and `python evals/check_costs.py` to verify the routing examples and worksheet.
- Run the walkthrough above, then `python evals/run.py`. Check for 36 rows, zero outstanding exposure and the simulated totals above.
- Start the loopback server with the quick-start commands, check readiness and run the receipt client. Keep credentials, local databases and environment files outside the release.

## Longer roadmap after the five-day sprint

- **Phases 0-1.** Review the design, run the HTTP lab and change one test.
- **Phases 2-8.** Add fake and LiteLLM providers, scoring, model ranking, pricing, PostgreSQL, Redis and hard budget checks. Keep the development route offline.
- **Phases 9-15.** Test recovery, publish telemetry, harden access, deploy a local Compose stack and automate checks in GitHub Actions.
- **Phases 16-17.** Measure quality, cost and latency under load. Publish methodology, raw results, limitations and a reproducible demo.

A real rollout would require TLS, managed credentials, external access controls, tested shared accounting, backups and rollback. Scale stateless containers behind a load balancer with bounded provider concurrency. Run migrations separately. Read the [deployment conditions](docs/architecture.md#what-must-be-true-before-real-traffic) before considering external use.

## License recommendation

MIT is a straightforward option for an educational repository. The author should choose and add the license text before public distribution. This starter does not grant a license on the author's behalf.
