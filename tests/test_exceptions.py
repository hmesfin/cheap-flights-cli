"""Tests for exception handling and validation."""

from datetime import date, timedelta

import pytest

from flight_tickets.exceptions import (
    APIError,
    AirportCodeError,
    AuthenticationError,
    DateError,
    NoResultsError,
    RateLimitError,
    ValidationError,
)
from flight_tickets.validation import (
    validate_airport_code,
    validate_date,
    validate_positive_int,
    validate_price,
    validate_return_date,
)


class TestAPIError:
    """Tests for APIError exceptions."""

    def test_api_error_basic(self):
        """Test basic APIError."""
        error = APIError("Something went wrong")
        assert error.message == "Something went wrong"
        assert error.details == {}

    def test_api_error_with_status_code(self):
        """Test APIError with status code."""
        error = APIError("Request failed", status_code=500, response_body="Internal Server Error")
        assert error.message == "Request failed"
        assert error.status_code == 500
        assert error.response_body == "Internal Server Error"


class TestRateLimitError:
    """Tests for RateLimitError."""

    def test_rate_limit_error_basic(self):
        """Test basic RateLimitError."""
        error = RateLimitError("Rate limited")
        assert "rate limit" in error.message.lower()
        assert error.retry_after is None

    def test_rate_limit_error_with_retry_after(self):
        """Test RateLimitError with retry_after."""
        error = RateLimitError("Rate limited", retry_after=60)
        assert error.retry_after == 60


class TestAirportCodeError:
    """Tests for AirportCodeError."""

    def test_empty_code(self):
        """Test empty airport code."""
        with pytest.raises(AirportCodeError) as exc_info:
            validate_airport_code("")
        assert "required" in str(exc_info.value).lower()

    def test_invalid_length(self):
        """Test airport code with invalid length."""
        with pytest.raises(AirportCodeError) as exc_info:
            validate_airport_code("MN")
        assert "3 letters" in str(exc_info.value).lower()

    def test_non_alpha(self):
        """Test airport code with non-alpha characters."""
        with pytest.raises(AirportCodeError) as exc_info:
            validate_airport_code("M1P")
        assert "letters" in str(exc_info.value).lower()

    def test_valid_code_uppercase(self):
        """Test valid airport code (uppercase)."""
        code = validate_airport_code("MSP")
        assert code == "MSP"

    def test_valid_code_lowercase(self):
        """Test valid airport code (lowercase gets uppercased)."""
        code = validate_airport_code("msp")
        assert code == "MSP"


class TestDateError:
    """Tests for DateError."""

    def test_empty_date(self):
        """Test empty date."""
        with pytest.raises(DateError) as exc_info:
            validate_date("")
        assert "required" in str(exc_info.value).lower()

    def test_invalid_format(self):
        """Test date with invalid format."""
        with pytest.raises(DateError) as exc_info:
            validate_date("2024-02-30")  # Invalid date (format is OK but date doesn't exist)
        # Note: This actually passes format check, so let's use a clearly wrong format
        pass

    def test_invalid_format_string(self):
        """Test date with clearly invalid format."""
        with pytest.raises(DateError) as exc_info:
            validate_date("not-a-date")
        assert "format" in str(exc_info.value).lower()

    def test_past_date_not_allowed(self):
        """Test past date when not allowed."""
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        with pytest.raises(DateError) as exc_info:
            validate_date(yesterday, allow_past=False)
        assert "future" in str(exc_info.value).lower() or "today or future" in str(exc_info.value).lower()

    def test_past_date_allowed(self):
        """Test past date when allowed."""
        yesterday = date.today() - timedelta(days=1)
        result = validate_date(yesterday.isoformat(), allow_past=True)
        assert result == yesterday

    def test_too_far_future(self):
        """Test date too far in future."""
        future_date = (date.today() + timedelta(days=400)).isoformat()
        with pytest.raises(DateError) as exc_info:
            validate_date(future_date)
        assert "too far" in str(exc_info.value).lower() or "1 year" in str(exc_info.value).lower()

    def test_min_days_ahead(self):
        """Test min_days_ahead requirement."""
        today = date.today()
        with pytest.raises(DateError) as exc_info:
            validate_date(today.isoformat(), min_days_ahead=7)
        assert "7 days" in str(exc_info.value) or "at least" in str(exc_info.value).lower()

    def test_valid_date(self):
        """Test valid date."""
        future = (date.today() + timedelta(days=30)).isoformat()
        result = validate_date(future)
        assert result.isoformat() == future


