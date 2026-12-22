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
