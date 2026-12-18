# Power Grid Management

A REST API that loads power sources and consumers from JSON and allocates source capacity to active consumers by priority. Built for the Alliander technical assessment.

## Quick start

From the repository root, start the API and import the [sample grid](data/) with Docker Compose.

```sh
docker compose up --build -d && docker compose run --rm import
```

**Import once per empty database.** On subsequent runs, use `docker compose up -d`. Open [Swagger UI](http://localhost:8000/docs) or launch the [terminal console](#terminal-console) with [uv](https://docs.astral.sh/uv/).

```sh
uv run grid-console
```

## Allocation rules

The assignment leaves the allocation policy open. This implementation uses these rules:

- A lower priority number means a higher priority; the consumer ID breaks ties.
- All consumers start inactive. Activation makes a consumer eligible for capacity.
- By default, each source is allocated independently (`partial`). The optional `all_or_nothing` strategy grants a consumer's full outstanding demand across all its sources or nothing.
- Existing allocations are never revoked. Priority decides who receives newly available capacity.
- Deactivation releases the consumer's capacity and allocates it to active consumers with unmet demand.
- Consumers draw only from the sources listed in their requirements; there is no substitution.

## API

| Assignment requirement | Endpoint |
| --- | --- |
| Get all consumers and their power allocation | `GET /api/v1/consumers` |
| Activate a consumer and update available capacity | `PUT /api/v1/consumers/{id}/activation` |
| Deactivate a consumer and release its capacity | `DELETE /api/v1/consumers/{id}/activation` |

Additional endpoints: `GET /api/v1/sources` for total and available capacity, `PUT` and `DELETE /api/v1/consumers/all/activation` for bulk changes, `GET /api/v1/grid/strategy-comparison` to preview both strategies without changing the grid, and `/health/live` and `/health/ready`.

Partial or zero allocation is a successful outcome. Unknown consumers return 404, and a temporary database or lock failure returns 503.

## Design decisions and trade-offs

Python with FastAPI, Pydantic and SQLAlchemy keeps the allocation logic in plain, typed Python. PostgreSQL supplies transactions, row locks and exact `NUMERIC` arithmetic for MW values.

| Approach | Advantages | Trade-offs |
| --- | --- | --- |
| Layered architecture | Clear responsibilities and familiar project structure. | Additional separation introduces some boilerplate. |
| Interchangeable allocation strategies | Supports policy comparison and independent testing. | Greedy allocation does not guarantee globally optimal results. |
| Partial allocation as default | Uses all available capacity. | A consumer can hold power it cannot use until its other sources are met. |
| Non-preemptive allocation | Preserves existing reservations. | Higher-priority consumers may wait for capacity held by lower-priority consumers. |
| Synchronous allocation within the request | No queue or background worker needed. | Request work grows with the number of active consumers. |
| Locking all power-source rows per write | Prevents concurrent operations from overcommitting capacity; reads are never blocked. | Writes are serialised grid-wide. |
| PostgreSQL with Testcontainers | Tests against the actual database engine. | Integration tests require Docker and take longer to execute. |
| AWS CDK with test and production configurations | Reproducible, environment-specific [infrastructure](INFRA.md). | Adds Node.js tooling and infrastructure code to maintain. |

## Future iterations

- Validate allocation policies with domain stakeholders, including fairness, preemption and minimum power requirements.
- Introduce more granular database locking if measured contention justifies it.
- Support dynamic source capacity changes, controlled data reimports and allocation history.
- Add authentication and authorisation to the API.
- Benchmark allocation strategies against larger, representative datasets.
- Extend AWS operations with monitoring dashboards, recovery procedures and credential rotation.

## Continuing development

- Start reading at [`services/capacity_allocation/`](src/power_grid_management/services/capacity_allocation/) for the allocation rules and [`services/grid/service.py`](src/power_grid_management/services/grid/service.py) for transactions.
- Every operation that changes allocations must call `lock_sources` first. This is what prevents over-allocation.
- To add a strategy, implement the `AllocationStrategy` protocol, register it in `ALLOCATION_STRATEGIES`, extend `AllocationStrategyName` and add it to the parametrised strategies in `tests/conftest.py`.
- Keep transaction management in the service layer and database queries in repositories.
- Preserve existing reservations when switching allocation strategies.
- Add database schema changes through Alembic migrations.
- Extend unit and integration tests alongside behavioural changes.

## Terminal console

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

Run the application test suite with uv and Docker. Integration tests use disposable PostgreSQL containers.

```sh
uv run --locked --all-packages pytest
```

- [Configuration](.env.example) includes `GRID_API_URL` and `ALLOCATION_STRATEGY`. To switch policies, set `ALLOCATION_STRATEGY=all_or_nothing` in `.env` and run `docker compose up -d api`. Existing reservations persist.
- [Application CI](.github/workflows/ci.yml) enforces 90% backend coverage. Infrastructure tests and checks are described in [INFRA.md](INFRA.md).
