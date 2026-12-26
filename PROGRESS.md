# Twiggy Genie progress

## Phase 1: Schema and seed

- Added SQLAlchemy models for user profiles, restaurants, dishes, carts, cart
  items, order confirmations, orders, and order items.
- Added DATABASE_URL-based PostgreSQL configuration with SQLite fallback.
- Added an idempotent seed command for the bundled restaurant and dish data.
- Matched the spice-level constraint to the actual dataset, which includes 0.
- Added focused schema, profile-default, and seeding tests.
- Documented database setup and seed/test commands in `backend/README.md`.

Verification: `uv run python -m pytest` from `backend/` (6 tests passed).

Next: Phase 2 — services and REST.

## Phase 2: Services and REST

- Added shared commerce services for restaurant search and menus, user-scoped
  carts, order previews/confirmations, order placement, status simulation, and
  cancellation.
- Enforced diet, Jain-friendly, allergen, closed-restaurant, confirmation
  expiry/single-use, and cart-change invalidation checks in services.
- Added ETA filtering using haversine distance and a documented 20 km/h travel
  estimate.
- Added typed FastAPI REST routes, request/response schemas, and service-error
  responses.
- Clarified the user `default_budget` column and user-confirmation ORM
  relationship; carts, orders, and confirmations have user foreign keys.
- Authentication was added in Phase 3 and replaces the previous development
  identity-header behavior.

Verification: `uv run python -m pytest` from `backend/` (16 tests; includes
eggetarian profile coverage).

Next: Phase 3 — auth and MCP.

## Phase 3: Auth and MCP

- Replaced request-supplied identity with verified bearer JWTs for every
  private REST route; no identity-header fallback remains.
- Added Argon2 password hashing, signup/login, profile retrieval, and the
  required fresh-user `POST /api/eval/token` contract.
- Added the authenticated Streamable HTTP MCP endpoint at `/mcp` using the
  official MCP Python SDK v2 `MCPServer`, typed tool schemas, and a JWT token
  verifier.
- Bound all cart/order MCP tools to the authenticated token subject.
- Added tests for header-only 401, test-token shape/profile, password handling,
  private profile access, MCP auth, and cross-user cart/order isolation.

Verification: `uv run python -m pytest` from `backend/` (22 tests passed).
Live smoke check: Uvicorn started against a fresh local SQLite database;
`POST /api/eval/token` and authenticated `GET /api/profile` both returned 200.
An external authenticated MCP client flow is now verified below, including
tool discovery and a high-value order.

Next: Phase 4 — Genie backend and web UI.

## Phase 4: Genie backend and web UI (implemented; live Gemini verified)

- Selected Gemini with `LLM_API_KEY` and configurable `LLM_MODEL`; dotenv
  loads `backend/.env`, and an empty `DATABASE_URL` uses local SQLite.
- Added authenticated streaming chat, persisted conversations, multi-turn cart
  edits, profile editing, visible tool activity, and the live cart UI.
- Genie uses the logged-in user's token with the same `/mcp` tools as external
  clients. Restaurant descriptions are omitted from MCP schemas and removed
  recursively from model history and tool-result events.
- Explicit per-request spending limits are enforced by commerce services.
  `place_order` is kept out of model tools and can only be called after a later
  user confirmation; orders over ₹2,000 need a separate second confirmation.
- Fixed the 400-prone follow-up history: text-only transcript reconstruction
  discarded Gemini function-call/response parts and thought signatures. These
  parts and provider call IDs are now persisted and restored when a saved
  conversation is reloaded; existing databases receive a nullable JSON
  metadata column. Legacy transcripts never stored these parts, so their
  missing tool history cannot be reconstructed.
- Gemini provider error bodies are logged server-side after redacting the
  configured API key; clients receive mapped safe messages, never the provider
  body. Known 429 quota periods and 503 availability failures are distinguished.
- Added safe per-minute/daily quota messages and retryable 503 messages, with
  bounded 503 backoff only before any text has streamed. Reduced redundant
  model calls after order previews and shortened the system instruction without
  relaxing any order, diet, allergen, budget, or untrusted-data guardrails.
