# RouteLedger

## RouteLedger

**An LLM gateway that finds the lowest-cost model for a task, explains its choice and tracks the cost of every attempt.**

### The problem

Imagine a university help desk that uses one premium model for everything. Most questions ask for a date or a short explanation. A few ask for help debugging concurrent code. Paying the same premium rates for both wastes money. Sending every question to the cheapest model risks poor answers on harder tasks.

Your job is to find out **when a less expensive model is good enough**. A useful system can defend that decision to a customer and measure the consequences.

| Workload | Example | What a good decision protects |
|---|---|---|
| Support chat | “What does CPU stand for?” | Low cost and quick responses |
| Research assistant | Summarize 10,000 tokens of meeting notes | Enough context and factual coverage |
| Coding assistant | Diagnose a race condition and propose tests | Correct reasoning and a working fix |
| Shared API | Two teams share a monthly allowance | Independent limits and attributable spend |

### What you will build

Start with a single Python service on your laptop. Add three simulated model tiers, reproduce decisions from recorded inputs, then introduce shared state. Only enable paid calls after the accounting and failure tests work. You can complete the local path without a GPU or a provider key.

> **First engineering question**  
> A request has $0.003 left in its budget. The model will probably cost $0.0021 but could cost $0.0035. Should the gateway send it? Under a strict limit, it should decline. Pages 6-8 show why.

### Reading guide

| Pages | What you should be able to explain |
|---|---|
| 2-5 | Draw the system, trace a request and describe the API. |
| 6-8 | Calculate a route, a spending hold and a final charge by hand. |
| 9-13 | Defend the schema, recover from failures and design a fair benchmark. |
| 14-17 | Plan each phase, run your first task and verify the integration references. |

## One gateway, three clear responsibilities

The application owns decisions, the provider adapter sends one attempt, and the ledger records the financial result. Keep these boundaries inside one deployable service while the workload is small.

![Target architecture with the gateway, data stores, providers and monitoring](architecture.svg)

| Component | Responsibility and reason for choosing it |
|---|---|
| Python, FastAPI, Pydantic, Uvicorn | Model the contract with types, validate inputs and serve concurrent I/O over HTTP. Middleware supplies IDs and timings. Lifespan manages shared clients. |
| Custom router | Pure Python accepts a snapshot of policy, request features, prices and health. Returning a ranked plan without network calls makes each decision reproducible. |
| LiteLLM SDK | Translate a selected deployment into a provider call and normalize results. A separate fake implements the same interface for offline tests. |
| PostgreSQL | Transactions protect reservations, usage, costs and audit history. A durable ledger supports customer reports and reconciliation. |
| Redis | Share expiring rate windows, circuit state and recent statistics across workers. Caching is opt-in. A restart cannot erase the spending ledger. |
| Prometheus and Grafana | Scrape aggregate metrics and visualize trends. Keep detailed billing queries in SQL. |

### Why a modular monolith?

One release and one process boundary make tracing easier. A standalone LiteLLM proxy could speed up standard gateway features, but a second routing layer complicates attribution. Split reporting or inference workers out when load tests show contention. Keep one owner for retries.

## A repository you can grow into

Use **routeledger** as the repository name. The initial package contains the design, evaluation inputs and a small Phase 1 reference solution. Create later modules when their first tests need them.

| Path relative to the repository | What belongs there | Phase |
|---|---|---|
| `app/main.py`, `app/contracts.py` | App factory, lifecycle, middleware, request and error shapes | 1 |
| `app/api/`, `app/settings.py` | Extract routes as they grow, validate environment settings | 2-6 |
| `app/providers/` | One-call interface, fake, LiteLLM adapter, normalized errors | 2 |
| `app/routing/` | Feature extraction, capability filters, ranking and reason codes | 3-4 |
| `app/billing/`, `app/db/`, `migrations/` | Decimal prices, budgets, repositories and Alembic revisions | 5-8 |
| `app/runtime/`, `app/telemetry/` | Deadline, retry, breaker, cache, metrics and traces | 7-11 |
| `tests/` | Unit, contract, database, concurrency and end-to-end suites | 1-17 |
| `infra/`, `Dockerfile`, `compose.yaml` | Prometheus configuration, provisioned Grafana dashboards and local stack | 10-14 |
| `.github/` | Issue and pull request templates, later CI workflows | 0, 15 |
| `evals/`, `examples/`, `load/`, `docs/` | Cases, client, load scripts, runbooks and evidence | 0-17 |

