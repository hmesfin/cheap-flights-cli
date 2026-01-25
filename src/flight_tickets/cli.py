"""CLI entry point for flight tickets application."""

import sys

from flight_tickets.config import get_settings, validate_secrets


def main() -> int:
    """Main CLI entry point.

    Validates secrets on startup and runs the application.

    Returns:
        Exit code (0 for success, 1 for error).
    """
    # Validate secrets before doing anything else
    errors = validate_secrets()
    if errors:
        print("Configuration errors:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print("Flight Ticket Finder v0.1.0")
    print("Configuration loaded successfully!")

    settings = get_settings()
    print(f"API Provider: {settings.api_provider}")
    print(f"Default Origin: {settings.default_origin}")

    # TODO: Implement actual CLI functionality
    print("\nComing soon: Interactive flight search!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
