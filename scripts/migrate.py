"""Run ECS migrations and provision the restricted API login."""

import os

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql


def main() -> None:
    password = os.environ.pop("API_DB_PASSWORD")
    command.upgrade(Config("alembic.ini"), "head")

    # Use the same libpq environment as Alembic. Keep the plaintext out of SQL.
    with psycopg.connect() as conn:
        verifier = conn.pgconn.encrypt_password(
            password.encode(), b"grid_app", b"scram-sha-256"
        ).decode()
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'grid_app'").fetchone():
            conn.execute("CREATE ROLE grid_app LOGIN")
        conn.execute(sql.SQL("ALTER ROLE grid_app PASSWORD {}").format(sql.Literal(verifier)))
        conn.execute("GRANT USAGE ON SCHEMA public TO grid_app")
        conn.execute(
            "GRANT SELECT ON public.power_sources, public.power_consumers, "
            "public.power_allocations TO grid_app"
        )
        # PostgreSQL requires UPDATE on at least one column for SELECT FOR UPDATE.
        conn.execute("GRANT UPDATE (id) ON public.power_sources TO grid_app")
        conn.execute("GRANT UPDATE (is_active) ON public.power_consumers TO grid_app")
        conn.execute("GRANT UPDATE (allocated_capacity_mw) ON public.power_allocations TO grid_app")


if __name__ == "__main__":
    main()
