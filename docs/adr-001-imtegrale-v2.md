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

## U1 — minimal release contract (2026-10-15)

Status: offline design accepted; activation and automatic updates are not implemented.
L2 Linux lifecycle remains **NOT CERTIFIED**; the deleted lab provides no current
qualification environment. Production M1 health is not certified. Four services
were previously observed with deleted executable objects; this remains unresolved.
The locally committed stale-worker PostgreSQL fencing correction is preserved.
All seven main student product sections and application behavior remain unchanged.

### Reuse and evidence boundary

| Property | Existing primitive and demonstrated scope | Missing guarantee |
| --- | --- | --- |
| ARTIFACT_INTEGRITY | `audit_release.py` emits manifest v3; `verify_release_artifact.py` checks exact inventory, sizes, SHA-256, wheel members, Vite references, safe file types/modes, secret/content boundaries | An attacker replacing both manifest and payload can pass; verification requires a protected, quiescent staging tree, then immutability enforced by ownership/permissions |
| ARTIFACT_PROVENANCE | Manifest binds source SHA, OpenAPI, migration and operator/helper bytes; CI describes upload/download digest checking and repeat verification | No local authentication of builder, repository, workflow/run or manifest digest; a matching digest or well-formed source SHA is not trusted provenance. CI configuration is not evidence that a run executed |
| RUNTIME_COMPATIBILITY | Exact Python pins in `deploy/requirements.lock`, frozen frontend lock, lock-derived SBOM; `smoke_release.py` imports wheel code and serves bundled frontend in-process | No binding to installed interpreter/dependency bytes, ABI, OS or native libraries; SBOM is a declared inventory, not installed-runtime attestation. Smoke uses host dependencies and does not prove Linux lifecycle |
| SCHEMA_COMPATIBILITY | Production `readiness_checks` checks exact `0029` and fresh worker heartbeats; existing observability tests exercise refusal | Post-start readiness is not a pre-activation gate. Manifest v3 hashes `0030` but declares no accepted schema set or migration safety contract |
| RELEASE_SELECTION_CONSISTENCY | Immutable release/venv instructions and common service paths | `current` and `runtime` are independently selected: two atomic replacements are not an atomic pair. Existing deployment tests check strings, not crash consistency |
| ROLLBACK_ELIGIBILITY | Deployment instructions describe specific historical application/schema/key combinations and retain the previous release | No generic executable eligibility check; previous selection alone proves neither schema nor credential/job compatibility |

Build output is already one wheel, `frontend/` (including `.vite/manifest.json`),
`imtegrale.cdx.json`, OpenAPI, migration `0030`, and `release-manifest.json`.
Reuse this format and verifier unchanged. Do not add an alternative digest scanner.
The workflow pins pnpm 11.9.0 while `frontend/package.json` requires 12.3.4;
toolchain alignment needs qualification before relying on a new build.

### One selection, one coherent generation

The target selects one root-owned, immutable directory
`/opt/botnote/releases/<selection-id>` through one `current` link. It contains the
verified bundle, its installed application wheel, and a private runtime reference
to `/opt/botnote/venvs/<runtime-id>`. That reference is fixed before publication;
there is no independently mutable global runtime selector. Runtime sharing is
allowed only when the complete qualified identity matches. Never edit an active
venv or rely on an interpreter symlink into an OS package path that can be replaced.
Executable bytes and necessary libraries must remain available for every live or
rollback-eligible generation; otherwise a package update invalidates qualification.

Manifest v3 remains the artifact inventory. Its strict parser cannot accept extra
fields, so the minimum future extension is one versioned extension of this same
JSON representation, produced and checked by the existing audit/verifier pair.
No parser or format change is implemented in U1. Bind these additional facts:

- Release version (wheel metadata matched to the declared version), source SHA,
  and existing backend/frontend/SBOM digests; an external authenticated record
  binds the final manifest digest to the trusted repository, reviewed commit,
  builder/workflow identity and successful qualification run.
- Runtime identity: exact interpreter version, executable digest, platform/CPU/ABI,
  native-library/base-package identities, Python lock digest and installed
  distribution identities/hashes including the application wheel. Bind frontend
  lock, Node/pnpm build versions and dependency integrity evidence too. Dependency
  resolution must use authenticated sources and checked artifact hashes; current
  Python version pins alone do not supply those hashes.
