"""Exception classes for flight tickets application."""


class FlightTicketsError(Exception):
    """Base exception for all flight tickets errors."""

    def __init__(self, message: str, details: dict | None = None) -> None:
        """Initialize exception.

        Args:
            message: Error message.
            details: Optional additional details.
        """
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


class APIError(FlightTicketsError):
    """Base exception for API-related errors."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response_body: str | None = None,
    ) -> None:
        """Initialize API error.

        Args:
            message: Error message.
            status_code: HTTP status code if applicable.
            response_body: Response body for debugging.
        """
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class RateLimitError(APIError):
    """Raised when API rate limit is exceeded."""

    def __init__(
        self,
        message: str = "API rate limit exceeded",
        retry_after: int | None = None,
    ) -> None:
        """Initialize rate limit error.

        Args:
            message: Error message.
            retry_after: Seconds to wait before retrying.
        """
        super().__init__(message)
        self.retry_after = retry_after


class AuthenticationError(APIError):
    """Raised when API authentication fails."""

    pass


class ValidationError(FlightTicketsError):
    """Raised when input validation fails."""

    pass


class AirportCodeError(ValidationError):
    """Raised when airport code is invalid."""

    def __init__(self, code: str, reason: str = "Invalid airport code") -> None:
        """Initialize airport code error.

        Args:
            code: The invalid airport code.
            reason: Specific reason for validation failure.
        """
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.reason = reason


class DateError(ValidationError):
    """Raised when date validation fails."""

    def __init__(self, value: str, reason: str = "Invalid date") -> None:
        """Initialize date error.

        Args:
            value: The invalid date value.
            reason: Specific reason for validation failure.
        """
        super().__init__(f"{value}: {reason}")
        self.value = value
        self.reason = reason


class NoResultsError(FlightTicketsError):
    """Raised when no flight results are found."""

    def __init__(
        self,
        origin: str,
        destination: str,
        departure_date: str,
    ) -> None:
        """Initialize no results error.

        Args:
            origin: Origin airport code.
            destination: Destination airport code.
            departure_date: Departure date.
        """
        super().__init__(
            f"No flights found for {origin} → {destination} on {departure_date}"
        )
        self.origin = origin
        self.destination = destination
        self.departure_date = departure_date


class DatabaseError(FlightTicketsError):
    """Raised when database operation fails."""

    pass


class ConfigurationError(FlightTicketsError):
    """Raised when configuration is invalid."""

    pass
