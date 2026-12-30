# RouteLedger in five days

## RouteLedger in five days

**Build a local LLM gateway that explains its choices, tracks simulated spend and recovers from a failed call.**

Assume five focused hours a day, including a daily test and debugging buffer. Starting on 30 December in Bangladesh gives you a demo on 3 January. Shift the dates together if you start later.

| Day | Work to finish | Proof before you stop |
|---|---|---|
| **1 · Wed 30 Dec** | Run the supplied preview. Learn how scores, cost, quality and deadlines interact. Add one test and check your database setup. | A code question goes to standard, then premium when standard is offline, then no model under a tight deadline. |
| **2 · Thu 31 Dec** | Connect the decision to chat. Wrap one LiteLLM mock call behind a provider interface. Return the selected alias and usage source. | Each tier handles a request. A denied request makes zero calls. |
| **3 · Fri 1 Jan** | Save requests, attempts, token counts and costs. Add a cost report and a receipt lookup. | Restart the server. The receipt and total survive and match a hand calculation. |
| **4 · Sat 2 Jan** | Inject an unbilled failure. Add a single eligible fallback and Prometheus metrics. | Show one successful request, two attempts, one fallback and the correct total charge. |
| **5 · Sun 3 Jan** | Run the 12 cases under three strategies. Publish the method, results, tests and a short demo in the README. | A clean copy installs, passes tests and reproduces the demo without API keys. |

### Protect the deadline

**Keep** FastAPI, LiteLLM mock mode, explainable three-tier selection, cost per attempt, one persistent database, a per-request spending ceiling, one safe fallback, Prometheus and pytest. Use PostgreSQL through Docker Compose if it starts on Day 1. A local SQLite file is the fallback for this demonstration.

**Defer** distributed budgets, Redis coordination, full authentication, streaming, automatic recovery from uncertain charges and public deployment. Keep the gateway on loopback. Grafana and GitHub Actions are worthwhile additions once the demo passes. The original architecture remains the longer-term design.

> **If you only have two hours a day**  
> Use the included preview and a deterministic fake, one SQLite table, a cost report and the three-way comparison. Keep the denial and fallback tests. Call this an offline routing prototype.

## Days 1 and 2 · From preview to chat

### Day 1 · Understand the choice

The included reference already runs the scoring and selection logic. The original chat endpoint still returns a fixed reply. Your first job is to predict the routes before reading the output.

| Time | Action |
|---|---|
| 45 min | Extract the ZIP and open the folder containing README.md. Install Python dependencies and run the tests. |
| 75 min | Read app/routing.py. For the code example, add 15 code points and 20 explanation points. Check why standard is the minimum. |
| 60 min | Change the availability, budget and deadline one at a time. Add a test for a new input. Explain why an upgrade can be valid while a downgrade is unsafe. |
| 60 min | Try a local PostgreSQL connection using Docker Compose. If setup consumes the hour, use SQLite for this sprint. Avoid losing Day 3 to installation. |
| 60 min | Fix problems, save a passing commit and record one case that fooled the heuristic. |

### Run from Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe preview.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --no-access-log
```

Open [the local API documentation](http://127.0.0.1:8000/docs) after starting the server. Try POST /v1/router/preview with the JSON in the README. The starting suite has 30 tests. The example routes five prompts to economy, four to standard and three to premium. These counts describe decisions, not answer quality.

### Day 2 · Connect one provider call

- **60 min** · Define a provider interface in app/providers.py. Return assistant text, serving alias, normalized usage, usage source and a safe error category. Use a counter in your fake to prove how many attempts were sent.
- **90 min** · Use the [LiteLLM SDK](https://docs.litellm.ai/docs/python_sdk) and [mock responses](https://docs.litellm.ai/docs/completion/mock_requests). Pin the version you test. Keep simulated token counts clearly labeled. Never enable a paid call by accident.
- **90 min** · In app/main.py, replace the fixed reply with a server-controlled decision and a single mock attempt. Reject an empty plan before the provider. Keep routing controls out of provider parameters.
- **60 min** · Update the original mock-local assertion to the selected alias. Check all three tiers, denied requests and sanitized errors. Save the passing commit.

## Days 3 to 5 · Make the result credible

### Day 3 · Build a receipt you can verify

**90 min** to add storage in app/ledger.py. Give each request an ID and each attempt a unique request ID plus sequence number. Save selected and served tier, status, input and output counts, price version, source, elapsed time and charge. Store no prompts or secrets.

**90 min** to compute charges and enforce a server-owned per-request cap before dispatch. Use Decimal in Python. Store exact USD in PostgreSQL or integer nano-USD in SQLite. The preview's character estimate only models cost. It cannot guarantee a real provider limit.

**60 min** to expose GET /v1/costs and GET /v1/router/explain?request_id=... from storage. **60 min** to test restart, duplicate writes, and missing usage. At USD 1 per million input tokens and USD 3 per million output tokens, 1,210 input and 240 output tokens cost **USD 0.00193**. A rejected request has zero attempts.

### Day 4 · Demonstrate a failure safely

**90 min** to simulate a confirmed unbilled rejection on standard. Exclude it, recompute time and cost, then try premium once if eligible. Never replay a timeout with unknown billing. **90 min** to expose GET /metrics with request, attempt, fallback, token and cost counters plus a latency histogram. Use bounded labels such as tier and status.

**60 min** to test a successful fallback, a blocked fallback and an uncertain timeout. **60 min** to debug and save a metrics sample. If time remains, graph cost rate, p95 latency and fallback count in Grafana. Read the [Prometheus instrumentation guidance](https://prometheus.io/docs/practices/instrumentation/).

### Day 5 · Publish evidence

| Time | Final checklist |
|---|---|
| 90 min | Build a runner in evals/run.py. Run 12 cases under always-economy, always-premium and actual policy selection. Save 36 rows. Keep the planned tier column out of the router. |
| 60 min | Report total and mean cost, tokens, errors, fallbacks and mean / p95 local time. State that a mock cannot measure model quality or provider speed. Keep the original fictional worksheet separate. |
| 60 min | Install from a clean copy and rerun every test. Confirm secrets are absent. Add a minimal test workflow only if the core demo works. |
| 90 min | Update README, include your result table and record a two-minute walkthrough. Keep time for fixes before tagging v0.1.0. |

> **Your two-minute demo**  
> Ask a simple question, then a coding question. Disable standard and explain the new route. Tighten the spending cap until the gateway refuses. Show the receipt, metrics and benchmark limitations.