### The dependency rule

Have the chat handler call a use case. The use case reads state, passes plain values into the policy and asks adapters to act on the result. A unit test should be able to import the policy without starting FastAPI, contacting Redis or importing a provider SDK.

### Delivery boundaries

- **First lab, Phase 1.** Local health, readiness, a fixed chat reply, validation, safe log fields and tests. Zero external calls.
- **MVP, Phases 2-8.** One local service, three mock tiers, deterministic routing, one attempt, usage, costs, daily and monthly holds, a basic application key and shared rate limits. Run PostgreSQL and Redis as development services as soon as needed.
- **Portfolio release, Phases 9-17.** Add fault recovery, dashboards, hardened authorization, reproducible deployment and comparative results. A production rollout requires the separate checks on page 12.

## Trace one request from arrival to receipt

A **request** is what the client sends. An **attempt** records one intended provider call. A rejected request has zero attempts. A successful fallback can have two. A single metric cannot represent both.

![Sequence of an admitted request and optional fallback](request-flow.svg)

1. **Identify and bound.** Generate a server request ID. Accept only a short, validated correlation ID. Cap bytes before parsing. At the protected gateway, verify the key, derive the application and enforce its quota.
2. **Validate and deduplicate.** Check roles, text, token limits and supported options. Claim a scoped idempotency key if supplied. Persist safe request metadata. Never put a prompt into a URL.
3. **Plan.** Read the active policy, eligible price versions, recent provider health and budget snapshot. Extract features, eliminate invalid candidates and rank the rest. Save the reasons.
4. **Check for reuse.** If explicitly enabled, check an authorized cache entry for the selected deployment. On a hit, record zero new provider spend and no provider attempt. The MVP bypasses this step.
5. **Reserve and dispatch.** Check both limits again under database locks. Commit the hold and attempt before contacting the provider. Release locks during network I/O.
6. **Settle or recover.** Record reported tokens, apply the frozen price and update balances atomically. For a permitted fallback, repeat eligibility and reservation with the remaining time. Preserve any unresolved hold.
7. **Respond.** Return the successful completion or a stable error with the request ID. Emit one terminal request event and separate attempt metrics. The authenticated explanation is a receipt for that decision.

## The HTTP contract

Support a documented text-only subset of Chat Completions. Use the gateway alias `auto`, a nonempty list of text messages, one choice, `stream=false` and a bounded `max_completion_tokens`. Explicitly reject unsupported features. Map fields per provider.

| Method and path | Contract | First available |
|---|---|---|
| `GET /health` | Process responds. No network dependency checks. | Lab |
| `GET /ready` | 200 when initialized, 503 while draining or missing required services. | Lab |
| `POST /v1/chat/completions` | Fixed local reply first. Later, a routed completion with a request ID header. | Lab |
| `GET /v1/models` | List allowed aliases, capabilities and context limits. | MVP |
| `GET /v1/router/explain` | Require `request_id`. Read the saved decision for this application. No second inference. | MVP |
| `GET /v1/usage` | Token totals, attempt counts and pending usage, grouped by allowed dimensions. | MVP |
| `GET /v1/costs` | Return settled, estimated and outstanding USD amounts separately. | MVP |
| `POST /v1/budgets` | Budget administrator sets an application limit with a period, amount and revision check. | MVP |
| `GET /v1/budgets/{application_id}` | Authorized daily and monthly limits, held, spent, available and reset time. | MVP |
| `GET /metrics` | Private Prometheus scrape, separate from customer access. | Phase 10 |

### A minimum chat request

```json
{
  "model": "auto",
  "messages": [{"role": "user", "content": "What is a cache?"}],
  "max_completion_tokens": 128
}
```

Return `id`, `object`, `created`, `model`, `choices` and reported `usage` when available. Use `X-Request-ID` and `X-Correlation-ID` headers. Put decisions in the explanation endpoint. A gateway header such as `X-Latency-Target-Ms` can tighten the target.

**Reporting rules.** Require scoped bearer keys outside the lab. Use UTC half-open intervals, a 31-day maximum, cursor pagination and allowlisted groupings by owner, key, application, model or time. Derive application access from credentials. Return 404 for another tenant's receipt.

## How the router makes a decision

Start with a deterministic policy called **rules-v1**. The analyzer describes the work. A separate policy decides which deployments may do it. The following weights are hypotheses to test on labeled prompts.