- Fixed the two frontend navigation lint errors.
- Added database-backed city choices for signup and profile, canonicalized the
  Bangalore alias to Bengaluru, and persist a city mentioned in chat. Genie
  supplies the profile city on restaurant searches and only sends delivery-ETA
  filters when profile coordinates are available.
- Added dish-name, diet, price, and ETA filtering to the existing MCP search
  and menu tools. Reuse identical read results and the cart returned from
  `add_to_cart`; Genie no longer needs a follow-up `view_cart` call to report
  the updated cart.
- The final allowed model round has no tools and returns a safe persisted text
  response if the model does not finish. Empty, `-`, and `none` allergen
  placeholders normalize to an empty list. Chat errors are displayed in the
  chat rather than in the profile save notice.
- Throttle Gemini requests, including retries, at 10 per minute; eval chat
  requests are also capped at 10 per minute by default.
- The latest stable Flash-Lite available from the live model list was
  `gemini-3.5-flash-lite`; Google's model documentation marks it stable and
  explicitly supports function calling. Changed only `LLM_MODEL` in
  `backend/.env` to this model; kept all other local configuration untouched.

Verification before the latest city/search changes: backend suite passed (49
tests); eval tests passed (3 tests); `npm run lint` and `npm run build` passed.
Mock tests cover history reload, provider error redaction/status
classification, 503 backoff, and the order guardrails.

One live chat smoke with `gemini-3.5-flash-lite` obtained an eval token, then
completed two model-issued MCP tool calls and received both results. It failed
before returning a final answer: SQLAlchemy raised `InvalidRequestError` when
the next model turn tried to persist its assistant message. The cause was
`get_session()` wrapping the whole response in `SessionLocal.begin()` while
Genie's multi-turn stream explicitly commits between tool rounds. Changed the
dependency to own a regular session, roll back on exceptions, commit on normal
completion, and close it; a fake-model integration regression now completes
multiple rounds and verifies saved messages. A post-fix real chat then completed
with a final assistant response and `done`, after six MCP tool calls/results.

## Phase 5: Resumable evals (implemented; fresh 25-intent run completed)

- Added `evals/run_eval.py` for 40 sample intents; it defaults to the first 25,
  records task checks, constraint violations, tool calls, latency, and a
  configured free-tier cost estimate.
- The request throttle is configurable with `--requests-per-minute` (default
  10). Results include the model and use model-specific append-only checkpoints;
  mismatched or legacy checkpoints are rejected, preserving older files.
- Existing `evals/results.jsonl` has 1 completed intent and 1 retryable failure
  out of a 25-intent selection: 0/1 task success, 0 constraint-violating
  intents, 6.00 average tool calls, 45.73 seconds average latency, and
  $0.0000 estimated free-tier cost. This old file has no model field, so its
  model is unrecorded and the metrics are historical only.
- After the post-fix live chat succeeded, ran all 25 intents using a fresh,
  model-specific `evals/results-gemini-3.5-flash-lite.jsonl` checkpoint at
  5 requests/minute. Results: 25/25 completed, 5/25 task success, 0
  constraint-violating intents, 0.84 average tool calls, 11.61 seconds average
  latency, and $0.0000 estimated free-tier cost. This is a heuristic score, not
  account billing data or proof that every behavior is satisfactory.
- One recorded failure was intent 5: the `asks_again_above_2000` task check
  failed; the run had no constraint violations. The separate live persistence
  failure was fixed in `get_session()` and covered by a multi-round fake-model
  regression; no sample-specific behavior was added.
- After the city/search/cart optimizations, ran another 25 intents at 10
  requests/minute to the fresh, ignored
  `evals/results-gemini-3.5-flash-lite-city-filter.jsonl` checkpoint. Results:
  25/25 completed, 15/25 task success, 0 constraint-violating intents, 3.32
  average tool calls, 23.99 seconds average latency, and $0.0000 configured
  free-tier estimate. Intent 5 (`order 10 paneer biryanis for the office`)
  again failed the `asks_again_above_2000` evaluator check, but the run
  recorded no order placement or constraint violation for it. The two-step
  confirmation requirement remains in the service/MCP code and has dedicated
  tests; no sample intent was special-cased.
