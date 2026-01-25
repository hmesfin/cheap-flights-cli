"""Amadeus API client implementation."""

import logging
import re
from datetime import date, datetime, timedelta
from typing import Any

import httpx

from flight_tickets.api.client import Airport, FlightAPIClient, FlightRoute

logger = logging.getLogger(__name__)

AMADEUS_BASE_URL = "https://test.api.amadeus.com"
AMADEUS_TOKEN_URL = "https://test.api.amadeus.com/v1/security/oauth2/token"


def _parse_iso8601_duration(duration: str) -> int:
    """Parse ISO 8601 duration string to minutes.

    Args:
        duration: Duration string like "PT2H30M" or "PT14H51M".

    Returns:
        Duration in minutes.
    """
    # Match patterns like PT2H30M, PT30M, PT2H
    match = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?", duration)
    if not match:
        return 0

    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    return hours * 60 + minutes


class AmadeusClient(FlightAPIClient):
    """Amadeus API client for flight search."""

    def __init__(self, client_id: str, client_secret: str) -> None:
        """Initialize Amadeus client.

        Args:
            client_id: Amadeus API client ID.
            client_secret: Amadeus API client secret.
        """
        self.client_id = client_id
        self.client_secret = client_secret
        self._access_token: str | None = None
        self._token_expires_at: datetime | None = None
        self._timeout = 10.0

    async def _get_token(self) -> str:
        """Get or refresh access token.

        Returns:
            Access token.
        """
        if self._access_token and self._token_expires_at and datetime.utcnow() < self._token_expires_at:
            return self._access_token

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                AMADEUS_TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            response.raise_for_status()
            data = response.json()

        self._access_token = data["access_token"]
        expires_in = data.get("expires_in", 1800)
        self._token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in - 60)  # Buffer

        return self._access_token

    async def _request(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Make an authenticated API request.

        Args:
            method: HTTP method.
            url: Request URL.
            params: Query parameters.

        Returns:
            JSON response data.
        """
        token = await self._get_token()

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.request(
                method,
                url,
                headers={"Authorization": f"Bearer {token}"},
                params=params,
            )
            response.raise_for_status()
            return response.json()

    async def search_flights(
        self,
        origin: str,
        destination: str,
        departure_date: date,
        return_date: date | None = None,
        flexible_days: int = 0,
        max_stops: int | None = None,
    ) -> list[FlightRoute]:
        """Search for flights using Amadeus API.

        Args:
            origin: Origin airport code.
            destination: Destination airport code.
            departure_date: Departure date.
            return_date: Return date for round-trip.
            flexible_days: Days to vary from departure date.
            max_stops: Maximum number of stops.

        Returns:
            List of flight routes, sorted by price.
        """
        routes = []

        # Amadeus requires dates in YYYY-MM-DD format
        dep_str = departure_date.isoformat()

        if return_date:
            # Round-trip search
            ret_str = return_date.isoformat()
            url = f"{AMADEUS_BASE_URL}/v2/shopping/flight-offers"
            params = {
                "originLocationCode": origin,
                "destinationLocationCode": destination,
                "departureDate": dep_str,
                "returnDate": ret_str,
                "adults": 1,
                "max": 50,  # Max results
            }

            if max_stops is not None:
                params["maxStops"] = max_stops
        else:
            # One-way search
            url = f"{AMADEUS_BASE_URL}/v2/shopping/flight-offers"
            params = {
                "originLocationCode": origin,
                "destinationLocationCode": destination,
                "departureDate": dep_str,
                "adults": 1,
                "max": 50,
            }

            if max_stops is not None:
                params["maxStops"] = max_stops

        try:
            data = await self._request("GET", url, params)
        except httpx.HTTPStatusError as e:
            logger.error(f"Amadeus API error: {e.response.status_code} - {e.response.text}")
            return []

        logger.debug(f"Amadeus response keys: {list(data.keys())}")

        if "data" not in data:
            return []

        for offer in data["data"]:
            try:
                # Parse price from response
                price_obj = offer.get("price", {})
                if isinstance(price_obj, dict):
                    grand_total_str = price_obj.get("grandTotal", "0")
                else:
                    grand_total_str = str(price_obj)

                # Convert string like "11353.62" to cents (1135362)
                try:
                    price_cents = int(float(grand_total_str.replace(",", "")) * 100)
                except (ValueError, AttributeError):
                    price_cents = 0

                # Handle different response structures
                itineraries = offer.get("itineraries", [])
                if not itineraries:
                    continue

                for itinerary in itineraries:
                    segments = itinerary.get("segments", [])
                    if not segments:
                        continue

                    # Parse itinerary duration (ISO 8601 format: "PT14H51M")
                    itinerary_duration_str = itinerary.get("duration", "")
                    if itinerary_duration_str:
                        duration_minutes = _parse_iso8601_duration(itinerary_duration_str)
                    else:
                        # Fallback: sum segment durations
                        duration_minutes = sum(
                            _parse_iso8601_duration(seg.get("duration", ""))
                            for seg in segments
                        )

                    # Count stops (segments - 1 for each itinerary)
                    stops = len(segments) - 1

                    # Get airline from first segment
                    carrier = segments[0].get("carrierCode", "Unknown")

                    routes.append(
                        FlightRoute(
                            airline=carrier,
                            price_cents=price_cents,
                            stops=stops,
                            duration_minutes=duration_minutes,
                            origin=origin,
                            destination=destination,
                            departure_time=segments[0].get("departure", {}).get("at"),
                            arrival_time=segments[-1].get("arrival", {}).get("at"),
                            aircraft=segments[0].get("aircraft", {}).get("code"),
                            raw=offer,
                        )
                    )
            except (KeyError, TypeError, ValueError) as e:
                logger.warning(f"Error parsing Amadeus offer: {e}")
                logger.debug(f"Problem offer: {offer}")
                continue

        # Sort by price
        routes.sort(key=lambda r: r.price_cents)
        return routes

    async def autocomplete_airport(self, query: str) -> list[Airport]:
        """Get airport suggestions using Amadeus API.

        Args:
            query: Airport code, city name, or airport name.

        Returns:
            List of matching airports.
        """
        url = f"{AMADEUS_BASE_URL}/v1/reference-data/locations"
        params = {
            "keyword": query,
            "subType": "AIRPORT",
        }

        try:
            data = await self._request("GET", url, params)
        except httpx.HTTPStatusError as e:
            logger.error(f"Amadeus airport API error: {e.response.status_code} - {e.response.text}")
            return []

        airports = []
        for item in data.get("data", []):
            try:
                address = item.get("address", {})
                airports.append(
                    Airport(
                        code=item.get("id"),
                        name=item.get("name"),
                        city=address.get("cityName"),
                        country=address.get("countryCode"),
                        latitude=item.get("geo", {}).get("latitude"),
                        longitude=item.get("geo", {}).get("longitude"),
                    )
                )
            except (KeyError, TypeError) as e:
                logger.warning(f"Error parsing Amadeus airport: {e}")
                continue

        return airports

    @property
    def name(self) -> str:
        """Provider name."""
        return "amadeus"

    async def check_health(self) -> bool:
        """Check if the API is accessible.

        Returns:
            True if API is accessible, False otherwise.
        """
        try:
            await self._get_token()
            return True
        except Exception as e:
            logger.warning(f"Amadeus health check failed: {e}")
            return False