- Explicit accepted Alembic revision set for this application/runtime, supported
  PostgreSQL major, configuration/credential generation requirements and durable
  job/payload compatibility. Qualification evidence is bound to this exact tuple.
  Absence, mismatch, unrecognized contract version or stale qualification denies
  automatic eligibility; numeric revision ordering is not compatibility evidence.

For current source, Alembic head is `0030` but production readiness explicitly
requires `0029` (`test_expected_database_revision_matches_the_single_alembic_head`).
Bundling `0030` does not authorize applying it. Neither `0029` nor `0030` is an
automatically qualified activation target until this discrepancy is reviewed and
tested, including the TAF tables and downgrade data-loss behavior. Do not change
readiness to conceal it or infer production schema from source.

Target lifecycle: prepare candidate at its final immutable paths; verify integrity,
authenticate provenance, qualify runtime and schema; acquire a host-local `flock`;
recheck selected generation and actual database revision while migrations are
excluded; drain/stop all affected application services and prevent timer/manual
starts; publish one selection; start and verify all services; retain the previous
qualified selection. Every launch must resolve `current` once and use the resulting
absolute release/runtime paths for executable, frontend and working directory.
Repeated path lookups through even one changing symlink can mix generations.
Use generation-specific systemd unit configuration with absolute paths; restarting
an old unit must still launch its old coherent tuple until deliberately replaced.
This configuration/launch mechanism and start exclusion remain Linux design work.

Publication uses a temporary link in the selector's directory and same-filesystem
`rename`, after candidate files/directories have been flushed; flush the selector
parent directory after replacement. Atomic name visibility is not durability or
an atomic restart of multiple services. A failed flush leaves outcome uncertain:
stop and inspect durable selection rather than reporting success. Restart/boot
recovery must validate the selected immutable tuple and observed process identities,
then converge all services to it, or remain stopped if evidence is incomplete.
Do not infer process state from a success marker or replay external effects.
No custom journal, RPC, daemon or distributed transaction controller is proposed.

Rollback is another qualified selection, under the same lock and stop/start rules.
Require the previous tuple to accept the **current** database revision, job formats,
configuration and credentials; recheck integrity, retained runtime and provenance.
Unknown compatibility, irreversible effects or missing runtime means no automatic
rollback: stop and request intervention. **Application rollback is never database
rollback.** Restoration from a tested backup is a separate recovery operation with
data-loss and session/credential consequences.

### Minimal offline executable evidence

Reuse `backend/tests/test_release_artifact_verifier.py` and its synthetic fixture:
A is `test_complete_artifact_is_verified`; B includes the existing digest/size
refusals plus `test_same_size_artifact_tampering_is_refused`, which changes actual
frontend bytes without rewriting the manifest. These prove offline acceptance
and integrity rejection, not filesystem-enforced immutability or provenance.

C (runtime mismatch), D (schema blocks automatic activation), and E (explicit
rollback eligibility) have **no existing release-selection enforcement point**.
Stop these executable subtasks here: a test-only predicate would invent a fake
deployment implementation. Existing observability tests prove only post-start
schema readiness refusal. Required future negative cases are: valid bundle with
wrong installed runtime; valid tuple with DB outside its accepted set (including
the unresolved `0029`/`0030` case); previous tuple with missing compatibility
evidence or incompatible current DB/jobs/keys. No U1 result claims these pass.

### Safe automatic update policy (design only)

Automatic eligibility always requires authenticated discovery, exact pins and
successful qualification of the resulting tuple. Patch numbering alone is
insufficient. Missing evidence denies eligibility. No updater is installed here.