- The task-success score increased from 5/25 to 15/25, while average tool calls
  rose from 0.84 to 3.32 and average latency from 11.61 to 23.99 seconds. The
  first 25 eval intents do not include a Bangalore request, so the city alias
  and tool-limit behavior is covered by focused regression tests, not this live
  eval.

## Phase 6: Documentation and deployment configuration

- Updated `README.md`, `backend/README.md`, and `ARCHITECTURE.md` with setup,
  execution, architecture, confirmation, eval, and container instructions.
- Added backend and web Dockerfiles, build-context exclusions, and `compose.yaml`.
  Secrets are injected only into the backend; the web image has no LLM or JWT
  keys.
- Docker configuration was not built because the Docker CLI is unavailable.
  No deployment was performed.

## Hardening and live MCP verification

- Commerce tests cover allergens, vegetarian/non-vegetarian diets, Jain,
  eggetarian, request budgets, preview expiry/reuse/cart changes, and both
  confirmation gates. A fake-LLM prompt-injection regression test confirms an
  injected restaurant name remains tool data and cannot trigger `place_order`.
- New regression tests cover database-derived city options, Bangalore alias
  persistence, city/price/ETA search filters, placeholder allergens, cart
  snapshot reuse, and the final tool-free round. Latest validation passed all
  56 backend tests, all 3 eval tests, web lint, and production build. A live
  API check returned six database cities and saved a profile city change while
  normalizing placeholder allergens to empty.
- An external MCP client discovered exactly eight tools and completed an order
  above ₹2,000 using only MCP commerce calls: the first confirmation returned
  `AWAITING_HIGH_VALUE_CONFIRMATION`, a later second call placed it, and
  `track_order` returned `PLACED`. No restaurant descriptions were exposed.
- Root `.env.example` contains empty values; `backend/.env` is ignored, and no
  key value was displayed, copied, or committed. `web/.env.local` is absent.
  No commit, push, deployment, or billing action was performed.

## How to run

Use Python 3.14 with `uv`, Node.js with npm, and keep credentials in the
existing `backend/.env` only. In a backend terminal:

```powershell
Set-Location .\backend
uv sync
uv run python -m app.db.seed
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
Set-Location .\web
npm ci
Copy-Item .env.example .env.local
npm run dev
```

Open `http://localhost:3000`. To validate or resume the live eval while the API
is running:

```powershell
Set-Location .\backend
uv run python -m pytest
uv run python ..\evals\run_eval.py --limit 25 --requests-per-minute 10
Set-Location ..\web
npm run lint
npm run build
```

## Remaining limitations and manual steps

- Port 8000 was already occupied by a pre-existing process, so it was left
  untouched. The temporary validation server on port 8001 was stopped. Restart
  the existing server to load the new model setting, or use `--port 8001` and
  set the eval `--base-url` to that port.
- Historical note: the city/filter eval scored 15/25 and had an unresolved
  intent 5 high-value confirmation check. The newer MCP-hardening run and its
  findings are recorded below.
- If Docker is installed, validate the configuration with
  `docker compose up --build`; this was not possible in the current environment.
- Review the UI manually at `http://localhost:3000`, then choose and create any
  commits yourself.

Suggested commit messages:

- `feat: add authenticated Genie chat and order confirmations`

## Continued hardening, evaluation, and deployment readiness

- Added MCP-only Streamable HTTP workflow tests using a temporary SQLite
  database and no LLM. The suite verifies the exact eight tools, allergen
  aliases, all four diets, budgets, high-value confirmation, closed
  restaurants, prompt-injection-as-data handling, expired/reused confirmations,
  cart removal/quantity/restaurant switching, and user isolation.
- Those MCP tests exposed a real response-boundary defect: expected
  `ServiceError` exceptions were turned into generic `Error executing tool`
  messages. The MCP server now maps only expected service errors to
  `ToolError`, so clients receive the useful message; unexpected exceptions
  are not swallowed. The allergen workflow test covers this regression.
