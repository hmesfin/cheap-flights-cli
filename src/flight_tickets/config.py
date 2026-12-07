"""Configuration management for flight tickets application."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from tomli import load


def app_home() -> Path:
    """Folder holding .env, config.toml and the database.

    FLIGHTS_HOME overrides it; otherwise $XDG_CONFIG_HOME/cheap-flights
    (~/.config/cheap-flights). Fixed so the CLI works from any directory.
    """
    if env_home := os.getenv("FLIGHTS_HOME"):
        return Path(env_home).expanduser()
    config_root = os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config_root) / "cheap-flights"


class AppSettings(BaseModel):
    """Application settings from config file."""

    default_origin: str = "MSP"
    flexible_days: int = 3
    max_stops: int = 2
    layover_limit_minutes: int = 300


class DatabaseSettings(BaseModel):
    """Database settings from config file."""

    path: str = ""
    timeout_seconds: int = 30
    wal_mode: bool = True

    def get_resolved_path(self) -> str:
        """Get the actual database path to use.

        Checks environment variable DATABASE_PATH first, then config path,
        then falls back to sensible defaults.

        Returns:
            Database file path.
        """
        # Environment variable override
        if env_path := os.getenv("DATABASE_PATH"):
            return env_path

        # Configured path (relative paths are relative to app_home)
        if self.path:
            return str(app_home() / Path(self.path).expanduser())

        # Defaults: /data for Docker, app_home otherwise
        if Path("/app/config.toml").exists():
            return "/data/flight_tickets.db"
        return str(app_home() / "flight_tickets.db")


class ApiSettings(BaseModel):
    """API settings from config file."""

    timeout_seconds: int = 10
    max_retries: int = 3
    retry_delay_seconds: int = 1
    cache_ttl_seconds: int = 3600


class SchedulerSettings(BaseModel):
    """Scheduler settings from config file."""

    enabled: bool = True
    days_of_week: list[str] = ["tuesday", "wednesday"]
    hour: int = 8
    minute: int = 0


class OutputSettings(BaseModel):
    """Output settings from config file."""

    table_format: str = "simple"
    show_currency: str = "USD"


class Config(BaseModel):
    """Application configuration loaded from TOML file."""

    app: AppSettings = Field(default_factory=AppSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)
    scheduler: SchedulerSettings = Field(default_factory=SchedulerSettings)
    output: OutputSettings = Field(default_factory=OutputSettings)

    @classmethod
    def from_file(cls, config_path: Path | str) -> "Config":
        """Load configuration from a TOML file.

        Args:
            config_path: Path to the config file.

        Returns:
            Config instance.
        """
        config_path = Path(config_path)
        if not config_path.exists():
            return cls()

        with config_path.open("rb") as f:
            data = load(f)

        return cls(**data)


def _find_config_file() -> Path:
    """Find the configuration file.

    Looks in the following locations:
    1. CONFIG_PATH environment variable
    2. /app/config.toml (Docker)
    3. app_home()/config.toml (may not exist; defaults apply then)
    """
    if env_path := os.getenv("CONFIG_PATH"):
        return Path(env_path)

    docker_config = Path("/app/config.toml")
    if docker_config.exists():
        return docker_config

    return app_home() / "config.toml"


class Settings(BaseSettings):
    """Environment-based settings (API keys, secrets)."""

    # Computed class property to check PYTEST_RUNNING at import time
    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=None if "PYTEST_RUNNING" in os.environ else app_home() / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API Provider selection
    api_provider: str = Field(
        default="amadeus",
        validation_alias="FLIGHT_API_PROVIDER",
        pattern="^(amadeus|kiwi|duffel|serpapi)$",
    )

    # Amadeus API
    amadeus_client_id: str | None = Field(default=None, validation_alias="AMADEUS_CLIENT_ID")
    amadeus_client_secret: str | None = Field(default=None, validation_alias="AMADEUS_CLIENT_SECRET")

    # Kiwi.com API
    kiwi_api_key: str | None = Field(default=None, validation_alias="KIWI_API_KEY")

    # Duffel API
    duffel_api_key: str | None = Field(default=None, validation_alias="DUFFEL_API_KEY")

    # SerpAPI
    serpapi_api_key: str | None = Field(default=None, validation_alias="SERPAPI_API_KEY")

    # General settings
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL", pattern="^(DEBUG|INFO|WARNING|ERROR)$")
    default_origin: str = "MSP"

    @field_validator("log_level", mode="before")
    @classmethod
    def uppercase_log_level(cls, v: str) -> str:
        """Convert log level to uppercase."""
        return v.upper() if isinstance(v, str) else v

    @model_validator(mode="after")
    def validate_api_credentials(self) -> "Settings":
        """Validate that credentials exist for the selected API provider."""
        if self.api_provider == "amadeus":
            if not self.amadeus_client_id or not self.amadeus_client_secret:
                raise ValueError(
                    "AMADEUS_CLIENT_ID and AMADEUS_CLIENT_SECRET are required "
                    "when using amadeus provider"
                )
        elif self.api_provider == "kiwi" and not self.kiwi_api_key:
            raise ValueError(
                "KIWI_API_KEY is required when using kiwi provider"
            )
        elif self.api_provider == "duffel" and not self.duffel_api_key:
            raise ValueError(
                "DUFFEL_API_KEY is required when using duffel provider"
            )
        elif self.api_provider == "serpapi" and not self.serpapi_api_key:
            raise ValueError(
                "SERPAPI_API_KEY is required when using serpapi provider"
            )
        return self


@lru_cache
def get_config() -> Config:
    """Get the singleton configuration instance.

    Returns:
        Config instance.
    """
    config_path = _find_config_file()
    return Config.from_file(config_path)


@lru_cache
def get_settings() -> Settings:
    """Get the singleton settings instance.

    Returns:
        Settings instance with environment variables.
    """
    return Settings()


def validate_secrets() -> list[str]:
    """Validate that all required secrets are present.

    Returns:
        List of validation errors. Empty if all valid.
    """
    from pydantic_core import ValidationError as CoreValidationError

    errors = []
    try:
        get_settings()
    except ValueError as e:
        errors.append(str(e))
    except CoreValidationError as e:
        # Extract the actual error message from pydantic validation error
        for error in e.errors():
            if "msg" in error:
                errors.append(error["msg"])
    except Exception as e:
        errors.append(str(e))
    return errors