| Class | Discovery, trust and pinning | Qualification and automatic eligibility | Health, recovery limits and human approval |
| --- | --- | --- | --- |
| APPLICATION_AND_FRONTEND | Reviewed repository releases/commits; authenticated build provenance bound to exact manifest digest | Existing backend/PostgreSQL tests, frontend tests/typecheck/build/budgets, generated API, audits, artifact roundtrip and wheel smoke; Linux lifecycle qualification of the exact tuple. Routine releases may qualify automatically within an already reviewed compatibility contract, without a source allowlist per patch | Readiness (DB, revision, each worker heartbeat), observed executable identities, selected frontend and bounded error/latency checks without external sync. Only compatible retained tuple may roll back. Human approval for contract changes, migrations, credentials, permissions or external-effect changes |
| PYTHON_AND_NPM_DEPENDENCIES | Established dependency bot such as Renovate proposes lock changes from authenticated upstream registries; exact versions and artifact hashes; immutable runtime rebuilt, never upgraded in place | Dependency/security review and existing application/frontend tests plus wheel smoke/native import and Linux runtime qualification. Auto-eligible patch updates only inside reviewed version/ABI/behavior bounds with evidence tied to resulting locks; Python/toolchain changes need their own qualification | Same application health plus installed identity checks. Recover by selecting retained compatible runtime with its release. Human approval for major/minor compatibility-window changes, new install scripts/native capabilities, unresolved advisories or changed trust sources |
| LINUX_PACKAGES_AND_TAILSCALE | Standard signed distribution repositories and official authenticated Tailscale package source, controlled channels; record exact package versions and origins. Standard package timers/unattended-upgrades only after qualification | Qualify package set on the intended Linux baseline, service restart/boot and executable retention; initially human-gated until L2 passes. Later routine security patches may qualify under reviewed package/origin bounds without a per-version source edit | Verify all process executable objects, readiness and management reachability through an existing independent recovery path. No blind connectivity-agent upgrade. Human approval for distro/kernel/reboot, Tailscale or network-affecting changes until recovery is proven. Package downgrade is not guaranteed; no promise to reverse OS/external effects |
| POSTGRESQL_ENGINE_AND_SCHEMA | Signed distribution/vendor engine packages pinned to qualified major/minor; reviewed migrations from exact application source, separately from package discovery | Synthetic PostgreSQL migration/compatibility tests, backup restoration and application contract tests; minor engine updates only in a qualified maintenance policy after Linux evidence. Schema activation remains human-gated; no automatic `upgrade head` | Check engine, exact schema and all application readiness after restart; test restore separately. Human approval for engine major changes, every unqualified migration and destructive changes. No automatic destructive downgrade, no application rollback presented as DB rollback |

Use systemd timers for bounded periodic discovery/qualification invocation and
systemd services for process supervision, restart limits, identities, credentials
and resource isolation. Timers are scheduling, not evidence of eligibility.
No new permanent deployment service is necessary.

### Responsibility reduction and retirement

| Before (application-local evidence / intended controller role) | Target owner |
| --- | --- |
| Separate release and runtime selectors; bespoke coordinated recovery | One immutable selection; Linux locking/rename/durability primitives, systemd service state |
| Bespoke process supervision and periodic orchestration | Existing systemd services/timers and standard package/dependency tooling |
| Artifact checking and app-specific migration/health decisions | Reuse audit/verifier, explicit compatibility facts and existing readiness/smoke checks |

Expected disposition: retire the separate deployment controller once equivalent
recovery is demonstrated; its private implementation was not inspected and no
claim is made about its current contents. First qualify the contract and Linux
failure cases, then switch one deployment entry point to the single selection,
disable competing activation writers, and retain the known recovery procedure.
Remove superseded selectors/orchestration only after recovery succeeds. Preserve
credential isolation, fencing and existing worker boundaries throughout.

Linux-only acceptance still required before production replacement: actual target
filesystem rename and file/directory fsync behavior; crash/power-loss injection at
each publication boundary; full reboot recovery; disk-full/failed flush and absent
runtime handling; concurrent activation/migration/start exclusion; stop timeouts
and unexpected restart during selection; no mixed generation across all services;
`/proc` executable/library identity with no deleted objects after package updates;
readiness timeout with eligible and ineligible rollback, including schema/key/job
changes; permissions and sync isolation. macOS tests certify none of these.
Next smallest milestone: offline binding of runtime identity and explicit schema/
rollback facts in the existing manifest/verifier, with synthetic negative tests;
leave activation and the unresolved production state untouched.

U1 local validation: Python 3.12.15 on macOS, checkout-local `.venv` installed
from `.[dev]` after user authorization (development dependency ranges, not the
production lock). Focused release/control/observability suite: 43 passed; full
application suite: 1217 passed, 51 SQLite datetime-adapter deprecation warnings.
Ruff `check backend scripts`, existing security lint `check --select S backend/app`,
`pip check`, Python syntax and `git diff --check` passed. Direct execution of the
existing synthetic fixture also accepted 10 files / 5 frontend files and refused
same-size tampering with `ARTIFACT_DIGEST_MISMATCH`. No locks or dependency source
files changed. This is not production-runtime qualification, a new PostgreSQL
integration run or Linux lifecycle evidence.

