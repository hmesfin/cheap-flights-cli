"""Price tracking service for monitoring flight prices."""

import logging
from datetime import date as date_type
from datetime import datetime

from flight_tickets.api.client import FlightRoute
from flight_tickets.models import PriceAlert, PriceHistory
from flight_tickets.price_details import PriceDetailsRepository
from flight_tickets.repositories import (
    PriceAlertRepository,
    PriceHistoryRepository,
)
from flight_tickets.search import SearchParams

logger = logging.getLogger(__name__)


class PriceTracker:
    """Service for tracking flight prices and generating alerts."""

    def __init__(
        self,
        history_repo: PriceHistoryRepository | None = None,
        alert_repo: PriceAlertRepository | None = None,
        details_repo: PriceDetailsRepository | None = None,
    ) -> None:
        """Initialize price tracker.

        Args:
            history_repo: Price history repository.
            alert_repo: Price alert repository.
        """
        self.history_repo = history_repo or PriceHistoryRepository()
        # Alerts and details point at history rows: share its connection so
        # one tracking run never holds two write transactions on the file.
        self.alert_repo = alert_repo or PriceAlertRepository(self.history_repo.db)
        self.details_repo = details_repo or PriceDetailsRepository(self.history_repo.db)

    def track_search_results(
        self,
        params: SearchParams,
        results: list[FlightRoute],
    ) -> list[PriceAlert]:
        """Track search results and create alerts for price drops.

        Args:
            params: Search parameters used.
            results: Flight routes found.

        Returns:
            List of price alerts created (if any).
        """
        alerts = []
        seen_at = datetime.utcnow()

        # Flexible-date searches mix several date pairs, and one airline can
        # have many itineraries per pair. Track only the cheapest per
        # (date pair, airline) so runs compare like with like.
        cheapest: dict[tuple[str, str], FlightRoute] = {}
        for route in results:
            departure = route.search_departure or params.departure_date
            return_date = route.search_return or params.return_date
            route_sig = _make_route_signature(
                params.origin, params.destination, departure, return_date, params.max_stops
            )
            key = (route_sig, route.airline)
            if key not in cheapest or route.price_cents < cheapest[key].price_cents:
                cheapest[key] = route

        for (route_sig, airline), route in cheapest.items():
            is_drop, drop_amount = self.history_repo.check_price_drop(
                route_sig, airline, route.price_cents
            )
            history = self.history_repo.get_or_create_history(
                route_sig, airline, route.price_cents, seen_at
            )
            if history.id and route.raw:
                self.details_repo.save(history.id, route.raw, seen_at)

            if is_drop and history.id:
                alert = PriceAlert(
                    price_history_id=history.id,
                    previous_price_cents=route.price_cents + drop_amount,
                    new_price_cents=route.price_cents,
                    drop_cents=drop_amount,
                    alerted_at=seen_at,
                )
                self.alert_repo.create_alert(alert)
                alerts.append(alert)
                logger.info(
                    f"Price drop: {airline} {route_sig} dropped ${drop_amount / 100:.2f}"
                )

        if alerts:
            logger.info(f"Created {len(alerts)} price alerts")

        return alerts

    def get_price_history(
        self,
        origin: str,
        destination: str,
        departure_date: date_type,
        return_date: date_type | None = None,
        max_stops: int | None = None,
    ) -> list[PriceHistory]:
        """Get price history for a route.

        Args:
            origin: Origin airport code.
            destination: Destination airport code.
            departure_date: Departure date.
            return_date: Return date for round-trip.

        Returns:
            List of price history records, sorted by lowest price.
        """
        route_sig = _make_route_signature(
            origin, destination, departure_date, return_date, max_stops
        )
        return self.history_repo.get_history_for_route(route_sig)

    def get_recent_alerts(self, hours: int = 24) -> list[PriceAlert]:
        """Get recent price alerts.

        Args:
            hours: Number of hours to look back.

        Returns:
            List of recent alerts.
        """
        return self.alert_repo.get_recent_alerts(hours)


def _make_route_signature(
    origin: str,
    destination: str,
    departure: date_type,
    return_date: date_type | None,
    max_stops: int | None = None,
) -> str:
    """Create a unique signature for a route.

    Args:
        origin: Origin airport code.
        destination: Destination airport code.
        departure: Departure date.
        return_date: Return date if round-trip.

    Returns:
        Route signature string.
    """
    sig = f"{origin}-{destination}-{departure.isoformat()}"
    if return_date:
        sig += f"-{return_date.isoformat()}"
    # A stops filter changes which fares exist, so it gets its own history
    if max_stops is not None:
        sig += f"|stops<={max_stops}"
    return sig