| Feature | Measurable trigger | Points |
|---|---|---:|
| Input size | At least 500 estimated tokens across the conversation | 10 |
| Characters | At least 1,800 Unicode characters in message content | 4 |
| Conversation | Four or more messages | 5 |
| Code | Fenced code or a recognized code pattern | 15 |
| Mathematics | Equation, symbolic operators or an explicit calculation | 12 |
| Long context | At least 4,096 estimated tokens, cumulative with input size | 16 |
| Structure | User requests JSON, a schema or a fixed table in text | 8 |
| Reasoning | Lookup or rewrite / comparison or explanation / proof, debugging or design | 0 / 20 / 30 |

Add points once per row and divide by 100. Detect the task from the latest instruction and its context. Prefer explicit proof or debugging over weaker cues. Use a common reference tokenizer for the score and each candidate's own tokenizer for capacity and price. These thresholds require multilingual validation.

### Turn the score into a shortlist

1. **Set a minimum tier.** Below 0.30 allows economy. From 0.30 to below 0.70 requires standard. At 0.70 or above require premium. A proof or concurrent-code diagnosis always requires premium. The application's minimum quality and permitted reasoning request can only raise this floor.
2. **Filter.** Remove disabled or unauthorized deployments, missing capabilities, open circuits, insufficient context and unsupported pricing. Check bounded input plus output against capacity. Drop any candidate whose hold exceeds available budget or whose predicted p95 plus overhead exceeds a strict deadline.
3. **Rank.** Default to lowest expected USD, then lower recent failure fraction, lower p95 and stable deployment ID. For authorized urgent work, consider only models within 10% of the cheapest eligible cost, then sort by p95, failures, cost and ID. This bounds the urgency premium.
4. **Explain.** Save the ranked candidates, exclusions, timestamps and policy version. If none qualify, return a typed error. Never lower a hard quality floor silently.

> **Design check**  
> A short proof can be harder than a long rewrite. Priority belongs to the customer and failure rate belongs to the deployment. Neither changes the intellectual difficulty of the same question.

## A $0.0021 decision, worked by hand

A student pastes code and asks, “Compare these two cache implementations. Return the trade-offs as JSON.” Assume four messages, 4,400 characters, 1,200 estimated input tokens, no math and moderate reasoning. This is a text request for JSON, without a guarantee of schema compliance.

**Score = (10 + 4 + 5 + 15 + 0 + 0 + 8 + 20) / 100 = 0.62.**  
The minimum tier is standard. The application allows all three tiers and has $0.020 remaining. Its end-to-end target is 2,000 ms, with 100 ms reserved for gateway work.

| Mock deployment | Input / output USD per 1M | Predicted p95 | Expected cost | Result |
|---|---:|---:|---:|---|
| economy-a | $0.20 / $0.60 | 350 ms | $0.00042 | Below quality floor |
| standard-a | $1 / $3 | 850 ms | $0.00210 | Cheapest eligible |
| premium-b | $4 / $12 | 1,500 ms | $0.00840 | Conditional fallback |

### Predict, reserve and settle

| Stage | Calculation for standard-a | USD |
|---|---|---:|
| Estimate | (1,200 input × 1 + 300 likely output × 3) / 1,000,000 | 0.00210 |
| Reserve | (1,250 bounded input × 1 + 750 maximum output × 3) / 1,000,000 | 0.00350 |
| Settle | (1,210 reported input × 1 + 240 actual output × 3) / 1,000,000 | 0.00193 |
| Release | 0.00350 less 0.00193 | 0.00157 |

The mock adapter guarantees the input bound in this exercise. A guessed margin cannot guarantee a real provider cap. For strict budgets require a defensible upper bound and supported token limits, or decline that deployment.

### How the decision changes

- With **$0.003 remaining**, standard cannot reserve $0.00350. Premium needs $0.014. Economy still fails quality. Return `budget_exceeded` without a call.
- If standard fails after **600 ms**, only 1,300 ms remain after overhead. Premium no longer fits. An early confirmed rejection could still leave time for premium.
- With a new cached-input rate or tokenizer, recalculate using the active price and tokenizer versions. These prices and timings are fictional teaching inputs.

## How to enforce a budget under concurrency

A balance read is already stale when two workers read it at the same time. If each sees $0.005 and reserves $0.0035 independently, their combined exposure reaches $0.007. The budget check and hold must take place in one transaction.

