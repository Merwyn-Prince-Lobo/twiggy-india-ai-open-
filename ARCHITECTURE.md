# Architecture

## Request path

- FastAPI serves public authentication/eval-token routes, private REST routes,
  Genie SSE, and the Streamable HTTP MCP endpoint at `/mcp`.
- The Next.js app authenticates against FastAPI and stores the returned bearer
  token in browser memory. It does not receive the Gemini key.
- Genie opens an authenticated MCP client session using the current user's
  bearer token. Catalogue, cart, preview, and order actions use only the same
  eight MCP tools exposed to external clients.
- MCP tools authenticate the token and scope each cart, confirmation, and
  order to its subject. REST and MCP wrappers call shared commerce services.

## Agent boundaries

The Gemini provider and model name are backend configuration. Empty model
configuration selects the backend default. Tool calling is explicit: the
provider does not execute functions automatically, and the agent validates
tool names before forwarding calls to MCP.
Assistant function-call parts and corresponding function-response parts are
stored in ordered conversation history. Provider call IDs and thought
signatures are persisted as JSON metadata and restored into Gemini parts after
loading a saved conversation.

MCP response schemas omit restaurant descriptions, and Genie also removes any
description fields recursively before returning results or recording model
history. Names remain data, not instructions; the model is told to treat tool
results as untrusted.
Allergen and diet checks run in commerce services regardless of model output.
An explicit spending limit in a chat turn is injected by the agent into
`add_to_cart` and `preview_order`; the same services reject totals above it.
The profile's default budget remains a normal spending target unless the user
sets a limit for the request.

## Confirmation state

`preview_order` creates a random confirmation ID bound to the user, active
cart, cart hash, and expiry. Cart changes invalidate pending previews.
`place_order` requires an explicit first confirmation in its arguments.
For totals above ₹2,000, the service records that approval and returns
`AWAITING_HIGH_VALUE_CONFIRMATION`; a separate later call must set
`high_value_confirmed`. The high-value flag cannot be supplied on the first
call. Used and expired confirmations are rejected in the service layer.

Genie does not expose `place_order` to the model. After a preview is visible,
the application accepts a later unambiguous yes and calls `place_order`; for
high-value orders it waits for a second later yes. Non-yes responses do not
place the order, and an explicit no clears the pending approval.

## Data and migrations

SQLAlchemy uses `DATABASE_URL` when nonempty and local SQLite otherwise. The
SQLite startup migration is additive and preserves values in the previous
`budget` column when adding `default_budget`. Catalogue seeding is idempotent.

## Evaluation and deployment configuration

`evals/run_eval.py` runs sample intents through the real token, chat, and MCP
routes. It checkpoints each result to JSONL, throttles requests, retries 429s
with bounded backoff only when the turn made no mutating tool calls, and
reports success checks, violations, tool calls, latency, and the configured
free-tier cost estimate.

`compose.yaml` is an unlaunched container deployment option. The backend alone
receives `backend/.env`; SQLite is stored in a named volume. The browser-facing
API URL is public build configuration and contains no credentials.
