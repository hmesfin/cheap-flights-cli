"""Database schema definitions."""

SQL_CREATE_TABLES = """
-- Flight searches: tracks each search run
CREATE TABLE IF NOT EXISTS flight_searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    departure_date DATE NOT NULL,
    return_date DATE,
    flexible_days INTEGER DEFAULT 3,
    searched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Flight offers from a single search
CREATE TABLE IF NOT EXISTS flight_offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    search_id INTEGER NOT NULL REFERENCES flight_searches(id) ON DELETE CASCADE,
    airline TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stops INTEGER NOT NULL,
    duration_minutes INTEGER,
    raw_response JSON,
    UNIQUE(search_id, airline)
);

-- Price history for tracking changes over time
CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route_signature TEXT NOT NULL,
    airline TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    first_seen_at TIMESTAMP NOT NULL,
    last_seen_at TIMESTAMP NOT NULL,
    lowest_price_cents INTEGER NOT NULL,
    UNIQUE(route_signature, airline)
);

-- Alert log - records when prices dropped
CREATE TABLE IF NOT EXISTS price_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    price_history_id INTEGER NOT NULL REFERENCES price_history(id) ON DELETE CASCADE,
    previous_price_cents INTEGER NOT NULL,
    new_price_cents INTEGER NOT NULL,
    drop_cents INTEGER NOT NULL,
    alerted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Job locks - prevent concurrent scheduled runs
CREATE TABLE IF NOT EXISTS job_locks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_name TEXT NOT NULL UNIQUE,
    locked_at TIMESTAMP NOT NULL,
    locked_by TEXT NOT NULL,
    expires_at TIMESTAMP NOT NULL
);

-- Full flight data behind each tracked price, so it can be opened later
CREATE TABLE IF NOT EXISTS price_details (
    price_history_id INTEGER PRIMARY KEY REFERENCES price_history(id) ON DELETE CASCADE,
    flight_json TEXT NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

-- Searches saved for scheduled re-checking
CREATE TABLE IF NOT EXISTS tracked_searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    departure_date DATE NOT NULL,
    return_date DATE,
    flexible_days INTEGER NOT NULL DEFAULT 3,
    max_stops INTEGER,
    max_price_cents INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(origin, destination, departure_date, return_date, flexible_days, max_stops, max_price_cents)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_search_dates ON flight_searches(departure_date, return_date);
CREATE INDEX IF NOT EXISTS idx_offers_search ON flight_offers(search_id);
CREATE INDEX IF NOT EXISTS idx_price_route ON price_history(route_signature);
CREATE INDEX IF NOT EXISTS idx_alerts_date ON price_alerts(alerted_at);
CREATE INDEX IF NOT EXISTS idx_locks_expires ON job_locks(expires_at);
"""

SQL_DROP_TABLES = """
DROP TABLE IF EXISTS flight_offers;
DROP TABLE IF EXISTS flight_searches;
DROP TABLE IF EXISTS price_details;
DROP TABLE IF EXISTS price_alerts;
DROP TABLE IF EXISTS price_history;
DROP TABLE IF EXISTS job_locks;
DROP TABLE IF EXISTS tracked_searches;
"""


def init_schema(cursor) -> None:
    """Initialize database schema.

    Args:
        cursor: Database cursor to execute SQL on.
    """
    cursor.executescript(SQL_CREATE_TABLES)


def drop_schema(cursor) -> None:
    """Drop all database tables.

    Args:
        cursor: Database cursor to execute SQL on.
    """
    cursor.executescript(SQL_DROP_TABLES)
