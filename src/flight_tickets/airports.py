"""Airport validation and lookup utilities."""

import logging
import re
from typing import Final

from flight_tickets.api.client import Airport

logger = logging.getLogger(__name__)

# IATA airport codes are exactly 3 uppercase letters
IATA_CODE_PATTERN: Final = re.compile(r"^[A-Z]{3}$")

# Common US airports with codes for validation/autocomplete
# In production, this could be loaded from a file or API
COMMON_AIRPORTS: Final[dict[str, Airport]] = {
    # Major hubs
    "ATL": Airport("ATL", "Hartsfield-Jackson Atlanta International", "Atlanta", "US"),
    "LAX": Airport("LAX", "Los Angeles International", "Los Angeles", "US"),
    "ORD": Airport("ORD", "O'Hare International", "Chicago", "US"),
    "DFW": Airport("DFW", "Dallas/Fort Worth International", "Dallas", "US"),
    "DEN": Airport("DEN", "Denver International", "Denver", "US"),
    "JFK": Airport("JFK", "John F Kennedy International", "New York", "US"),
    "SFO": Airport("SFO", "San Francisco International", "San Francisco", "US"),
    "SEA": Airport("SEA", "Seattle-Tacoma International", "Seattle", "US"),
    "MIA": Airport("MIA", "Miami International", "Miami", "US"),
    "EWR": Airport("EWR", "Newark Liberty International", "Newark", "US"),
    # Minnesota/Wisconsin
    "MSP": Airport("MSP", "Minneapolis-Saint Paul International", "Minneapolis", "US"),
    "DLH": Airport("DLH", "Duluth International", "Duluth", "US"),
    "RST": Airport("RST", "Rochester International", "Rochester", "US"),
    # East Coast
    "BOS": Airport("BOS", "Logan International", "Boston", "US"),
    "LGA": Airport("LGA", "LaGuardia", "New York", "US"),
    "PHL": Airport("PHL", "Philadelphia International", "Philadelphia", "US"),
    "DCA": Airport("DCA", "Ronald Reagan Washington National", "Washington", "US"),
    "IAD": Airport("IAD", "Washington Dulles International", "Washington", "US"),
    "CLT": Airport("CLT", "Charlotte Douglas International", "Charlotte", "US"),
    # West Coast
    "PDX": Airport("PDX", "Portland International", "Portland", "US"),
    "PHX": Airport("PHX", "Phoenix Sky Harbor", "Phoenix", "US"),
    "SAN": Airport("SAN", "San Diego International", "San Diego", "US"),
    "SLC": Airport("SLC", "Salt Lake City International", "Salt Lake City", "US"),
    # Midwest
    "DTW": Airport("DTW", "Detroit Metropolitan", "Detroit", "US"),
    "MKE": Airport("MKE", "General Mitchell International", "Milwaukee", "US"),
    "CLE": Airport("CLE", "Cleveland Hopkins International", "Cleveland", "US"),
    "STL": Airport("STL", "St Louis Lambert International", "St Louis", "US"),
    "MCI": Airport("MCI", "Kansas City International", "Kansas City", "US"),
    "IND": Airport("IND", "Indianapolis International", "Indianapolis", "US"),
    # South
    "IAH": Airport("IAH", "George Bush Intercontinental", "Houston", "US"),
    "HOU": Airport("HOU", "William P Hobby", "Houston", "US"),
    "MSY": Airport("MSY", "Louis Armstrong New Orleans International", "New Orleans", "US"),
    "BNA": Airport("BNA", "Nashville International", "Nashville", "US"),
    # International
    "LHR": Airport("LHR", "Heathrow", "London", "GB"),
    "CDG": Airport("CDG", "Charles de Gaulle", "Paris", "FR"),
    "FRA": Airport("FRA", "Frankfurt Airport", "Frankfurt", "DE"),
    "AMS": Airport("AMS", "Schiphol", "Amsterdam", "NL"),
    "MAD": Airport("MAD", "Adolfo Suarez-Barajas", "Madrid", "ES"),
    "FCO": Airport("FCO", "Leonardo da Vinci-Fiumicino", "Rome", "IT"),
    "MUC": Airport("MUC", "Munich Airport", "Munich", "DE"),
    "BCN": Airport("BCN", "El Prat", "Barcelona", "ES"),
    "ZRH": Airport("ZRH", "Zurich Airport", "Zurich", "CH"),
    "VIE": Airport("VIE", "Vienna International", "Vienna", "AT"),
    "IST": Airport("IST", "Istanbul Airport", "Istanbul", "TR"),
    "NRT": Airport("NRT", "Narita International", "Tokyo", "JP"),
    "HND": Airport("HND", "Haneda Airport", "Tokyo", "JP"),
    "KIX": Airport("KIX", "Kansai International", "Osaka", "JP"),
    "ICN": Airport("ICN", "Incheon International", "Seoul", "KR"),
    "PEK": Airport("PEK", "Beijing Capital International", "Beijing", "CN"),
    "PVG": Airport("PVG", "Shanghai Pudong International", "Shanghai", "CN"),
    "HKG": Airport("HKG", "Hong Kong International", "Hong Kong", "HK"),
    "SIN": Airport("SIN", "Singapore Changi", "Singapore", "SG"),
    "SYD": Airport("SYD", "Sydney Kingsford Smith", "Sydney", "AU"),
    "MEX": Airport("MEX", "Mexico City International", "Mexico City", "MX"),
    "GRU": Airport("GRU", "Sao Paulo-Guarulhos", "Sao Paulo", "BR"),
    "EZE": Airport("EZE", "Ministro Pistarini", "Buenos Aires", "AR"),
    "YYZ": Airport("YYZ", "Toronto Pearson", "Toronto", "CA"),
    "YVR": Airport("YVR", "Vancouver International", "Vancouver", "CA"),
    "YUL": Airport("YUL", "Montreal-Trudeau", "Montreal", "CA"),
    "YOW": Airport("YOW", "Ottawa Macdonald-Cartier", "Ottawa", "CA"),
    "YEG": Airport("YEG", "Edmonton International", "Edmonton", "CA"),
    "Yyc": Airport("YYC", "Calgary International", "Calgary", "CA"),
}


