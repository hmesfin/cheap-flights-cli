# Flight Ticket Finder

A CLI-based flight ticket price finder and tracker for personal use. Searches airline APIs for best pricing from Minneapolis/St. Paul (MSP) to worldwide destinations, with flexible date search and automated price tracking.

## Features

- **Interactive CLI search** - Prompt-based flight search with filters
- **Flexible dates** - Search ±N days from your target date
- **Price tracking** - Save searches and track price changes over time
- **Price drop alerts** - Get notified when prices drop
- **Multiple API support** - SerpAPI (Google Flights), with extensible client for others
- **SQLite database** - Local storage with WAL mode for concurrency
- **Scheduled checks** - Automated price monitoring (Docker/cron)

## Installation

### Local Development

1. Clone the repository:

```bash
git clone https://github.com/hmesfin/cheap-flights-cli.git
cd cheap-flights-cli
```

1. Install dependencies using uv:

```bash
uv sync
```

1. Set up your environment:

```bash
mkdir -p ~/.config/cheap-flights
cp .env.example ~/.config/cheap-flights/.env
cp config.toml ~/.config/cheap-flights/
# Edit ~/.config/cheap-flights/.env with your API keys
uv tool install -e .   # puts `flight-finder` on your PATH
```

`.env`, `config.toml` and the database live in `~/.config/cheap-flights`
(override with `FLIGHTS_HOME`), so `flight-finder` works from any directory.
For Docker Compose, symlink the repo's `.env` to that file.

1. Run the CLI:

```bash
uv run python -m flight_tickets.cli
```

### Docker

1. Build the image:

```bash
docker build -t flight-finder .
```

1. Run with Docker Compose:

```bash
docker compose up -d
```

1. Run a one-off search:

```bash
docker compose run --rm app python -m flight_tickets.cli
```

## API Setup

### SerpAPI (Google Flights)

SerpAPI provides access to Google Flights data. It's the easiest to get started with.

