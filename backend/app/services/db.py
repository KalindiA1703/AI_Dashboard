"""Unified database adapter supporting PostgreSQL (production) and SQLite (local/test fallback)."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterator, Optional, Sequence

from app.core.config import settings

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover - optional when running SQLite-only tests
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]
    ConnectionPool = None  # type: ignore[assignment]

_PG_POOL_LOCK = threading.Lock()
_PG_POOLS: dict[str, Any] = {}


class HybridRow(dict):
    """Dictionary row that also supports integer positional indexing like sqlite3.Row."""

    def __init__(self, mapping: Any):
        super().__init__(mapping)
        self._values = list(self.values())

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _translate_qmark_to_percent(sql: str) -> str:
    """Convert SQLite-style '?' placeholders to PostgreSQL '%s', ignoring string literals."""
    out: list[str] = []
    in_single_quote = False
    i = 0
    length = len(sql)
    while i < length:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_single_quote and i + 1 < length and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single_quote = not in_single_quote
        elif ch == "?" and not in_single_quote:
            out.append("%s")
        elif ch == "%" and not in_single_quote:
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class DBCursorWrapper:
    """Cursor wrapper returning HybridRow instances consistently across SQLite and PostgreSQL."""

    def __init__(self, raw_cursor: Any, is_postgres: bool):
        self._cur = raw_cursor
        self._is_postgres = is_postgres

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount

    def _wrap(self, row: Any) -> Optional[HybridRow]:
        if row is None:
            return None
        if isinstance(row, HybridRow):
            return row
        return HybridRow(dict(row))

    def fetchone(self) -> Optional[HybridRow]:
        return self._wrap(self._cur.fetchone())

    def fetchall(self) -> list[HybridRow]:
        return [HybridRow(dict(r)) for r in self._cur.fetchall()]


class DBConnectionWrapper:
    """Connection wrapper unifying SQLite and PostgreSQL execute/commit/rollback semantics."""

    def __init__(self, raw_conn: Any, is_postgres: bool):
        self._conn = raw_conn
        self.is_postgres = is_postgres

    def execute(self, sql: str, params: Optional[Sequence[Any]] = None) -> DBCursorWrapper:
        if self.is_postgres:
            pg_sql = _translate_qmark_to_percent(sql)
            cur = self._conn.execute(pg_sql, tuple(params) if params is not None else ())
            return DBCursorWrapper(cur, True)
        cur = self._conn.execute(sql, tuple(params) if params is not None else ())
        return DBCursorWrapper(cur, False)

    def executescript(self, script: str) -> None:
        if self.is_postgres:
            for stmt in script.split(";"):
                cleaned = stmt.strip()
                if cleaned:
                    self._conn.execute(cleaned)
        else:
            self._conn.executescript(script)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def _get_pg_pool(database_url: str) -> Any:
    if psycopg is None or ConnectionPool is None:
        raise RuntimeError(
            "psycopg[binary,pool] is required for PostgreSQL connections."
        )
    pool = _PG_POOLS.get(database_url)
    if pool is not None:
        return pool
    with _PG_POOL_LOCK:
        pool = _PG_POOLS.get(database_url)
        if pool is None:
            pool = ConnectionPool(
                conninfo=database_url,
                min_size=1,
                max_size=10,
                max_idle=300,
                timeout=10.0,
                reconnect_timeout=10.0,
                kwargs={"row_factory": dict_row, "prepare_threshold": None},
                check=ConnectionPool.check_connection,
                open=True,
            )
            _PG_POOLS[database_url] = pool
        return pool


def get_postgres_connection(database_url: str) -> DBConnectionWrapper:
    if psycopg is None:
        raise RuntimeError(
            "psycopg is required for PostgreSQL connections. Install 'psycopg[binary,pool]'."
        )
    conn = psycopg.connect(database_url, row_factory=dict_row, prepare_threshold=None)
    return DBConnectionWrapper(conn, is_postgres=True)


def get_sqlite_connection(db_path: Path) -> DBConnectionWrapper:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = FULL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return DBConnectionWrapper(conn, is_postgres=False)


@contextmanager
def open_db_connection(
    db_path: Optional[Path] = None,
    database_url: Optional[str] = None,
) -> Iterator[DBConnectionWrapper]:
    """Context-managed DB connection that commits on success and rolls back on failure."""
    effective_url = (database_url if database_url is not None else settings.DATABASE_URL).strip()
    use_postgres = db_path is None and (
        effective_url.lower().startswith("postgresql://")
        or effective_url.lower().startswith("postgres://")
    )

    if use_postgres:
        if ConnectionPool is not None:
            pool = _get_pg_pool(effective_url)
            with pool.connection() as raw_conn:
                wrapper = DBConnectionWrapper(raw_conn, is_postgres=True)
                try:
                    yield wrapper
                    wrapper.commit()
                except Exception:
                    wrapper.rollback()
                    raise
            return

        wrapper = get_postgres_connection(effective_url)
    else:
        target_path = db_path or settings.DB_PATH
        target_path.parent.mkdir(parents=True, exist_ok=True)
        wrapper = get_sqlite_connection(target_path)

    try:
        yield wrapper
        wrapper.commit()
    except Exception:
        wrapper.rollback()
        raise
    finally:
        wrapper.close()


def get_schema_statements(is_postgres: bool) -> list[str]:
    """Return DDL statements compatible with PostgreSQL or SQLite."""
    identity_pk = "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY" if is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
    blob_type = "BYTEA" if is_postgres else "BLOB"
    return [
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            username TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL DEFAULT '',
            password_hash TEXT NOT NULL,
            plan_tier TEXT NOT NULL DEFAULT 'free',
            role TEXT NOT NULL DEFAULT 'user',
            is_active INTEGER NOT NULL DEFAULT 1,
            login_count INTEGER NOT NULL DEFAULT 0,
            seed_sync_digest TEXT,
            created_at TEXT NOT NULL,
            last_login_at TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS workspaces (
            id TEXT PRIMARY KEY,
            owner_user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS datasets (
            id TEXT PRIMARY KEY,
            workspace_id TEXT,
            owner_user_id TEXT,
            name TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            original_hash TEXT NOT NULL,
            logical_fingerprint TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'IDLE',
            analysis_mode TEXT DEFAULT 'standard',
            ingestion_meta TEXT,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS operations (
            op_id TEXT PRIMARY KEY,
            dataset_id TEXT NOT NULL,
            state_from INTEGER NOT NULL,
            state_to INTEGER NOT NULL,
            status TEXT NOT NULL,
            before_hash TEXT NOT NULL,
            expected_after_hash TEXT,
            action TEXT,
            parameters TEXT,
            affected_rows INTEGER,
            summary TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS checkpoints (
            id TEXT PRIMARY KEY,
            dataset_id TEXT NOT NULL,
            state_index INTEGER NOT NULL,
            epoch_index INTEGER NOT NULL,
            filename TEXT NOT NULL,
            file_hash TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            is_active_branch INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS quarantine_log (
            id {identity_pk},
            filename TEXT NOT NULL,
            file_hash TEXT NOT NULL,
            reason TEXT NOT NULL,
            quarantined_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            workspace_id TEXT,
            owner_user_id TEXT,
            name TEXT NOT NULL,
            dataset_id TEXT NOT NULL,
            original_filename TEXT,
            stage TEXT NOT NULL DEFAULT 'inspection',
            config_substep TEXT DEFAULT 'identity',
            status TEXT NOT NULL DEFAULT 'draft',
            theme_id TEXT DEFAULT 'midnight-executive',
            row_count INTEGER DEFAULT 0,
            column_count INTEGER DEFAULT 0,
            project_data TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS dashboard_configurations (
            id TEXT PRIMARY KEY,
            workspace_id TEXT,
            owner_user_id TEXT,
            dataset_id TEXT NOT NULL,
            state_index INTEGER NOT NULL,
            theme_id TEXT NOT NULL,
            config_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS feedback_submissions (
            id TEXT PRIMARY KEY,
            workspace_id TEXT,
            owner_user_id TEXT,
            name TEXT NOT NULL,
            designation TEXT NOT NULL,
            place TEXT NOT NULL,
            field TEXT NOT NULL,
            overall_experience TEXT NOT NULL,
            ease_of_use TEXT NOT NULL,
            features_tried TEXT NOT NULL,
            ai_performed_as_expected TEXT NOT NULL,
            errors_or_difficulties TEXT DEFAULT '',
            improvements_suggested TEXT DEFAULT '',
            would_use_again TEXT NOT NULL,
            dashboard_title TEXT,
            dataset_id TEXT,
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS dataset_blobs (
            dataset_id TEXT PRIMARY KEY,
            working_parquet {blob_type} NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_workspaces_owner ON workspaces (owner_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_datasets_workspace ON datasets (workspace_id, owner_user_id)",
        "CREATE INDEX IF NOT EXISTS idx_projects_workspace_updated ON projects (workspace_id, updated_at)",
        "CREATE INDEX IF NOT EXISTS idx_feedback_owner ON feedback_submissions (owner_user_id, created_at)",
    ]
