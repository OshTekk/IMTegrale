# Frontend verification

## Pinned local toolchain

Use **Node 24.18.1** (`.node-version`) and **pnpm 12.3.4** (`packageManager`).
Do not change global runtimes to run this project. With the already installed
mise runtime, select it for each command, for example:

```sh
cd frontend
mise exec node@24.18.1 -- node --version
mise exec node@24.18.1 -- pnpm with current --version
mise exec node@24.18.1 -- pnpm with current install --frozen-lockfile
mise exec node@24.18.1 -- pnpm with current test
mise exec node@24.18.1 -- pnpm with current typecheck
mise exec node@24.18.1 -- pnpm with current lint
mise exec node@24.18.1 -- pnpm with current build
```

mise is an available local tool, not a new project dependency. For the installed
native pnpm 12 executable, `with current` uses the already verified 12.3.4 binary
instead of implicitly acquiring a package-manager executable from the manifest.
Check both version commands first; stop if either differs from the pins. An equivalent
existing runtime selector is sufficient. If Node 24.18.1 is unavailable, obtain
that runtime before claiming the pinned baseline; do not silently use the host
version. Keep `pnpm-lock.yaml` unchanged unless intentionally updating dependencies.

The installed dependency engine ranges admit Node 24.18.1. Their combined Node 22
floor is 22.18.0 (OpenAPI generation). The package engine range preserves the
existing CI Node 22 line; F2 qualifies only the exact local Node 24.18.1 runtime.
GitHub Actions remains unchanged. A future CI toolchain alignment is separate work.
Both application and tooling/E2E TypeScript projects enforce `strict` and
`noUncheckedIndexedAccess`. Generated sources are not edited manually.

## Node 26 Web Storage caveat

Node 26.11.0 satisfies the dependencies' broad engine ranges, but is outside this
project's selected engine lines. In the installed Vitest 4.1.10 jsdom environment,
`populateGlobal` preserves existing Node globals unless explicitly overridden.
Node 26 exposes `localStorage` even when no backing file is configured (its getter
returns undefined), so Vitest does not substitute jsdom's storage. `window` then
aliases the Node global, and storage-dependent tests fail. This is a runner/global
collision, not evidence of a browser storage failure.

On that host runtime, F1 used `NODE_OPTIONS=--no-experimental-webstorage`. Under
Node 24.18.1, the complete 202-test suite passes **without** that option. Do not add
storage shims or persist a test storage file to hide the collision.

## Small real-browser baseline

Reuse `playwright.config.ts`: one Chromium worker, local Vite preview at
`http://127.0.0.1:4173`, and the existing intercepted synthetic API fixtures.
No backend, real accounts or academic-network credentials are needed. The fixture
records unexpected external requests. This checks frontend behavior against
synthetic responses; it does not prove backend authentication enforcement.

After a compatible Playwright Chromium executable is available:

```sh
mise exec node@24.18.1 -- pnpm with current build
mise exec node@24.18.1 -- pnpm with current exec playwright test \
  app.spec.ts results.spec.ts logout.spec.ts \
  --grep 'baseline BrowserRouter|connexion IMT fictive|viewer reste|Résultats remplace|principal concurrent B|query A tardive'
```

This selection covers navigation/refresh, synthetic login and CSRF headers,
viewer guards, results data, and account changes including a late account-A query.
Reuse the existing tests rather than create another harness. Account isolation
coverage is bounded to these scenarios, not an exhaustive cross-account proof.

The existing PDF.js viewer scenario can be selected separately:

```sh
mise exec node@24.18.1 -- pnpm with current exec playwright test learning.spec.ts \
  --grep 'une référence ouvre la page exacte dans PDF.js'
```

It uses a synthetic document fixture and does not prove bulletin downloads.
Bulletin download browser coverage remains a separate small test requiring a
synthetic PDF response; current binary-adapter unit tests are not browser evidence.

F2 environment observation: Playwright 1.61.1 is installed, but Chromium build
1228 (including its headless shell), Firefox 1532 and WebKit 2311 executables are
absent. Chromium launch fails before opening a page. **No browser scenario has
been validated in F2.** Supply the matching Chromium executable through the normal
Playwright installation workflow before running the selection above. No browser
was downloaded automatically, and no system service is required.
