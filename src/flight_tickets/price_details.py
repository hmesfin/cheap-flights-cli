"""Flight data saved alongside tracked prices."""

import json
from datetime import datetime
from typing import Any

from flight_tickets.db import Database


class PriceDetailsRepository:
    """Stores the raw API flight behind each price_history row."""

    def __init__(self, db: Database | None = None) -> None:
        self.db = db or Database()

    def save(self, price_history_id: int, flight: dict[str, Any], seen_at: datetime) -> None:
        """Replace the saved flight for a price_history row."""
        self.db.execute(
            """
            INSERT INTO price_details (price_history_id, flight_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(price_history_id) DO UPDATE
            SET flight_json = excluded.flight_json, updated_at = excluded.updated_at
            """,
            (price_history_id, json.dumps(flight), seen_at),
        )
        self.db.commit()

    def get(self, price_history_id: int) -> dict[str, Any] | None:
        """The saved flight, or None if this row predates saved details."""
        row = self.db.execute(
            "SELECT flight_json FROM price_details WHERE price_history_id = ?",
            (price_history_id,),
        ).fetchone()
        return json.loads(row["flight_json"]) if row else None
