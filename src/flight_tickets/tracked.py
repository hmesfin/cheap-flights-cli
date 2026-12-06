"""Saved searches that the scheduler re-runs."""

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from flight_tickets.db import Database
from flight_tickets.prompts import SearchParams


@dataclass
class TrackedSearch:
    """A saved search plus its database id."""

    id: int
    params: SearchParams

    @property
    def job_name(self) -> str:
        """Readable name used for locks and output."""
        p = self.params
        dates = p.departure_date.isoformat()
        if p.return_date:
            dates += f"_{p.return_date.isoformat()}"
        # id keeps searches that differ only by filters from colliding
        return f"price_check_{self.id}_{p.origin}_{p.destination}_{dates}"

    @property
    def last_departure(self) -> date:
        """Latest departure date in the flexible window."""
        return self.params.departure_date + timedelta(days=self.params.flexible_days)


class TrackedSearchRepository:
    """Stores and loads tracked searches."""

    def __init__(self, db: Database | None = None) -> None:
        self.db = db or Database()

    def save(self, params: SearchParams) -> TrackedSearch:
        """Save a search, or return the existing identical one."""
        existing = self._find(params)
        if existing:
            return existing

        cursor = self.db.execute(
            """
            INSERT INTO tracked_searches
            (origin, destination, departure_date, return_date,
             flexible_days, max_stops, max_price_cents)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            _to_row(params),
        )
        self.db.commit()
        return TrackedSearch(id=cursor.lastrowid, params=params)

    def list_active(self, today: date | None = None) -> list[TrackedSearch]:
        """Searches with at least one departure date in the window still ahead."""
        today = today or date.today()
        cursor = self.db.execute(
            "SELECT * FROM tracked_searches ORDER BY departure_date, id"
        )
        searches = [_from_row(row) for row in cursor.fetchall()]
        return [s for s in searches if s.last_departure >= today]

    def delete_expired(self, today: date | None = None) -> int:
        """Remove searches whose whole flexible window is in the past."""
        today = today or date.today()
        cursor = self.db.execute(
            "SELECT * FROM tracked_searches ORDER BY id"
        )
        expired = [
            s.id for s in map(_from_row, cursor.fetchall()) if s.last_departure < today
        ]
        for search_id in expired:
            self.delete(search_id)
        return len(expired)

    def delete(self, search_id: int) -> bool:
        """Stop tracking a search."""
        cursor = self.db.execute(
            "DELETE FROM tracked_searches WHERE id = ?", (search_id,)
        )
        self.db.commit()
        return cursor.rowcount > 0

    def _find(self, params: SearchParams) -> TrackedSearch | None:
        # IS (not =) so NULL return_date / filters compare equal.
        cursor = self.db.execute(
            """
            SELECT * FROM tracked_searches
            WHERE origin = ? AND destination = ? AND departure_date = ?
              AND return_date IS ? AND flexible_days = ?
              AND max_stops IS ? AND max_price_cents IS ?
            """,
            _to_row(params),
        )
        row = cursor.fetchone()
        return _from_row(row) if row else None


def _to_row(p: SearchParams) -> tuple:
    return (
        p.origin,
        p.destination,
        p.departure_date.isoformat(),
        p.return_date.isoformat() if p.return_date else None,
        p.flexible_days,
        p.max_stops,
        p.max_price_cents,
    )


def _from_row(row: sqlite3.Row) -> TrackedSearch:
    return TrackedSearch(
        id=row["id"],
        params=SearchParams(
            origin=row["origin"],
            destination=row["destination"],
            departure_date=date.fromisoformat(row["departure_date"]),
            return_date=(
                date.fromisoformat(row["return_date"]) if row["return_date"] else None
            ),
            flexible_days=row["flexible_days"],
            max_stops=row["max_stops"],
            max_price_cents=row["max_price_cents"],
        ),
    )
