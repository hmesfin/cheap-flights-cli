"""Validation helpers for input validation."""

import logging
from datetime import date, datetime, timedelta

from flight_tickets.airports import is_valid_iata_code
from flight_tickets.exceptions import AirportCodeError, DateError, ValidationError

logger = logging.getLogger(__name__)


def validate_airport_code(code: str) -> str:
    """Validate airport code.

    Args:
        code: Airport code to validate.

    Returns:
        The validated airport code (uppercase).

    Raises:
        AirportCodeError: If code is invalid.
    """
    if not code:
        raise AirportCodeError("", "Airport code is required")

    code = code.upper().strip()
    if len(code) != 3:
        raise AirportCodeError(code, "Airport code must be 3 letters")

    if not code.isalpha():
        raise AirportCodeError(code, "Airport code must contain only letters")

    if not is_valid_iata_code(code):
        # Not in our known list, but format is valid
        logger.warning(f"Airport code {code} not in known airports list")

    return code


def validate_date(
    date_str: str,
    allow_past: bool = False,
    min_days_ahead: int = 0,
) -> date:
    """Validate date string.

    Args:
        date_str: Date string in ISO format (YYYY-MM-DD).
        allow_past: Whether past dates are allowed.
        min_days_ahead: Minimum days ahead (0 for today OK).

    Returns:
        Validated date object.

    Raises:
        DateError: If date is invalid.
    """
    if not date_str:
        raise DateError("", "Date is required")

    try:
        parsed_date = date.fromisoformat(date_str)
    except ValueError:
        raise DateError(date_str, "Date must be in YYYY-MM-DD format")

    today = date.today()

    if not allow_past and parsed_date < today:
        raise DateError(
            date_str, f"Date must be today or future (provided: {date_str}, today: {today})"
        )

    if min_days_ahead > 0:
        min_date = today + timedelta(days=min_days_ahead)
        if parsed_date < min_date:
            raise DateError(
                date_str,
                f"Date must be at least {min_days_ahead} days ahead (provided: {date_str}, required: {min_date})"
            )

    # Don't allow dates too far in future (more than 1 year)
    max_date = today + timedelta(days=365)
    if parsed_date > max_date:
        raise DateError(
            date_str, f"Date is too far in the future (more than 1 year ahead)"
        )

    return parsed_date


def validate_return_date(
    departure_date: date,
    return_date_str: str | None,
) -> date | None:
    """Validate return date for round-trip flights.

    Args:
        departure_date: Departure date.
        return_date_str: Return date string or None.

    Returns:
        Validated return date or None.

    Raises:
        DateError: If return date is invalid.
    """
    if not return_date_str:
        return None

    try:
        return_date = date.fromisoformat(return_date_str)
    except ValueError:
        raise DateError(return_date_str, "Return date must be in YYYY-MM-DD format")

    if return_date <= departure_date:
        raise DateError(
            return_date_str,
            f"Return date must be after departure date (departure: {departure_date}, return: {return_date})"
        )

    # Check if return date is more than 30 days after departure
    max_return = departure_date + timedelta(days=30)
    if return_date > max_return:
        raise DateError(
            return_date_str,
            f"Return date is more than 30 days after departure"
        )

    return return_date


def validate_positive_int(
    value: str,
    field_name: str = "Value",
    min_value: int = 0,
    max_value: int | None = None,
) -> int:
    """Validate positive integer value.

    Args:
        value: String value to parse.
        field_name: Name of the field for error messages.
        min_value: Minimum allowed value.
        max_value: Maximum allowed value (None for no max).

    Returns:
        Parsed integer value.

    Raises:
        ValidationError: If value is invalid.
    """
    if not value:
        raise ValidationError(f"{field_name} is required")

    try:
        int_value = int(value)
    except ValueError:
        raise ValidationError(f"{field_name} must be a whole number")

    if int_value < min_value:
        raise ValidationError(
            f"{field_name} must be at least {min_value} (got: {int_value})"
        )

    if max_value is not None and int_value > max_value:
        raise ValidationError(
            f"{field_name} must be at most {max_value} (got: {int_value})"
        )

    return int_value


def validate_price(value: str | None) -> int | None:
    """Validate and parse price string.

    Args:
        value: Price string (e.g., "100", "100.50").

    Returns:
        Price in cents, or None if value is empty.

    Raises:
        ValidationError: If value is invalid.
    """
    if not value:
        return None

    try:
        # Try parsing as float first
        float_value = float(value)
        if float_value <= 0:
            raise ValidationError("Price must be positive")
        # Convert to cents
        return int(float_value * 100)
    except ValueError:
        raise ValidationError(f"Invalid price: {value}")