def is_valid_iata_code(code: str) -> bool:
    """Check if a string is a valid IATA airport code.

    Args:
        code: String to validate.

    Returns:
        True if valid IATA code format, False otherwise.
    """
    if not code:
        return False
    return bool(IATA_CODE_PATTERN.match(code.upper()))


def normalize_iata_code(code: str) -> str | None:
    """Normalize an IATA airport code to uppercase.

    Args:
        code: Airport code to normalize.

    Returns:
        Uppercase IATA code or None if invalid format.
    """
    if not code:
        return None
    code = code.upper().strip()
    if is_valid_iata_code(code):
        return code
    return None


def get_airport_by_code(code: str) -> Airport | None:
    """Look up an airport by IATA code.

    Args:
        code: IATA airport code.

    Returns:
        Airport info if found, None otherwise.
    """
    normalized = normalize_iata_code(code)
    if not normalized:
        return None
    return COMMON_AIRPORTS.get(normalized)


def search_airports(query: str, limit: int = 10) -> list[Airport]:
    """Search for airports by code, city, or name.

    Args:
        query: Search query (airport code, city name, or airport name).
        limit: Maximum results to return.

    Returns:
        List of matching airports.
    """
    if not query or not query.strip():
        return []

    query = query.strip().upper()
    results = []

    # Exact code match first
    if airport := COMMON_AIRPORTS.get(query):
        results.append(airport)
        if len(results) >= limit:
            return results

    # Search by city and name
    query_lower = query.lower()
    for code, airport in COMMON_AIRPORTS.items():
        if code == query:
            continue  # Already added
        if (
            query_lower in code.lower()
            or (airport.city and query_lower in airport.city.lower())
            or (airport.name and query_lower in airport.name.lower())
        ):
            results.append(airport)
            if len(results) >= limit:
                break

    return results


def validate_airport_pair(origin: str, destination: str) -> tuple[bool, str]:
    """Validate a pair of airport codes.

    Args:
        origin: Origin airport code.
        destination: Destination airport code.

    Returns:
        Tuple of (is_valid, error_message).
    """
    if not origin:
        return False, "Origin airport code is required"

    if not destination:
        return False, "Destination airport code is required"

    origin_normalized = normalize_iata_code(origin)
    if not origin_normalized:
        return False, f"Invalid origin airport code: '{origin}'. Must be 3 letters (e.g., MSP, JFK)."

    dest_normalized = normalize_iata_code(destination)
    if not dest_normalized:
        return False, f"Invalid destination airport code: '{destination}'. Must be 3 letters (e.g., MSP, JFK)."

    if origin_normalized == dest_normalized:
        return False, "Origin and destination cannot be the same"

    return True, ""


def suggest_airports(query: str, limit: int = 5) -> list[str]:
    """Get airport code suggestions for a query.

    Args:
        query: Search query.
        limit: Maximum suggestions.

    Returns:
        List of formatted suggestions like "MSP - Minneapolis".
    """
    airports = search_airports(query, limit)
    return [f"{a.code} - {a.city}" for a in airports]