## U2 — offline runtime, schema and rollback verification

The existing manifest now has an **opt-in v4** with one `compatibility` object:

```json
{
  "runtime": [
    {"path": "bin/python", "sha256": "<64 lowercase hex digits>", "size": 123},
    {"path": "requirements.lock", "sha256": "<64 lowercase hex digits>", "size": 456}
  ],
  "schemas": {
    "compatible": ["0029"],
    "upgrade_required": ["0028"],
    "incompatible": ["0030"]
  }
}
```

This is an illustrative synthetic contract, **not a production compatibility
declaration**. The runtime list must inventory every regular file in the supplied
immutable runtime evidence tree, including interpreter, dependency lock, installed
code/dependencies and any bundled native libraries. The two example records are
only the required minimum names; they are not a complete real runtime. Existing
`path`/SHA-256/size records express exact byte identity without another identity
label or manifest. `bin/python` and the lock must be nonempty; Python must have
owner execute permission. Existing traversal, inventory, digest, link, permission
and size checks are reused; executable files are allowed only for runtime evidence.
No runtime is executed, created, installed or resolved through `current`.

The auditor's Python API accepts optional `compatibility=` metadata and validates
it before writing v4. Existing auditor CLI/build consumers still emit v3. Old v3
bundles retain integrity-only verification and are refused by the compatibility
gate (`COMPATIBILITY_REQUIRED`); installed releases and systemd units are unchanged.
No production contract is generated automatically from the local interpreter or
the Alembic head. Source SHA, wheel, frontend, SBOM and migration identities retain
their existing meaning. Authenticated publisher provenance is still missing.

`verify_compatibility(root, runtime_root=..., schema_revision=...)` reuses full
artifact verification, then checks exact runtime inventory and bytes, then schema.
Revision sets are explicit, nonoverlapping and duplicate-free; only `compatible`
passes. `upgrade_required`, `incompatible` and `unknown` have distinct refusal
codes. Unlisted, missing or malformed observations are unknown; no lexical/numeric
ordering or ancestry inference authorizes migration. Tests confirm the graph's
`0028` → `0029` → `0030` identities separately from synthetic compatibility claims.
The unresolved production-oriented `0029`/application-head `0030` question remains.

`verify_rollback(candidate, previous, ...)` verifies both artifact/runtime pairs
and requires the previous contract to accept the stated **current** schema. The
candidate need not accept it: a failing candidate can motivate rollback. This
checks application/runtime/schema compatibility only; a pass does not establish
credential/job compatibility, trusted provenance or safety of external effects.
It neither reverses database migrations, OS/Tailscale updates or external effects,
nor executes rollback. Those U1 activation requirements remain separate gates.

For offline CLI checks, use the existing verifier with `--check-compatibility
--runtime-root <evidence-tree> --schema-revision <observed-revision>`. Add
`--previous-release <bundle> --previous-runtime-root <previous-evidence-tree>` for
rollback checking. Compatibility inputs without the explicit check mode are an
argument error, never silently ignored. The caller supplies an observed schema;
the verifier does not connect to a database or attest its freshness.

Evidence trees must be quiescent and protected during checking. U2 proves equality
to declared bytes, not that declarations describe a functional Linux runtime,
correct dependency resolution, all external libraries, or a running process.
Symlinked venvs are deliberately refused; real runtime packaging/closure and Linux
ABI qualification remain work before activation. No filesystem publication,
systemd execution, migration, updater, new policy source or controller is added.

U2 validation on the existing Python 3.12.15 macOS development environment:
87 focused release/control/observability tests passed; full application suite
1261 passed with 51 SQLite datetime-adapter deprecation warnings. Ruff on
`backend scripts`, existing application security lint, Python compilation,
dependency consistency and diff checks passed. Tests cover v3 preservation,
v4 acceptance, interpreter/dependency/lock mismatch, absent/incomplete/unsafe
runtime evidence, all four schema states, compatible/incompatible rollback,
previous-runtime verification, malformed/duplicate metadata and CLI refusal.
No real Linux runtime or production database was used. L2 remains NOT CERTIFIED.

