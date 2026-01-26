"""CLI entry point for flight tickets application."""

import asyncio
import logging
from datetime import date

from flight_tickets.api.serpapi import SerpApiClient
from flight_tickets.config import get_config, get_settings
from flight_tickets.prompts import FlightPrompts, PromptResult, print_error, print_info, print_results
from flight_tickets.search import SearchParams, search_flights

logger = logging.getLogger(__name__)


async def run_search(params: SearchParams) -> None:
    """Execute flight search and display results.

    Args:
        params: Search parameters.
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
        return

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

    # Run search (async - use asyncio.run() here)
    asyncio.run(run_search(result.params))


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

    try:
        # Run interactive search (synchronous, manages its own asyncio for search)
        interactive_search()
        return 0
    except KeyboardInterrupt:
        print("\n\n[yellow]Interrupted.[/yellow]")
        return 0
    except Exception as e:
        logger.exception("Unexpected error")
        print_error(f"An error occurred: {e}")
        return 1


if __name__ == "__main__":
    import sys

    sys.exit(main())
