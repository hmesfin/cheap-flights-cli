"""Interactive CLI prompts for flight search."""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from flight_tickets.airports import (
    search_airports,
    suggest_airports,
    validate_airport_pair,
)

logger = logging.getLogger(__name__)


@dataclass
class SearchParams:
    """Parameters collected from user for flight search."""

    origin: str
    destination: str
    departure_date: date
    return_date: date | None = None
    flexible_days: int = 3
    max_stops: int | None = None
    max_price_cents: int | None = None


@dataclass
class PromptResult:
    """Result from prompting the user."""

    cancelled: bool = False
    params: SearchParams | None = None
    error: str | None = None


class FlightPrompts:
    """Interactive prompts for flight search using questionary."""

    def __init__(self, default_origin: str = "MSP", default_flexible_days: int = 3):
        """Initialize prompts.

        Args:
            default_origin: Default origin airport code.
            default_flexible_days: Default flexible days range.
        """
        self.default_origin = default_origin
        self.default_flexible_days = default_flexible_days

    def ask_origin(self) -> str | None:
        """Ask user for origin airport.

        Returns:
            Origin airport code or None if cancelled.
        """
        from questionary import confirm

        use_default = confirm(
            f"Use default origin airport: {self.default_origin}?",
            default=True,
        ).ask()

        if use_default is None:
            return None  # Cancelled
        if use_default:
            return self.default_origin

        return self._ask_airport("origin")

    def ask_destination(self, origin: str) -> str | None:
        """Ask user for destination airport.

        Args:
            origin: Origin airport (for validation).

        Returns:
            Destination airport code or None if cancelled.
        """
        from questionary import autocomplete, text

        destination = self._ask_airport("destination", origin != origin)

        return destination

    def _ask_airport(self, label: str, exclude: str | None = None) -> str | None:
        """Ask user for an airport code with autocomplete.

        Args:
            label: Label for the prompt (e.g., "origin").
            exclude: Airport code to exclude (e.g., same as origin).

        Returns:
            Airport code or None if cancelled.
        """
        from questionary import autocomplete

        code = autocomplete(
            f"{label.capitalize()} airport code:",
            choices=self._get_airport_choices(exclude=exclude),
            validate=self._validate_airport_code,
        ).ask()

        return code

    def _get_airport_choices(self, exclude: str | None = None) -> list[str]:
        """Get airport choices for autocomplete.

        Args:
            exclude: Airport code to exclude.

        Returns:
            List of airport codes.
        """
        from flight_tickets.airports import COMMON_AIRPORTS

        choices = list(COMMON_AIRPORTS.keys())
        if exclude and exclude in choices:
            choices.remove(exclude)
        return sorted(choices)

    def _validate_airport_code(self, text: str) -> bool | str:
        """Validate airport code input.

        Args:
            text: User input.

        Returns:
            True if valid, error message string otherwise.
        """
        if not text or len(text) != 3:
            return "Airport code must be 3 letters (e.g., MSP, JFK)"

        from flight_tickets.airports import is_valid_iata_code

        if not is_valid_iata_code(text):
            return "Invalid airport code format"

        return True

    def ask_departure_date(self) -> date | None:
        """Ask user for departure date.

        Returns:
            Departure date or None if cancelled.
        """
        from questionary import confirm

        use_suggested = confirm(
            f"Search for flights 30 days from now?",
            default=True,
        ).ask()

        if use_suggested is None:
            return None  # Cancelled
        if use_suggested:
            return date.today() + timedelta(days=30)

        return self._ask_custom_date("departure")

    def _ask_custom_date(self, label: str) -> date | None:
        """Ask user for a custom date.

        Args:
            label: Label for the prompt.

        Returns:
            Date or None if cancelled.
        """
        from questionary import text

        while True:
            date_str = text(
                f"{label.capitalize()} date (YYYY-MM-DD) or 'cancel':",
                validate=self._validate_date_format,
            ).ask()

            if date_str is None or date_str.lower() == "cancel":
                return None

            try:
                return date.fromisoformat(date_str)
            except ValueError as e:
                from questionary import print

                print(f"Invalid date: {e}")

    def _validate_date_format(self, text: str) -> bool | str:
        """Validate date format.

        Args:
            text: User input.

        Returns:
            True if valid, error message string otherwise.
        """
        if not text:
            return "Date is required"

        if text.lower() == "cancel":
            return True

        try:
            parsed = date.fromisoformat(text)
            if parsed < date.today():
                return "Date must be today or in the future"
            return True
        except ValueError:
            return "Use YYYY-MM-DD format (e.g., 2025-02-24)"

    def ask_return_date(self) -> bool | None:
        """Ask if user wants a round-trip.

        Returns:
            True for round-trip, False for one-way, None if cancelled.
        """
        from questionary import confirm

        return confirm("Round-trip ticket?", default=False).ask()

    def ask_return_date_input(self, departure: date) -> date | None:
        """Ask user for return date.

        Args:
            departure: Departure date.

        Returns:
            Return date or None if cancelled.
        """
        from questionary import confirm

        use_suggested = confirm(
            f"Return 7 days after departure ({departure + timedelta(days=7)})?",
            default=True,
        ).ask()

        if use_suggested is None:
            return None
        if use_suggested:
            return departure + timedelta(days=7)

        return self._ask_custom_date("return")

    def ask_flexible_days(self) -> int | None:
        """Ask user for flexible days range.

        Returns:
            Number of flexible days or None if cancelled.
        """
        from questionary import confirm

        use_default = confirm(
            f"Use default flexible days: ±{self.default_flexible_days}?",
            default=True,
        ).ask()

        if use_default is None:
            return None
        if use_default:
            return self.default_flexible_days

        from questionary import select

        return select(
            "Flexible days range:",
            choices=[
                "0 (exact date only)",
                "±1 day",
                "±2 days",
                "±3 days",
                "±7 days",
            ],
            default="±3 days",
        ).ask()

    def ask_filters(self) -> tuple[int | None, int | None] | None:
        """Ask user for additional filters.

        Returns:
            Tuple of (max_stops, max_price_cents) or None if cancelled.
        """
        from questionary import confirm, select, text

        # Max stops
        want_stops_filter = confirm("Add a maximum stops filter?", default=False).ask()
        if want_stops_filter is None:
            return None

        max_stops = None
        if want_stops_filter:
            max_stops_choice = select(
                "Maximum stops:",
                choices=[
                    "Nonstop only",
                    "1 stop max",
                    "2 stops max",
                    "Any number of stops",
                ],
                default="Any number of stops",
            ).ask()

            if max_stops_choice is None:
                return None

            max_stops_map = {
                "Nonstop only": 0,
                "1 stop max": 1,
                "2 stops max": 2,
                "Any number of stops": None,
            }
            max_stops = max_stops_map.get(max_stops_choice)

        # Max price
        want_price_filter = confirm("Add a maximum price filter?", default=False).ask()
        if want_price_filter is None:
            return None

        max_price_cents = None
        if want_price_filter:
            price_str = text(
                "Maximum price in USD (e.g., 500) or 'skip':",
            ).ask()

            if price_str is None:
                return None

            if price_str.lower() != "skip":
                try:
                    max_price_cents = int(float(price_str) * 100)
                except ValueError:
                    from questionary import print

                    print("Invalid price, skipping filter")

        return max_stops, max_price_cents

    def run_search_flow(self) -> PromptResult:
        """Run the complete search prompt flow.

        Returns:
            PromptResult with search parameters or cancellation.
        """
        # Origin
        origin = self.ask_origin()
        if origin is None:
            return PromptResult(cancelled=True)

        # Destination
        destination = self.ask_destination(origin)
        if destination is None:
            return PromptResult(cancelled=True)

        # Validate pair
        valid, error = validate_airport_pair(origin, destination)
        if not valid:
            return PromptResult(error=error)

        # Departure date
        departure = self.ask_departure_date()
        if departure is None:
            return PromptResult(cancelled=True)

        # Return date
        return_date = None
        is_round_trip = self.ask_return_date()
        if is_round_trip is None:
            return PromptResult(cancelled=True)

        if is_round_trip:
            return_date = self.ask_return_date_input(departure)
            if return_date is None:
                return PromptResult(cancelled=True)

        # Flexible days
        flexible_choice = self.ask_flexible_days()
        if flexible_choice is None:
            return PromptResult(cancelled=True)

        flexible_map = {
            "0 (exact date only)": 0,
            "±1 day": 1,
            "±2 days": 2,
            "±3 days": 3,
            "±7 days": 7,
        }
        flexible_days = flexible_map.get(flexible_choice, 3)

        # Filters
        filters = self.ask_filters()
        if filters is None:
            return PromptResult(cancelled=True)

        max_stops, max_price_cents = filters

        params = SearchParams(
            origin=origin,
            destination=destination,
            departure_date=departure,
            return_date=return_date,
            flexible_days=flexible_days,
            max_stops=max_stops,
            max_price_cents=max_price_cents,
        )

        return PromptResult(params=params)


