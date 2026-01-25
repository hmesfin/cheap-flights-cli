"""Tests for configuration management."""


import pytest

from flight_tickets.config import Config, Settings, get_config, get_settings, validate_secrets


class TestSettings:
    """Tests for Settings class."""

    def test_load_settings_from_env(self, mock_env_vars, monkeypatch):
        """Test loading settings from environment variables."""
        # Clear any existing env vars that might interfere
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET",
                    "KIWI_API_KEY", "DUFFEL_API_KEY", "SERPAPI_API_KEY", "LOG_LEVEL"]:
            monkeypatch.delenv(key, raising=False)

        # Set fresh env vars
        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
        monkeypatch.setenv("AMADEUS_CLIENT_ID", "test_client_id")
        monkeypatch.setenv("AMADEUS_CLIENT_SECRET", "test_client_secret")
        monkeypatch.setenv("LOG_LEVEL", "INFO")

        settings = Settings()
        assert settings.api_provider == "amadeus"
        assert settings.amadeus_client_id == "test_client_id"
        assert settings.amadeus_client_secret == "test_client_secret"
        assert settings.log_level == "INFO"

    def test_missing_api_credentials_raises_error(self, monkeypatch):
        """Test that missing API credentials raise ValidationError."""
        # Clear all API credentials
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET",
                    "KIWI_API_KEY", "DUFFEL_API_KEY", "SERPAPI_API_KEY", "LOG_LEVEL"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")

        with pytest.raises(ValueError) as exc_info:
            Settings()

        assert "AMADEUS_CLIENT_ID" in str(exc_info.value)
        assert "AMADEUS_CLIENT_SECRET" in str(exc_info.value)

    def test_kiwi_credentials_required_when_kiwi_selected(self, monkeypatch):
        """Test that Kiwi credentials are required when Kiwi is selected."""
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET",
                    "KIWI_API_KEY", "DUFFEL_API_KEY", "SERPAPI_API_KEY"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "kiwi")
        monkeypatch.setenv("KIWI_API_KEY", "test_key")

        settings = Settings()
        assert settings.api_provider == "kiwi"
        assert settings.kiwi_api_key == "test_key"

    def test_duffel_credentials_required_when_duffel_selected(self, monkeypatch):
        """Test that Duffel credentials are required when Duffel is selected."""
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET",
                    "KIWI_API_KEY", "DUFFEL_API_KEY", "SERPAPI_API_KEY"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "duffel")
        monkeypatch.setenv("DUFFEL_API_KEY", "test_key")

        settings = Settings()
        assert settings.api_provider == "duffel"
        assert settings.duffel_api_key == "test_key"

    def test_serpapi_credentials_required_when_serpapi_selected(self, monkeypatch):
        """Test that SerpAPI credentials are required when SerpAPI is selected."""
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET",
                    "KIWI_API_KEY", "DUFFEL_API_KEY", "SERPAPI_API_KEY"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "serpapi")
        monkeypatch.setenv("SERPAPI_API_KEY", "test_key")

        settings = Settings()
        assert settings.api_provider == "serpapi"
        assert settings.serpapi_api_key == "test_key"

    def test_kiwi_missing_credentials_raises_error(self, monkeypatch):
        """Test that missing Kiwi credentials raise ValueError."""
        for key in ["FLIGHT_API_PROVIDER", "KIWI_API_KEY"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "kiwi")
        # Don't set KIWI_API_KEY

        with pytest.raises(ValueError) as exc_info:
            Settings()

        assert "KIWI_API_KEY" in str(exc_info.value)

    def test_duffel_missing_credentials_raises_error(self, monkeypatch):
        """Test that missing Duffel credentials raise ValueError."""
        for key in ["FLIGHT_API_PROVIDER", "DUFFEL_API_KEY"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "duffel")
        # Don't set DUFFEL_API_KEY

        with pytest.raises(ValueError) as exc_info:
            Settings()

        assert "DUFFEL_API_KEY" in str(exc_info.value)

    def test_serpapi_missing_credentials_raises_error(self, monkeypatch):
        """Test that missing SerpAPI credentials raise ValueError."""
        for key in ["FLIGHT_API_PROVIDER", "SERPAPI_API_KEY"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "serpapi")
        # Don't set SERPAPI_API_KEY

        with pytest.raises(ValueError) as exc_info:
            Settings()

        assert "SERPAPI_API_KEY" in str(exc_info.value)

    def test_default_values(self, monkeypatch):
        """Test default values for optional settings."""
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET",
                    "LOG_LEVEL", "DEFAULT_ORIGIN"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
        monkeypatch.setenv("AMADEUS_CLIENT_ID", "test_id")
        monkeypatch.setenv("AMADEUS_CLIENT_SECRET", "test_secret")

        settings = Settings()
        assert settings.log_level == "INFO"
        assert settings.default_origin == "MSP"


