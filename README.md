# Power Grid Management

A tool that uses different allocation strategies to distribute available power from multiple sources among consumers. Built for the Alliander technical assessment.

## Quick start

From the repository root, start the API and import the [sample grid](data/) with Docker Compose.

```sh
docker compose up --build -d && docker compose run --rm import
```

**Import once per empty database.** On subsequent runs, use `docker compose up -d`. Open [Swagger UI](http://localhost:8000/docs) or launch the terminal console with [uv](https://docs.astral.sh/uv/).

```sh
uv run grid-console
```

## Explore the terminal console

The demo moves through all four tabs, activates consumers, filters unmet demand and compares allocation strategies. Use the number keys to follow along.

![Terminal demo of the Sources, Consumers, Allocations and Compare tabs](docs/grid-console.gif)

| Key | Tab | What you can do |
| --- | --- | --- |
| **1** | Sources | Check each source's total, allocated and available capacity in MW. |
| **2** | Consumers | Activate or deactivate consumers individually or all at once. |
| **3** | Allocations | View requested and allocated power by source. Press **U** to show unmet demand. |
| **4** | Compare | Preview partial and all-or-nothing allocation side by side without changing the live grid. |

Press **?** for help or **Q** to quit. `docker compose down` stops the services and preserves the data.

## Development

Run the full test suite with uv and Docker. Integration tests use disposable PostgreSQL containers.

```sh
uv run --locked --all-packages pytest
```

- [Project overview](PROJECT_OVERVIEW.md) covers allocation rules, trade-offs, API routes and future work.
- [Configuration](.env.example) includes `GRID_API_URL` and `ALLOCATION_STRATEGY`. To switch policies, set `ALLOCATION_STRATEGY=all_or_nothing` in `.env` and run `docker compose up -d api`. Existing reservations persist.
- [Application CI](.github/workflows/ci.yml) enforces 90% backend coverage. [Infrastructure CI](.github/workflows/infra.yml) checks both AWS environments. Deployment is disabled.
