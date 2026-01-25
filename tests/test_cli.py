"""Tests for CLI module."""


from flight_tickets.cli import main
from flight_tickets.config import get_settings


class TestCLI:
    """Tests for CLI functionality."""

    def test_main_with_valid_credentials(self, monkeypatch, capsys):
        """Test main with valid credentials."""
        # Clear cache and set fresh env vars
        get_settings.cache_clear()
        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
        monkeypatch.setenv("AMADEUS_CLIENT_ID", "test_id")
        monkeypatch.setenv("AMADEUS_CLIENT_SECRET", "test_secret")

        result = main()

        captured = capsys.readouterr()
        assert result == 0
        assert "Flight Ticket Finder" in captured.out
        assert "Configuration loaded successfully" in captured.out
        assert "API Provider: amadeus" in captured.out

    def test_main_with_invalid_credentials(self, monkeypatch, capsys):
        """Test main with invalid credentials exits with error."""
        # Clear cache and set invalid env vars
        get_settings.cache_clear()
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET"]:
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
        # Don't set credentials

        result = main()

        captured = capsys.readouterr()
        assert result == 1
        assert "Configuration errors" in captured.err

    def test_main_shows_default_origin(self, monkeypatch, capsys):
        """Test main shows default origin."""
        get_settings.cache_clear()
        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
        monkeypatch.setenv("AMADEUS_CLIENT_ID", "test_id")
        monkeypatch.setenv("AMADEUS_CLIENT_SECRET", "test_secret")

        main()
        captured = capsys.readouterr()
        assert "Default Origin: MSP" in captured.out
