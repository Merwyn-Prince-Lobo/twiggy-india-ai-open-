# Backend

## Configuration

The backend loads `backend/.env` before importing application settings. Copy the
empty root `.env.example` to `backend/.env` and set local values there. Empty
`DATABASE_URL` uses SQLite at `backend/twiggy_genie.db`; an unset or empty
`LLM_MODEL` uses the application default. The Gemini key is only read by the
backend and must not be copied into `web/`.

`JWT_SECRET` should be a high-entropy value for a persistent deployment. When
unset, the backend generates an ephemeral key, so existing tokens become
invalid after restart. `MCP_RESOURCE_URL`, `JWT_ISSUER`, and `WEB_ORIGINS` can
be configured for non-local environments; empty values use local defaults.

## Database

From this directory:

```powershell
uv sync
uv run python -m app.db.seed
```

The idempotent seed loads `data\twiggy_genie_v1\restaurants.json` and
`data\twiggy_genie_v1\dishes.json`. The local SQLite startup migration
preserves an existing legacy `budget` column's values while adding
`default_budget`.

## API and Genie

Run the API from this directory:

```powershell
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The web UI runs separately from `web/` with `npm ci` and `npm run dev`. Its
`NEXT_PUBLIC_API_URL` is public configuration, not a place for credentials.
The Genie chat endpoint streams SSE events at `POST /api/genie/chat`; every
catalogue/cart/order operation goes through authenticated MCP calls to `/mcp`
with the logged-in user's bearer token.

Sign up or log in through `/api/auth/signup` and `/api/auth/login`. For a fresh
test token, `POST /api/eval/token` accepts:

```json
{
  "diet": "veg",
  "allergens": [],
  "city": "Bengaluru",
  "budget": 500
}
```

It returns `{"token":"..."}`. MCP clients pass that token as a Bearer token.
The server exposes exactly these tools: `search_restaurants`, `get_menu`,
`add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and
`cancel_order`.

`preview_order` creates a one-use, expiring confirmation ID bound to the user
and cart contents. `place_order` requires an explicit user confirmation; a
subtotal above ₹2,000 requires another separate confirmation call. These
checks are in the commerce service, not only in the model prompt. Genie also
passes an explicit per-request spending limit into `add_to_cart` and
`preview_order`, where the services reject an over-limit cart.

## Evals

With the API running, use another terminal from this directory:

```powershell
uv run python ..\evals\run_eval.py --limit 25
```

The script makes real API/MCP calls, saves each case to
`evals/results.jsonl`, and resumes incomplete cases on rerun. It honors a
minimum request interval, retries 429 responses with bounded exponential
backoff only when the turn made no mutating tool calls, and reports task
success, constraint violations, average tool calls, latency, and a free-tier
cost estimate. The cost is not account billing data; see the root README for
the recorded run results.

## Verification

```powershell
uv run python -m pytest
```
