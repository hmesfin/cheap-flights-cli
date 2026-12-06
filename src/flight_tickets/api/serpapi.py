"""SerpApi Google Flights API client implementation."""

import logging
from datetime import date, timedelta
from typing import Any

import httpx

from flight_tickets.api.cache import get_cache
from flight_tickets.api.client import Airport, FlightAPIClient, FlightRoute
from flight_tickets.exceptions import APIError, AuthenticationError, RateLimitError

logger = logging.getLogger(__name__)

SERPAPI_BASE_URL = "https://serpapi.com/search"


def _parse_duration_minutes(duration: int | str | None) -> int | None:
    """Parse duration to minutes.

    Args:
        duration: Duration in minutes (int) or already parsed.

    Returns:
        Duration in minutes or None.
    """
    if duration is None:
        return None
    if isinstance(duration, int):
        return duration
    try:
        return int(duration)
    except (ValueError, TypeError):
        return None


class SerpApiClient(FlightAPIClient):
    """SerpApi Google Flights API client for flight search."""

    def __init__(
        self,
        api_key: str,
        timeout: float = 30.0,
        cache_ttl_seconds: int = 3600,
        use_cache: bool = True,
    ) -> None:
        """Initialize SerpApi client.

        Args:
            api_key: SerpApi API key.
            timeout: Request timeout in seconds.
            cache_ttl_seconds: Cache time-to-live in seconds.
            use_cache: Whether to use response caching.
        """
        self.api_key = api_key
        self._timeout = timeout
        self._cache_ttl = cache_ttl_seconds
        self._use_cache = use_cache
        self._cache = get_cache(ttl_seconds=cache_ttl_seconds) if use_cache else None

    async def _request(
        self,
        params: dict[str, Any],
        retries: int = 3,
        initial_backoff: float = 1.0,
    ) -> Any:
        """Make an API request with exponential backoff retry.

        Args:
            params: Query parameters.
            retries: Number of retry attempts.
            initial_backoff: Initial backoff time in seconds.

        Returns:
            JSON response data.

        Raises:
            httpx.HTTPStatusError: If all retries fail.
        """
        # Check cache first
        if self._cache:
            if cached_data := self._cache.get(params):
                return cached_data

        params["api_key"] = self.api_key
        params["engine"] = "google_flights"

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for attempt in range(retries + 1):
                try:
                    response = await client.get(
                        SERPAPI_BASE_URL,
                        params=params,
                    )
                    response.raise_for_status()
                    data = response.json()

                    # Cache successful response (without api_key)
                    if self._cache:
                        cache_params = {k: v for k, v in params.items() if k != "api_key"}
                        self._cache.set(cache_params, data)

                    return data
                except httpx.HTTPStatusError as e:
                    # Rate limit
                    if e.response.status_code == 429:
                        retry_after = None
                        if "Retry-After" in e.response.headers:
                            try:
                                retry_after = int(e.response.headers["Retry-After"])
                            except (ValueError, KeyError):
                                pass
                        raise RateLimitError(
                            "API rate limit exceeded",
                            retry_after=retry_after,
                        ) from e

                    # Authentication error
                    if e.response.status_code == 401:
                        raise AuthenticationError(
                            "Invalid API key - check your credentials"
                        ) from e

                    # Other client errors - don't retry
                    if 400 <= e.response.status_code < 500:
                        raise APIError(
                            f"API request failed: {e.response.status_code}",
                            status_code=e.response.status_code,
                            response_body=e.response.text[:1000],
                        ) from e

                    # Server errors - retry
                    if e.response.status_code in (500, 502, 503, 504):
                        if attempt < retries:
                            backoff = initial_backoff * (2**attempt)
                            logger.warning(
                                f"API error {e.response.status_code}, "
                                f"retrying in {backoff}s (attempt {attempt + 1}/{retries})"
                            )
                            await _async_sleep(backoff)
                            continue
                    raise APIError(
                        f"API error: {e.response.status_code}",
                        status_code=e.response.status_code,
                        response_body=e.response.text[:1000],
                    ) from e

                except httpx.TimeoutException as e:
                    if attempt < retries:
                        backoff = initial_backoff * (2**attempt)
                        logger.warning(
                            f"Timeout, retrying in {backoff}s (attempt {attempt + 1}/{retries})"
                        )
                        await _async_sleep(backoff)
                        continue
                    raise APIError(f"API request timed out after {self._timeout}s") from e

    async def search_flights(
        self,
        origin: str,
        destination: str,
        departure_date: date,
        return_date: date | None = None,
        flexible_days: int = 0,
        max_stops: int | None = None,
    ) -> list[FlightRoute]:
        """Search for flights using SerpApi Google Flights.

        Args:
            origin: Origin airport code.
            destination: Destination airport code.
            departure_date: Departure date.
            return_date: Return date for round-trip.
            flexible_days: Days to vary from departure date (unused in API call).
            max_stops: Maximum number of stops.

        Returns:
            List of flight routes, sorted by price.
        """
        params = _build_search_params(
            origin, destination, departure_date, return_date, max_stops
        )

        try:
            data = await self._request(params)
        except httpx.HTTPStatusError as e:
            logger.error(f"SerpApi error: {e.response.status_code} - {e.response.text}")
            return []

        return _parse_flights(data, origin, destination)

    async def get_return_flights(
        self,
        origin: str,
        destination: str,
        departure_date: date,
        return_date: date,
        departure_token: str,
        max_stops: int | None = None,
    ) -> list[FlightRoute]:
        """Get return-leg options for one outbound flight (costs one API call).

        Prices on the returned routes are round-trip totals.
        """
        params = _build_search_params(
            origin, destination, departure_date, return_date, max_stops
        )
        params["departure_token"] = departure_token
        try:
            data = await self._request(params)
        except httpx.HTTPStatusError as e:
            logger.error(f"SerpApi error: {e.response.status_code} - {e.response.text}")
            return []

        return _parse_flights(data, destination, origin)

    async def autocomplete_airport(self, query: str) -> list[Airport]:
        """Get airport suggestions using SerpApi.

        Note: SerpApi doesn't have a dedicated airport autocomplete endpoint.
        This returns a limited set of common airports matching the query.

        Args:
            query: Airport code, city name, or airport name.

        Returns:
            List of matching airports.
        """
        # SerpApi doesn't have airport autocomplete - return empty
        # Users should use IATA airport codes directly
        logger.warning("SerpApi does not support airport autocomplete")
        return []

    @property
    def name(self) -> str:
        """Provider name."""
        return "serpapi"

    async def check_health(self) -> bool:
        """Check if the API is accessible.

        Returns:
            True if API is accessible, False otherwise.
        """
        try:
            # Simple search to check API health
            await self._request({
                "departure_id": "MSP",
                "arrival_id": "JFK",
                "outbound_date": (date.today() + timedelta(days=30)).isoformat(),
                "type": "2",
            })
            return True
        except Exception as e:
            logger.warning(f"SerpApi health check failed: {e}")
            return False


