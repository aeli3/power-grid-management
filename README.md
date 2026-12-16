## Run with Docker Compose

From the repository root, build and start the API and PostgreSQL. Compose runs migrations before starting the API.

```powershell
docker compose up -d --build api
```

On an empty database, load `data/sources.json` and `data/consumers.json` once.

```powershell
docker compose run --rm import
```

The importer rejects a grid that already contains data. The `--rm` option removes the temporary import container after it exits. PostgreSQL stores the grid in a named volume that survives restarts and `docker compose down`. Running `docker compose down -v` deletes that volume.

Open [Swagger UI](http://localhost:8000/docs) to explore the API. The root URL redirects there.

## Import custom files without Docker

Set `DATABASE_URL` in the environment or `.env` and run against an empty, migrated database.

```powershell
uv run python scripts/import_grid_data.py --sources custom_sources.json --consumers custom_consumers.json
```
