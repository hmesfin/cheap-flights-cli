"""Tests for database module."""



from flight_tickets.db import Database


class TestDatabase:
    """Tests for Database class."""

    def test_database_creates_file(self, tmp_path):
        """Test that database file is created."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))

        # File is created when connection is first used
        _ = db.connection
        assert db_path.exists()

        db.close()

    def test_wal_mode_enabled(self, tmp_path):
        """Test that WAL mode is enabled."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))

        cursor = db.execute("PRAGMA journal_mode;")
        result = cursor.fetchone()
        assert result[0] == "wal"

        db.close()

    def test_execute_sql(self, tmp_path):
        """Test executing SQL statements."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))

        db.execute("""
            CREATE TABLE test (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            )
        """)
        db.execute("INSERT INTO test (name) VALUES (?)", ("test_name",))

        cursor = db.execute("SELECT name FROM test WHERE name = ?", ("test_name",))
        result = cursor.fetchone()
        assert result["name"] == "test_name"

        db.close()

    def test_executemany(self, tmp_path):
        """Test executing SQL with multiple parameter sets."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))

        db.execute("""
            CREATE TABLE test (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            )
        """)
        db.executemany("INSERT INTO test (name) VALUES (?)", [("a",), ("b",), ("c",)])

        cursor = db.execute("SELECT COUNT(*) as count FROM test")
        result = cursor.fetchone()
        assert result["count"] == 3

        db.close()

    def test_context_manager(self, tmp_path):
        """Test using database as context manager."""
        db_path = tmp_path / "test.db"

        with Database(str(db_path)) as db:
            db.execute("""
                CREATE TABLE test (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL
                )
            """)
            db.execute("INSERT INTO test (name) VALUES (?)", ("test",))

        # Connection should be closed after context
        # Reopen to verify data was committed
        with Database(str(db_path)) as db:
            cursor = db.execute("SELECT name FROM test")
            result = cursor.fetchone()
            assert result["name"] == "test"

    def test_connection_reuse(self, tmp_path):
        """Test that connection is reused."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))

        conn1 = db.connection
        conn2 = db.connection
        assert conn1 is conn2

        db.close()

    def test_close_on_context_exit(self, tmp_path):
        """Test that connection is closed on context exit."""
        db_path = tmp_path / "test.db"

        with Database(str(db_path)) as db:
            conn = db.connection
            assert conn is not None

        # After context exit, connection should be closed
        assert db._connection is None
