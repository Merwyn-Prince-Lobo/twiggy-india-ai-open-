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

## Phase 4: Genie backend and web UI (implemented; live Gemini limited)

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
- Fixed the two frontend navigation lint errors.

Verification: backend suite passed (38 tests); `npm run lint` and `npm run
build` passed. A real Gemini function-call request returned one tool call, but
its follow-up received a provider 503. A real Genie chat request returned a
retryable provider error; a successful user-facing Gemini chat is not yet
verified.

## Phase 5: Resumable evals (implemented; partial provider-limited run)

- Added `evals/run_eval.py` for 40 sample intents; it defaults to the first 25,
  records task checks, constraint violations, tool calls, latency, and a
  configured free-tier cost estimate.
- Results are appended and flushed to the ignored `evals/results.jsonl`
  checkpoint. The script resumes completed work, throttles requests, and uses
  bounded backoff for 429 responses only when no mutating tool ran.
- Latest run selected 25 intents, completed 1, and paused on a retryable model
  limit at intent 2. Partial metrics: task success 0/1, constraint-violating
  intents 0, average tool calls 6.00, average latency 45.73 seconds, and
  estimated free-tier cost $0.0000. The remaining 23 intents were not run.
  These heuristics and partial results are not a full quality score.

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
- An external MCP client discovered exactly eight tools and completed an order
  above ₹2,000 using only MCP commerce calls: the first confirmation returned
  `AWAITING_HIGH_VALUE_CONFIRMATION`, a later second call placed it, and
  `track_order` returned `PLACED`. No restaurant descriptions were exposed.
- Root `.env.example` contains empty values; `backend/.env` is ignored and was
  not read or printed. `web/.env.local` is absent. No commit, push, deployment,
  or billing action was performed.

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
uv run python ..\evals\run_eval.py --limit 25
Set-Location ..\web
npm run lint
npm run build
```

## Remaining limitations and manual steps

- Retry the eval after Gemini provider limits clear; the checkpoint preserves
  completed intents and the retryable intent.
- Verify one successful user-facing Gemini chat and review the partial eval
  results before treating Phase 5 as complete.
- If Docker is installed, validate the configuration with
  `docker compose up --build`; this was not possible in the current environment.
- Review the UI manually at `http://localhost:3000`, then choose and create any
  commits yourself.

Suggested commit messages:

- `feat: add authenticated Genie chat and order confirmations`
- `test: harden commerce constraints and add resumable Genie evals`
- `docs: document architecture, local setup, and container configuration`