class TestConfig:
    """Tests for Config class."""

    def test_load_config_from_file(self, temp_config_file):
        """Test loading configuration from TOML file."""
        config = Config.from_file(temp_config_file)
        assert config.app.default_origin == "MSP"
        assert config.app.flexible_days == 3
        assert config.app.max_stops == 2
        assert config.app.layover_limit_minutes == 300

    def test_database_config(self, temp_config_file):
        """Test database configuration."""
        config = Config.from_file(temp_config_file)
        assert config.database.path == "/data/test.db"
        assert config.database.timeout_seconds == 30

    def test_api_config(self, temp_config_file):
        """Test API configuration."""
        config = Config.from_file(temp_config_file)
        assert config.api.timeout_seconds == 10
        assert config.api.max_retries == 3
        assert config.api.retry_delay_seconds == 1
        assert config.api.cache_ttl_seconds == 3600

    def test_scheduler_config(self, temp_config_file):
        """Test scheduler configuration."""
        config = Config.from_file(temp_config_file)
        assert config.scheduler.enabled is True
        assert config.scheduler.days_of_week == ["tuesday", "wednesday"]
        assert config.scheduler.hour == 8
        assert config.scheduler.minute == 0

    def test_output_config(self, temp_config_file):
        """Test output configuration."""
        config = Config.from_file(temp_config_file)
        assert config.output.table_format == "simple"
        assert config.output.show_currency == "USD"

    def test_get_config_singleton(self, temp_config_file, monkeypatch):
        """Test that get_config returns a singleton instance."""
        monkeypatch.setenv("CONFIG_PATH", str(temp_config_file))
        get_config.cache_clear()  # Clear cache
        config1 = get_config()
        config2 = get_config()
        assert config1 is config2

    def test_config_from_existing_file(self, tmp_path):
        """Test Config.from_file finds config.toml in current directory."""
        config_content = """
[app]
default_origin = "NYC"

[database]
path = "/data/custom.db"
"""
        config_file = tmp_path / "config.toml"
        config_file.write_text(config_content)

        # Change to the temp directory
        import os
        original_cwd = os.getcwd()
        try:
            os.chdir(tmp_path)
            config = Config.from_file("config.toml")
            assert config.app.default_origin == "NYC"
            assert config.database.path == "/data/custom.db"
        finally:
            os.chdir(original_cwd)


class TestSecretsValidation:
    """Tests for secrets validation."""

    def test_validate_secrets_with_valid_credentials(self, monkeypatch):
        """Test validate_secrets returns empty list with valid credentials."""
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
        monkeypatch.setenv("AMADEUS_CLIENT_ID", "test_id")
        monkeypatch.setenv("AMADEUS_CLIENT_SECRET", "test_secret")

        get_settings.cache_clear()
        errors = validate_secrets()
        assert errors == []

    def test_validate_secrets_with_invalid_credentials(self, monkeypatch):
        """Test validate_secrets returns errors with invalid credentials."""
        for key in ["FLIGHT_API_PROVIDER", "AMADEUS_CLIENT_ID", "AMADEUS_CLIENT_SECRET"]:
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
        # Don't set credentials

        get_settings.cache_clear()
        errors = validate_secrets()
        assert len(errors) > 0
        assert "AMADEUS_CLIENT" in errors[0]
