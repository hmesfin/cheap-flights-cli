"""Repository layer for database operations."""

from datetime import date, datetime, timedelta

from flight_tickets.db import Database
from flight_tickets.models import (
    FlightOffer,
    FlightSearch,
    JobLock,
    PriceAlert,
    PriceHistory,
)


class FlightSearchRepository:
    """Repository for flight search operations."""

    def __init__(self, db: Database | None = None) -> None:
        """Initialize repository.

        Args:
            db: Database instance. If None, creates new one.
        """
        self.db = db or Database()

    def create_search(self, search: FlightSearch) -> FlightSearch:
        """Create a new flight search record.

        Args:
            search: Flight search to create.

        Returns:
            Created search with ID assigned.
        """
        sql = """
            INSERT INTO flight_searches
            (origin, destination, departure_date, return_date, flexible_days, searched_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        cursor = self.db.execute(
            sql,
            (
                search.origin,
                search.destination,
                search.departure_date.isoformat(),
                search.return_date.isoformat() if search.return_date else None,
                search.flexible_days,
                search.searched_at or datetime.utcnow(),
            ),
        )
        search.id = cursor.lastrowid
        return search

    def get_search(self, search_id: int) -> FlightSearch | None:
        """Get a search by ID.

        Args:
            search_id: Search ID.

        Returns:
            Flight search or None if not found.
        """
        sql = """
            SELECT id, origin, destination, departure_date, return_date,
                   flexible_days, searched_at
            FROM flight_searches
            WHERE id = ?
        """
        cursor = self.db.execute(sql, (search_id,))
        row = cursor.fetchone()

        if row is None:
            return None

        return FlightSearch(
            id=row["id"],
            origin=row["origin"],
            destination=row["destination"],
            departure_date=date.fromisoformat(row["departure_date"]),
            return_date=date.fromisoformat(row["return_date"]) if row["return_date"] else None,
            flexible_days=row["flexible_days"],
            searched_at=datetime.fromisoformat(row["searched_at"]) if row["searched_at"] else None,
        )


class FlightOfferRepository:
    """Repository for flight offer operations."""

    def __init__(self, db: Database | None = None) -> None:
        """Initialize repository.

        Args:
            db: Database instance. If None, creates new one.
        """
        self.db = db or Database()

    def create_offer(self, offer: FlightOffer) -> FlightOffer:
        """Create a new flight offer.

        Args:
            offer: Flight offer to create.

        Returns:
            Created offer with ID assigned.
        """
        sql = """
            INSERT INTO flight_offers
            (search_id, airline, price_cents, stops, duration_minutes, raw_response)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        import json

        cursor = self.db.execute(
            sql,
            (
                offer.search_id,
                offer.airline,
                offer.price_cents,
                offer.stops,
                offer.duration_minutes,
                json.dumps(offer.raw_response) if offer.raw_response else None,
            ),
        )
        offer.id = cursor.lastrowid
        return offer

    def get_offers_by_search(self, search_id: int) -> list[FlightOffer]:
        """Get all offers for a search.

        Args:
            search_id: Search ID.

        Returns:
            List of flight offers.
        """
        sql = """
            SELECT id, search_id, airline, price_cents, stops, duration_minutes, raw_response
            FROM flight_offers
            WHERE search_id = ?
            ORDER BY price_cents ASC
        """
        cursor = self.db.execute(sql, (search_id,))

        import json

        offers = []
        for row in cursor.fetchall():
            offers.append(
                FlightOffer(
                    id=row["id"],
                    search_id=row["search_id"],
                    airline=row["airline"],
                    price_cents=row["price_cents"],
                    stops=row["stops"],
                    duration_minutes=row["duration_minutes"],
                    raw_response=json.loads(row["raw_response"]) if row["raw_response"] else None,
                )
            )
        return offers

    def get_cheapest_offer(self, search_id: int) -> FlightOffer | None:
        """Get the cheapest offer for a search.

        Args:
            search_id: Search ID.

        Returns:
            Cheapest flight offer or None.
        """
        offers = self.get_offers_by_search(search_id)
        return offers[0] if offers else None


