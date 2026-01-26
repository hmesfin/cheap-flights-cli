"""Tests for airport validation and lookup utilities."""

import pytest

from flight_tickets.airports import (
    COMMON_AIRPORTS,
    get_airport_by_code,
    is_valid_iata_code,
    normalize_iata_code,
    search_airports,
    suggest_airports,
    validate_airport_pair,
)
from flight_tickets.api.client import Airport


class TestIATAValidation:
    """Test IATA code validation."""

    def test_valid_codes(self):
        """Test valid IATA codes."""
        assert is_valid_iata_code("MSP") is True
        assert is_valid_iata_code("JFK") is True
        assert is_valid_iata_code("LHR") is True
        assert is_valid_iata_code("ABC") is True

    def test_invalid_codes(self):
        """Test invalid IATA codes."""
        assert is_valid_iata_code("") is False
        assert is_valid_iata_code("M") is False
        assert is_valid_iata_code("MSPX") is False
        # Note: lowercase is valid format, gets normalized to uppercase
        assert is_valid_iata_code("msp") is True
        assert is_valid_iata_code("12A") is False
        assert is_valid_iata_code("123") is False
        assert is_valid_iata_code("M-S") is False
        assert is_valid_iata_code(None) is False

    def test_normalize_valid_codes(self):
        """Test normalizing valid codes."""
        assert normalize_iata_code("msp") == "MSP"
        assert normalize_iata_code("MSP") == "MSP"
        assert normalize_iata_code(" msp ") == "MSP"
        assert normalize_iata_code("Jfk") == "JFK"

    def test_normalize_invalid_codes(self):
        """Test normalizing invalid codes returns None."""
        assert normalize_iata_code("") is None
        assert normalize_iata_code("M") is None
        assert normalize_iata_code("MSPX") is None
        assert normalize_iata_code(None) is None


class TestAirportLookup:
    """Test airport lookup functionality."""

    def test_get_known_airport(self):
        """Test looking up a known airport."""
        msp = get_airport_by_code("MSP")
        assert msp is not None
        assert msp.code == "MSP"
        assert msp.city == "Minneapolis"
        assert msp.country == "US"

    def test_get_unknown_airport(self):
        """Test looking up an unknown airport."""
        unknown = get_airport_by_code("XYZ")
        assert unknown is None

    def test_get_case_insensitive(self):
        """Test lookup is case-insensitive."""
        assert get_airport_by_code("msp") is not None
        assert get_airport_by_code("Msp") is not None
        assert get_airport_by_code("MSP") is not None

    def test_common_airports_has_expected(self):
        """Test common airport database has expected entries."""
        expected = ["MSP", "JFK", "LAX", "LHR", "CDG", "NRT", "SYD"]
        for code in expected:
            assert code in COMMON_AIRPORTS
            airport = COMMON_AIRPORTS[code]
            assert airport.code == code


class TestAirportSearch:
    """Test airport search functionality."""

    def test_search_by_code(self):
        """Test searching by exact airport code."""
        results = search_airports("MSP")
        assert len(results) >= 1
        assert results[0].code == "MSP"

    def test_search_by_city(self):
        """Test searching by city name."""
        results = search_airports("Minneapolis")
        assert len(results) >= 1
        assert any(a.code == "MSP" for a in results)

    def test_search_by_name(self):
        """Test searching by airport name."""
        results = search_airports("O'Hare")
        assert len(results) >= 1
        assert any(a.code == "ORD" for a in results)

    def test_search_case_insensitive(self):
        """Test search is case-insensitive."""
        assert len(search_airports("minneapolis")) > 0
        assert len(search_airports("MINNEAPOLIS")) > 0
        assert len(search_airports("Minneapolis")) > 0

    def test_search_empty_query(self):
        """Test search with empty query."""
        assert search_airports("") == []
        assert search_airports("   ") == []

    def test_search_limit(self):
        """Test search result limit."""
        # "International" should match many airports
        results = search_airports("International", limit=3)
        assert len(results) <= 3

    def test_search_partial_match(self):
        """Test partial matching in results."""
        results = search_airports("York")
        assert any(a.code == "JFK" for a in results or a.city == "New York" for a in results)


class TestSuggestAirports:
    """Test airport suggestions for user input."""

    def test_suggest_by_code(self):
        """Test suggestions by airport code."""
        suggestions = suggest_airports("MSP")
        assert len(suggestions) >= 1
        assert "MSP" in suggestions[0]

    def test_suggest_by_city(self):
        """Test suggestions by city."""
        suggestions = suggest_airports("Chicago")
        assert any("ORD" in s for s in suggestions)

    def test_suggest_limit(self):
        """Test suggestion limit."""
        suggestions = suggest_airports("International", limit=3)
        assert len(suggestions) <= 3

    def test_suggest_format(self):
        """Test suggestion format."""
        suggestions = suggest_airports("MSP")
        assert all(" - " in s for s in suggestions)


class TestValidateAirportPair:
    """Test airport pair validation."""

    def test_valid_pair(self):
        """Test valid airport pair."""
        valid, error = validate_airport_pair("MSP", "JFK")
        assert valid is True
        assert error == ""

    def test_case_insensitive(self):
        """Test validation is case-insensitive."""
        valid, error = validate_airport_pair("msp", "jfk")
        assert valid is True
        assert error == ""

    def test_missing_origin(self):
        """Test missing origin."""
        valid, error = validate_airport_pair("", "JFK")
        assert valid is False
        assert "required" in error.lower()

    def test_missing_destination(self):
        """Test missing destination."""
        valid, error = validate_airport_pair("MSP", "")
        assert valid is False
        assert "required" in error.lower()

    def test_invalid_origin(self):
        """Test invalid origin code."""
        valid, error = validate_airport_pair("XXXX", "JFK")
        assert valid is False
        assert "origin" in error.lower()

    def test_invalid_destination(self):
        """Test invalid destination code."""
        valid, error = validate_airport_pair("MSP", "1234")
        assert valid is False
        assert "destination" in error.lower()

    def test_same_origin_destination(self):
        """Test origin and destination cannot be the same."""
        valid, error = validate_airport_pair("MSP", "MSP")
        assert valid is False
        assert "same" in error.lower()

    def test_whitespace_handling(self):
        """Test whitespace is handled correctly."""
        valid, error = validate_airport_pair(" MSP ", " JFK ")
        assert valid is True
        assert error == ""
