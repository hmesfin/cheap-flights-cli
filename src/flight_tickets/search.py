"""Flight search service with flexible date support."""

import logging
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from flight_tickets.api.client import FlightAPIClient, FlightRoute
from flight_tickets.prompts import SearchParams

logger = logging.getLogger(__name__)


async def search_flights(
    params: SearchParams,
    api_client: FlightAPIClient | None = None,
) -> list[FlightRoute]:
    """Search for flights with flexible date options.

    Args:
        params: Search parameters from user input.
        api_client: API client to use. If None, creates default.

    Returns:
        Filtered, deduplicated flight routes, sorted by price.
    """
    raw = await fetch_flights(params, api_client)
    return filter_results(params, raw)


async def fetch_flights(
    params: SearchParams,
    api_client: FlightAPIClient | None = None,
) -> list[FlightRoute]:
    """Query every date pair in the flexible window, unfiltered.

    Price tracking uses this so every (date pair, airline) price gets
    recorded, including ones the display filters would hide.

    Returns:
        All routes across date pairs, sorted by price.
    """
    if api_client is None:
        # For now, we'd need API credentials from config
        # This will be wired up in the CLI
        logger.error("API client not configured")
        return []

    results = []
    searched_pairs = set()

    # Determine date range
    dates = _get_date_range(
        params.departure_date,
        params.return_date,
        params.flexible_days,
    )

    logger.info(
        f"Searching {params.origin}→{params.destination} "
        f"across {len(dates)} date combinations"
    )

    for departure, return_date in dates:
        # Create route signature for deduplication
        route_sig = _make_route_signature(
            params.origin,
            params.destination,
            departure,
            return_date,
        )

        if route_sig in searched_pairs or departure < date.today():
            continue
        searched_pairs.add(route_sig)

        try:
            # Search for this date combination
            routes = await api_client.search_flights(
                origin=params.origin,
                destination=params.destination,
                departure_date=departure,
                return_date=return_date,
                flexible_days=0,  # Already handling flexible dates
                max_stops=params.max_stops,
            )

            # Annotate with actual departure date for sorting
            for route in routes:
                route.search_departure = departure
                route.search_return = return_date

            results.extend(routes)
            logger.debug(f"Found {len(routes)} routes for {departure}")

        except Exception as e:
            logger.warning(f"Search failed for {departure}: {e}")
            continue

    results.sort(key=lambda r: r.price_cents)
    return results


def filter_results(
    params: SearchParams, results: list[FlightRoute]
) -> list[FlightRoute]:
    """Apply the max-price filter and collapse near-duplicates for display."""
    if params.max_price_cents is not None:
        results = [r for r in results if r.price_cents <= params.max_price_cents]

    # Sort by price (ascending)
    results.sort(key=lambda r: r.price_cents)

    # Remove duplicates (same airline, same price, similar duration)
    results = _deduplicate_results(results)

    logger.info(f"Returning {len(results)} unique routes after filtering")
    return results


def _get_date_range(
    departure: date,
    return_date: date | None,
    flexible_days: int,
) -> list[tuple[date, date | None]]:
    """Get list of date combinations to search.

    Args:
        departure: Primary departure date.
        return_date: Return date (None for one-way).
        flexible_days: Days to vary before/after departure.

    Returns:
        List of (departure, return_date) tuples.
    """
    dates = []

    if flexible_days == 0:
        dates.append((departure, return_date))
        return dates

    # Generate date range
    start_date = departure - timedelta(days=flexible_days)
    end_date = departure + timedelta(days=flexible_days)

    current = start_date
    while current <= end_date:
        if return_date:
            # For round-trip, keep same duration
            duration = (return_date - departure).days
            dates.append((current, current + timedelta(days=duration)))
        else:
            dates.append((current, None))

        current += timedelta(days=1)

    return dates


def _make_route_signature(
    origin: str,
    destination: str,
    departure: date,
    return_date: date | None,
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
    if return_date:
        return f"{origin}-{destination}-{departure.isoformat()}-{return_date.isoformat()}"
    return f"{origin}-{destination}-{departure.isoformat()}"


def _deduplicate_results(results: list[FlightRoute]) -> list[FlightRoute]:
    """Remove duplicate or near-duplicate results.

    Args:
        results: List of flight routes.

    Returns:
        Deduplicated list.
    """
    if not results:
        return results

    # Group by price and stops
    groups = defaultdict(list)
    for route in results:
        # Round to nearest $10 for grouping
        price_group = (route.price_cents // 1000) * 1000
        key = (price_group, route.stops, route.airline)
        groups[key].append(route)

    # Take best option from each group
    deduplicated = []
    seen_signatures = set()

    for key in sorted(groups.keys()):
        # Prefer routes with earlier/better departure times
        routes = groups[key]
        best = routes[0]
        deduplicated.append(best)

        # Track unique route signatures
        sig = (best.airline, best.price_cents, best.stops, best.duration_minutes)
        seen_signatures.add(sig)

    return deduplicated


def group_results_by_price(
    results: list[FlightRoute],
    buckets: int = 3,
) -> dict[str, list[FlightRoute]]:
    """Group results into price buckets.

    Args:
        results: List of flight routes.
        buckets: Number of price buckets.

    Returns:
        Dictionary with bucket names and routes.
    """
    if not results:
        return {}

    min_price = min(r.price_cents for r in results)
    max_price = max(r.price_cents for r in results)

    if min_price == max_price:
        return {"All": results}

    bucket_size = (max_price - min_price) / buckets

    bucket_names = ["Best Value", "Good Value", "Premium"]
    grouped: dict[str, list[FlightRoute]] = {
        "Best Value": [],
        "Good Value": [],
        "Premium": [],
    }

    for route in results:
        if bucket_size == 0:
            grouped["Best Value"].append(route)
        else:
            bucket_index = int((route.price_cents - min_price) / bucket_size)
            bucket_index = min(bucket_index, buckets - 1)
            bucket_name = list(grouped.keys())[bucket_index]
            grouped[bucket_name].append(route)

    # Remove empty buckets
    return {k: v for k, v in grouped.items() if v}


def format_route_summary(route: FlightRoute, index: int) -> dict[str, Any]:
    """Format a route for display.

    Args:
        route: Flight route to format.
        index: Result index.

    Returns:
        Dictionary with formatted route info.
    """
    return {
        "index": index,
        "airline": route.airline,
        "stops": "Direct" if route.stops == 0 else f"{route.stops} stop" + ("s" if route.stops > 1 else ""),
        "duration": f"{route.duration_minutes // 60}h {route.duration_minutes % 60}m" if route.duration_minutes else "-",
        "departure": route.departure_time or "-",
        "arrival": route.arrival_time or "-",
        "price_usd": f"${route.price_cents / 100:.2f}",
        "price_cents": route.price_cents,
    }


def get_price_stats(results: list[FlightRoute]) -> dict[str, Any]:
    """Calculate price statistics.

    Args:
        results: List of flight routes.

    Returns:
        Dictionary with price stats.
    """
    if not results:
        return {
            "min": None,
            "max": None,
            "avg": 0,
            "count": 0,
        }

    prices = [r.price_cents for r in results]

    return {
        "min": min(prices),
        "max": max(prices),
        "avg": sum(prices) / len(prices),
        "count": len(results),
    }
