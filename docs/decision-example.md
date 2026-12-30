# Worked decision receipt

This example illustrates a planned API response for the case in the workbook. It is a design fixture. The local lab implements only health, readiness and chat.

`GET /v1/router/explain?request_id=00000000-0000-4000-8000-000000000062` will require a scoped bearer key. The request ID is opaque. No prompts appear in the URL. The response reads the saved policy snapshot and has no side effects.

```json
{
  "request_id": "00000000-0000-4000-8000-000000000062",
  "policy": "rules-v1",
  "task": "code_comparison",
  "complexity": 0.62,
  "points": {
    "size": 10, "characters": 4, "history": 5, "code": 15,
    "math": 0, "long_context": 0, "structured_text": 8, "reasoning": 20
  },
  "minimum_tier": "standard",
  "selected_model": "standard-a",
  "served_model": "standard-a",
  "reason": "The comparison requires standard quality. Standard-a is the least expensive model within the time and budget limits.",
  "excluded": [{"model": "economy-a", "reason": "quality_floor"}],
  "conditional_fallback": "premium-b",
  "deadline_ms": 2000,
  "predicted_provider_p95_ms": 850,
  "estimated_usd": "0.002100",
  "reserved_usd": "0.003500",
  "settled_usd": "0.001930",
  "released_usd": "0.001570",
  "budget_status": "within_limit",
  "usage": {"prompt_tokens": 1210, "completion_tokens": 240, "total_tokens": 1450},
  "attempts": 1,
  "fallback_used": false
}
```

## How to implement the policy later

The strategy interface accepts a request description, immutable application rules and an observation snapshot. It returns candidate IDs, exclusions, numeric inputs, reason codes and a policy revision. Keep tenant checks, price validation, reservations and dispatch outside the replaceable strategy. A future learned ranker must never override them.

- **Cold start.** Configure a conservative latency estimate per deployment. Estimate output from the smaller of the authorized cap and a task-specific default, then replace the default with a validated rolling median when samples are sufficient. The hold always uses the safe bound.
- **Conflicting constraints.** Reject unsupported input first, then missing capability or quality, then unhealthy or too-slow capacity, then insufficient budget. Return typed reasons in authorized metadata without revealing another tenant or provider credentials. Distinguish an unachievable target at admission from a timeout after dispatch.
- **Retry owner.** Use the documented LiteLLM Python SDK `acompletion` entry point with selected server-side configuration. Pass `num_retries=0` and verify the actual upstream count with an HTTP stub. Confirm provider SDK settings and any other retry layers separately. Do not stack a second automatic router. Adapt the output cap only when provider behavior is verified. A malformed response can still be billable.
- **Cache policy.** Disable reuse by default. Allow only explicitly approved deterministic, nonsensitive workloads. Use an opaque keyed fingerprint over the authenticated application, principal, current policy, model revision, prompt, output controls and all applicable generation options. Enforce authorization on reads. Keep values encrypted, set a short expiry and invalidate on policy or access changes. Never reuse an error. A cache hit incurs no new provider calls or charges. Track logical usage apart from billed usage.
- **A useful distinction.** A cache entry can answer equivalent work. An idempotency claim prevents duplicate execution of a specific operation. A correlation ID connects related work, which may be intentionally different.

### First policy tests

1. Compare 0.29 with 0.30 and 0.69 with 0.70. The minimum tier must change at the exact boundary.
2. Repeat the same input, policy, observations and price snapshots. Expect identical candidate order and code reasons.
3. Give two qualified deployments expected costs of $0.00210 and $0.00225 and p95s of 850 and 600 ms. The default policy picks the cheaper option. An authorized urgent request picks the faster one if both holds fit.
4. Leave only a cheap deployment available for a mandatory premium task. The router must decline it.
5. Simulate an early rejection versus a late failure. Recompute the time available to the second deployment, including backoff and finalization.
