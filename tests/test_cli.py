"""Tests for CLI module."""

from unittest.mock import MagicMock, patch

from flight_tickets.cli import main
from flight_tickets.config import get_settings
from flight_tickets.prompts import PromptResult


class TestCLI:
    """Tests for CLI functionality."""

    def test_main_with_valid_credentials(self, monkeypatch, capsys):
        """Test main with valid credentials."""
        # Clear cache and set fresh env vars
        get_settings.cache_clear()
        monkeypatch.setenv("FLIGHT_API_PROVIDER", "serpapi")
        monkeypatch.setenv("SERPAPI_API_KEY", "test_key")

        # Mock interactive search to avoid user input
        with patch(
            "flight_tickets.cli.interactive_search",
            new=MagicMock(),
        ):
            result = main()

        captured = capsys.readouterr()
        assert result == 0
        assert "Flight Ticket Finder" in captured.out
        assert "API Provider: serpapi" in captured.out
        assert "Default Origin: MSP" in captured.out

    def test_main_with_invalid_credentials(self, monkeypatch, capsys):
        """Test main with invalid credentials exits with error."""
        # Clear cache and set invalid env vars
        get_settings.cache_clear()
        for key in ["FLIGHT_API_PROVIDER", "SERPAPI_API_KEY"]:
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setenv("FLIGHT_API_PROVIDER", "serpapi")
        # Don't set API key

        result = main()

        captured = capsys.readouterr()
        assert result == 1
        assert "Configuration errors" in captured.out

    def test_main_shows_default_origin(self, monkeypatch, capsys):
        """Test main shows default origin."""
        get_settings.cache_clear()
        monkeypatch.setenv("FLIGHT_API_PROVIDER", "serpapi")
        monkeypatch.setenv("SERPAPI_API_KEY", "test_key")

        with patch(
            "flight_tickets.cli.interactive_search",
            new=MagicMock(),
        ):
            main()

        captured = capsys.readouterr()
        assert "Default Origin: MSP" in captured.out