> **Admission rule**  
> For each active window, available = limit - settled - held. Admit an attempt only if the hold fits both today's and this month's available balances. A hold in two windows represents one possible charge.

### Three short transactions

1. **Claim.** Scope the idempotency key to application and endpoint. Save a keyed digest of the canonical request. A duplicate with changed content returns 409. A matching in-flight request returns 409 with a retry hint. Never send a duplicate while a claim is unresolved.
2. **Reserve.** Create missing UTC windows using unique keys. Lock the applicable policy and window rows in a consistent daily-then-monthly order with `SELECT FOR UPDATE`. Check both balances, then create an attempt, increment both holds and write events. On denial, persist the rejection without partial holds. Commit before any provider I/O.
3. **Settle.** Lock the attempt and original windows in a fixed order. In a single transaction, insert usage and cost, remove the hold, add actual spend in both windows, append events and mark the attempt resolved. A repeated settlement is a no-op. Store each cost once, irrespective of window count.

### What happens when the answer is uncertain?

| Situation | Safe action |
|---|---|
| Confirmed unbilled rejection | Release the hold. Record the failed attempt and recheck before a new attempt. |
| Timeout or crash after dispatch | Mark unknown. Keep funds held. Reconcile against provider records by reference. Never infer zero spend from silence. |
| Usage absent or inconsistent | Track a pending estimate separately. Alert on aged holds. Require an audited correction if no automated match exists. |
| Actual exceeds hold | Record the full amount, flag the discrepancy and block new spend as needed. Investigate the pricing or bound error. |
| Midnight during inference | Settle into the attempt's original windows. A later attempt reserves against its own start time. |

Use Python Decimal and PostgreSQL `numeric(24,12)` for USD. Round holds upward at storage precision. Count cached input as a subset of input and reasoning as a subset of completion when the provider specifies this. Reject unknown pricing dimensions in strict mode. Provider invoices remain the external reconciliation authority.

## The database behind an explanation

A user owns applications. Each application has its own credentials, active policy and budget. A request points to the identity and policy used at arrival. Each attempt identifies one immutable deployment configuration and price version. This preserves the explanation after an upgrade.

### Identity and configuration

| Table | Fields and purpose | Keys and lookup |
|---|---|---|
| `users` | `id` identifies the owner, `subject` is an opaque login identity, `created_at` starts the account and `disabled_at` ends access. | Unique subject |
| `applications` | `id`, `owner_id`, display `name`, `active_policy_id`, `created_at` and optional `disabled_at`. The application is the spending boundary. | Unique owner and name. Validate policy ownership. |
| `api_keys` | `id`, `app_id`, public `prefix`, keyed `digest`, authorized `scopes`, `created_at`, optional `expires_at` and `revoked_at`. Store no raw key. | Unique prefix and digest. Index app for rotation. |
| `model_configs` | `id`, logical `alias`, `version`, `tier`, `provider`, upstream `model`, allowlisted `endpoint_ref`, `context_limit`, `output_limit`, `capabilities`, `enabled`. | Unique alias and version. Only the kill switch changes in place. |
| `price_versions` | `id`, `config_id`, effective `valid_from`, per-million USD `input_rate`, `output_rate`, optional `cached_rate` and evidence `source_ref`. | Unique config and start. Select latest effective rate at admission. |
| `routing_policies` | `id`, `app_id`, `version`, validated `rules` and `created_at`. Rules hold weights, floors, allowed deployments, priorities, time limits, attempts and quotas. | Unique app and version. Insert a new version for changes. |

### Conventions for both schema pages

Use UUID primary keys named `id` unless a parent key is specified instead. Foreign keys point to the named parent. Correlation IDs and provider references are external identifiers. Use UTC `timestamptz`, integer counts, checked statuses and exact nonnegative prices. Validate structured JSON against a versioned schema.

Create the application with no active policy, then add its policy and bind it within the same transaction. Use composite foreign keys to prevent mixing applications, credentials and policies. Disable access immediately on revocation. Retain referenced identities and configuration versions until their dependent records expire.

## The database behind a charge

A child table with a unique parent key can hold at most one row per parent. This makes a second settlement detectable. Keep failed attempts even if the final response succeeds.

