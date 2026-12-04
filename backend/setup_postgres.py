"""Initialize PostgreSQL database and multi-tenant SaaS schema for Personal AI Data Analyst V4."""

import os
import sys
from urllib.parse import urlparse, urlunparse

import psycopg

from app.core.config import settings
from app.services.storage import StorageEngine


def ensure_postgres_database(database_url: str) -> None:
    try:
        with psycopg.connect(database_url, connect_timeout=10) as conn:
            conn.execute("SELECT 1").fetchone()
            print("Connected to target PostgreSQL database successfully.")
            return
    except psycopg.OperationalError:
        pass

    parsed = urlparse(database_url)
    target_db = parsed.path.lstrip("/") or "analytics_v4"
    admin_url = urlunparse(parsed._replace(path="/postgres"))

    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (target_db,)
        ).fetchone()
        if not exists:
            safe_db = target_db.replace('"', '""')
            conn.execute(f'CREATE DATABASE "{safe_db}"')
            print(f"Created PostgreSQL database '{target_db}'.")
        else:
            print(f"PostgreSQL database '{target_db}' already exists.")


def main() -> int:
    db_url = (sys.argv[1] if len(sys.argv) > 1 else os.getenv("DATABASE_URL") or settings.DATABASE_URL).strip()
    if not db_url or not (db_url.startswith("postgresql://") or db_url.startswith("postgres://")):
        print("Error: Provide a valid postgresql:// DATABASE_URL as argument or in backend/.env.")
        return 1

    ensure_postgres_database(db_url)
    StorageEngine(database_url=db_url)
    print("Initialized all PostgreSQL multi-user tables and indexes successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
