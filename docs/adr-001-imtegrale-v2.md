# ADR 001 — IMTegrale V2: prove contracts before consolidation

Status: accepted direction; worker consolidation remains a hypothesis.

PostgreSQL remains the durable work authority. Domain writes and outbox enqueueing
can share one transaction; unique keys and row locks provide concrete ownership
contracts without a broker. Milestone 1 tests the existing implementation rather
than replacing it. Delivery remains at least once: a remote side effect followed
by a lost acknowledgment can repeat. Lease expiry alone is not a fencing event in
the current engine; recovery/reclaim changes ownership and rejects the old owner.

Sync retains a separate Unix/database identity because it opens external-system
credentials that the web and general worker should not receive. Consolidating
calendar, outbox and scheduling into a general worker is only a hypothesis until
fairness, deadlines, shutdown and failure isolation are demonstrated.

The future deployment lifecycle should use immutable releases, systemd supervision,
Linux locking and persistent atomic state instead of overlapping bespoke
orchestration. Retiring the existing controller requires equivalent crash/rollback
evidence; this decision does not authorize deployment or transaction replay.

Safe automated updates need separate policies: application updates require behavior
and rollback checks; runtime/dependency updates require compatibility and executable
identity checks; OS/network updates require maintenance and connectivity recovery;
PostgreSQL/schema changes require backup/restore proof and explicit compatibility
windows. None is authorized merely because another class passes its checks.

React/TypeScript and the generated API contract remain. Frontend restructuring or
dependency removal requires measured UX, accessibility or resource evidence.

## Local PostgreSQL evidence

With the existing application dev dependencies and PostgreSQL binaries on PATH:

```sh
python scripts/test_postgres_local.py
IMTEGRALE_CLAIM_BASELINE=1 python scripts/test_postgres_local.py -s
```

Each run creates/migrates a disposable cluster with TCP disabled and a private
Unix socket, then stops/removes only that cluster. No existing database is reused.
Run this suite separately from the SQLite application suite: their module-level
database configuration is intentionally different.

Tests cover competing claims for one job, an explicitly held PostgreSQL row lock,
recovery/reclaim fencing, and domain-note/outbox commit versus rollback. These are
bounded ownership/transaction proofs, not exactly-once external-delivery proofs.
The optional baseline uses 200 synthetic calendar jobs at one and four threads;
it reports claim latency and claim-plus-ack throughput, excluding setup. There are
no performance pass thresholds and no production capacity claims.

Milestone 1 observation (2026-10-10): PostgreSQL 17.11 (Homebrew), Python 3.12.15,
macOS 27.2 arm64, private Unix socket, default cluster settings with `fsync`,
`synchronous_commit` and `full_page_writes` on. Synthetic jobs have empty payloads;
no network handlers run. One measured batch per worker count is an initial baseline,
not a capacity estimate; cache state and other host activity were not controlled.

| Threads | Successful claims | Claim p50 / p95 / p99 (ms) | Claim + ack jobs/s |
| --- | --- | --- | --- |
| 1 | 200 | 0.860 / 1.167 / 2.011 | 685.55 |
| 4 | 200 | 2.833 / 3.938 / 4.425 | 794.96 |

Validation: PostgreSQL suite 90 passed, 2 opt-in benchmark skips; fresh repeat with
benchmarks 92 passed. Existing application suite: 1216 passed (51 existing
SQLite datetime-adapter deprecation warnings). No production queue code changed.
