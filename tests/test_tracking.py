"""Tests for price tracking service."""

from datetime import date, datetime
from types import SimpleNamespace

import pytest

from flight_tickets.api.client import FlightRoute
from flight_tickets.api.serpapi import route_from_raw
from flight_tickets.db import Database
from flight_tickets.models import PriceAlert, PriceHistory
from flight_tickets.repositories import PriceAlertRepository, PriceHistoryRepository
from flight_tickets.schema import init_schema
from flight_tickets.search import SearchParams
from flight_tickets.tracking import PriceTracker, _make_route_signature


class TestMakeRouteSignature:
    """Test route signature generation."""

    def test_one_way_signature(self):
        """Test signature for one-way route."""
        sig = _make_route_signature("MSP", "JFK", date(2025, 2, 24), None)
        assert sig == "MSP-JFK-2025-02-24"

    def test_round_trip_signature(self):
        """Test signature for round-trip route."""
        sig = _make_route_signature("MSP", "JFK", date(2025, 2, 24), date(2025, 3, 3))
        assert sig == "MSP-JFK-2025-02-24-2025-03-03"


class TestPriceTracker:
    """Test PriceTracker service."""

    @pytest.fixture
    def tracker(self, tmp_path):
        """Create a PriceTracker with test database."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        with db.connection:
            init_schema(db.connection.cursor())
        return PriceTracker(
            history_repo=PriceHistoryRepository(db),
            alert_repo=PriceAlertRepository(db),
        )

    @pytest.fixture
    def sample_params(self):
        """Sample search parameters."""
        return SearchParams(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
            return_date=None,
            flexible_days=0,
        )

    @pytest.fixture
    def sample_results(self):
        """Sample flight results."""
        return [
            FlightRoute(
                airline="Delta",
                price_cents=15600,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
            ),
            FlightRoute(
                airline="United",
                price_cents=18900,
                stops=1,
                duration_minutes=250,
                origin="MSP",
                destination="JFK",
            ),
        ]

    def test_track_search_results_creates_history(self, tracker, sample_params, sample_results):
        """Test tracking creates price history records."""
        alerts = tracker.track_search_results(sample_params, sample_results)

        # No alerts on first track (no previous history)
        assert len(alerts) == 0

        # Check history was created
        history = tracker.get_price_history(
            sample_params.origin,
            sample_params.destination,
            sample_params.departure_date,
        )

        assert len(history) == 2
        airlines = {h.airline for h in history}
        assert "Delta" in airlines
        assert "United" in airlines

    def test_track_search_results_detects_price_drop(self, tracker, sample_params):
        """Test price drop detection."""
        # First, track a higher price
        high_price_results = [
            FlightRoute(
                airline="Delta",
                price_cents=20000,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
            ),
        ]
        tracker.track_search_results(sample_params, high_price_results)

        # Now track a lower price
        low_price_results = [
            FlightRoute(
                airline="Delta",
                price_cents=15000,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
            ),
        ]
        alerts = tracker.track_search_results(sample_params, low_price_results)

        # Should have detected a $50 drop
        assert len(alerts) == 1
        assert alerts[0].drop_cents == 5000
        assert alerts[0].previous_price_cents == 20000
        assert alerts[0].new_price_cents == 15000

    def test_track_search_results_no_drop_same_price(self, tracker, sample_params):
        """Test no alert when price is the same."""
        # Track the same price twice
        results = [
            FlightRoute(
                airline="Delta",
                price_cents=15600,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
            ),
        ]
        tracker.track_search_results(sample_params, results)

        alerts = tracker.track_search_results(sample_params, results)
        assert len(alerts) == 0

    def test_get_price_history_empty(self, tracker):
        """Test getting history for route with no data."""
        history = tracker.get_price_history("MSP", "LAX", date(2025, 3, 1))
        assert history == []

    def test_get_price_history_sorted_by_lowest(self, tracker, sample_params, sample_results):
        """Test price history is sorted by lowest price."""
        tracker.track_search_results(sample_params, sample_results)

        history = tracker.get_price_history(
            sample_params.origin,
            sample_params.destination,
            sample_params.departure_date,
        )

        # Should be sorted by lowest_price_cents
        prices = [h.lowest_price_cents for h in history]
        assert prices == sorted(prices)

    def test_get_recent_alerts(self, tracker, sample_params):
        """Test getting recent alerts."""
        # Create a price drop scenario
        high_price = [
            FlightRoute(
                airline="Delta",
                price_cents=20000,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
            ),
        ]
        tracker.track_search_results(sample_params, high_price)

        low_price = [
            FlightRoute(
                airline="Delta",
                price_cents=15000,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
            ),
        ]
        tracker.track_search_results(sample_params, low_price)

        # Get recent alerts
        alerts = tracker.get_recent_alerts(hours=24)
        assert len(alerts) == 1
        assert alerts[0].drop_cents == 5000


class TestFlexibleDateTracking:
    """Regression: a flex-date search must not produce fake price drops."""

    @pytest.fixture
    def tracker(self, tmp_path):
        db = Database(str(tmp_path / "test.db"))
        yield PriceTracker(
            history_repo=PriceHistoryRepository(db),
            alert_repo=PriceAlertRepository(db),
        )
        db.close()

    @pytest.fixture
    def params(self):
        return SearchParams(
            origin="MSP",
            destination="CUN",
            departure_date=date(2026, 12, 27),
            return_date=date(2027, 1, 3),
            flexible_days=3,
            max_stops=0,
        )

    def _route(self, price_cents: int, dep: date, ret: date) -> FlightRoute:
        return FlightRoute(
            airline="Delta",
            price_cents=price_cents,
            stops=0,
            search_departure=dep,
            search_return=ret,
        )

    def test_unchanged_prices_rerun_creates_no_alerts(self, tracker, params):
        # Same airline, two itineraries on one date pair, cheapest first
        # (search results are sorted by price).
        results = [
            self._route(42900, date(2026, 12, 27), date(2027, 1, 3)),
            self._route(159200, date(2026, 12, 27), date(2027, 1, 3)),
        ]
        tracker.track_search_results(params, results)

        alerts = tracker.track_search_results(params, results)

        assert alerts == []
        history = tracker.get_price_history(
            "MSP", "CUN", date(2026, 12, 27), date(2027, 1, 3), max_stops=0
        )
        assert [(h.price_cents, h.lowest_price_cents) for h in history] == [
            (42900, 42900)
        ]

    def test_each_date_pair_tracked_separately(self, tracker, params):
        tracker.track_search_results(
            params,
            [
                self._route(42900, date(2026, 12, 24), date(2026, 12, 31)),
                self._route(61000, date(2026, 12, 27), date(2027, 1, 3)),
            ],
        )

        dec27 = tracker.get_price_history(
            "MSP", "CUN", date(2026, 12, 27), date(2027, 1, 3), max_stops=0
        )
        dec24 = tracker.get_price_history(
            "MSP", "CUN", date(2026, 12, 24), date(2026, 12, 31), max_stops=0
        )
        assert [h.price_cents for h in dec27] == [61000]
        assert [h.price_cents for h in dec24] == [42900]

    def test_stops_filter_gets_separate_history(self, tracker, params):
        """Nonstop and any-stops searches for the same dates don't share rows."""
        route = self._route(42900, date(2026, 12, 27), date(2027, 1, 3))
        tracker.track_search_results(params, [route])  # nonstop search

        any_stops = SearchParams(**{**params.__dict__, "max_stops": None})
        tracker.track_search_results(
            any_stops, [self._route(30000, date(2026, 12, 27), date(2027, 1, 3))]
        )

        nonstop = tracker.get_price_history(
            "MSP", "CUN", date(2026, 12, 27), date(2027, 1, 3), max_stops=0
        )
        assert [h.lowest_price_cents for h in nonstop] == [42900]

    def test_saved_details_follow_the_current_price(self, tracker, params):
        """Details reopened later are the flight behind 'Current', as an API flight."""
        dep, ret = date(2026, 12, 27), date(2027, 1, 3)

        def api_flight(price: int, number: str) -> dict:
            return {
                "price": price,
                "total_duration": 245,
                "flights": [{"airline": "Delta", "flight_number": number}],
                "departure_token": "tok",
            }

        def route(flight: dict) -> FlightRoute:
            return FlightRoute(
                airline="Delta", price_cents=flight["price"] * 100, stops=0,
                search_departure=dep, search_return=ret, raw=flight,
            )

        tracker.track_search_results(params, [route(api_flight(429, "DL 1"))])
        tracker.track_search_results(
            params, [route(api_flight(399, "DL 2")), route(api_flight(450, "DL 3"))]
        )

        (history,) = tracker.get_price_history("MSP", "CUN", dep, ret, max_stops=0)
        saved = tracker.details_repo.get(history.id)
        reopened = route_from_raw(saved, "MSP", "CUN")
        assert saved["flights"][0]["flight_number"] == "DL 2"
        assert reopened.price_cents == history.price_cents == 39900


