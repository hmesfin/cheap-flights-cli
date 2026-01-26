"""Tests for SerpApi Google Flights client."""

import json
from datetime import date

import pytest
from httpx import Response

from flight_tickets.api.serpapi import SerpApiClient


@pytest.fixture
def serpapi_client():
    """Create a SerpApi client with test API key."""
    return SerpApiClient(api_key="test_key")


@pytest.fixture
def sample_serpapi_response():
    """Sample SerpApi Google Flights response."""
    return {
        "search_metadata": {
            "id": "test123",
            "status": "Success",
        },
        "best_flights": [
            {
                "flights": [
                    {
                        "departure_airport": {
                            "name": "Minneapolis-St Paul International",
                            "id": "MSP",
                            "time": "2025-02-24 06:00",
                        },
                        "arrival_airport": {
                            "name": "John F Kennedy International",
                            "id": "JFK",
                            "time": "2025-02-24 10:15",
                        },
                        "duration": 255,
                        "airplane": "Boeing 737-800",
                        "airline": "Delta",
                        "flight_number": "DL 1234",
                    }
                ],
                "layovers": [],
                "total_duration": 255,
                "price": 15600,  # $156.00 in cents
            },
            {
                "flights": [
                    {
                        "departure_airport": {
                            "name": "Minneapolis-St Paul International",
                            "id": "MSP",
                            "time": "2025-02-24 08:30",
                        },
                        "arrival_airport": {
                            "name": "O'Hare International",
                            "id": "ORD",
                            "time": "2025-02-24 10:00",
                        },
                        "duration": 90,
                        "airline": "United",
                        "flight_number": "UA 567",
                    },
                    {
                        "departure_airport": {
                            "name": "O'Hare International",
                            "id": "ORD",
                            "time": "2025-02-24 12:30",
                        },
                        "arrival_airport": {
                            "name": "John F Kennedy International",
                            "id": "JFK",
                            "time": "2025-02-24 15:45",
                        },
                        "duration": 135,
                        "airline": "United",
                        "flight_number": "UA 890",
                    },
                ],
                "layovers": [
                    {
                        "duration": 150,
                        "name": "O'Hare International",
                        "id": "ORD",
                    }
                ],
                "total_duration": 375,
                "price": 18900,  # $189.00 in cents
            },
        ],
        "other_flights": [
            {
                "flights": [
                    {
                        "departure_airport": {
                            "name": "Minneapolis-St Paul International",
                            "id": "MSP",
                            "time": "2025-02-24 14:00",
                        },
                        "arrival_airport": {
                            "name": "John F Kennedy International",
                            "id": "JFK",
                            "time": "2025-02-24 17:20",
                        },
                        "duration": 200,
                        "airline": "American",
                        "flight_number": "AA 456",
                    }
                ],
                "layovers": [],
                "total_duration": 200,
                "price": 17500,  # $175.00 in cents
            }
        ],
    }


