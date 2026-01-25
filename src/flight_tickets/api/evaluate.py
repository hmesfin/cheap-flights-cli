"""Evaluate and compare flight APIs for MSP coverage."""

import asyncio
import logging
import os
from datetime import date, datetime, timedelta

from flight_tickets.api.amadeus import AmadeusClient

logging.basicConfig(level=logging.INFO)


async def evaluate_amadeus(client_id: str, client_secret: str) -> dict:
    """Evaluate Amadeus API.

    Args:
        client_id: API client ID.
        client_secret: API client secret.

    Returns:
        Evaluation results dict.
    """
    print("\n=== Evaluating Amadeus API ===")

    client = AmadeusClient(client_id, client_secret)

    # Health check
    print("Checking API health...")
    is_healthy = await client.check_health()
    print(f"  Health: {'✓ OK' if is_healthy else '✗ FAILED'}")

    if not is_healthy:
        return {"name": "amadeus", "healthy": False, "error": "Authentication failed"}

    results = {
        "name": "amadeus",
        "healthy": True,
        "tests": [],
    }

    # Test 1: Airport autocomplete for MSP
    print("\nTest 1: Airport autocomplete for MSP")
    try:
        airports = await client.autocomplete_airport("MSP")
        print(f"  Found {len(airports)} airports")
        for airport in airports[:3]:
            print(f"    - {airport.code}: {airport.name} ({airport.city}, {airport.country})")
        results["tests"].append({"test": "autocomplete", "passed": True, "count": len(airports)})
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        results["tests"].append({"test": "autocomplete", "passed": False, "error": str(e)})

    # Test 2: MSP to popular destinations
    print("\nTest 2: MSP to popular destinations (one-way)")
    destinations = ["JFK", "LHR", "CDG", "LAX", "HND"]

    for dest in destinations:
        try:
            dep_date = date.today() + timedelta(days=30)
            flights = await client.search_flights("MSP", dest, dep_date)
            print(f"  MSP -> {dest}: {len(flights)} offers")
            if flights:
                cheapest = flights[0]
                print(f"    Cheapest: ${cheapest.price_cents / 100:.2f} via {cheapest.airline}, "
                      f"{cheapest.stops} stops, {cheapest.duration_minutes // 60}h {cheapest.duration_minutes % 60}m")
                results["tests"].append({
                    "test": f"search_MSP_{dest}",
                    "passed": True,
                    "count": len(flights),
                    "cheapest_cents": cheapest.price_cents,
                })
            else:
                print(f"    No flights found")
                results["tests"].append({
                    "test": f"search_MSP_{dest}",
                    "passed": True,
                    "count": 0,
                })
        except Exception as e:
            print(f"  ✗ FAILED: {e}")
            results["tests"].append({"test": f"search_MSP_{dest}", "passed": False, "error": str(e)})

    # Test 3: Round-trip search
    print("\nTest 3: Round-trip MSP -> JFK")
    try:
        dep_date = date.today() + timedelta(days=30)
        ret_date = dep_date + timedelta(days=7)
        flights = await client.search_flights("MSP", "JFK", dep_date, ret_date)
        print(f"  Found {len(flights)} round-trip offers")
        if flights:
            cheapest = flights[0]
            print(f"    Cheapest: ${cheapest.price_cents / 100:.2f}")
            results["tests"].append({
                "test": "round_trip_MSP_JFK",
                "passed": True,
                "count": len(flights),
                "cheapest_cents": cheapest.price_cents,
            })
        else:
            print("    No flights found")
            results["tests"].append({"test": "round_trip_MSP_JFK", "passed": True, "count": 0})
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        results["tests"].append({"test": "round_trip_MSP_JFK", "passed": False, "error": str(e)})

    return results


async def main() -> None:
    """Run API evaluation."""
    # Test Amadeus
    amadeus_id = os.getenv("AMADEUS_CLIENT_ID")
    amadeus_secret = os.getenv("AMADEUS_CLIENT_SECRET")

    if amadeus_id and amadeus_secret != "your_client_id_here":
        amadeus_results = await evaluate_amadeus(amadeus_id, amadeus_secret)

        print("\n=== Amadeus Summary ===")
        passed = sum(1 for t in amadeus_results["tests"] if t.get("passed", False))
        total = len(amadeus_results["tests"])
        print(f"Tests passed: {passed}/{total}")

        # Check if MSP searches work well
        msp_tests = [t for t in amadeus_results["tests"] if t.get("test", "").startswith("search_MSP")]
        if msp_tests:
            avg_results = sum(t.get("count", 0) for t in msp_tests) / len(msp_tests)
            print(f"Average results per MSP search: {avg_results:.1f}")
    else:
        print("\nNo Amadeus credentials configured - skipping")


if __name__ == "__main__":
    asyncio.run(main())