| Table | Fields and meaning | Index or invariant |
|---|---|---|
| `request_logs` | `id`, `app_id`, `key_id`, `policy_id`, `correlation_id`, `started_at`, `latency_ms`, `status`, `http_status`, safe `decision` and `cache_hit`. | App and time, key and time. Decision stores scores, exclusions and chosen alias. |
| `attempts` | `id`, `request_id`, ordinal `seq`, `config_id`, `price_id`, `provider_ref`, `started_at`, `latency_ms`, `status`, `estimated_usd` and `hold_usd`. | Unique request and seq. Index config and time, pending state and age. |
| `token_usage` | Primary `attempt_id`, `input_tokens`, `cached_tokens`, `output_tokens`, `reasoning_tokens` and measurement `source`. | Detail counts cannot exceed their parent counts. Missing usage stays unknown. |
| `cost_records` | Primary `attempt_id`, `amount_usd`, calculation `basis` and `settled_at`. One settlement per call. | Index settlement time. Audited corrections use signed adjustments. |
| `budgets` | `id`, `app_id`, `period` (day or month), `limit_usd`, change `revision` and `updated_at`. | Unique app and period. Reject a new limit below committed exposure. |
| `budget_windows` | `id`, `budget_id`, UTC `starts_at`, frozen `limit_usd`, running `held_usd` and `spent_usd`. | Unique budget and start. Change current limit under lock for immediate edits. |
| `budget_events` | `id`, `window_id`, optional `attempt_id`, `request_id`, `kind`, signed `held_delta`, `spent_delta`, unique `event_key`, `created_at`. | Window and time, attempt. Link hold and release to the same original windows. |
| `failure_events` | `id`, `attempt_id`, safe error `category`, `action`, optional `next_attempt_id`, `created_at`. | Attempt and time. Record fallback, retry or stop. |
| `idempotency_keys` | `app_id`, `endpoint`, `key_digest`, `body_digest`, original `request_id` and `expires_at`. | Composite primary key on first three. Index expiry. |

**Retention proposal.** Keep resolved idempotency claims for 24 hours, detail and linked financial evidence for 13 months, sanitized traces for 7 days and aggregate metrics for 30 days. Never purge pending disputes. The repository dictionary covers adjustment and audit tables, deletion order and field constraints.

## How to know what went wrong

A customer cares about the total delay and bill. An operator needs to see which provider failed. Measure both at their own boundaries. A request with a recovered failure counts as one success, two attempts and one fallback.

| Signal | Proposed Prometheus metric | How to use it |
|---|---|---|
| Demand and errors | `rl_requests_total{outcome}` | Separate success, rejection, timeout and server error. |
| Time | `rl_request_duration_seconds` and `rl_attempt_duration_seconds{tier}` | Histograms for end-to-end and provider p95. |
| Routing | `rl_selections_total{tier}`, `rl_attempts_total{tier,result}` | Count initial decisions and all actual calls separately. |
| Reliability | `rl_fallbacks_total{from_tier,to_tier}` | Spot increased dependence on an alternate deployment. |
| Spend | `rl_tokens_total{tier,direction}` and `rl_cost_usd_total{tier}` | Count reported tokens and positive settlements. SQL handles adjustments. |
| Limits and cache | `rl_budget_denials_total{period}` and `rl_cache_total{result}` | Track denials and hits divided by hits plus misses. Exclude bypasses. |
| Reconciliation | `rl_oldest_hold_seconds` | Alert on unresolved charges. Export from one elected collector. |

### Read p95 in Grafana

The 95th percentile is the delay at or below which roughly 95% of requests finish. With classic histograms, aggregate buckets across workers before estimating the percentile.

```promql
histogram_quantile(0.95,
  sum by (le) (rate(rl_request_duration_seconds_bucket[5m]))
)
```

Provision five views in source control. **Cost** shows USD per hour and tokens by tier. **Model performance** compares mix and attempt outcomes. **Recovery** shows failures and fallback rates. **Budget** shows denials and aged holds. **Latency** compares gateway and provider distributions. Use an authorized SQL report for individual balances.

### Follow a single request

Emit structured JSON with IDs, route template, result, selected alias and elapsed time. Trace validation, planning, reservation, each provider attempt and settlement. Keep prompts, credentials, URLs with query strings and raw exceptions out. Never label metrics with user, key or request IDs. Test the metrics output with a known secret marker and ensure it is absent.

## What must be true before real traffic

The local lab binds to loopback by default. The production design adds shared enforcement, tested recovery and operational controls before accepting external requests.

### Reliability policy

