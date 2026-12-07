"""CLI entry point for flight tickets application."""

import asyncio
import logging
import sys
from datetime import UTC, date
from typing import TYPE_CHECKING

from rich import print
from rich.console import Console
from rich.table import Table

from flight_tickets.api.serpapi import SerpApiClient, route_from_raw
from flight_tickets.config import get_config, get_settings
from flight_tickets.details import details_loop
from flight_tickets.exceptions import (
    AirportCodeError,
    APIError,
    AuthenticationError,
    DateError,
    RateLimitError,
    ValidationError,
)
from flight_tickets.prompts import (
    FlightPrompts,
    print_error,
    print_info,
    print_results,
)
from flight_tickets.scheduler import JobRunner, Scheduler
from flight_tickets.search import (
    SearchParams,
    _get_date_range,
    fetch_flights,
    filter_results,
    get_price_stats,
)
from flight_tickets.tracked import TrackedSearchRepository
from flight_tickets.tracking import PriceTracker, _make_route_signature

if TYPE_CHECKING:
    from flight_tickets.api.client import FlightRoute

logger = logging.getLogger(__name__)


def make_client() -> SerpApiClient | None:
    """Build the configured API client, or None if the provider isn't supported."""
    settings = get_settings()
    config = get_config()
    if settings.api_provider != "serpapi":
        print_error(f"API provider '{settings.api_provider}' not yet implemented")
        return None
    return SerpApiClient(
        api_key=settings.serpapi_api_key,
        timeout=config.api.timeout_seconds,
        cache_ttl_seconds=config.api.cache_ttl_seconds,
    )


async def run_search(
    params: SearchParams,
    track: bool = False,
    client: SerpApiClient | None = None,
) -> tuple[list, list]:
    """Execute flight search and display results.

    Args:
        params: Search parameters.
        track: Whether to save the search and record its prices.
        client: API client; built from settings when omitted.

    Returns:
        Tuple of (results, alerts) where alerts are PriceAlert objects.
    """
    client = client or make_client()
    if client is None:
        return [], []

    print_info(f"Searching {params.origin} → {params.destination}...")

    # Run search
    raw_results = await fetch_flights(params, api_client=client)
    results = filter_results(params, raw_results)

    # Display results
    print_results(
        results,
        origin=params.origin,
        destination=params.destination,
        departure=params.departure_date,
        return_date=params.return_date,
    )

    # Show price stats
    stats = get_price_stats(results)
    if stats["count"] > 0:
        print(f"\n[dim]Price range: ${stats['min'] / 100:.2f} - ${stats['max'] / 100:.2f} | "
              f"Avg: ${stats['avg'] / 100:.2f}[/dim]")

    # Track results if requested
    alerts = []
    if track:
        tracked = TrackedSearchRepository().save(params)
        print(f"\n[dim]Tracking this search (id {tracked.id}); "
              f"`schedule` will re-check it.[/dim]")
    if track and raw_results:
        tracker = PriceTracker()
        alerts = tracker.track_search_results(params, raw_results)

        if alerts:
            print("\n[bold green]Price Alerts:[/bold green]")
            for alert in alerts:
                print(f"  • ${alert.drop_cents / 100:.2f} drop on {alert.previous_price_cents / 100:.2f} → "
                      f"${alert.new_price_cents / 100:.2f}")

    return results, alerts


def ask_to_track() -> bool:
    """Ask user if they want to track the search.

    Returns:
        True if user wants to track, False otherwise.
    """
    from questionary import confirm

    return confirm("Save this search for price tracking?", default=True).ask()


def interactive_search() -> None:
    """Run interactive flight search prompt flow."""
    settings = get_settings()
    config = get_config()

    prompts = FlightPrompts(
        default_origin=settings.default_origin,
        default_flexible_days=config.app.flexible_days,
    )

    print("\n[bold cyan]Flight Search[/bold cyan]")
    print("[dim](Press Ctrl+C at any time to cancel)[/dim]\n")

    # Run prompt flow (synchronous - questionary manages its own event loop)
    result = prompts.run_search_flow()

    if result.cancelled:
        print("\n[yellow]Search cancelled.[/yellow]")
        return

    if result.error:
        print_error(result.error)
        return

    # Ask if user wants to track
    track = ask_to_track() if result.params else False

    client = make_client()
    if client is None:
        return

    # Run search (async - use asyncio.run() here)
    results, _ = asyncio.run(run_search(result.params, track=track, client=client))

    if results:
        details_loop([(r, result.params) for r in results], client)