1. Sign up at [serpapi.com](https://serpapi.com/users/sign_up)
2. Get your API key from the dashboard
3. Set the environment variable:

```bash
export SERPAPI_API_KEY=your_api_key_here
```

Or add to `.env`:

```
SERPAPI_API_KEY=your_api_key_here
FLIGHT_API_PROVIDER=serpapi
```

**Free tier:** 100 searches/month

### Other Providers (Future)

The codebase has stub implementations for:

- **Amadeus** - Requires client ID and secret
- **Kiwi.com** - Requires API key
- **Duffel** - Requires API key

These can be enabled by setting `FLIGHT_API_PROVIDER` and the corresponding credentials.

## Usage

### Interactive Search

Run the CLI and follow the prompts:

```bash
python -m flight_tickets.cli
```

Example session:

```
? Use default origin airport: MSP? Yes
? Destination airport code: CUN
? Search for flights 30 days from now? No
? Departure date (YYYY-MM-DD): 2025-03-15
? Round-trip ticket? Yes
? Return date (YYYY-MM-DD): 2025-03-22
? Add a maximum stops filter? No
? Add a maximum price filter? No
? Save this search for price tracking? Yes
```

### CLI Commands

```bash
# Interactive search (default)
python -m flight_tickets.cli

# Show recent price alerts (last 24 hours)
python -m flight_tickets.cli alerts
python -m flight_tickets.cli alerts 48  # last 48 hours

# Show tracked searches with current vs lowest price per date pair
python -m flight_tickets.cli tracked

# Stop tracking a search (id from `tracked`)
python -m flight_tickets.cli untrack 1

# Show price history for a route (add a return date for round trips)
python -m flight_tickets.cli history MSP CUN 2025-03-15
python -m flight_tickets.cli history MSP CUN 2025-03-15 2025-03-22

# Run a one-off price check
python -m flight_tickets.cli check MSP CUN
python -m flight_tickets.cli check MSP CUN 2025-03-15

# Re-check every tracked search (for cron; only runs on [scheduler] days)
python -m flight_tickets.cli schedule
```

### Docker Commands

```bash
# Interactive search
docker compose run --rm app

# Price alerts
docker compose run --rm app python -m flight_tickets.cli alerts

# Price history
docker compose run --rm app python -m flight_tickets.cli history MSP CUN 2025-03-15

# One-off check
docker compose run --rm app python -m flight_tickets.cli check MSP CUN
```

## Configuration

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `FLIGHT_API_PROVIDER` | No | `serpapi` | API provider to use |
| `SERPAPI_API_KEY` | Yes* | - | SerpAPI key (*if using serpapi) |
| `AMADEUS_CLIENT_ID` | Yes* | - | Amadeus client ID (*if using amadeus) |
| `AMADEUS_CLIENT_SECRET` | Yes* | - | Amadeus secret (*if using amadeus) |
| `LOG_LEVEL` | No | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |
| `DATABASE_PATH` | No | `~/.config/cheap-flights/flight_tickets.db` | Path to SQLite database |
| `FLIGHTS_HOME` | No | `~/.config/cheap-flights` | Folder for `.env`, `config.toml` and the database |
| `DEFAULT_ORIGIN` | No | `MSP` | Default origin airport |

### Config File

You can also use a `config.toml` file:

```toml
[app]
default_origin = "MSP"
flexible_days = 3
max_stops = 2

[database]
path = "flight_tickets.db"
timeout_seconds = 30

[api]
timeout_seconds = 10
max_retries = 3
cache_ttl_seconds = 3600

[scheduler]
enabled = true
days_of_week = ["tuesday", "wednesday"]
hour = 8
minute = 0
```

## Scheduled Price Checks

### Using Cron

Add to your crontab (`crontab -e`):

```bash
# Check prices every Tuesday and Wednesday at 8 AM
0 8 * * 2,3 cd /path/to/flight-finder && /path/to/uv run python -m flight_tickets.cli schedule >> data/schedule.log 2>&1
```

`schedule` re-runs every search you chose to save, with its original dates,
flexible range and filters. Each run of a ±3-day search costs 7 API calls.

After a search, enter a result's number to see its legs, flight numbers,
layovers, aircraft and legroom. For round trips you can also fetch that
flight's return options (1 extra API call).

### Using Docker Cron

1. Create a `cronfile`:

```cron
0 8 * * 2,3 cd /app && python -m flight_tickets.cli schedule
```

1. Update `docker-compose.yml` to include the cron service.

## Troubleshooting

### Permission Denied: `/data`

**Error:** `PermissionError: [Errno 13] Permission denied: '/data'`

**Solution:** Your `config.toml` has the Docker-only path. Update it:

```toml
[database]
path = ""  # Uses ~/.config/cheap-flights/flight_tickets.db
```

Or set the `DATABASE_PATH` environment variable:

```bash
DATABASE_PATH=~/flights.db flight-finder
```

### No Such Table: `price_history`

**Error:** `sqlite3.OperationalError: no such table: price_history`

**Solution:** The database auto-initializes on first run. If you see this, delete the database file and let it recreate:

```bash
rm flight_tickets.db
python -m flight_tickets.cli
```

### API Rate Limit Errors

**Error:** `API rate limit exceeded`

**Solution:** Wait for the rate limit to reset (usually 1 hour), or upgrade your API plan. The CLI includes exponential backoff and caching to minimize API calls.

### Invalid API Key

**Error:** `Invalid API key - check your credentials`

**Solution:** Verify your `.env` file has the correct API key:

```bash
echo $SERPAPI_API_KEY  # Should show your key
```

### No Results Found

**Issue:** Search returns empty results

**Possible causes:**

1. No flights available for the route/date
2. Airport code not recognized
3. Date too far in future (>1 year)

**Solution:** Try a major airport code (LAX, JFK, ORD) and a date within 1 year.

## Development

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=src/flight_tickets

# Run specific test file
uv run pytest tests/test_repositories.py
```

### Code Quality

```bash
# Format code
uv run black src/ tests/
uv run ruff check src/ tests/ --fix
```

## Project Structure

```
flight-tickets/
├── src/flight_tickets/
│   ├── api/           # API client implementations
│   ├── cli.py         # CLI entry point
│   ├── config.py      # Configuration management
│   ├── db.py          # Database connection
│   ├── exceptions.py  # Custom exceptions
│   ├── models.py      # Data models
│   ├── prompts.py     # Interactive prompts
│   ├── repositories.py# Database repositories
│   ├── retry.py       # Retry decorators
│   ├── scheduler.py   # Scheduled job runner
│   ├── search.py      # Search logic
│   ├── tracking.py    # Price tracking
│   └── validation.py  # Input validation
├── tests/             # Test files
├── config.toml        # Configuration file
├── pyproject.toml     # Project dependencies
└── README.md          # This file
```

## License

MIT

## Contributing

This is a personal project, but suggestions and improvements are welcome via pull requests.
