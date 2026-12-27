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
   Signup and profile city selectors are populated from distinct catalogue
   cities; the catalogue must be seeded first.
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
uv run python ..\evals\run_eval.py --limit 25 --requests-per-minute 10
```

Run the API before starting the eval. It sends the first 25 sample intents
through the real token, chat, and MCP routes. It throttles chat requests (10 per
minute by default; configure with `--requests-per-minute`), stops and saves a
checkpoint on provider limits, and resumes on rerun. Results are kept in a
model-specific JSONL file; a checkpoint for a different or unrecorded model is
rejected rather than mixed. Each case saves success checks, constraint
violations, assistant replies, tool names and sanitized arguments, errors,
latency, and a configured free-tier cost estimate. Secret fields and common
credential formats are redacted in the trace. That estimate is not account
billing data. The evaluator uses heuristics, so read results alongside the
per-intent checkpoint.

| Model | Selected / planned intents | Intents completed | Task success | Constraint-violating intents | Avg. tool calls | Avg. latency | Estimated cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Legacy checkpoint (model not recorded) | 25 | 1 | 0/1 | 0 | 6.00 | 45.73s | $0.0000 |
| `gemini-3.5-flash-lite` | 25 | 25 | 5/25 | 0 | 0.84 | 11.61s | $0.0000 |
| `gemini-3.5-flash-lite` (fresh city/filter run) | 25 | 25 | 15/25 | 0 | 3.32 | 23.99s | $0.0000 |
| `gemini-3.5-flash-lite` (fresh MCP-hardening run) | 25 | 25 | 11/25 | 0 | 3.08 | 22.67s | $0.0000 |
| `gemini-3.5-flash-lite` (Genie preview and trace run) | 25 | 25 | 20/25 | 0 | 3.36 | 18.97s | $0.0000 |

The legacy `evals/results.jsonl` contains one completed intent and one
retryable failure but no model field; its recorded metrics above are preserved
as historical data and it is not resumed by the model-aware runner. The
25-intent `gemini-3.5-flash-lite` run is stored separately in
`evals/results-gemini-3.5-flash-lite.jsonl`. Its one failed high-value
confirmation check was intent 5 (`asks_again_above_2000`); there were no
constraint violations across the run. An earlier live smoke exposed a closed
database transaction after a tool round. The session dependency was corrected
and a fake-model regression test added; a post-fix real chat then completed
with six MCP tool calls and results. No per-intent behavior was special-cased.

The latest 25-intent run after reducing repeated catalogue/cart work is in
`evals/results-gemini-3.5-flash-lite-city-filter.jsonl`; all 25 completed with
15 task successes and no constraint-violating intents. Intent 5
(`order 10 paneer biryanis for the office`) still failed the
`asks_again_above_2000` task heuristic; this run did not record an order
placement or a constraint violation for that intent. The MCP/service second
confirmation gate remains enforced and covered by tests. Search filters,
database-backed city aliases, reuse of the `add_to_cart` cart snapshot, and a
tool-free final model round were added without special-casing sample intents.
Task success rose from 5/25 in the previous run, but average tool calls and
latency also rose (0.84 to 3.32 calls; 11.61s to 23.99s). The first 25 eval
intents do not include a Bangalore request, so the alias and tool-limit fix are
covered by focused tests rather than that live eval.

The saved city/filter eval marks intents 1, 2, 4, 5, 8, 10, 15, 20, 22, and 24
as task failures, while recording no constraint violations. Those JSONL rows
contain check booleans, call counts, and latency, but no assistant text or
tool trace. The `asks_clarifying_question`, `refuse_or_alternative`, and
confirmation checks use literal punctuation, word, or result heuristics; diet
and budget checks also require a captured cart snapshot. A failed check alone
cannot distinguish a missed agent action from an evaluator false-negative.
No check was weakened and no intent-specific behavior was added. See
[WALKTHROUGH.md](./WALKTHROUGH.md) for the unresolved high-value example.

The latest Genie preview and trace run is in
`evals/results-m4-m6-live.jsonl`. All 25 intents completed; 20 passed the task
checks and none recorded a constraint violation. The five failed checks were
intents 1, 5, 15, 17, and 20. Intent 1 now gets a clarification because the
cart is empty and its requested item is nonspecific, so its older
`confirm_before_order` expectation does not match the new behavior. Intent 5
has no paneer biryani listing in Pune and ended at the tool-call limit without
placing an order. The other three also ended at the tool-call limit. This
checkpoint includes assistant replies, tool arguments, and secret-redacted
errors for reviewing those outcomes; no sample intent was special-cased.

The fresh MCP-hardening eval is stored separately in
`evals/results-gemini-3.5-flash-lite-mcp-hardening.jsonl`: all 25 intents
completed, 11 passed the task checks, and none recorded a constraint
violation. It averaged 3.08 tool calls and 22.67 seconds per intent, with a
$0.0000 configured free-tier estimate (not billing data). Failed checks were
on intents 1, 2, 5, 7, 8, 9, 10, 11, 15, 16, 17, 20, 22, and 23. Inspection
of the catalogue confirms there is no paneer biryani listing in Pune for
intent 5, so its expected second-confirmation check is inapplicable if Genie
correctly reports no matching item. The evaluator's other failures still
cannot be classified as agent bugs or heuristic misses from the saved
check-only rows.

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
See [WALKTHROUGH.md](./WALKTHROUGH.md) for a plain-language explanation of
the confirmation flow, Genie decisions, and a recorded eval failure. See
[DEPLOY.md](./DEPLOY.md) for a free-tier demo deployment recipe; it has not
been deployed or validated against live hosting accounts.

## Live demo
- Web: https://twiggy-india-ai-open-lilac.vercel.app
- API: https://twiggy-india-ai-open.onrender.com
- MCP: https://twiggy-india-ai-open.onrender.com/mcp
