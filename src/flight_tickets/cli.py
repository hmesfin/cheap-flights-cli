"""CLI entry point for flight tickets application."""

import asyncio
import logging
from datetime import date

from flight_tickets.api.serpapi import SerpApiClient
from flight_tickets.config import get_config, get_settings
from flight_tickets.exceptions import (
    APIError,
    AirportCodeError,
    AuthenticationError,
    DateError,
    NoResultsError,
    RateLimitError,
    ValidationError,
)
from flight_tickets.prompts import FlightPrompts, PromptResult, print_error, print_info, print_results
from flight_tickets.search import SearchParams, search_flights
from flight_tickets.scheduler import Scheduler
from flight_tickets.tracking import PriceTracker

logger = logging.getLogger(__name__)


async def run_search(params: SearchParams, track: bool = False) -> tuple[list, list]:
    """Execute flight search and display results.

    Args:
        params: Search parameters.
        track: Whether to track results for price history.

    Returns:
        Tuple of (results, alerts) where alerts are PriceAlert objects.
    """
    settings = get_settings()
    config = get_config()

    # Create API client
    if settings.api_provider == "serpapi":
        client = SerpApiClient(
            api_key=settings.serpapi_api_key,
            timeout=config.api.timeout_seconds,
            cache_ttl_seconds=config.api.cache_ttl_seconds,
        )
    else:
        print_error(f"API provider '{settings.api_provider}' not yet implemented")
        return [], []

    print_info(f"Searching {params.origin} → {params.destination}...")

    # Run search
    results = await search_flights(params, api_client=client)

    # Display results
    print_results(
        results,
        origin=params.origin,
        destination=params.destination,
        departure=params.departure_date,
        return_date=params.return_date,
    )

    # Show price stats
    from flight_tickets.search import get_price_stats

    stats = get_price_stats(results)
    if stats["count"] > 0:
        print(f"\n[dim]Price range: ${stats['min'] / 100:.2f} - ${stats['max'] / 100:.2f} | "
              f"Avg: ${stats['avg'] / 100:.2f}[/dim]")

    # Track results if requested
    alerts = []
    if track and results:
        tracker = PriceTracker()
        alerts = tracker.track_search_results(params, results)

        if alerts:
            print(f"\n[bold green]Price Alerts:[/bold green]")
            for alert in alerts:
                print(f"  • ${alert.drop_cents / 100:.2f} drop on {alert.previous_price_cents / 100:.2f} → "
                      f"${alert.new_price_cents / 100:.2f}")
        else:
            print("\n[dim]Search results saved for tracking.[/dim]")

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

    # Run search (async - use asyncio.run() here)
    asyncio.run(run_search(result.params, track=track))


def show_price_history(origin: str, destination: str, departure_date: date) -> None:
    """Show price history for a route.

    Args:
        origin: Origin airport code.
        destination: Destination airport code.
        departure_date: Departure date.
    """
    tracker = PriceTracker()
    history = tracker.get_price_history(origin, destination, departure_date)

    if not history:
        print(f"\n[dim]No price history found for {origin} → {destination} on {departure_date}[/dim]")
        return

    print(f"\n[bold]Price History: {origin} → {destination} on {departure_date}[/bold]")
    print("[dim](Best prices tracked across searches)[/dim]\n")

    from rich.table import Table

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

    from rich.console import Console

    console = Console()
    console.print(table)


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

    from rich.table import Table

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

    from rich.console import Console

    console = Console()
    console.print(table)


def main() -> int:
    """Main CLI entry point.

    Returns:
        Exit code (0 for success, 1 for error).
    """
    import sys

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
        format="%(message)s",
    )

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
                print("Usage: python -m flight_tickets.cli history <origin> <destination> <YYYY-MM-DD>")
                return 1
            origin = sys.argv[2]
            destination = sys.argv[3]
            departure_date = date.fromisoformat(sys.argv[4])
            show_price_history(origin, destination, departure_date)
            return 0
        elif cmd == "schedule":
            # Run scheduled price check jobs
            scheduler = Scheduler()
            if not scheduler.should_run_today():
                print(f"[dim]Scheduler not configured to run today[/dim]")
                return 0

            print(f"[bold cyan]Running scheduled price checks...[/bold cyan]")
            results = scheduler.run_all_scheduled_jobs()

            if not results:
                print("[dim]No scheduled jobs configured[/dim]")
                return 0

            print(f"\n[bold]Results:[/bold]")
            for job_name, success in results.items():
                status = "[green]✓[/green]" if success else "[red]✗[/red]"
                print(f"  {status} {job_name}")

            return 0
        elif cmd == "check":
            # Run a one-off price check
            if len(sys.argv) < 3:
                print("Usage: python -m flight_tickets.cli check <origin> <destination> [YYYY-MM-DD]")
                return 1
            origin = sys.argv[2]
            destination = sys.argv[3]
            departure_date = None
            if len(sys.argv) >= 4:
                departure_date = date.fromisoformat(sys.argv[4])

            from flight_tickets.scheduler import JobRunner

            runner = JobRunner()
            success = runner.run_price_check_job(origin, destination, departure_date)

            if success:
                print(f"[green]Price check complete for {origin} → {destination}[/green]")
            else:
                print(f"[yellow]Price check skipped or failed[/yellow]")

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
    import sys

    sys.exit(main())
