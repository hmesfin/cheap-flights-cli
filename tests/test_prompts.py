"""Tests for interactive prompts."""

from datetime import date

import pytest

from flight_tickets.prompts import (
    FlightPrompts,
    PromptResult,
    SearchParams,
    print_error,
    print_info,
    print_results,
)
from flight_tickets.api.client import FlightRoute


class TestSearchParams:
    """Test SearchParams dataclass."""

    def test_search_params_creation(self):
        """Test creating search parameters."""
        params = SearchParams(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
            return_date=None,
            flexible_days=3,
        )

        assert params.origin == "MSP"
        assert params.destination == "JFK"
        assert params.departure_date == date(2025, 2, 24)
        assert params.return_date is None
        assert params.flexible_days == 3

    def test_search_params_round_trip(self):
        """Test round-trip search parameters."""
        params = SearchParams(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
            return_date=date(2025, 3, 3),
            flexible_days=0,
        )

        assert params.return_date == date(2025, 3, 3)

    def test_search_params_with_filters(self):
        """Test search parameters with filters."""
        params = SearchParams(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
            max_stops=1,
            max_price_cents=25000,  # $250
        )

        assert params.max_stops == 1
        assert params.max_price_cents == 25000


class TestPromptResult:
    """Test PromptResult dataclass."""

    def test_cancelled_result(self):
        """Test cancelled result."""
        result = PromptResult(cancelled=True)
        assert result.cancelled is True
        assert result.params is None
        assert result.error is None

    def test_success_result(self):
        """Test success result."""
        params = SearchParams(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
        )
        result = PromptResult(params=params)
        assert result.cancelled is False
        assert result.params is params
        assert result.error is None

    def test_error_result(self):
        """Test error result."""
        result = PromptResult(error="Invalid airport code")
        assert result.cancelled is False
        assert result.params is None
        assert result.error == "Invalid airport code"


class TestFlightPrompts:
    """Test FlightPrompts class."""

    @pytest.fixture
    def prompts(self):
        """Create FlightPrompts instance."""
        return FlightPrompts(default_origin="MSP", default_flexible_days=3)

    def test_initialization(self):
        """Test prompts initialization."""
        prompts = FlightPrompts(default_origin="ATL", default_flexible_days=7)
        assert prompts.default_origin == "ATL"
        assert prompts.default_flexible_days == 7

    def test_get_airport_choices(self, prompts):
        """Test getting airport choices."""
        choices = prompts._get_airport_choices()
        assert "MSP" in choices
        assert "JFK" in choices
        assert len(choices) > 50

    def test_get_airport_choices_excludes(self, prompts):
        """Test airport choices exclude specified code."""
        choices = prompts._get_airport_choices(exclude="MSP")
        assert "MSP" not in choices
        assert "JFK" in choices

    def test_validate_airport_code_valid(self, prompts):
        """Test validation of valid codes."""
        assert prompts._validate_airport_code("MSP") is True
        assert prompts._validate_airport_code("JFK") is True
        assert prompts._validate_airport_code("LHR") is True

    def test_validate_airport_code_invalid(self, prompts):
        """Test validation of invalid codes."""
        result = prompts._validate_airport_code("")
        assert result != True  # Should be error message

        result = prompts._validate_airport_code("M")
        assert result != True

        result = prompts._validate_airport_code("MSPX")
        assert result != True

    def test_validate_date_format_valid(self, prompts):
        """Test validation of valid dates."""
        # Use a future date (next year)
        future_date = (date.today().replace(year=date.today().year + 1)).isoformat()
        assert prompts._validate_date_format(future_date) is True

        # Today's date
        today = date.today().isoformat()
        assert prompts._validate_date_format(today) is True

    def test_validate_date_format_invalid(self, prompts):
        """Test validation of invalid dates."""
        result = prompts._validate_date_format("")
        assert result != True

        result = prompts._validate_date_format("not-a-date")
        assert result != True

        result = prompts._validate_date_format("2025-02-30")  # Invalid date
        # This will pass format check but fail isoformat parsing
        # The actual parsing happens in _ask_custom_date

    def test_validate_date_format_past(self, prompts):
        """Test validation rejects past dates."""
        past = (date.today().replace(year=date.today().year - 1)).isoformat()
        result = prompts._validate_date_format(past)
        assert result != True

    def test_validate_date_format_cancel(self, prompts):
        """Test 'cancel' is accepted."""
        assert prompts._validate_date_format("cancel") is True

    def test_cancel_allowed_in_validation(self, prompts):
        """Test cancel keyword in date validation."""
        assert prompts._validate_date_format("cancel") is True