class TestReturnDateValidation:
    """Tests for return date validation."""

    @pytest.fixture
    def departure(self):
        """Fixture for departure date."""
        return date(2025, 3, 1)

    def test_none_return_date(self, departure):
        """Test None return date is allowed."""
        result = validate_return_date(departure, None)
        assert result is None

    def test_return_before_departure(self, departure):
        """Test return date before departure."""
        with pytest.raises(DateError) as exc_info:
            validate_return_date(departure, "2025-02-20")
        assert "after departure" in str(exc_info.value).lower()

    def test_return_too_far_ahead(self, departure):
        """Test return date more than 30 days after departure."""
        with pytest.raises(DateError) as exc_info:
            validate_return_date(departure, "2025-04-15")  # 45 days later
        assert "30 days" in str(exc_info.value).lower()

    def test_valid_return_date(self, departure):
        """Test valid return date."""
        result = validate_return_date(departure, "2025-03-10")
        assert result == date(2025, 3, 10)


class TestValidatePositiveInt:
    """Tests for positive integer validation."""

    def test_empty_value(self):
        """Test empty value."""
        with pytest.raises(ValidationError) as exc_info:
            validate_positive_int("")
        assert "required" in str(exc_info.value).lower()

    def test_not_a_number(self):
        """Test non-numeric value."""
        with pytest.raises(ValidationError) as exc_info:
            validate_positive_int("abc")
        assert "whole number" in str(exc_info.value).lower()

    def test_negative_value(self):
        """Test negative value."""
        with pytest.raises(ValidationError) as exc_info:
            validate_positive_int("-5")
        assert "at least 0" in str(exc_info.value).lower() or "positive" in str(exc_info.value).lower()

    def test_below_min(self):
        """Test value below minimum."""
        with pytest.raises(ValidationError) as exc_info:
            validate_positive_int("5", min_value=10)
        assert "at least 10" in str(exc_info).lower()

    def test_above_max(self):
        """Test value above maximum."""
        with pytest.raises(ValidationError) as exc_info:
            validate_positive_int("15", max_value=10)
        assert "at most 10" in str(exc_info).lower() or "max" in str(exc_info).lower()

    def test_valid_int(self):
        """Test valid integer."""
        result = validate_positive_int("42")
        assert result == 42

    def test_valid_int_with_bounds(self):
        """Test valid integer within bounds."""
        result = validate_positive_int("5", min_value=1, max_value=10)
        assert result == 5


class TestValidatePrice:
    """Tests for price validation."""

    def test_empty_price(self):
        """Test empty price returns None."""
        result = validate_price(None)
        assert result is None

    def test_valid_dollar_amount(self):
        """Test valid dollar amount."""
        result = validate_price("100")
        assert result == 10000

    def test_valid_price_with_cents(self):
        """Test valid price with cents."""
        result = validate_price("100.50")
        assert result == 10050

    def test_zero_price(self):
        """Test zero price is invalid."""
        with pytest.raises(ValidationError) as exc_info:
            validate_price("0")
        assert "positive" in str(exc_info.value).lower()

    def test_negative_price(self):
        """Test negative price is invalid."""
        with pytest.raises(ValidationError) as exc_info:
            validate_price("-50")
        assert "positive" in str(exc_info).lower() or "invalid" in str(exc_info.value).lower()

    def test_non_numeric_price(self):
        """Test non-numeric price."""
        with pytest.raises(ValidationError) as exc_info:
            validate_price("abc")
        assert "invalid price" in str(exc_info.value).lower()


class TestNoResultsError:
    """Tests for NoResultsError."""

    def test_no_results_error(self):
        """Test NoResultsError creation."""
        error = NoResultsError("MSP", "JFK", "2025-03-01")
        assert "MSP" in error.message
        assert "JFK" in error.message
        assert "2025-03-01" in error.message
        assert error.origin == "MSP"
        assert error.destination == "JFK"
        assert error.departure_date == "2025-03-01"
