"""Database models for flight ticket data."""

from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class FlightSearch:
    """Represents a flight search query."""

    origin: str
    destination: str
    departure_date: date
    return_date: date | None
    flexible_days: int = 3
    searched_at: datetime | None = None
    id: int | None = None


@dataclass
class FlightOffer:
    """Represents a flight offer from an API."""

    search_id: int
    airline: str
    price_cents: int
    stops: int
    duration_minutes: int | None = None
    raw_response: dict | None = None
    id: int | None = None


@dataclass
class PriceHistory:
    """Represents price history for a route."""

    route_signature: str
    airline: str
    price_cents: int
    first_seen_at: datetime
    last_seen_at: datetime
    lowest_price_cents: int
    id: int | None = None


@dataclass
class PriceAlert:
    """Represents a price drop alert."""

    price_history_id: int
    previous_price_cents: int
    new_price_cents: int
    drop_cents: int
    alerted_at: datetime | None = None
    id: int | None = None


@dataclass
class JobLock:
    """Represents a job lock for preventing concurrent runs."""

    job_name: str
    locked_at: datetime
    locked_by: str
    expires_at: datetime
    id: int | None = None


def route_signature(origin: str, destination: str, departure_date: date) -> str:
    """Generate a unique signature for a route.

    Args:
        origin: Origin airport code.
        destination: Destination airport code.
        departure_date: Departure date.

    Returns:
        Route signature string.
    """
    return f"{origin}-{destination}-{departure_date.isoformat()}"
