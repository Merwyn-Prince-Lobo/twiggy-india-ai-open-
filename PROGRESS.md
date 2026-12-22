# Twiggy Genie progress

## Phase 1: Schema and seed

- Added SQLAlchemy models for user profiles, restaurants, dishes, carts, cart
  items, order confirmations, orders, and order items.
- Added DATABASE_URL-based PostgreSQL configuration with SQLite fallback.
- Added an idempotent seed command for the bundled restaurant and dish data.
- Matched the spice-level constraint to the actual dataset, which includes 0.
- Added focused schema, profile-default, and seeding tests.
- Documented database setup and seed/test commands in `backend/README.md`.

Verification: `uv run python -m pytest` from `backend/`.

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
- Authentication is intentionally still Phase 3; current local REST cart/order
  routes use a development-only `X-User-ID` header and bind to loopback.

Verification: `uv run python -m pytest` from `backend/` (16 tests; includes
eggetarian profile coverage).

Next: Phase 3 — auth and MCP.