- Added a CORS regression test for configured `WEB_ORIGINS`. The API image now
  uses the hosting platform's `PORT` environment variable, defaulting to 8000
  for local container use.
- Verified a README setup from a clean copy with an empty `.env.example` copied
  to `backend/.env`: an empty `DATABASE_URL` selected local SQLite, seeding
  exposed six cities, and an eval token authenticated to the expected profile.
  The token was not printed.
- Validation after the code changes: backend suite 103 passed; eval-runner unit
  tests 3 passed; web lint and production build passed. All 24 collected
  MCP-only workflow cases passed. `git diff --check` passed.
- A live Gemini smoke chat completed with a final `done` SSE event on a
  temporary seeded database. One initial PowerShell HTTP-client attempt failed
  while parsing a noninteractive response and was inconclusive; the Python
  HTTP-client retry is the verified result. Chat text and tokens were
  suppressed.
- Ran one fresh `gemini-3.5-flash-lite` eval at 10 requests/minute, stored in
  `evals/results-gemini-3.5-flash-lite-mcp-hardening.jsonl`: 25/25 completed,
  11/25 task-check success, 0 constraint-violating intents, 3.08 average tool
  calls, 22.67 seconds average latency, and $0.0000 configured free-tier cost
  estimate (not account billing data). The older result files were preserved.
- The latest failed checks were intents 1, 2, 5, 7, 8, 9, 10, 11, 15, 16, 17,
  20, 22, and 23. All recorded `violations` arrays were empty, but the JSONL
  files do not retain model text or tool traces. Intent 5 expects a
  second-confirmation request for ten paneer biryanis in Pune; inspection of
  the actual dataset found no paneer biryani listing in Pune. That check is
  therefore inapplicable if Genie correctly reports the item is unavailable.
  No sample-specific exception or weaker check was introduced. Other failed
  checks cannot be reliably classified from the saved summaries alone.
- Added `DEPLOY.md` with manual Render/Neon/Vercel free-tier steps and
  `WALKTHROUGH.md` with the confirmation design, ask/act behavior, and the
  unresolved evaluator mismatch. No cloud service was deployed. Docker is not
  installed in this environment, and a live Postgres deployment was not
  attempted.

## Current run instructions

For local development, keep credentials in `backend/.env`, then in one
PowerShell terminal run:

```powershell
Set-Location .\backend
uv sync
uv run python -m app.db.seed
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
Set-Location .\web
npm ci
Copy-Item .env.example .env.local
npm run dev
```

Run verification with `uv run python -m pytest` from `backend/`,
`uv run python ..\evals\test_run_eval.py` from `backend/`, then `npm run lint`
and `npm run build` from `web/`. With the backend running, the resumable
Gemini eval command is:

```powershell
Set-Location .\backend
uv run python ..\evals\run_eval.py --limit 25 --requests-per-minute 10
```

The newest run uses an explicit checkpoint. To resume that file, use:

```powershell
uv run python ..\evals\run_eval.py --base-url http://127.0.0.1:8000 --limit 25 --requests-per-minute 10 --results ..\evals\results-gemini-3.5-flash-lite-mcp-hardening.jsonl
```

Use the same model-specific checkpoint to resume after a quota limit. Do not
mix model results or overwrite the recorded eval files.

## Morning review / manual steps

1. Review the 11/25 heuristic score and the per-intent rows in the new
   MCP-hardening results file. The result file does not contain transcripts;
   do not infer specific model behavior from a false check alone.
2. Decide whether to improve the eval format generically so future failures
   preserve safe, minimal evidence; do not add sample-specific workarounds or
   weaken the service gates.
3. If desired, review `DEPLOY.md` and decide whether to publish the current
   changes and deploy them yourself. No commit, push, deploy, billing, or
   payment-method action was taken.
4. Docker image build and live Postgres seeding remain to be tested when those
   tools/services are available.

Suggested commit messages:

- `fix: preserve actionable MCP service errors`
- `test: cover guarded ordering workflows through MCP`
- `docs: add deployment guide and Genie walkthrough`
- `test: harden commerce constraints and add resumable Genie evals`
- `docs: document architecture, local setup, and container configuration`
