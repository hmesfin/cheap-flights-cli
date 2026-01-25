# Flight Ticket Price Finder - Requirements

## Project Overview
A CLI-based flight ticket price finder and tracker for personal use. The application searches multiple airline APIs to find the best pricing and routes from Minneapolis/St. Paul (MSP) to destinations worldwide, with price tracking and alerting capabilities.

## Core Features

### 1. Interactive CLI Search
- Prompt-based input for: origin airport, destination airport, departure date, return date
- Configurable filters: maximum stops, layover limits, flexible days range (±N days)
- Ranked results displayed in simple table format showing: price, airline, number of stops, duration

### 2. Flexible Date Search
- Runtime-configurable date range (default ±3 days)
- Search across multiple dates to find best pricing
- Return sorted results by price

### 3. Price Tracking
- Weekly scheduled checks (Tuesdays and Wednesdays)
- Compare current prices against historical data
- Alert when prices drop below previously recorded prices
- Output alerts to stdout

### 4. Data Persistence
- SQLite database for price history
- Store raw API responses for accuracy
- Timestamp all price records
- Docker volume for persistence across container restarts

## Technical Requirements

### Language & Framework
- Python
- Docker Compose for containerization

### Configuration
- TOML-based configuration file
- Environment variables for API secrets (never committed)
- Secrets validation on startup (fail fast if missing)
- Settings via pydantic-settings

### APIs
- Evaluate and integrate with: Amadeus, Kiwi.com, Duffel, or SerpAPI
- Prioritize free tier/low-cost options
- Must support MSP airport searches
- Abstract client interface for provider swapping

### Database
- SQLite with WAL mode for better concurrency
- Persisted via Docker volume
- Schema: searches, offers, price history, alerts, job locks

### Scheduling
- Cron-based scheduling within Docker
- Weekly checks on Tuesday and Wednesday
- Job locking to prevent duplicate runs

### Logging
- Structured JSON logging (structlog)
- Logs to stdout for Docker capture
- Configurable log levels

### Output Format
- Simple terminal table format for search results
- Stdout for price drop alerts

## Non-Functional Requirements

### Testing
- Unit tests for: API client mocking, price comparison logic, date range calculations
- Integration tests with real API calls using test credentials
- Target code coverage: 85%+

### Reliability
- Exponential backoff for API rate limiting
- Request timeouts configured for all API calls
- Result caching to minimize API calls
- Graceful handling of API failures
- Job locking prevents duplicate scheduled runs

### Data Quality
- Validate airport codes using autocomplete API
- Store raw API responses for audit trail
- Timestamp all price records

### Security
- API keys stored in environment variables only
- .env file never committed to git
- Secrets validation on application startup
- SQLite database file permissions set to 0600
- Airport codes validated against whitelist even after API lookup