def print_results(
    results: list,
    origin: str,
    destination: str,
    departure: date,
    return_date: date | None = None,
) -> None:
    """Print flight search results to terminal.

    Args:
        results: List of FlightRoute results.
        origin: Origin airport code.
        destination: Destination airport code.
        departure: Departure date.
        return_date: Return date if round-trip.
    """
    from rich.console import Console
    from rich.table import Table

    console = Console()

    trip_type = "Round-trip" if return_date else "One-way"

    console.print(f"\n[bold cyan]Flight Search Results[/bold cyan]")
    console.print(f"[dim]{origin} → {destination} | {departure} | {trip_type}[/dim]\n")

    if not results:
        console.print("[yellow]No flights found matching your criteria.[/yellow]")
        return

    table = Table(title=f"Found {len(results)} flight(s)")

    show_dates = any(getattr(r, "search_departure", None) for r in results)

    table.add_column("#", style="dim", width=3)
    if show_dates:
        table.add_column("Dates")
    table.add_column("Airline", style="cyan")
    table.add_column("Stops", justify="center")
    table.add_column("Duration", justify="right")
    table.add_column("Price", justify="right", style="green bold")

    for i, route in enumerate(results, 1):
        stops_str = "Direct" if route.stops == 0 else f"{route.stops} stop"
        if route.stops > 1:
            stops_str += "s"

        duration = "-"
        if route.duration_minutes:
            hours = route.duration_minutes // 60
            mins = route.duration_minutes % 60
            duration = f"{hours}h {mins}m"

        price_dollars = route.price_cents / 100
        price_str = f"${price_dollars:,.2f}"

        dates = []
        if show_dates and route.search_departure:
            dates = [f"{route.search_departure:%b %d}"
                     + (f" – {route.search_return:%b %d}" if route.search_return else "")]
        elif show_dates:
            dates = ["-"]
        table.add_row(str(i), *dates, route.airline, stops_str, duration, price_str)

    console.print(table)


def print_error(message: str) -> None:
    """Print an error message.

    Args:
        message: Error message to display.
    """
    from rich.console import Console

    console = Console()
    console.print(f"[bold red]Error:[/bold red] {message}")


def print_info(message: str) -> None:
    """Print an info message.

    Args:
        message: Info message to display.
    """
    from rich.console import Console

    console = Console()
    console.print(f"[bold blue]Info:[/bold blue] {message}")
