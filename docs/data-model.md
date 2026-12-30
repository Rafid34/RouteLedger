# PostgreSQL design dictionary

**Design only.** Turn these definitions into Alembic migrations in Phases 6 and 8. Begin with identities and one immutable price snapshot, then add transactions. The HTTP lab needs no database.

## Relationships

```mermaid
---
config:
  theme: dark
  fontFamily: '"Times New Roman", Times, serif'
---
erDiagram
    USERS ||--o{ APPLICATIONS : owns
    APPLICATIONS ||--o{ API_KEYS : grants
    APPLICATIONS ||--o{ ROUTING_POLICIES : versions
    APPLICATIONS ||--o{ REQUEST_LOGS : receives
    API_KEYS ||--o{ REQUEST_LOGS : authenticates
    ROUTING_POLICIES ||--o{ REQUEST_LOGS : explains
    REQUEST_LOGS ||--o| IDEMPOTENCY_KEYS : claims
    REQUEST_LOGS ||--o{ ATTEMPTS : tries
    MODEL_CONFIGS ||--o{ PRICE_VERSIONS : prices
    PRICE_VERSIONS ||--o{ ATTEMPTS : values
    ATTEMPTS ||--o| TOKEN_USAGE : measures
    ATTEMPTS ||--o| COST_RECORDS : settles
    COST_RECORDS ||--o{ COST_ADJUSTMENTS : corrects
    ATTEMPTS ||--o{ FAILURE_EVENTS : reports
    APPLICATIONS ||--o{ BUDGETS : limits
    BUDGETS ||--o{ BUDGET_WINDOWS : opens
    BUDGET_WINDOWS ||--o{ BUDGET_EVENTS : records
    ATTEMPTS o|--o{ BUDGET_EVENTS : affects
    APPLICATIONS o|--o{ AUDIT_EVENTS : scopes
```

## How to read the fields

All primary keys called `id` are server-generated UUIDs. References are UUID foreign keys unless marked otherwise. Use UTC timestamps with time zone and half-open periods. Currency is USD with exact `numeric(24,12)` amounts. Counts use nonnegative bigint, durations use integer milliseconds, flags use boolean. Constrain bounded text enums. Use version-validated JSONB only for structured policy, decision or sanitized audit detail. Fields are required unless marked optional or described as pending. Every primary key has a unique lookup index.

**Tenancy.** Each application belongs to one owner with immutable ownership in this version. Per-user reporting means the authenticated owner, never a free-form end-user field from the prompt. If applications later support multiple end users, add authenticated principal membership and snapshot the principal on each request. Reports group by owner, application, credential ID, model deployment or UTC period. Cross-application reads require separate operator authorization.

## Configuration

| Table | Field definitions | Constraints and indexes |
|---|---|---|
| `users` | `id` owner. `subject` opaque identity from an authentication service. `created_at` registration. Optional `disabled_at` revocation time. | Unique subject resolves a login. Disable downstream access on account closure. |
| `applications` | `id` spending boundary. `owner_id` user. `name` display label. `active_policy_id` current version, initially null during setup. `created_at` creation. Optional `disabled_at` suspension. | Unique owner and name supports selection. Bind the active policy with an app-scoped foreign key. Inactive or incompletely provisioned apps cannot dispatch. |
| `api_keys` | `id` opaque credential ID. `app_id` parent. `prefix` public lookup handle. `digest` keyed digest of a high-entropy bearer secret. `scopes` checked permissions. `created_at` issuance. Optional `expires_at` and `revoked_at` validity bounds. | Unique prefix and digest for lookup and duplicate prevention. Unique app and ID for scoped references. Never persist the secret itself. |
| `routing_policies` | `id` immutable policy. `app_id` owner. `version` growing revision. `rules` allowlists, reason weights, required tier, deadlines, attempt ceiling, priority, cache and rate settings. `created_at` publication. | Unique app and version for change history. Unique app and ID for request and active-policy references. Validate aliases against the server registry. |
| `model_configs` | `id` immutable deployment version. `alias` logical name. `version` revision. `tier` price class. `provider` adapter provider. `model` upstream ID. `endpoint_ref` trusted configuration key. `context_limit`, `output_limit` caps. `capabilities` supported inputs, outputs and tokenizer reference. `enabled` operational switch. | Unique alias and version for reproducibility. Positive limits with output no larger than context. Registry specifies the active revision. Only enabled changes in place, with an audit event. |
| `price_versions` | `id` immutable tariff. `config_id` deployment. `valid_from` effective time. `input_rate`, `output_rate`, optional `cached_rate` USD per million tokens. `source_ref` approved document revision. | Unique config and validity start for as-of lookup. Unique config and ID binds attempts to a matching deployment. No negative rates. Do not backdate a tariff into settled history. |

## Request, usage and cost

