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
MCP Inspector is running at `http://127.0.0.1:6274`; authenticated tool
connection remains a manual check.

Next: Phase 4 — Genie backend and web UI.

## Phase 4: Genie backend and web UI (in progress)

- Selected Gemini; added `LLM_API_KEY` and configurable `LLM_MODEL` support.
- Added a streaming Genie API that forwards authenticated MCP calls to `/mcp`
  with the logged-in user's bearer token; restaurant descriptions are removed
  from tool results before they reach the model.
- Added persisted conversations, profile editing, and order approval steps.
  Services require the first preview confirmation and a separate second
  confirmation for totals over ₹2,000, including for MCP clients.
- Scaffolded the Next.js app with sign-up/login, profile, chat activity, and
  cart UI. Setup documentation and UI validation are not finished.

Verification so far: targeted backend tests (20 passed), including fake-LLM
confirmation checks. `npm run lint` currently reports two navigation errors in
`web/src/app/page.tsx` (use Next.js `Link` instead of `<a>`).

Next: complete Phase 4; fix lint, run the frontend build and full backend tests,
document setup/run steps, and then verify the live MCP tool flow.