def show_price_history(
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date | None = None,
) -> None:
    """Show price history for a route.

    Args:
        origin: Origin airport code.
        destination: Destination airport code.
        departure_date: Departure date.
    """
    tracker = PriceTracker()
    history = tracker.get_price_history(origin, destination, departure_date, return_date)

    if not history:
        print(f"\n[dim]No price history found for {origin} → {destination} on {departure_date}[/dim]")
        return

    print(f"\n[bold]Price History: {origin} → {destination} on {departure_date}[/bold]")
    print("[dim](Best prices tracked across searches)[/dim]\n")


    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Airline", style="cyan")
    table.add_column("Current", justify="right")
    table.add_column("Lowest", justify="right", style="green bold")
    table.add_column("First Seen", style="dim")
    table.add_column("Last Seen", style="dim")

    for h in history:
        table.add_row(
            h.airline,
            f"${h.price_cents / 100:.2f}",
            f"${h.lowest_price_cents / 100:.2f}",
            h.first_seen_at.strftime("%Y-%m-%d %H:%M"),
            h.last_seen_at.strftime("%Y-%m-%d %H:%M"),
        )


    console = Console()
    console.print(table)


def show_tracked() -> None:
    """Show each tracked search with current and lowest prices per date pair."""
    tracked = TrackedSearchRepository().list_active()
    if not tracked:
        print("\n[dim]No tracked searches. Run a search and choose to save it.[/dim]")
        return

    tracker = PriceTracker()
    console = Console()
    # Rows with saved flight data, numbered across all searches for the details prompt
    openable: list[tuple[FlightRoute, SearchParams]] = []
    for t in tracked:
        p = t.params
        filters = []
        if p.max_stops is not None:
            filters.append("nonstop" if p.max_stops == 0 else f"≤{p.max_stops} stops")
        if p.max_price_cents is not None:
            filters.append(f"≤${p.max_price_cents / 100:,.0f}")
        trip = f"{p.departure_date} → {p.return_date}" if p.return_date else str(p.departure_date)
        console.print(
            f"\n[bold cyan][{t.id}] {p.origin} → {p.destination}[/bold cyan] "
            f"{trip} ±{p.flexible_days}d"
            + (f" [dim]({', '.join(filters)})[/dim]" if filters else "")
        )

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("#", style="dim", justify="right")
        table.add_column("Dates")
        table.add_column("Airline", style="cyan")
        table.add_column("Current", justify="right")
        table.add_column("Lowest", justify="right", style="green bold")
        table.add_column("Last checked", style="dim")

        for dep, ret in _get_date_range(p.departure_date, p.return_date, p.flexible_days):
            sig = _make_route_signature(p.origin, p.destination, dep, ret, p.max_stops)
            dates = f"{dep:%b %d} – {ret:%b %d}" if ret else f"{dep:%b %d}"
            for h in tracker.history_repo.get_history_for_route(sig):
                current = f"${h.price_cents / 100:,.2f}"
                if h.price_cents > h.lowest_price_cents:
                    current = f"[yellow]{current}[/yellow]"
                number = ""
                flight = tracker.details_repo.get(h.id) if h.id else None
                route = route_from_raw(flight, p.origin, p.destination) if flight else None
                if route:
                    # Saved flight is the one behind "Current"
                    route.search_departure, route.search_return = dep, ret
                    openable.append((route, p))
                    number = str(len(openable))
                table.add_row(
                    number,
                    dates,
                    h.airline,
                    current,
                    f"${h.lowest_price_cents / 100:,.2f}",
                    # Stored as naive UTC; show local time to match schedule.log
                    h.last_seen_at.replace(tzinfo=UTC)
                    .astimezone()
                    .strftime("%Y-%m-%d %H:%M"),
                )
                dates = ""

        if table.row_count:
            console.print(table)
        else:
            console.print("[dim]  No prices recorded yet.[/dim]")

    if not openable:
        console.print("\n[dim]Flight details are saved from the next price check on.[/dim]")
        return
    if sys.stdin.isatty():
        details_loop(openable, make_client())


def show_recent_alerts(hours: int = 24) -> None:
    """Show recent price alerts.

    Args:
        hours: Number of hours to look back.
    """
    tracker = PriceTracker()
    alerts = tracker.get_recent_alerts(hours)

    if not alerts:
        print(f"\n[dim]No price alerts in the last {hours} hours[/dim]")
        return

    print(f"\n[bold]Price Alerts (last {hours} hours)[/bold]\n")


    table = Table(show_header=True, header_style="bold green")
    table.add_column("Drop", justify="right", style="green bold")
    table.add_column("Previous", justify="right")
    table.add_column("New", justify="right")
    table.add_column("Time", style="dim")

    for alert in alerts:
        table.add_row(
            f"-${alert.drop_cents / 100:.2f}",
            f"${alert.previous_price_cents / 100:.2f}",
            f"${alert.new_price_cents / 100:.2f}",
            alert.alerted_at.strftime("%Y-%m-%d %H:%M") if alert.alerted_at else "N/A",
        )


    console = Console()
    console.print(table)