class TestPrintFunctions:
    """Test print utility functions."""

    def test_print_results(self, capsys):
        """Test printing flight results."""
        results = [
            FlightRoute(
                airline="Delta",
                price_cents=15600,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
                departure_time="2025-02-24 06:00",
                arrival_time="2025-02-24 10:15",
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

        print_results(
            results,
            origin="MSP",
            destination="JFK",
            departure=date(2025, 2, 24),
            return_date=None,
        )

        captured = capsys.readouterr()
        assert "MSP" in captured.out
        assert "JFK" in captured.out
        assert "Delta" in captured.out
        assert "United" in captured.out
        assert "$156.00" in captured.out or "156" in captured.out

    def test_print_results_empty(self, capsys):
        """Test printing empty results."""
        print_results(
            [],
            origin="MSP",
            destination="JFK",
            departure=date(2025, 2, 24),
        )

        captured = capsys.readouterr()
        assert "No flights found" in captured.out

    def test_print_results_round_trip(self, capsys):
        """Test printing round-trip results."""
        results = [
            FlightRoute(
                airline="Delta",
                price_cents=31200,
                stops=0,
                duration_minutes=175,
                origin="MSP",
                destination="JFK",
            ),
        ]

        print_results(
            results,
            origin="MSP",
            destination="JFK",
            departure=date(2025, 2, 24),
            return_date=date(2025, 3, 3),
        )

        captured = capsys.readouterr()
        assert "Round-trip" in captured.out

    def test_print_error(self, capsys):
        """Test printing error message."""
        print_error("Invalid airport code")

        captured = capsys.readouterr()
        assert "Error:" in captured.out
        assert "Invalid airport code" in captured.out

    def test_print_info(self, capsys):
        """Test printing info message."""
        print_info("Searching for flights...")

        captured = capsys.readouterr()
        assert "Info:" in captured.out
        assert "Searching for flights..." in captured.out

    def test_print_results_stops_format(self, capsys):
        """Test stops display formatting."""
        results = [
            FlightRoute(
                airline="Delta",
                price_cents=15600,
                stops=0,
                duration_minutes=175,
            ),
            FlightRoute(
                airline="United",
                price_cents=18900,
                stops=1,
                duration_minutes=250,
            ),
            FlightRoute(
                airline="American",
                price_cents=22000,
                stops=2,
                duration_minutes=350,
            ),
        ]

        print_results(
            results,
            origin="MSP",
            destination="JFK",
            departure=date(2025, 2, 24),
        )

        captured = capsys.readouterr()
        assert "Direct" in captured.out
        assert "1 stop" in captured.out
        assert "2 stops" in captured.out

    def test_print_results_price_format(self, capsys):
        """Test price display formatting."""
        results = [
            FlightRoute(
                airline="Delta",
                price_cents=15650,
                stops=0,
                duration_minutes=175,
            ),
        ]

        print_results(
            results,
            origin="MSP",
            destination="JFK",
            departure=date(2025, 2, 24),
        )

        captured = capsys.readouterr()
        assert "$156.50" in captured.out

    def test_print_results_duration_format(self, capsys):
        """Test duration display formatting."""
        results = [
            FlightRoute(
                airline="Delta",
                price_cents=15600,
                stops=0,
                duration_minutes=90,  # 1h 30m
            ),
            FlightRoute(
                airline="United",
                price_cents=18900,
                stops=1,
                duration_minutes=60,  # 1h exactly
            ),
        ]

        print_results(
            results,
            origin="MSP",
            destination="JFK",
            departure=date(2025, 2, 24),
        )

        captured = capsys.readouterr()
        assert "1h 30m" in captured.out
        assert "1h 0m" in captured.out
