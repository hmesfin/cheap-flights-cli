"""Tests for flight search service."""

from datetime import date

import pytest

from flight_tickets.api.client import FlightRoute
from flight_tickets.prompts import SearchParams
from flight_tickets.search import (
    _deduplicate_results,
    _get_date_range,
    _make_route_signature,
    format_route_summary,
    get_price_stats,
    group_results_by_price,
)


class TestGetDateRange:
    """Test date range generation."""

    def test_no_flexible_days(self):
        """Test date range with no flexibility."""
        departure = date(2025, 2, 24)
        return_date = date(2025, 3, 3)

        dates = _get_date_range(departure, return_date, 0)

        assert len(dates) == 1
        assert dates[0] == (departure, return_date)

    def test_flexible_days_one_way(self):
        """Test date range for one-way with flexibility."""
        departure = date(2025, 2, 24)

        dates = _get_date_range(departure, None, 2)

        assert len(dates) == 5  # -2, -1, 0, +1, +2 days
        assert (date(2025, 2, 22), None) in dates
        assert (date(2025, 2, 23), None) in dates
        assert (date(2025, 2, 24), None) in dates
        assert (date(2025, 2, 25), None) in dates
        assert (date(2025, 2, 26), None) in dates

    def test_flexible_days_round_trip(self):
        """Test date range for round-trip with flexibility."""
        departure = date(2025, 2, 24)
        return_date = date(2025, 3, 3)

        dates = _get_date_range(departure, return_date, 1)

        assert len(dates) == 3  # -1, 0, +1 days
        # Check that return dates maintain the same duration
        assert (date(2025, 2, 23), date(2025, 3, 2)) in dates
        assert (date(2025, 2, 24), date(2025, 3, 3)) in dates
        assert (date(2025, 2, 25), date(2025, 3, 4)) in dates


class TestRouteSignature:
    """Test route signature generation."""

    def test_one_way_signature(self):
        """Test signature for one-way route."""
        sig = _make_route_signature("MSP", "JFK", date(2025, 2, 24), None)
        assert sig == "MSP-JFK-2025-02-24"

    def test_round_trip_signature(self):
        """Test signature for round-trip route."""
        sig = _make_route_signature("MSP", "JFK", date(2025, 2, 24), date(2025, 3, 3))
        assert sig == "MSP-JFK-2025-02-24-2025-03-03"

    def test_unique_signatures(self):
        """Test different routes have different signatures."""
        sig1 = _make_route_signature("MSP", "JFK", date(2025, 2, 24), None)
        sig2 = _make_route_signature("MSP", "JFK", date(2025, 2, 25), None)
        sig3 = _make_route_signature("MSP", "LAX", date(2025, 2, 24), None)

        assert sig1 != sig2
        assert sig1 != sig3
        assert sig2 != sig3


class TestDeduplicateResults:
    """Test result deduplication."""

    def test_empty_results(self):
        """Test deduplicating empty list."""
        assert _deduplicate_results([]) == []

    def test_no_duplicates(self):
        """Test results with no duplicates."""
        results = [
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
            FlightRoute(airline="United", price_cents=18000, stops=1, duration_minutes=180),
        ]
        deduped = _deduplicate_results(results)

        assert len(deduped) == 2

    def test_removes_exact_duplicates(self):
        """Test removing exact duplicates."""
        results = [
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
        ]
        deduped = _deduplicate_results(results)

        assert len(deduped) == 1

    def test_groups_similar_prices(self):
        """Test grouping similar-priced routes."""
        # Different airlines at similar prices are kept separate
        results = [
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),  # Exact dupe
            FlightRoute(airline="United", price_cents=15009, stops=0, duration_minutes=125),
        ]
        deduped = _deduplicate_results(results)

        # Delta exact duplicate removed, United kept (different airline)
        assert len(deduped) == 2

    def test_keeps_different_airlines(self):
        """Test keeps different airlines at same price."""
        results = [
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
            FlightRoute(airline="United", price_cents=15000, stops=0, duration_minutes=120),
        ]
        deduped = _deduplicate_results(results)

        # Different airlines, same price - keep both
        assert len(deduped) == 2

    def test_sorted_output(self):
        """Test output is sorted by price."""
        results = [
            FlightRoute(airline="United", price_cents=20000, stops=1, duration_minutes=200),
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
            FlightRoute(airline="American", price_cents=17500, stops=0, duration_minutes=130),
        ]
        deduped = _deduplicate_results(results)

        prices = [r.price_cents for r in deduped]
        assert prices == sorted(prices)


