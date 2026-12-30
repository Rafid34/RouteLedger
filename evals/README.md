# Evaluation design

## Simulated gateway comparison

Run `python evals/run.py --output results-local.csv` for a fresh CSV and summary. The [saved run](results.csv) uses Python 3.12 on Windows, a single trial per case and strategy, fictional mock-v1 pricing and the deterministic fake. Rows appear in fixture order, economy then premium then router. Receipts supply settled charges, recorded usage, pending attempts and outstanding exposure. The runner checks totals against the cost endpoint. Token totals include known usage only. An unresolved attempt retains its exposure. Local mean and nearest-rank p95 cover the chat POST, with receipt lookup outside the timer. Times vary across runs.

## Pricing worksheet

Run `python evals/check_costs.py` from the repository root. The calculator checks each cell of [the cost illustration](illustration.csv) against [the 12 inputs](cases.csv). It uses fictional token counts and rates. It has no provider, network, tokenizer or router dependency. The assigned tiers describe intended policy behavior and may be wrong for real answers.

For q08 the preview and comparison split the complete [synthetic meeting minutes](minutes.txt) into 15,000-character messages before the final instruction. The numeric assumptions in the CSV do not come from tokenizing these files. For q09 use an application minimum of standard, for q12 use premium, and for other cases allow economy before applying the task and score rules. All cases assume enough context, budget and time. Use a separate, unlabeled holdout for release claims.

The three pricing pairs, in USD per million input and output tokens, are 0.20 and 0.60 for economy, 1 and 3 for standard, 4 and 12 for premium. Each example uses the same assumed counts under every model. Divide the sum of input times input price and output times output price by one million.

| Arm | Total USD | Mean USD | Quality, time and failures |
|---|---:|---:|---|
| Economy | 0.0017912 | 0.00014927 | Unmeasured |
| Premium | 0.0358240 | 0.00298533 | Unmeasured |
| Planned mix | 0.0146418 | 0.00122015 | Unmeasured |

The 59.13% difference from premium is sensitive to q08. Compare it again after excluding q08. Does your conclusion change? Explain why economy-only also needs a quality check.

## What to collect later

One row per logical request should include case ID, category, arm, trial, seed where supported, policy and price versions, actual serving alias, attempted aliases, final status, fallback flag, input and output totals, unresolved spend, settled USD, end-to-end milliseconds and blinded rubric outcome. Preserve a separate attempt table for retries. Never store personal prompts in benchmark artifacts.

| Metric | Definition |
|---|---|
| Mean / total USD | Sum all settled attempt charges plus adjustments. Divide by offered request count for mean. Disclose pending amounts. |
| Average and p95 delay | Measure from ingress to the last byte, including waits and retries. Use the nearest-rank p95 over raw values. Report successes and all requests separately. |
| Error and rejection rates | Report provider or gateway failures and policy denials separately over all offered requests. Show timeouts. |
| Fallback rate | Requests actually sent to a different deployment after an initial attempt, divided by dispatched requests. Also report retries to the same deployment. |
| Quality | Count correct completed answers divided by offered requests. Report answer-only accuracy separately. Require all critical rubric elements. |
| Cost per pass | Total spend divided by passing requests. Undefined when none pass. |
| Tokens | Sum all attempts. Do not count cached and reasoning subfields twice. Disclose missing usage. |
| Savings | 100 times one minus the routed to premium total-cost ratio. Undefined if premium spend is zero or reconciliation is incomplete. |

Freeze the primary quality criterion before scoring. An example for a larger held-out dataset is a maximum 2 percentage point drop in pass rate against premium, with a paired confidence interval and a target p95. Twelve examples cannot establish that margin. Blind reviewers to strategy and randomize run order. Use paired resampling by case, not by repeated response. Present categories and absolute counts with any averages. Preserve the measurement environment and the commit hash.

### Separate functional and fault scenarios

| Scenario | Expected behavior after implementation |
|---|---|
| High priority | Prefer a faster candidate within the authorized price ceiling. Reject self-promotion. |
| Budget too low | No provider call, explicit denial, no leaked hold. |
| Two parallel reservations | With $0.005 left and $0.0035 per hold, exactly one attempt is admitted. |
| Premium rejection | A second healthy premium deployment can serve a hard premium request if affordable and timely. No silent downgrade. |
| Provider timeout after dispatch | Keep a pending hold. Reconcile. Do not issue an automatic duplicate. |
| Repeated cacheable request | With explicit opt-in, identical authorized requests can reuse a result. Changing application, user, policy, model version or sampling settings must miss. |
| Rate limit | Exactly N calls are allowed per configured fixed window, then 429. Verify expiry. |
| Token details | Cached and reasoning tokens are subsets when the vendor specifies it. Duplicate settlement is harmless. |

For load tests use a local synthetic provider first. Increase concurrency in measured steps and report throughput, error rate, pool wait, lock contention and p95. Keep a separate, capped run for provider quality and pricing. Never infer inference speed from the fixed HTTP reply.
