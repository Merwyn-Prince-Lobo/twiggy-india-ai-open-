# Twiggy Genie backend

## Database schema and dataset

The backend uses `DATABASE_URL` when set. Without it, SQLAlchemy creates a local
SQLite database at `./twiggy_genie.db` (relative to the backend working
directory). For PostgreSQL, use a `postgresql://` or `postgres://` URL; the
backend connects through psycopg 3.

From the repository root, initialize the schema and seed the bundled dataset:

```powershell
Set-Location .\backend
uv run python -m app.db.seed
```

The seed command loads `data\twiggy_genie_v1\restaurants.json` and
`data\twiggy_genie_v1\dishes.json`. Existing IDs are left unchanged, so reruns
do not duplicate records. Tests can be run with:

```powershell
uv run python -m pytest
```

## Commerce REST API

Run the local API from `backend/` with `uv run backend`. It listens on
`http://127.0.0.1:8000`. The catalog endpoints are `GET /api/restaurants` and
`GET /api/restaurants/{restaurant_id}/menu`. Cart and order endpoints are
`GET /api/cart`, `POST /api/cart/items`, `DELETE /api/cart/items/{dish_id}`,
`POST /api/cart/preview`, `POST /api/orders`, `GET /api/orders/{order_id}`,
`POST /api/orders/{order_id}/cancel`, and
`POST /api/orders/{order_id}/simulate-next`.

All private REST endpoints require `Authorization: Bearer <token>`. Sign up at
`POST /api/auth/signup` and log in at `POST /api/auth/login`; both return a
`token`. The test-token endpoint accepts exactly this profile shape and creates
a fresh user:

```json
{
  "diet": "veg",
  "allergens": [],
  "city": "Bengaluru",
  "budget": 500
}
```

Send it to `POST /api/eval/token`; the response is `{"token":"..."}`. Use that
token as the bearer token for REST and the MCP endpoint at `/mcp`. The MCP
server exposes `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`,
`preview_order`, `place_order`, `track_order`, and `cancel_order`.

Configure `JWT_SECRET` to a high-entropy value for a persistent deployment.
When unset, the process uses an ephemeral random key, so tokens stop working
after a restart. The order simulator advances an owned order by one lifecycle
state per call to `simulate-next`.
