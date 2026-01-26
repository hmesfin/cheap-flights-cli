"""Database module for SQLite with WAL mode."""

import sqlite3
from pathlib import Path
from typing import Any

from flight_tickets.config import get_config


class Database:
    """Database connection manager with WAL mode."""

    def __init__(self, db_path: str | None = None) -> None:
        """Initialize database connection.

        Args:
            db_path: Path to the database file. If None, uses config.
        """
        config = get_config()
        self._db_path = Path(db_path or config.database.get_resolved_path())
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection: sqlite3.Connection | None = None

    @property
    def connection(self) -> sqlite3.Connection:
        """Get or create database connection.

        Returns:
            SQLite connection with WAL mode enabled.
        """
        if self._connection is None:
            self._connection = sqlite3.connect(
                self._db_path,
                timeout=get_config().database.timeout_seconds,
            )
            self._connection.row_factory = sqlite3.Row
            self._enable_wal_mode()
            self._init_tables()

        return self._connection

    def _init_tables(self) -> None:
        """Initialize database tables if they don't exist."""
        from flight_tickets.schema import init_schema

        cursor = self._connection.cursor()
        try:
            # Check if tables exist by checking for price_history
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='price_history'"
            )
            if not cursor.fetchone():
                init_schema(cursor)
        finally:
            cursor.close()

    def _enable_wal_mode(self) -> None:
        """Enable WAL (Write-Ahead Logging) mode for better concurrency."""
        cursor = self._connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        self._connection.commit()

    def execute(self, sql: str, params: tuple[Any, ...] | None = None) -> sqlite3.Cursor:
        """Execute a SQL statement.

        Args:
            sql: SQL statement to execute.
            params: Parameters for the SQL statement.

        Returns:
            Cursor for the executed statement.
        """
        cursor = self.connection.cursor()
        cursor.execute(sql, params or ())
        return cursor

    def executemany(self, sql: str, params: list[tuple[Any, ...]]) -> sqlite3.Cursor:
        """Execute a SQL statement with multiple parameter sets.

        Args:
            sql: SQL statement to execute.
            params: List of parameter tuples.

        Returns:
            Cursor for the executed statement.
        """
        cursor = self.connection.cursor()
        cursor.executemany(sql, params)
        return cursor

    def commit(self) -> None:
        """Commit pending transactions."""
        if self._connection:
            self._connection.commit()

    def rollback(self) -> None:
        """Rollback pending transactions."""
        if self._connection:
            self._connection.rollback()

    def close(self) -> None:
        """Close the database connection."""
        if self._connection:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> "Database":
        """Context manager entry."""
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit."""
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        self.close()
