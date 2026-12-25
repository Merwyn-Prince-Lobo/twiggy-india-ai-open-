# Twiggy Genie

Twiggy Genie is a food-ordering application with a FastAPI commerce backend,
an authenticated Streamable HTTP MCP server, and a Next.js chat UI. Genie uses
the same eight MCP tools as external clients; it does not call commerce
services directly.

## Local setup

Requirements: Python 3.14 with `uv`, Node.js with npm, and a Gemini API key.

1. Create `backend/.env` from the empty root example and set local values there.
   Keep credentials in `backend/.env`; never put them in `web/`.
2. Install backend dependencies, initialize the local SQLite database, and
   seed the catalogue:

   ```powershell
   Set-Location .\backend
   uv sync
   uv run python -m app.db.seed
   ```

   An empty `DATABASE_URL` selects `backend/twiggy_genie.db`. Database setup
   and the environment-variable list are in [backend/README.md](./backend/README.md).
3. Start the backend in that terminal:

   ```powershell
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

4. In a second terminal, install and start the web app:

   ```powershell
   Set-Location .\web
   npm ci
   Copy-Item .env.example .env.local
   npm run dev
   ```

   `NEXT_PUBLIC_API_URL` may be left blank for the local default
   `http://127.0.0.1:8000`. Open `http://localhost:3000`, sign up, and edit the
   address, city, diet, allergens, and normal spending target in the profile.
   Genie streams chat text and tool activity; the cart panel refreshes after
   tool calls.

## Authentication and MCP

Sign up or log in in the web app, or request a fresh test user token from
PowerShell:

```powershell
$response = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/eval/token `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$token = $response.token
```

Connect an MCP client to `http://127.0.0.1:8000/mcp` using that token as its
Bearer token. The server publishes exactly:
`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`,
`place_order`, `track_order`, and `cancel_order`.

After `preview_order`, `place_order` requires `user_confirmed: true`. For a
subtotal above ₹2,000, the first confirmed call returns
`AWAITING_HIGH_VALUE_CONFIRMATION`; only a later, separate call with
`high_value_confirmed: true` places the order. The code enforces these gates
for MCP clients as well as Genie. A request-specific budget in Genie is also
checked by the cart and preview services.

## Tests and evals

```powershell
Set-Location .\backend
uv run python -m pytest
Set-Location ..\web
npm run lint
npm run build
Set-Location ..\backend
uv run python ..\evals\run_eval.py --limit 25
```

Run the API before starting the eval. It sends the first 25 sample intents
through the real token, chat, and MCP routes, throttles requests, retries 429s
with bounded exponential backoff only when no mutating tool ran, and saves each
result to `evals/results.jsonl`. Rerun the command to resume. Each case reports
success checks, constraint violations, tool calls, latency, and a free-tier
cost estimate. The cost estimate is not account billing data. The evaluator's
heuristics and any partial/quota-limited results should be read alongside the
per-intent checkpoint.

Latest live attempt: the run selected 25 intents, completed 1 (0/1 task
successes, 0 constraint-violating intents, 6 average tool calls, 45.73s average
latency, and a $0.0000 free-tier estimate), then paused after a retryable
provider limit on intent 2. The remaining 23 intents were not run. This is a
partial heuristic result, not a full evaluation score; resume after provider
availability improves.

## Container configuration

`compose.yaml` builds the backend and web images, keeps SQLite data in a named
volume, and injects the host's `backend/.env` only into the backend container.
It is configuration only; no deployment is performed. Create the local env
file first and run:

```powershell
docker compose up --build
```

The app seeds its bundled catalogue on API container startup. The web browser
uses the public API URL build argument; it contains no LLM or JWT secrets.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for guardrail and confirmation design.
