"""Abstract API client interface for flight search providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass
class Airport:
    """Airport information."""

    code: str
    name: str
    city: str | None = None
    country: str | None = None
    latitude: float | None = None
    longitude: float | None = None


@dataclass
class FlightRoute:
    """A flight route/offer."""

    airline: str
    price_cents: int
    stops: int
    duration_minutes: int | None = None
    origin: str | None = None
    destination: str | None = None
    departure_time: str | None = None
    arrival_time: str | None = None
    aircraft: str | None = None
    raw: dict[str, Any] | None = None
    # Dates of the search that produced this route (set by flexible search)
    search_departure: date | None = None
    search_return: date | None = None


class FlightAPIClient(ABC):
    """Abstract base class for flight API clients."""

    @abstractmethod
    async def search_flights(
        self,
        origin: str,
        destination: str,
        departure_date: date,
        return_date: date | None = None,
        flexible_days: int = 0,
        max_stops: int | None = None,
    ) -> list[FlightRoute]:
        """Search for flights between two airports.

        Args:
            origin: Origin airport code.
            destination: Destination airport code.
            departure_date: Departure date.
            return_date: Return date for round-trip.
            flexible_days: Number of days to vary from departure date.
            max_stops: Maximum number of stops allowed.

        Returns:
            List of flight routes, sorted by price.
        """

    @abstractmethod
    async def autocomplete_airport(self, query: str) -> list[Airport]:
        """Get airport suggestions for a query.

        Args:
            query: Airport code, city name, or airport name.

        Returns:
            List of matching airports.
        """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name."""

    @abstractmethod
    async def check_health(self) -> bool:
        """Check if the API is accessible.

        Returns:
            True if API is accessible, False otherwise.
        """