def main() -> int:
    """Main CLI entry point.

    Returns:
        Exit code (0 for success, 1 for error).
    """

    # Validate secrets first
    from flight_tickets.config import validate_secrets

    errors = validate_secrets()
    if errors:
        print("[bold red]Configuration errors:[/bold red]")
        for error in errors:
            print(f"  • {error}")
        print("\nHint: Copy .env.example to .env and add your API key.")
        return 1

    # Now configure logging (settings are validated)
    logging.basicConfig(
        level=get_settings().log_level,
        format="%(asctime)s %(message)s",
        datefmt="%Y-%m-%d %H:%M",
    )
    # httpx logs full request URLs at INFO, and SerpAPI URLs carry the API key.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    print("[dim]Flight Ticket Finder v0.1.0[/dim]")
    print(f"[dim]API Provider: {get_settings().api_provider}[/dim]")
    print(f"[dim]Default Origin: {get_settings().default_origin}[/dim]")
    print("")

    # Check for command line arguments
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "alerts":
            hours = int(sys.argv[2]) if len(sys.argv) > 2 else 24
            show_recent_alerts(hours)
            return 0
        elif cmd == "history":
            if len(sys.argv) < 5:
                print("Usage: python -m flight_tickets.cli history <origin> <destination> "
                      "<YYYY-MM-DD> [return YYYY-MM-DD]")
                return 1
            origin = sys.argv[2].upper()
            destination = sys.argv[3].upper()
            try:
                departure_date = date.fromisoformat(sys.argv[4])
                return_date = date.fromisoformat(sys.argv[5]) if len(sys.argv) > 5 else None
            except ValueError as e:
                print_error(f"{e}. Dates must be YYYY-MM-DD.")
                return 1
            show_price_history(origin, destination, departure_date, return_date)
            return 0
        elif cmd == "tracked":
            show_tracked()
            return 0
        elif cmd == "untrack":
            if len(sys.argv) < 3 or not sys.argv[2].isdigit():
                print("Usage: python -m flight_tickets.cli untrack <id>  (ids from `tracked`)")
                return 1
            if TrackedSearchRepository().delete(int(sys.argv[2])):
                print(f"[green]Stopped tracking search {sys.argv[2]}[/green]")
                return 0
            print(f"[yellow]No tracked search with id {sys.argv[2]}[/yellow]")
            return 1
        elif cmd == "schedule":
            # Run scheduled price check jobs
            scheduler = Scheduler()
            if not scheduler.should_run_today():
                print("[dim]Scheduler not configured to run today[/dim]")
                return 0

            print("[bold cyan]Running scheduled price checks...[/bold cyan]")
            results = scheduler.run_all_scheduled_jobs()

            if not results:
                print("[dim]No scheduled jobs configured[/dim]")
                return 0

            print("\n[bold]Results:[/bold]")
            for job_name, success in results.items():
                status = "[green]✓[/green]" if success else "[red]✗[/red]"
                print(f"  {status} {job_name}")

            return 0
        elif cmd == "check":
            # Run a one-off price check
            if len(sys.argv) < 4:
                print("Usage: python -m flight_tickets.cli check <origin> <destination> [YYYY-MM-DD]")
                return 1
            origin = sys.argv[2].upper()
            destination = sys.argv[3].upper()
            departure_date = None
            if len(sys.argv) > 4:
                try:
                    departure_date = date.fromisoformat(sys.argv[4])
                except ValueError as e:
                    print_error(f"{e}. Dates must be YYYY-MM-DD.")
                    return 1

            runner = JobRunner()
            success = runner.run_price_check_job(origin, destination, departure_date)

            if success:
                print(f"[green]Price check complete for {origin} → {destination}[/green]")
            else:
                print("[yellow]Price check skipped or failed[/yellow]")

            return 0

    try:
        # Run interactive search (synchronous, manages its own asyncio for search)
        interactive_search()
        return 0
    except KeyboardInterrupt:
        print("\n\n[yellow]Interrupted.[/yellow]")
        return 0
    except AuthenticationError:
        print_error("Invalid API key. Please check your SERPAPI_API_KEY.")
        return 1
    except RateLimitError as e:
        wait_min = e.retry_after / 60 if e.retry_after else 1
        print_error(f"API rate limit exceeded. Please wait {wait_min:.0f} minutes and try again.")
        return 1
    except APIError as e:
        print_error(f"API error: {e.message}")
        if e.details and "response_body" in e.details:
            logger.debug(f"API response: {e.details['response_body']}")
        return 1
    except (AirportCodeError, DateError, ValidationError) as e:
        print_error(str(e))
        return 1
    except Exception as e:
        logger.exception("Unexpected error")
        print_error(f"An unexpected error occurred: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