- **One deadline and one retry owner.** Budget every step against a monotonic deadline. Use LiteLLM's asynchronous SDK call with retries disabled and verify outbound call counts at the transport. Permit at most two attempts total, including fallback. Verify that no client or proxy retries remain.
- **Classify before retrying.** Never retry malformed requests, invalid credentials or a policy refusal. For a retryable, safely repeatable rejection use capped exponential backoff with full jitter, honor Retry-After and stop if time or funds are insufficient. A timeout after dispatch is ambiguous. Do not replay it automatically.
- **Circuit breaker.** As initial test settings, open a deployment for 30 seconds after five consecutive transient failures. Redis grants one half-open probe. Close on success, reopen on failure. For ranking, use a rolling five-minute failure fraction and p95. Use conservative configured defaults until 20 observations.
- **Outages.** Paid traffic fails closed if required identity, limit or accounting state is unavailable. A cache-only outage bypasses cache. Return 429 for a caller quota, 503 for unavailable capacity, 504 for an exhausted deadline and 502 for an invalid upstream reply.

### Security, deployment and scale

| Area | Required control and proof |
|---|---|
| Access | TLS, scoped high-entropy bearer keys, rotation, revocation, audit events and tenant isolation. Read secrets at runtime. Deny caller-supplied provider endpoints and unauthorized priority changes. |
| Abuse and privacy | Enforce request size, token, request-rate and concurrency caps. A short atomic Redis script updates the counter and expiry together. Disable body logging and response caching by default. Test cross-tenant denial. |
| Release | Run one Alembic migration job. Use health checks and Compose dependency conditions for local startup. Docker isolates the dependencies. GitHub Actions runs pytest and upgrade tests with synthetic data on pull requests. |
| Operations | Deploy stateless replicas behind a load balancer, one process per container. Bound connection pools and in-flight calls. Drain before shutdown. Back up PostgreSQL and rehearse restore, rollback and stuck-hold recovery. |

**Scale trigger.** Measure pool waits and per-application lock time before adding infrastructure. Move reporting off the write path first. A hot spending window serializes admissions by design. Partition unrelated applications before considering more complex quota allocation.

## How to prove whether routing saves money

The comparison must answer two questions. How much does a useful answer cost? Which categories lose quality when you route them to cheaper models?

### A reproducible arithmetic exercise

The repository includes 12 synthetic prompts, hand-assigned tiers and fictional token counts. Assume the same 5,785 input and 1,057 output tokens under each strategy, the rates on page 7, one call per case and no cache. For this illustration all deployments have sufficient context and time.

| Strategy | Total USD | Mean USD per request | Below premium |
|---|---:|---:|---:|
| Always premium | 0.0358240 | 0.00298533 | 0% |
| Always economy | 0.0017912 | 0.00014927 | 95.00% |
| Planned mix of 5 economy, 4 standard, 3 premium | 0.0146418 | 0.00122015 | 59.13% |

**No model generated an answer for this calculation.** The table checks arithmetic only. The long-summary case alone accounts for $0.01701 of the $0.0211822 difference from premium. A different workload could change the conclusion completely. Economy has the lowest price here. Whether its answers pass is unknown.

### The experiment for Phase 16

1. **Freeze the comparison.** Expand to a held-out, representative set. Freeze the model revisions, price snapshots, output limits, concurrency, policy version and rubric. Keep development cases out of the final evaluation. Use synthetic or consented inputs.
2. **Run three arms.** Send each case to a fixed premium deployment, a fixed economy deployment and the router. For baseline comparisons bypass tier preferences only in an isolated harness. Enforce safety, capability and spending limits in every arm. Interleave order, repeat runs, disable cache and report warm-up separately.
3. **Grade blind.** Check exact answers, parse structured outputs and use isolated tests for code. For open questions, hide the model and have reviewers score correctness, coverage and unsupported claims. Count empty, rejected and failed requests as unsuccessful. Report per-language and per-task results.
4. **Publish results.** Report total and mean spend, mean and p95 end-to-end latency, errors, rejections, fallbacks, input and output tokens, pass rate and cost per passing answer. Include all billed attempts. Show pending spend separately and defer final savings until reconciled.

> **Proposed release gate**  
> Savings = 100 × (1 - routed cost / premium cost), provided premium cost is positive. Only claim a win if savings are positive, the quality loss is within a predeclared margin and latency stays within the target. Include uncertainty and sample sizes.

## Learning path from HTTP to budgets

At **seven hours per week**, budget about eight weeks for the MVP and 17 weeks for all 116 hours. These are study estimates. Finish each phase by explaining the test in your own words.