class TestSeparateConnections:
    """Regression: a price drop locked the database for the next history write.

    The CLI and scheduler build PriceTracker() with defaults, so each repository
    opens its own connection to the same file. Mirror that here.
    """

    @pytest.fixture
    def db_path(self, tmp_path, monkeypatch):
        # Fail in 1s instead of waiting out the configured 30s busy timeout
        fast = SimpleNamespace(
            database=SimpleNamespace(timeout_seconds=1, get_resolved_path=lambda: "")
        )
        monkeypatch.setattr("flight_tickets.db.get_config", lambda: fast)
        return str(tmp_path / "test.db")

    def test_drop_then_more_routes_does_not_lock(self, db_path):
        params = SearchParams(
            origin="MSP",
            destination="CUN",
            departure_date=date(2026, 12, 30),
            return_date=date(2027, 1, 6),
            max_stops=0,
        )

        def routes(sun_country: int) -> list[FlightRoute]:
            return [
                FlightRoute(airline="Sun Country", price_cents=sun_country, stops=0),
                FlightRoute(airline="Delta", price_cents=60000, stops=0),
            ]

        history_db, alert_db = Database(db_path), Database(db_path)
        tracker = PriceTracker(
            history_repo=PriceHistoryRepository(history_db),
            alert_repo=PriceAlertRepository(alert_db),
        )
        tracker.track_search_results(params, routes(50000))

        alerts = tracker.track_search_results(params, routes(45900))
        history_db.close()
        alert_db.close()

        assert [a.drop_cents for a in alerts] == [4100]
        fresh = Database(db_path)
        saved = fresh.execute("SELECT drop_cents FROM price_alerts").fetchall()
        fresh.close()
        assert [row["drop_cents"] for row in saved] == [4100]