async def _async_sleep(seconds: float) -> None:
    """Async sleep helper.

    Args:
        seconds: Seconds to sleep.
    """
    import asyncio

    await asyncio.sleep(seconds)


def _build_search_params(
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date | None,
    max_stops: int | None,
) -> dict[str, Any]:
    """Google Flights query params shared by outbound and return searches."""
    params = {
        "departure_id": origin,
        "arrival_id": destination,
        "outbound_date": departure_date.isoformat(),
        "type": "2" if return_date is None else "1",  # 2=one-way, 1=round-trip
    }

    if return_date:
        params["return_date"] = return_date.isoformat()

    if max_stops is not None:
        # Map to SerpApi stops: 0=any, 1=nonstop, 2=1 stop max, 3=2 stops max
        if max_stops == 0:
            params["stops"] = "1"  # Nonstop only
        elif max_stops == 1:
            params["stops"] = "2"  # 1 stop or fewer
        elif max_stops >= 2:
            params["stops"] = "3"  # 2 stops or fewer

    return params


def _parse_flights(data: dict[str, Any], origin: str, destination: str) -> list[FlightRoute]:
    """Turn best_flights/other_flights into FlightRoutes, cheapest first."""
    routes = []
    # Parse best_flights and other_flights
    for flight in data.get("best_flights", []) + data.get("other_flights", []):
        try:
            price = flight.get("price", 0)
            if not isinstance(price, (int, float)):
                continue

            # SerpApi typically returns price in cents (e.g., 15600 = $156.00)
            # But sometimes returns in dollars (e.g., 491 = $491)
            # Use heuristic: if < 10000, assume dollars; otherwise cents
            price_value = int(price) if isinstance(price, int) else int(float(price))
            if price_value < 10000:
                # Likely in dollars (e.g., 491 = $491.00)
                price_cents = price_value * 100
            else:
                # Likely in cents (e.g., 15600 = $156.00)
                price_cents = price_value

            # Build airline name from flights
            segments = flight.get("flights", [])
            if not segments:
                continue

            airlines = set()
            for seg in segments:
                airline = seg.get("airline", "")
                if airline:
                    airlines.add(airline)

            airline = ", ".join(sorted(airlines)) if airlines else "Multiple"

            # Count stops
            layovers = flight.get("layovers", [])
            stops = len(layovers)

            # Get duration
            duration = _parse_duration_minutes(flight.get("total_duration"))

            # Get times
            departure_time = None
            arrival_time = None
            if segments:
                dep_airport = segments[0].get("departure_airport", {})
                if dep_airport:
                    departure_time = dep_airport.get("time")

                arr_airport = segments[-1].get("arrival_airport", {})
                if arr_airport:
                    arrival_time = arr_airport.get("time")

            routes.append(
                FlightRoute(
                    airline=airline,
                    price_cents=price_cents,
                    stops=stops,
                    duration_minutes=duration,
                    origin=origin,
                    destination=destination,
                    departure_time=departure_time,
                    arrival_time=arrival_time,
                    raw=flight,
                )
            )
        except (KeyError, TypeError, ValueError) as e:
            logger.warning(f"Error parsing SerpApi flight: {e}")
            continue

    routes.sort(key=lambda r: r.price_cents)
    return routes