| Phase and time | Build and understand | Finish when you can demonstrate |
|---|---|---|
| 0 · 3 h | Architecture. Trace a request and distinguish estimate, hold and settlement. | Predict the decision at $0.020 and $0.003 remaining and justify both. |
| 1 · 5 h | FastAPI. Separate validation, lifecycle and a local fixed completion. | Send valid and invalid requests. Show unique IDs and prove rejected prompts stay out of logs. |
| 2 · 7 h | Providers. Define one async attempt contract. Implement a fake and a LiteLLM SDK adapter against a local chat completion stub. | Select each configured deployment in a test. Simulate usage, rejection and timeout without spending money. |
| 3 · 5 h | Analyzer. Extract task, size, code, math and reasoning features. | Explain every point in a score. Test short proofs, Bangla, large inputs and boundary values. |
| 4 · 7 h | Router. Implement an interchangeable policy with filters, ranking and reasons. | Change only the deadline or quality floor and predict the new plan. Verify ties and empty candidate lists. |
| 5 · 5 h | Cost. Use versioned prices and Decimal. Normalize token details. | Reproduce all four values on page 7. Missing usage is never recorded as free. |
| 6 · 9 h | PostgreSQL. Create migrations, scoped keys, request history, price snapshots and receipt queries. | Migrate an empty database, restart, then retrieve an old decision after a price change. |
| 7 · 6 h | Redis. Add atomic rate windows and short-lived statistics. Keep cache disabled by default. | Verify request N+1 returns 429. Test expiry and tenant separation with two workers. |
| 8 · 9 h | Budgets. Reserve and settle both windows in one transaction per state change. | Race two $0.0035 attempts against $0.005. Exactly one gets through. Duplicate settlement changes nothing. |

### MVP demonstration

Send a factual question, a long summary and a difficult coding request. Compare the three explanations with the ledger. Lower the available balance until a request is denied, then show the provider call counter stayed unchanged. This is the first useful portfolio milestone.

## Learning path from failures to release

Continue with the same API contract. Implement tests in each phase. The dedicated testing phase brings the components together under failure.

| Phase and time | Build and understand | Finish when you can demonstrate |
|---|---|---|
| 9 · 9 h | Deadlines, backoff, fallback and a Redis circuit breaker. | A confirmed premium failure reaches a second eligible premium deployment or fails explicitly. An unknown charge stays held. |
| 10 · 5 h | Prometheus counters and histograms. | A two-attempt success increments the right counters. No key, prompt or unbounded label appears. |
| 11 · 5 h | Provision Grafana views from versioned files. | Recreate a clean dashboard, trigger a spike and trace it to attempts. |
| 12 · 7 h | Harden the existing key system, audit scopes, cap load and isolate tenants. | A revoked key is denied. Another application cannot read a receipt or alter a budget. |
| 13 · 9 h | pytest integration, mock-provider scenarios and crash tests. | Simulate a timeout, duplicate POST, stale hold, database restart and invalid upstream response. |
| 14 · 6 h | Build a Docker image and Compose stack, including one migration job. | A fresh checkout becomes ready without paid credentials. Shutdown drains active work. |
| 15 · 5 h | GitHub Actions checks, image build and controlled deployment. | A failing migration blocks release. Pull requests need no provider secrets. |
| 16 · 9 h | Load test and benchmark three strategies under the same conditions. | Publish raw rows, quality rubric, confidence intervals and resource saturation points. |
| 17 · 5 h | Write the case study, runbook and GitHub demonstration. | A peer can run the demo, change a policy, reproduce a result and explain one trade-off. |

### When should you try a smarter policy?

Keep the rule policy as a baseline. If errors cluster by language or task, try an inexpensive classifier or embedding neighbors. Use a calibrated judge offline with human spot checks. Estimate success by task and deployment from controlled trials before trusting historical data. Logged decisions alone bias comparisons.

Only experiment with a constrained contextual bandit after you have safe alternatives and a measurable reward. Explore reinforcement learning if sequences of decisions genuinely affect later outcomes. All strategies must pass the same budget and capability checks.

## Prove the HTTP contract in your first task

**Goal for your first session.** Run a gateway that can prove it is alive, report readiness and return one predictable completion without sending the prompt anywhere. Try it yourself first, then compare your work with the optional reference in the ZIP.

### Build in this order