| Table | Field definitions | Constraints and indexes |
|---|---|---|
| `request_logs` | `id` logical request. `app_id`, `key_id` and `policy_id` origin. `correlation_id` external or generated UUID. `started_at` receipt. `latency_ms` and `http_status` pending until completion. `status` lifecycle outcome. `decision` sanitized feature values, versions, ranked aliases, latency estimates, exclusion codes, chosen and serving IDs. `cache_hit` reuse flag. | App and start for reports. Key and start for attribution. Scoped key and policy references. Allow an empty decision while evaluating or for early rejects. Anonymous invalid traffic belongs in separate sanitized logs. |
| `attempts` | `id` one dispatch intent. `request_id` parent. `seq` one-based order. `config_id`, `price_id` frozen deployment and tariff. Optional `provider_ref` opaque upstream correlation. `started_at` admission. `latency_ms` when complete. `status` reserved, dispatched, unknown, settled or released. `estimated_usd` prediction. `hold_usd` original upper bound. | Unique request and sequence. Index config and time for model reports. Partial index on pending start times for reconciliation. Bind config to price by composite foreign key. Derive current outstanding exposure from state and events. |
| `token_usage` | Primary `attempt_id`. `input_tokens`, `output_tokens` totals. Optional `cached_tokens` and `reasoning_tokens` subsets. `source` provider, reconciled, estimated or mock. | At most one normalized row per attempt. Track unavailable counts as absent, not zero. Never add a subset back into its total. Estimates cannot silently settle a real charge. |
| `cost_records` | Primary `attempt_id`. `amount_usd` nonnegative base settlement. `basis` provider usage, invoice, confirmed free or simulation. `settled_at` resolution time. | Unique primary key prevents duplicate charging. Index settlement time for close-out reports. Isolate simulations from paid accounts. |
| `cost_adjustments` | `id`, `attempt_id` settled cost, `delta_usd` signed correction, `external_ref` reconciliation item, `reason` bounded code and `created_at` application time. | Unique external item reference for idempotence. Index attempt for net spend. Append matching budget events to both original windows atomically. |
| `failure_events` | `id`, failed `attempt_id`, safe `category`, recovery `action`, optional `next_attempt_id` for retry or fallback, `created_at` failure time. | Index attempt and time to reconstruct the sequence. Both attempts must belong to the same logical request. No raw exceptions. |
| `idempotency_keys` | `app_id`, normalized `endpoint`, `key_digest` scoped claim, `body_digest` keyed canonical fingerprint, original `request_id`, `expires_at` earliest deletion. | Composite primary key on app, endpoint and key digest. Unique request ID. Index expiry. Claim and request insert share a transaction. Keep unresolved duplicates blocked even after nominal expiry. |

## Budget and audit

| Table | Field definitions | Constraints and indexes |
|---|---|---|
| `budgets` | `id`, `app_id`, `period` day or month, `limit_usd` default ceiling, `revision` optimistic update version, `updated_at` edit time. | Unique app and period. Require both windows for paid mode. A zero limit blocks paid spend. Reject stale revisions with 409. |
| `budget_windows` | `id`, `budget_id`, `starts_at` midnight UTC for the day or first day of the month, `limit_usd` active ceiling, `held_usd` unresolved authorizations, `spent_usd` net settled amount. | Unique budget and start for atomic window creation. Keep balances nonnegative. Permit actual overspend to be recorded, then block admission. Implement edits under the same locks as reservations. |
| `budget_events` | `id`, `window_id`, `request_id`, optional `attempt_id` for denials, `kind` hold, release, settle, adjustment or denial. Signed `held_delta`, `spent_delta`, `event_key` operation identity, `created_at` time. | Unique event key includes window and operation. Index window and time to rebuild balances and attempt to locate both original windows. A denial has zero deltas. Never total both windows to infer spend. |
| `audit_events` | `id`, optional `app_id` for global events, opaque `actor_ref`, bounded `action`, `target_ref`, redacted `changes`, `created_at` time. | Index app and time for investigations. Append only under a restricted role. Log credential, model, price, policy, budget and correction changes. No raw secrets. |

### Operational invariants

- **Money.** For ordinary text with known cached rates, compute ((input - cached) × input rate + cached × cached rate + output × output rate) / 1,000,000. Use the provider's billing semantics. If a required billing dimension is missing, retain a pending record. Sum base charges and signed adjustments at attempt grain before joining. Joining raw budget events to usage will multiply totals.
- **Concurrency.** Serialize a transition on its attempt, then lock the budget definitions and windows in the same order in every writer. New reservations use a new attempt with no competing writers. Apply each state transition, the ledger entries and both window changes in a single short transaction. Never hold a row lock across an HTTP call. A worker crash after dispatch requires reconciliation. External exactly-once execution cannot be guaranteed without upstream support.
- **Replay.** No plaintext response storage by default. A completed duplicate gets a 409 receipt reference so the client can find the prior request without another charge. If exact replay is required, enable a separately protected, short-lived response store with explicit consent and per-tenant access checks. A matching correlation ID alone never deduplicates a call.
- **Retention.** Proposed practice defaults are 24 hours for completed claims, seven days for sanitized traces and 30 days for metrics. Apply a 13-month rolling minimum to settled requests, attempts, usage, costs, adjustments, events and audit entries. Purge complete, resolved financial periods after aggregation and approval. Wait for linked monthly windows and all pending investigations to clear. Delete children before parents and preserve immutable config references while used. Revoke first, pseudonymize account metadata where feasible and remove unreferenced identity/configuration records last. Reconfirm all durations before deployment.