@pytest.mark.asyncio
class TestSerpApiClient:
    """Test SerpApiClient functionality."""

    async def test_search_flights_one_way(
        self, serpapi_client, sample_serpapi_response, mocker
    ):
        """Test one-way flight search."""
        mock_get = mocker.patch("httpx.AsyncClient.get")

        # Create mock response
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = sample_serpapi_response
        mock_response.raise_for_status = mocker.Mock()

        mock_get.return_value = mock_response

        results = await serpapi_client.search_flights(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
        )

        assert len(results) == 3
        # Results should be sorted by price
        assert results[0].price_cents == 15600
        assert results[1].price_cents == 17500
        assert results[2].price_cents == 18900

        # Check first result (direct flight)
        assert results[0].airline == "Delta"
        assert results[0].stops == 0
        assert results[0].duration_minutes == 255
        assert results[0].origin == "MSP"
        assert results[0].destination == "JFK"
        assert results[0].departure_time == "2025-02-24 06:00"
        assert results[0].arrival_time == "2025-02-24 10:15"

        # Check second result (1 stop)
        assert results[1].airline == "American"
        assert results[1].stops == 0
        assert results[1].duration_minutes == 200

    async def test_search_flights_round_trip(
        self, serpapi_client, sample_serpapi_response, mocker
    ):
        """Test round-trip flight search."""
        mock_get = mocker.patch("httpx.AsyncClient.get")

        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = sample_serpapi_response
        mock_response.raise_for_status = mocker.Mock()

        mock_get.return_value = mock_response

        results = await serpapi_client.search_flights(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
            return_date=date(2025, 3, 3),
        )

        assert len(results) == 3

    async def test_search_flights_max_stops(self, serpapi_client, mocker):
        """Test flight search with max_stops filter."""
        mock_get = mocker.patch("httpx.AsyncClient.get")

        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"best_flights": [], "other_flights": []}
        mock_response.raise_for_status = mocker.Mock()

        mock_get.return_value = mock_response

        # Test nonstop only
        await serpapi_client.search_flights(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
            max_stops=0,
        )

        call_args = mock_get.call_args
        params = call_args[1]["params"]
        assert params["stops"] == "1"  # SerpApi: 1 = nonstop

        # Test 1 stop max
        await serpapi_client.search_flights(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
            max_stops=1,
        )

        call_args = mock_get.call_args
        params = call_args[1]["params"]
        assert params["stops"] == "2"  # SerpApi: 2 = 1 stop or fewer

    async def test_search_flights_empty_response(
        self, serpapi_client, mocker
    ):
        """Test handling of empty response."""
        mock_get = mocker.patch("httpx.AsyncClient.get")

        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}
        mock_response.raise_for_status = mocker.Mock()

        mock_get.return_value = mock_response

        results = await serpapi_client.search_flights(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 2, 24),
        )

        assert results == []

    async def test_search_flights_api_error(
        self, serpapi_client, sample_serpapi_response, mocker
    ):
        """Test handling of API rate limit errors."""
        import httpx
        from flight_tickets.exceptions import RateLimitError

        mock_get = mocker.patch("httpx.AsyncClient.get")

        # Create a proper HTTPStatusError mock
        request = mocker.Mock()
        request.url = "https://serpapi.com/search"

        response = mocker.Mock(spec=Response)
        response.status_code = 429
        response.text = "Rate limit exceeded"
        response.headers = {}  # Add headers for exception handling

        error = httpx.HTTPStatusError(
            "429 Client Error", request=request, response=response
        )

        mock_get.return_value = response
        response.raise_for_status.side_effect = error

        # Should raise RateLimitError for 429 status
        with pytest.raises(RateLimitError):
            await serpapi_client.search_flights(
                origin="MSP",
                destination="JFK",
                departure_date=date(2025, 2, 24),
            )

    async def test_autocomplete_airport(self, serpapi_client):
        """Test airport autocomplete (not supported)."""
        results = await serpapi_client.autocomplete_airport("MSP")
        assert results == []

    def test_name(self, serpapi_client):
        """Test provider name."""
        assert serpapi_client.name == "serpapi"

    async def test_check_health_success(
        self, serpapi_client, sample_serpapi_response, mocker
    ):
        """Test health check success."""
        mock_get = mocker.patch("httpx.AsyncClient.get")

        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = sample_serpapi_response
        mock_response.raise_for_status = mocker.Mock()

        mock_get.return_value = mock_response

        result = await serpapi_client.check_health()
        assert result is True

    async def test_check_health_failure(self, serpapi_client, mocker):
        """Test health check failure."""
        mock_get = mocker.patch("httpx.AsyncClient.get")

        mock_get.side_effect = Exception("Connection error")

        result = await serpapi_client.check_health()
        assert result is False

    async def test_exponential_backoff_retry(
        self, serpapi_client, mocker
    ):
        """Test exponential backoff on retry for server errors."""
        import httpx

        mock_get = mocker.patch("httpx.AsyncClient.get")
        mock_sleep = mocker.patch("flight_tickets.api.serpapi._async_sleep")

        # Create proper HTTPStatusError for first call (503 triggers retry)
        request = mocker.Mock()
        request.url = "https://serpapi.com/search"

        response_fail = mocker.Mock(spec=Response)
        response_fail.status_code = 503  # Service Unavailable - triggers retry
        response_fail.text = "Service unavailable"
        response_fail.headers = {}

        error = httpx.HTTPStatusError(
            "503 Server Error", request=request, response=response_fail
        )

        response_success = mocker.Mock(spec=Response)
        response_success.status_code = 200
        response_success.json.return_value = {
            "best_flights": [],
            "other_flights": [],
        }
        response_success.raise_for_status = mocker.Mock()

        # First call fails with 503, second succeeds
        mock_get.side_effect = [
            error,
            response_success,
        ]

        # Call _request directly - should succeed after retry
        result = await serpapi_client._request({
            "departure_id": "MSP",
            "arrival_id": "JFK",
            "outbound_date": "2025-02-24",
            "type": "2",
        })

        # Should have gotten the success response
        assert result == {"best_flights": [], "other_flights": []}
        # Should have called get twice (initial + retry)
        assert mock_get.call_count == 2
        # Should have slept with exponential backoff once
        assert mock_sleep.call_count == 1

    async def test_parse_duration_minutes(self):
        """Test duration parsing helper."""
        from flight_tickets.api.serpapi import _parse_duration_minutes

        assert _parse_duration_minutes(255) == 255
        assert _parse_duration_minutes("255") == 255
        assert _parse_duration_minutes(None) is None
        assert _parse_duration_minutes("invalid") is None