## U3 — reconciliation with application source and real packaging

Source decision: this application requires **0030**. It creates `taf_preferences`
with account FK/cascade, account/code primary key, unique account/rank, bounded
ranks/codes and timestamps. TAF wishes read/write/delete it; normal leaderboard
assembly loads it for participants too. There is no missing-table fallback.
0030 upgrade is additive to existing tables; its downgrade drops all preference
data. 0029 instead reconciles the operational singleton sequence monotonically;
its downgrade intentionally does not undo that state. Neither fact authorizes a
migration or certifies backward compatibility of a particular old application.

Readiness now requires 0030, matching the source graph's single head, instead of
accepting 0029 and rejecting the schema required by TAF. Its existing test also
checks rejection of 0029 with fresh workers. This supersedes the earlier U1/U2
source-level uncertainty only: installed schema and production health remain
unknown. No migration or business feature is changed. Local M1 source at
`b56213b` already has the TAF table consumer and the old 0029 readiness requirement;
it is not a demonstrated coherent rollback target. An additive table alone cannot
prove old readiness, runtime, credentials or job compatibility. No production M1
artifact identity or rollback eligibility has been established.

Packaging decision: V4 exists in the auditor Python API only. The current build
CLI and workflow still emit V3. `python3 -m venv` in the deployment instructions
does not create a sealed interpreter distribution: interpreter links, `pyvenv.cfg`
base paths, standard library and platform libraries remain outside the venv.
The checkout-local macOS venv has interpreter symlinks too; this is illustrative,
not Linux qualification. V4 correctly refuses them. `--copies` alone would not
close standard-library/native-library dependencies. Do not weaken link checks.

Real identity needs the exact Python/ABI/platform, interpreter and standard library,
loader/libc and other resolved shared libraries, installed application and native
wheels (notably psycopg-binary, cryptography/cffi, Pillow, pydantic-core, httptools,
uvloop), plus the exact lock and selected distribution hashes. The precise library
closure depends on the target Linux packages/wheels and was not determined here.
The Python lock has version pins but no wheel hashes or interpreter identity;
the SBOM inventories versions and does not prove installed bytes. The lock's
Debian 12/Python 3.11 comment is not qualification of CI's Python 3.12 runtime.

V4's flat regular-file evidence tree can prove byte equality, but cannot safely
describe the documented linked venv plus external OS runtime. Keep existing
distro-package/venv packaging. The minimum correct representation direction is
to bind exact standard package payload identities for interpreter/base libraries
and the venv's installed-wheel evidence in the **same V4 compatibility object**,
with their relationship to executable paths verified. A bare symlink target or
package version is insufficient. Concrete mapping depends on the intended Linux
package layout; it is deliberately unimplemented, rather than inventing a second
runtime packager or generating fake evidence. No V5 or new framework is proposed.

One authority: the reviewed application build produces one final manifest. Future
integration should derive its schema requirement from `EXPECTED_DATABASE_REVISION`
(checked against the graph), its application version from `pyproject.toml`/wheel
metadata, and runtime identities from the actual qualified package/install outputs.
Do not hand-maintain a contradictory production schema list. The frozen operational
reconciliation helper is not the release authority. Keep V3 build output until real
runtime evidence exists; then use the existing auditor V4 API in that same build.
The workflow's pnpm 11.9.0 also conflicts with `packageManager` 12.3.4: future build
integration must consume that existing toolchain declaration. No workflow changed.

Next main work should be a minimal safe-update workflow using established dependency
tooling/package mechanisms and systemd scheduling, initially preparation and checks
with activation gated by real runtime/provenance/Linux evidence. No more general
release-metadata framework is needed. Automatic activation is not ready; L2 remains
NOT CERTIFIED, including executable retention, crash/boot recovery and rollback.

U3 validation on Python 3.12.15/macOS: 98 focused release/control/observability/TAF
tests passed; full application suite 1261 passed with 51 SQLite datetime-adapter
deprecation warnings. The user explicitly authorized existing synthetic migration
tests on disposable SQLite; no installed or production database was accessed or
migrated. Ruff, application security lint, Python compilation, dependency
consistency and diff checks passed. No Linux runtime was qualified.
