# RouteLedger progress

[Project brief and agent rules](projectbrief.md) · [Five-day plan](FIVE-DAY-PLAN.md) · [Local setup](README.md#quick-start)

## Current handoff

| Item | Current state |
|---|---|
| Last verified | 2026-12-30 · Asia/Dhaka · Python 3.12.15 |
| Sprint | **DONE** · Days 1–5 complete · 30 December 2026 to 3 January 2027 |
| Working | Mock chat persists receipts and exact spend in SQLite. A confirmed unbilled rejection can trigger one eligible alternative. Timeouts retain their reservation. `/metrics` reports dispatches and settled spend. |
| Next task | **D5.3 · DONE** · Rehearse the verified walkthrough. |
| Blockers | None for the local demo. |

**Resume here.** Run `.\.venv\Scripts\python.exe -m examples.demo` and follow the [two-minute walkthrough](README.md#two-minute-walkthrough). The five-day implementation scope is complete.

## Milestones and acceptance checks

### Day 1 · 30 Dec · DONE

- [x] **D1.1** Verify health, readiness, input validation, request IDs, sanitized logs and fixed chat behavior.
- [x] **D1.2** Reproduce 12 preview decisions and the standard, premium and no-eligible-model scenarios.
- [x] **D1.3 · DONE** · The coding fixture earns 15 code points and 20 reasoning points. Economy falls below the standard floor. Standard needs 850 + 100 ms, so 949 ms excludes it and 950 ms admits it. The synthetic task of spelling the word “proof” triggered the proof override and selected premium. Matching a keyword without recognizing its use in a spelling task can inflate simulated cost.
- [x] **D1.4 · DONE** · Docker CLI unavailable. Selected file-backed SQLite. An isolated test commits a synthetic integer, closes the writer and reads the value through a fresh connection.

### Day 2 · 31 Dec · DONE

- [x] **D2.1 · DONE** Add a single-attempt provider interface and counting fake in `app/providers.py`. Test the LiteLLM mock adapter offline and pin the tested version.
- [x] **D2.2 · DONE** Connect [chat](app/main.py) to the server-controlled policy. Return the serving alias and label simulated usage.
- [x] **D2.3 · DONE** Test all three tiers, rejected requests with zero provider calls, and sanitized provider errors.

### Day 3 · 1 Jan · DONE

- [x] **D3.1 · DONE** Restarted the app against the same isolated SQLite file, retrieved the receipt and checked that the synthetic prompt and credential marker were absent from the file.
- [x] **D3.2 · DONE** Verified exact USD 0.00193 settlement for 1,210 input and 240 output tokens, rejection of duplicate settlement, and outstanding exposure for missing usage and timeouts. A cap one nano-USD below the maximum denied dispatch. Equality allowed one attempt.
- [x] **D3.3 · DONE** Reconciled a stored receipt with `GET /v1/costs` after restart. Unknown request IDs returned 404. Ran the updated sample client on loopback.

### Day 4 · 2 Jan · DONE

- [x] **D4.1 · DONE** A confirmed unbilled standard rejection releases its reservation. The router checks eligibility again using the remaining deadline and cap, excludes standard, and records premium as the serving tier. A second rejection ends the request.
- [x] **D4.2 · DONE** A cap one nano-USD below the premium maximum, insufficient remaining time, and a premium quality floor each blocked a second dispatch. A first-attempt timeout retained its full hold and stopped. A timeout on the fallback also remained unresolved.
- [x] **D4.3 · DONE** The receipt, aggregate costs and [metrics sample](examples/fallback.prom) reconcile one success, two attempts, one fallback and one settled charge of USD 0.000044000. Verified bounded labels and one local latency observation.

### Day 5 · 3 Jan · DONE

- [x] **D5.1 · DONE** Run 12 cases under economy-only, premium-only and actual policy selection. Save 36 rows without using expected tiers as policy inputs.
- [x] **D5.2 · DONE** Report simulated costs, tokens, errors, fallbacks and local mean and p95 latency. State which quality and provider metrics remain unmeasured.
- [x] **D5.3 · DONE** Verify a clean installation, passing suite and key-free demo. Update the README and prepare a two-minute walkthrough.

**DEFERRED** · Redis coordination, distributed budgets, full authentication, streaming and public deployment. Grafana and CI are optional after the demo passes.

## Verification baseline · 2026-12-30

Run from the repository root using the project virtual environment. Preserve these initial results for comparison.

| Command | Observed result |
|---|---|
| `python -m pytest -q` | 30 passed |
| `python preview.py` | 5 economy, 4 standard, 3 premium. The coding example selected standard, then premium with standard unavailable, then no model with a 900 ms deadline. |
| `python evals/check_costs.py` | 12 worksheet rows matched. The planned mix cost USD 0.0146418 versus USD 0.0358240 for premium. The 59.13% difference uses fictional prices and assigned tiers. |

No provider calls ran. The worksheet validates arithmetic only. D5.1 remains open.

## Work log

Keep the handoff and checkboxes current. Append one entry per verified change or blocker. Use **TODO**, **IN PROGRESS**, **BLOCKED**, **DONE** or **DEFERRED**. Check a task only when the recorded evidence covers its acceptance criteria. For a blocker, record the failed check and what would unblock it. Preserve previous entries and omit credentials and private inputs.

| Date in Dhaka | Agent and task | Status | Change and evidence | Next action |
|---|---|---|---|---|
| 2026-12-30 | Progress keeper · D1.1–D1.2 | DONE | Inspected the gateway and routing code, ran all three baseline commands above and initialized this tracker. | D1.3 boundary test and counterexample |
| 2026-12-30 | Lead · Agent setup | DONE | Added projectbrief.md, linked the tracker from AGENTS.md and README.md, and matched each daily prompt to the task IDs below its milestone. No application behavior changed. | Resume D1.3 in tests/test_routing.py |
| 2026-12-30 | Lead · D1.3 | DONE | Extended tests/test_routing.py. Routing suite 14 passed, full suite 30 passed. A direct preview returned override proof and tier premium for the spelling task. Reproduced the 12 preview selections, refusal and worksheet baseline above. | D1.4 check Compose and test storage |
| 2026-12-30 | Lead · D1.4 | DONE | `docker compose version` could not run because Docker was unavailable. PostgreSQL connection check unrun. Added tests/test_storage_setup.py. `python -m pytest -q tests/test_storage_setup.py` passed (1), full suite passed (31). Git metadata unavailable in this folder, so no milestone commit. | D2.1 implement the one-attempt interface and counting fake |
| 2026-12-30 | Lead · D2.1–D2.3 | DONE | Added app/providers.py and tests/test_providers.py, routed chat in app/main.py, updated tests/test_gateway.py and README.md, and pinned LiteLLM 1.116.0 in requirements-dev.txt. The SDK served all three aliases with external networking blocked. The fake counted zero calls for preview, malformed input and denial, and one per timeout, missing-usage or generic provider failure. Targeted gateway/provider tests passed (27). Full `python -m pytest -q` passed (42), `python -m pip check` passed. Preview and worksheet reproduced the Day 1 baseline. Git metadata remains unavailable. | D3.1 write a restart test using an isolated SQLite file |
| 2026-12-30 | Lead · D3.1–D3.3 | DONE | Added app/ledger.py, tests/conftest.py and tests/test_ledger.py. Updated app/main.py, app/routing.py, tests/test_gateway.py, .gitignore, README.md and examples/chat.py. Baseline suite passed (42). Targeted ledger/gateway checks passed (30), full `python -m pytest -q` passed (46), and `python -m pip check` passed. Preview and worksheet matched the baseline. Ran `python examples/chat.py` against local Uvicorn in mock mode with a temporary database. The receipt settled USD 0.000002200 with zero pending attempts. Git metadata unavailable. | D4.1 add the confirmed-unbilled rejection test described above |
| 2026-12-30 | Lead · D4.1–D4.3 | DONE | Updated app/main.py, app/providers.py, app/ledger.py, requirements-dev.txt and README.md. Added app/metrics.py, tests/test_recovery.py and examples/fallback.prom. Gateway/ledger baseline passed (30), targeted recovery/gateway/ledger tests passed (37), full `python -m pytest -q` passed (53) and `python -m pip check` passed. Preview and worksheet reproduced the baseline. Captured the fallback scrape against a temporary SQLite file. Git metadata unavailable. | D5.1 reproduce the preview and reuse its chunking for the 36-row runner. |
| 2026-12-30 | Lead · D5.1–D5.2 | DONE | Shared the fixture builder in preview.py, added evals/run.py, evals/results.csv and tests/test_evaluation.py. Updated evals/README.md and README.md. From a clean copy, `python evals/run.py --output results-local.csv` reproduced all 36 pairs and monetary totals. Router and premium completed 12/12 at USD 0.006860800 and 0.026792000. Economy denied 7/12. Zero errors, fallbacks or pending charges in the comparison. Timings vary by run. | D5.3 verify clean setup and walkthrough |
| 2026-12-30 | Lead · D5.3 | DONE | Added examples/demo.py, README walkthrough and release checklist. The Windows launcher could not locate 3.12. Used `uv venv --python 3.12` and `uv pip install --python <clean-python> -r requirements-dev.txt` with package index access. Clean Python 3.12.15, dependency check passed (72 packages), `python -m pytest -q` passed (55). Preview and worksheet matched baseline. `python -m examples.demo` verified four requests, one fallback, zero attempts for the denial and USD 0.000112600 settled. Uvicorn on loopback passed readiness and examples/chat.py reconciled USD 0.000002200. Filename and common credential-pattern scan found no matches. Git metadata unavailable. | Rehearse with `.\.venv\Scripts\python.exe -m examples.demo` |
| 2026-12-30 | Lead · D5.3 local kickoff | DONE | Started Uvicorn in mock mode on 127.0.0.1:8000. Readiness returned ready and /docs returned 200. The sample client recorded one economy attempt and reconciled USD 0.000002200 with zero pending attempts. | Open the local /docs page and try a coding request. |
| 2026-12-30 | Lead · Local metadata cleanup | DONE | Removed vendor references from app/providers.py and docs/architecture.md. Scanned project files and live /docs, /redoc and /openapi.json. Full suite passed (55), including the offline SDK test. Restarted the loopback mock gateway and verified readiness. | Open /docs to use the running gateway. |
| 2026-12-30 | Lead · Repository publication | DONE | Pushed the project to the private Rafid34/RouteLedger repository on main. Verified remote project commit f531fd4 against local HEAD. Full suite passed (55). | Open the GitHub README and follow the quick start. |
| 2026-12-30 | Lead · Repository visibility | DONE | Set Rafid34/RouteLedger to public and verified anonymous access to the README on main. | Open the public README for the demo quick start. |
| 2026-12-30 | Lead - README edit | DONE | Removed the final license recommendation section and verified the README ends with the deployment guidance. | Use the README quick start for the demo. |

Copy this row to the end of the table for the next update.

```markdown
| YYYY-MM-DD | Agent · task ID | STATUS | Files changed, command and observed result or blocker | Next task ID and action |
```