class PriceHistoryRepository:
    """Repository for price history operations."""

    def __init__(self, db: Database | None = None) -> None:
        """Initialize repository.

        Args:
            db: Database instance. If None, creates new one.
        """
        self.db = db or Database()

    def get_or_create_history(
        self,
        route_signature: str,
        airline: str,
        price_cents: int,
        seen_at: datetime | None = None,
    ) -> PriceHistory:
        """Get existing price history or create new one.

        Args:
            route_signature: Route signature.
            airline: Airline name.
            price_cents: Current price in cents.
            seen_at: When this price was seen.

        Returns:
            Price history record.
        """
        seen_at = seen_at or datetime.utcnow()

        # Try to get existing
        existing = self.get_history(route_signature, airline)
        if existing:
            # Update existing
            sql = """
                UPDATE price_history
                SET price_cents = ?,
                    last_seen_at = ?,
                    lowest_price_cents = MIN(lowest_price_cents, ?)
                WHERE id = ?
            """
            self.db.execute(
                sql,
                (price_cents, seen_at, price_cents, existing.id),
            )
            self.db.commit()

            # Refresh the record
            existing = self.get_history(route_signature, airline)
            return existing

        # Create new
        sql = """
            INSERT INTO price_history
            (route_signature, airline, price_cents, first_seen_at, last_seen_at, lowest_price_cents)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        cursor = self.db.execute(
            sql,
            (route_signature, airline, price_cents, seen_at, seen_at, price_cents),
        )
        self.db.commit()

        return PriceHistory(
            id=cursor.lastrowid,
            route_signature=route_signature,
            airline=airline,
            price_cents=price_cents,
            first_seen_at=seen_at,
            last_seen_at=seen_at,
            lowest_price_cents=price_cents,
        )

    def get_history(self, route_signature: str, airline: str) -> PriceHistory | None:
        """Get price history for a route and airline.

        Args:
            route_signature: Route signature.
            airline: Airline name.

        Returns:
            Price history or None if not found.
        """
        sql = """
            SELECT id, route_signature, airline, price_cents,
                   first_seen_at, last_seen_at, lowest_price_cents
            FROM price_history
            WHERE route_signature = ? AND airline = ?
        """
        cursor = self.db.execute(sql, (route_signature, airline))
        row = cursor.fetchone()

        if row is None:
            return None

        return PriceHistory(
            id=row["id"],
            route_signature=row["route_signature"],
            airline=row["airline"],
            price_cents=row["price_cents"],
            first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
            last_seen_at=datetime.fromisoformat(row["last_seen_at"]),
            lowest_price_cents=row["lowest_price_cents"],
        )

    def check_price_drop(
        self,
        route_signature: str,
        airline: str,
        current_price_cents: int,
    ) -> tuple[bool, int]:
        """Check if current price is lower than previous lowest.

        Args:
            route_signature: Route signature.
            airline: Airline name.
            current_price_cents: Current price in cents.

        Returns:
            Tuple of (is_drop, drop_amount_cents).
        """
        history = self.get_history(route_signature, airline)
        if history and current_price_cents < history.lowest_price_cents:
            drop = history.lowest_price_cents - current_price_cents
            return True, drop
        return False, 0

    def get_history_for_route(self, route_signature: str) -> list[PriceHistory]:
        """Get all price history for a route across all airlines.

        Args:
            route_signature: Route signature.

        Returns:
            List of price history records, sorted by lowest price.
        """
        sql = """
            SELECT id, route_signature, airline, price_cents,
                   first_seen_at, last_seen_at, lowest_price_cents
            FROM price_history
            WHERE route_signature = ?
            ORDER BY lowest_price_cents ASC
        """
        cursor = self.db.execute(sql, (route_signature,))
        rows = cursor.fetchall()

        return [
            PriceHistory(
                id=row["id"],
                route_signature=row["route_signature"],
                airline=row["airline"],
                price_cents=row["price_cents"],
                first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
                last_seen_at=datetime.fromisoformat(row["last_seen_at"]),
                lowest_price_cents=row["lowest_price_cents"],
            )
            for row in rows
        ]


class PriceAlertRepository:
    """Repository for price alert operations."""

    def __init__(self, db: Database | None = None) -> None:
        """Initialize repository.

        Args:
            db: Database instance. If None, creates new one.
        """
        self.db = db or Database()

    def create_alert(self, alert: PriceAlert) -> PriceAlert:
        """Create a new price alert.

        Args:
            alert: Price alert to create.

        Returns:
            Created alert with ID assigned.
        """
        sql = """
            INSERT INTO price_alerts
            (price_history_id, previous_price_cents, new_price_cents, drop_cents, alerted_at)
            VALUES (?, ?, ?, ?, ?)
        """
        # Format timestamp to match SQLite storage format
        alerted_at = alert.alerted_at or datetime.utcnow()
        timestamp_str = alerted_at.strftime("%Y-%m-%d %H:%M:%S")

        cursor = self.db.execute(
            sql,
            (
                alert.price_history_id,
                alert.previous_price_cents,
                alert.new_price_cents,
                alert.drop_cents,
                timestamp_str,
            ),
        )
        self.db.commit()
        alert.id = cursor.lastrowid
        return alert

    def get_recent_alerts(self, hours: int = 24) -> list[PriceAlert]:
        """Get recent alerts.

        Args:
            hours: Number of hours to look back.

        Returns:
            List of recent price alerts.
        """
        since = datetime.utcnow() - timedelta(hours=hours)
        # Use SQLite-compatible timestamp format
        since_str = since.strftime("%Y-%m-%d %H:%M:%S")

        sql = """
            SELECT id, price_history_id, previous_price_cents, new_price_cents,
                   drop_cents, alerted_at
            FROM price_alerts
            WHERE alerted_at >= ?
            ORDER BY alerted_at DESC
        """
        cursor = self.db.execute(sql, (since_str,))

        alerts = []
        for row in cursor.fetchall():
            # Parse SQLite timestamp format (YYYY-MM-DD HH:MM:SS)
            alerted_at_str = row["alerted_at"]
            alerted_at = datetime.strptime(alerted_at_str, "%Y-%m-%d %H:%M:%S")

            alerts.append(
                PriceAlert(
                    id=row["id"],
                    price_history_id=row["price_history_id"],
                    previous_price_cents=row["previous_price_cents"],
                    new_price_cents=row["new_price_cents"],
                    drop_cents=row["drop_cents"],
                    alerted_at=alerted_at,
                )
            )
        return alerts


class JobLockRepository:
    """Repository for job lock operations."""

    LOCK_TIMEOUT_MINUTES = 30

    def __init__(self, db: Database | None = None) -> None:
        """Initialize repository.

        Args:
            db: Database instance. If None, creates new one.
        """
        self.db = db or Database()

    def acquire_lock(self, job_name: str, locked_by: str) -> JobLock | None:
        """Acquire a job lock.

        Args:
            job_name: Name of the job to lock.
            locked_by: Identifier for who is acquiring the lock.

        Returns:
            JobLock if acquired, None if lock is held by another.
        """
        import sqlite3

        now = datetime.utcnow()
        expires_at = now + timedelta(minutes=self.LOCK_TIMEOUT_MINUTES)

        # First, clean up expired locks
        self.cleanup_expired()

        # Check if lock already exists and is still valid
        existing = self.get_lock(job_name)
        if existing and existing.expires_at > now:
            return None  # Lock is still held

        # Try to acquire lock (or update if we own an expired one)
        sql = """
            INSERT INTO job_locks (job_name, locked_at, locked_by, expires_at)
            VALUES (?, ?, ?, ?)
        """
        try:
            cursor = self.db.execute(sql, (job_name, now, locked_by, expires_at))
            self.db.commit()

            return JobLock(
                id=cursor.lastrowid,
                job_name=job_name,
                locked_at=now,
                locked_by=locked_by,
                expires_at=expires_at,
            )
        except sqlite3.IntegrityError:
            # Lock already held
            return None

    def release_lock(self, job_name: str, locked_by: str) -> bool:
        """Release a job lock.

        Args:
            job_name: Name of the job to unlock.
            locked_by: Identifier for who is releasing the lock.

        Returns:
            True if lock was released, False otherwise.
        """
        sql = """
            DELETE FROM job_locks
            WHERE job_name = ? AND locked_by = ?
        """
        cursor = self.db.execute(sql, (job_name, locked_by))
        self.db.commit()
        return cursor.rowcount > 0

    def cleanup_expired(self) -> int:
        """Clean up expired locks.

        Returns:
            Number of locks cleaned up.
        """
        # Use the same timestamp format as SQLite (space instead of T)
        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        sql = "DELETE FROM job_locks WHERE expires_at < ?"
        cursor = self.db.execute(sql, (now_str,))
        self.db.commit()
        return cursor.rowcount

    def get_lock(self, job_name: str) -> JobLock | None:
        """Get current lock for a job.

        Args:
            job_name: Name of the job.

        Returns:
            Current JobLock or None.
        """
        sql = """
            SELECT id, job_name, locked_at, locked_by, expires_at
            FROM job_locks
            WHERE job_name = ?
            ORDER BY locked_at DESC
            LIMIT 1
        """
        cursor = self.db.execute(sql, (job_name,))
        row = cursor.fetchone()

        if row is None:
            return None

        return JobLock(
            id=row["id"],
            job_name=row["job_name"],
            locked_at=datetime.fromisoformat(row["locked_at"]),
            locked_by=row["locked_by"],
            expires_at=datetime.fromisoformat(row["expires_at"]),
        )
