# Free-tier demo deployment

This is a manual recipe for a demo deployment, not a production recommendation.
No cloud resources have been created. Free-plan availability, limits, and terms
change; check each provider's current plan before continuing. Do not upgrade,
add a payment method, or enable billing unless you choose to do so.

The steps use Neon for persistent Postgres, Render for the Docker API, and
Vercel for the Next.js site. Render's free web services can sleep and have an
ephemeral filesystem, so do not use the container's SQLite file for data you
need to keep. The app's catalogue is seeded on API startup; users, carts, and
orders live in Postgres.

Provider guides:

- [Render Docker services](https://render.com/docs/docker) and
  [Render free services and their limitations](https://render.com/docs/free)
- [Neon plans](https://neon.com/docs/introduction/plans) and
  [connecting an application](https://neon.com/docs/connect/connect-from-any-app)
- [Next.js on Vercel](https://vercel.com/docs/frameworks/full-stack/nextjs)

## 1. Create the Postgres database

1. Create a Neon project on a plan you have confirmed is free.
2. In the Neon console, choose the database and role, then copy the **pooled**
   connection string. Keep it private; do not paste it into a source file,
   issue, chat, or browser environment variable.
3. Use that value as the API's `DATABASE_URL`. It should be a
   `postgresql://...` connection string with TLS enabled as shown by Neon.
   The backend uses `psycopg` and accepts both `postgres://` and
   `postgresql://` schemes.

## 2. Deploy the API on Render

1. Make the reviewed code available in the Git provider connected to Render.
   This repository's current local changes are not published by these steps.
2. In Render, create a **Web Service** from the repository and choose the
   **Free** compute option if it is still offered.
3. Use the repository root as the Docker build context (leave Root Directory
   blank) and set Dockerfile Path to `backend/Dockerfile`. The image seeds the
   database before starting Uvicorn and listens on Render's `PORT` (or 8000
   locally).
4. Set the health check path to `/api/cities`.
5. Once Render assigns the service hostname, configure the following runtime
   environment variables before relying on the service. Substitute the
   assigned hostname and your eventual Vercel origin; do not include a trailing
   slash in an origin.

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Neon pooled Postgres connection string; secret |
| `JWT_SECRET` | A newly generated high-entropy secret; secret |
| `LLM_API_KEY` | Your Gemini API key; secret |
| `LLM_MODEL` | `gemini-3.5-flash-lite` or another tested function-calling model |
| `JWT_ISSUER` | `https://<api-host>` |
| `MCP_RESOURCE_URL` | `https://<api-host>/mcp` |
| `MCP_SERVER_URL` | `https://<api-host>/mcp` |
| `MCP_ALLOWED_HOSTS` | `<api-host>` (hostname only, no scheme) |
| `MCP_ALLOWED_ORIGINS` | `https://<web-host>.vercel.app` |
| `WEB_ORIGINS` | `https://<web-host>.vercel.app` |
| `ORDER_SIMULATOR_INTERVAL_SECONDS` | `30` |

Use the exact externally assigned HTTPS origin and hostname. Keep DNS-rebinding
protection enabled; do not use `*` for either allowlist. If the web app later
gets a custom domain, add that exact HTTPS origin to both origin variables and
redeploy the API. If an external MCP client needs a browser origin, add that
origin to `MCP_ALLOWED_ORIGINS` as well.

6. Deploy the API. Confirm `https://<api-host>/api/cities` returns the seeded
   city list. Check Render logs for startup errors; never copy secret values
   into a log or support ticket.

## 3. Deploy the web app on Vercel

1. Import the same repository into Vercel.
2. Set **Root Directory** to `web` and select Next.js. Use the normal
   `npm run build` command.
3. Set the `NEXT_PUBLIC_API_URL` environment variable to
   `https://<api-host>` for the deployment environment. It is a public URL, not
   a credential. Do not add the Gemini key, JWT secret, or database URL to
   Vercel.
4. Deploy and note the exact assigned origin, for example
   `https://<web-host>.vercel.app`.
5. If the actual web origin differs from the one configured on Render, update
   both `WEB_ORIGINS` and `MCP_ALLOWED_ORIGINS` on Render and redeploy the API.

## 4. Smoke-check the demo

1. Open the Vercel URL, sign up with a test account, and verify that the city
   selector contains database cities and the profile saves.
2. Send a basic restaurant-search message. A sleeping free API may take about
   a minute to wake. If chat reports an MCP host/origin rejection, compare the
   exact API hostname and UI origin against the four URL/allowlist variables
   above.
3. To get a test profile token instead, use the API's `POST /api/eval/token`
   endpoint as shown in the root README. Keep the returned token private.
4. For an external MCP smoke test, connect to `https://<api-host>/mcp` with the
   token as a Bearer token. The server must still expose exactly the eight
   documented tools; order confirmations are enforced by the service.

## Limitations

- Free API instances may sleep, cold-start, and lose local filesystem changes.
  Keep `DATABASE_URL` pointed at persistent Postgres, not SQLite.
- Free database, API, and web allowances are bounded and may change. This is
  suitable only for a small demo; it has not been load-tested or deployed here.
- The order simulator runs inside the API process. It is a demo simulation, not
  a delivery integration or guaranteed background job.
- The API key belongs only in the API provider's secret environment settings.
  Rotate it if it is ever exposed. Never put it in `web/` or a `NEXT_PUBLIC_*`
  variable.
