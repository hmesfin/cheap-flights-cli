"""Detail view for a single search result."""

import asyncio
from typing import Any

import httpx
from questionary import confirm, text
from rich.console import Console
from rich.table import Table

from flight_tickets.api.client import FlightRoute
from flight_tickets.api.serpapi import SerpApiClient
from flight_tickets.exceptions import APIError
from flight_tickets.prompts import SearchParams

RETURN_OPTIONS_SHOWN = 3


def _fmt_minutes(minutes: int | None) -> str:
    if not minutes:
        return "-"
    return f"{minutes // 60}h {minutes % 60}m"


def _airport(info: dict[str, Any] | None) -> str:
    info = info or {}
    return f"{info.get('id', '?')} {info.get('time', '')}".strip()


def _segments_table(route: FlightRoute, title: str) -> Table:
    raw = route.raw or {}
    table = Table(title=title, title_justify="left", show_header=True)
    table.add_column("Flight", style="cyan")
    table.add_column("Depart")
    table.add_column("Arrive")
    table.add_column("Time", justify="right")
    table.add_column("Aircraft", style="dim")
    table.add_column("Legroom", style="dim")

    segments = raw.get("flights", [])
    layovers = raw.get("layovers", [])
    for i, seg in enumerate(segments):
        flags = []
        if seg.get("overnight"):
            flags.append("overnight")
        if seg.get("often_delayed_by_over_30_min"):
            flags.append("[yellow]often delayed 30m+[/yellow]")
        flight = seg.get("flight_number") or seg.get("airline", "?")
        if flags:
            flight += "\n" + ", ".join(flags)
        table.add_row(
            flight,
            _airport(seg.get("departure_airport")),
            _airport(seg.get("arrival_airport")),
            _fmt_minutes(seg.get("duration")),
            seg.get("airplane") or "-",
            seg.get("legroom") or "-",
        )
        if i < len(layovers):
            lay = layovers[i]
            note = " (overnight)" if lay.get("overnight") else ""
            table.add_row(
                f"[dim]layover{note}[/dim]",
                f"[dim]{lay.get('id', '?')}[/dim]",
                "",
                f"[dim]{_fmt_minutes(lay.get('duration'))}[/dim]",
                "",
                "",
            )
    return table


def print_route_details(route: FlightRoute, index: int, console: Console) -> None:
    """Print everything we know about one result from the outbound search."""
    raw = route.raw or {}
    dates = ""
    if route.search_departure:
        dates = f" | departs {route.search_departure}"
        if route.search_return:
            dates += f", returns {route.search_return}"

    console.print(
        f"\n[bold cyan]#{index} {route.airline}[/bold cyan]  "
        f"[green bold]${route.price_cents / 100:,.2f}[/green bold]"
        f"[dim]{' round-trip' if route.search_return else ''}{dates}[/dim]"
    )
    console.print(_segments_table(route, "Outbound"))
    console.print(f"Total travel time: {_fmt_minutes(route.duration_minutes)}")

    carbon = raw.get("carbon_emissions") or {}
    if carbon.get("this_flight"):
        diff = carbon.get("difference_percent")
        diff_str = f" ({diff:+d}% vs typical)" if isinstance(diff, int) else ""
        console.print(f"CO₂: {carbon['this_flight'] / 1000:.0f} kg{diff_str}")

    extensions = raw.get("extensions") or []
    if extensions:
        console.print(f"[dim]{'; '.join(extensions)}[/dim]")


async def _fetch_returns(
    client: SerpApiClient, params: SearchParams, route: FlightRoute
) -> list[FlightRoute]:
    return await client.get_return_flights(
        origin=params.origin,
        destination=params.destination,
        departure_date=route.search_departure or params.departure_date,
        return_date=route.search_return or params.return_date,
        departure_token=(route.raw or {})["departure_token"],
        max_stops=params.max_stops,
    )


def print_return_options(
    client: SerpApiClient, params: SearchParams, route: FlightRoute, console: Console
) -> None:
    """Fetch and show the cheapest return legs paired with this outbound flight."""
    try:
        returns = asyncio.run(_fetch_returns(client, params, route))
    except (APIError, httpx.HTTPError) as e:
        # Keep the session alive so other results can still be opened
        console.print(f"[yellow]Couldn't fetch return flights: {e}[/yellow]")
        return
    if not returns:
        console.print("[yellow]No return flights came back for this outbound.[/yellow]")
        return

    for n, ret in enumerate(returns[:RETURN_OPTIONS_SHOWN], 1):
        console.print(
            f"\n[bold]Return option {n}: {ret.airline}[/bold]  "
            f"[green]${ret.price_cents / 100:,.2f} round-trip total[/green]"
        )
        console.print(_segments_table(ret, "Return"))
    if len(returns) > RETURN_OPTIONS_SHOWN:
        console.print(f"[dim]+{len(returns) - RETURN_OPTIONS_SHOWN} more return options[/dim]")


def details_loop(
    results: list[tuple[FlightRoute, SearchParams]], client: SerpApiClient | None
) -> None:
    """Let the user open results by number until they press Enter.

    Each route carries the search it came from, so results from several
    tracked searches can share one numbered list.
    """
    console = Console()

    def _valid(value: str) -> bool | str:
        if value.strip() == "":
            return True
        if value.strip().isdecimal() and 1 <= int(value) <= len(results):
            return True
        return f"Enter a number from 1 to {len(results)}, or press Enter to finish"

    while True:
        choice = text("Show details for # (Enter to finish):", validate=_valid).ask()
        if choice is None or choice.strip() == "":
            return

        index = int(choice)
        route, params = results[index - 1]
        print_route_details(route, index, console)

        if client and params.return_date and (route.raw or {}).get("departure_token"):
            want = confirm(
                "Look up return flights for this one? (uses 1 API call)",
                default=False,
            ).ask()
            if want:
                print_return_options(client, params, route, console)