class TestGroupResultsByPrice:
    """Test price grouping."""

    def test_empty_results(self):
        """Test grouping empty results."""
        assert group_results_by_price([]) == {}

    def test_single_result(self):
        """Test grouping single result."""
        results = [
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
        ]
        grouped = group_results_by_price(results, buckets=3)

        # Single result goes to "All" bucket when min == max
        assert "All" in grouped
        assert len(grouped["All"]) == 1

    def test_three_buckets(self):
        """Test grouping into three price buckets."""
        results = [
            FlightRoute(airline="Delta", price_cents=10000, stops=0, duration_minutes=120),
            FlightRoute(airline="United", price_cents=15000, stops=1, duration_minutes=180),
            FlightRoute(airline="American", price_cents=20000, stops=0, duration_minutes=140),
            FlightRoute(airline="JetBlue", price_cents=25000, stops=0, duration_minutes=150),
        ]
        grouped = group_results_by_price(results, buckets=3)

        assert "Best Value" in grouped
        assert "Good Value" in grouped or "Premium" in grouped

        # Cheapest should be in Best Value
        assert grouped["Best Value"][0].price_cents == 10000

    def test_same_price_all_buckets(self):
        """Test when all prices are the same."""
        results = [
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
            FlightRoute(airline="United", price_cents=15000, stops=0, duration_minutes=120),
        ]
        grouped = group_results_by_price(results, buckets=3)

        assert "All" in grouped
        assert len(grouped["All"]) == 2


class TestFormatRouteSummary:
    """Test route formatting for display."""

    def test_format_direct_flight(self):
        """Test formatting direct flight."""
        route = FlightRoute(
            airline="Delta",
            price_cents=15600,
            stops=0,
            duration_minutes=175,
            departure_time="2025-02-24 06:00",
            arrival_time="2025-02-24 10:15",
        )

        summary = format_route_summary(route, 1)

        assert summary["index"] == 1
        assert summary["airline"] == "Delta"
        assert summary["stops"] == "Direct"
        assert summary["duration"] == "2h 55m"
        assert summary["price_usd"] == "$156.00"

    def test_format_one_stop(self):
        """Test formatting flight with one stop."""
        route = FlightRoute(
            airline="United",
            price_cents=18900,
            stops=1,
            duration_minutes=250,
        )

        summary = format_route_summary(route, 1)

        assert summary["stops"] == "1 stop"

    def test_format_two_stops(self):
        """Test formatting flight with two stops."""
        route = FlightRoute(
            airline="American",
            price_cents=22000,
            stops=2,
            duration_minutes=350,
        )

        summary = format_route_summary(route, 1)

        assert summary["stops"] == "2 stops"

    def test_format_no_duration(self):
        """Test formatting flight without duration."""
        route = FlightRoute(
            airline="Delta",
            price_cents=15600,
            stops=0,
            duration_minutes=None,
        )

        summary = format_route_summary(route, 1)

        assert summary["duration"] == "-"


class TestGetPriceStats:
    """Test price statistics."""

    def test_empty_results(self):
        """Test stats with no results."""
        stats = get_price_stats([])

        assert stats["min"] is None
        assert stats["max"] is None
        assert stats["avg"] == 0
        assert stats["count"] == 0

    def test_single_result(self):
        """Test stats with one result."""
        results = [
            FlightRoute(airline="Delta", price_cents=15000, stops=0, duration_minutes=120),
        ]
        stats = get_price_stats(results)

        assert stats["min"] == 15000
        assert stats["max"] == 15000
        assert stats["avg"] == 15000
        assert stats["count"] == 1

    def test_multiple_results(self):
        """Test stats with multiple results."""
        results = [
            FlightRoute(airline="Delta", price_cents=10000, stops=0, duration_minutes=120),
            FlightRoute(airline="United", price_cents=20000, stops=1, duration_minutes=180),
            FlightRoute(airline="American", price_cents=30000, stops=0, duration_minutes=140),
        ]
        stats = get_price_stats(results)

        assert stats["min"] == 10000
        assert stats["max"] == 30000
        assert stats["avg"] == 20000
        assert stats["count"] == 3

    def test_sorted_results_still_sorted(self):
        """Test that input sorting doesn't affect stats."""
        results = [
            FlightRoute(airline="Delta", price_cents=30000, stops=0, duration_minutes=120),
            FlightRoute(airline="United", price_cents=10000, stops=1, duration_minutes=180),
            FlightRoute(airline="American", price_cents=20000, stops=0, duration_minutes=140),
        ]
        stats = get_price_stats(results)

        assert stats["min"] == 10000
        assert stats["max"] == 30000