1. In `app/contracts.py`, allow only text messages with roles `system`, `user` or `assistant`. Require a user message. Reject empty text, unsupported fields, streaming and unreasonable token limits.
2. In `app/main.py`, build the app factory. Mark readiness at startup and clear it during shutdown. Give every request a fresh ID. Reject invalid payloads with a safe error body and return a fixed assistant message for valid input.
3. In `tests/test_gateway.py`, exercise the app with HTTPX and pytest. Check the status, headers, response envelope, logs and shutdown state. Run the project locally before adding a provider.

### Run the reference on Windows

From the extracted repository folder in PowerShell, with Python 3.12 installed, run the following commands. Directly invoking the virtual environment avoids activation-policy issues.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --no-access-log
```

In a second terminal in the same folder, run `curl.exe -i http://127.0.0.1:8000/ready` and then `.\.venv\Scripts\python.exe examples/chat.py`. For Linux and macOS, use the README commands.

| Check | Expected result |
|---|---|
| Ready server | HTTP 200 with `{"status":"ready"}` |
| Valid chat | `model` is `mock-local`, assistant content is `OK` and the ID changes each time. No usage is fabricated. |
| Empty messages or streaming | HTTP 400 with a sanitized error and request ID. |
| Wrong directory or port in use | Start in the folder containing `app`. Stop the other server or use a new port and update the client URL. |

**Exercise.** Add a test for a conversation with only assistant messages. Explain why a live process can return 503 on readiness. Your next task is to replace the fixed response with a fake provider interface while keeping the public tests green.

## Official references and next checks

Use these links at the integration point. The tier names, price examples, endpoints beyond the documented chat subset, thresholds and retry policy are project choices.

| Integration | Reference and what to verify |
|---|---|
| Gateway HTTP | [Local API](../README.md#current-api) documents supported chat fields, completion limits and simulated usage. |
| FastAPI | [Lifespan](https://fastapi.tiangolo.com/advanced/lifespan/), [middleware](https://fastapi.tiangolo.com/tutorial/middleware/), [validation errors](https://fastapi.tiangolo.com/tutorial/handling-errors/) and [async tests](https://fastapi.tiangolo.com/advanced/async-tests/) cover the local reference. |
| HTTPX and Uvicorn | [ASGI transport and lifespan](https://www.python-httpx.org/advanced/transports/) and [server settings](https://uvicorn.dev/settings/) explain in-process tests and loopback binding. |
| LiteLLM | [Python SDK](https://docs.litellm.ai/docs/python_sdk), [input parameters](https://docs.litellm.ai/docs/completion/input), [usage](https://docs.litellm.ai/docs/completion/usage) and [errors](https://docs.litellm.ai/docs/exception_mapping) guide a single-attempt adapter. |
| PostgreSQL and migrations | [Row locks](https://www.postgresql.org/docs/current/explicit-locking.html), [numeric precision](https://www.postgresql.org/docs/current/datatype-numeric.html), [conflict handling](https://www.postgresql.org/docs/current/sql-insert.html) and [Alembic migrations](https://alembic.sqlalchemy.org/en/latest/tutorial.html). |
| Redis | [Rate limiting](https://redis.io/docs/latest/develop/use-cases/rate-limiter/) and [atomic scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/) explain shared counters and short server-side operations. |
| Observability | Prometheus [instrumentation](https://prometheus.io/docs/practices/instrumentation/), [histograms](https://prometheus.io/docs/practices/histograms/) and [scrape configuration](https://prometheus.io/docs/prometheus/latest/configuration/configuration/), plus [Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/). |
| Delivery | Docker Compose [startup order](https://docs.docker.com/compose/how-tos/startup-order/) and [secrets](https://docs.docker.com/compose/how-tos/use-secrets/), [pytest](https://docs.pytest.org/en/stable/getting-started.html) and [Python in GitHub Actions](https://docs.github.com/en/actions/tutorials/build-and-test-code/python). |
| Security | OWASP [REST security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html) and [safe logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) cover access, transport and sensitive fields. |

### Before connecting a real provider

Pin the dependency versions, check the vendor's current rates and capabilities, confirm tokenizer and reasoning-token semantics, run a local stub to count actual outbound requests and test missing usage. Keep real traffic off until you can recover a crash after dispatch.

> **Portfolio challenge**  
> Record a short demo in which a model fails, the application still gets a useful answer and your ledger explains the cost. Then tighten the budget and show why the same fallback becomes ineligible.
