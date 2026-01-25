# Project Plan: Flight Ticket Price Finder

## Overview

A CLI-based flight ticket price finder and tracker for personal use. Searches airline APIs for best pricing from Minneapolis/St. Paul (MSP) to worldwide destinations, with automated price tracking and alerts.

## Technical Stack

- **Language**: Python
- **Containerization**: Docker Compose
- **Database**: SQLite with WAL mode (persisted via volume, Postgres upgrade path)
- **Configuration**: pydantic-settings + TOML
- **Logging**: structlog (structured JSON logs)
- **APIs**: Amadeus / Kiwi.com / Duffel / SerpAPI (TBD based on evaluation)
- **Scheduling**: Cron-based in Docker with job locking
- **Testing**: Pytest, 85%+ coverage target
- **HTTP**: httpx with async support, respx for mocking

## Scope & Complexity

**Complexity Level**: Intermediate

## Phases

### Phase 1: Project Setup & Infrastructure

**Goal**: Set up development environment and core structure

**Sessions**:

1. **Session 1: Project Skeleton** (3h)
   - Initialize Python project with proper structure
   - Set up Docker Compose configuration
   - Configure SQLite with Docker volume and WAL mode
   - Add configuration management (pydantic-settings + TOML)
   - Set up secrets validation on startup
   - Set up development tools (ruff, pytest, black)
   - Write basic tests for Docker setup and config loading

2. **Session 2: Database Schema** (3h)
   - Implement SQLite schema (5 tables: searches, offers, history, alerts, locks)
   - Create database models/migrations with proper indexes
   - Implement repository layer for data access
   - Add job lock acquisition/release logic
   - Write tests for database operations and locking

### Phase 2: API Integration

**Goal**: Connect to flight data APIs

**Sessions**:
3. **Session 3: API Evaluation** (2h)

- Test Amadeus, Kiwi, Duffel, SerpAPI
- Evaluate MSP coverage and response quality
- Select primary API and fallback option
- Document API quirks and limitations

1. **Session 4: API Client** (3h)
   - Abstract API client behind interface
   - Implement exponential backoff and rate limiting
   - Add response caching layer
   - Write mocked unit tests and integration tests

2. **Session 5: Airport Autocomplete** (2h)
   - Integrate airport suggestion API
   - Validate airport codes on input
   - Handle ambiguous airport codes
   - Write tests for validation logic

### Phase 3: CLI Interface

**Goal**: Interactive search functionality

**Sessions**:
6. **Session 6: Interactive Prompts** (3h)

- Build prompt system for search inputs
- Implement date range configuration (±N days)
- Add filters: max stops, layover limits
- Write tests for prompt flow and validation

1. **Session 7: Search & Display** (3h)
   - Implement flexible date search logic
   - Rank and sort results by price
   - Format output as terminal table
   - Write tests for search logic and formatting

### Phase 4: Price Tracking

**Goal**: Scheduled monitoring and alerts

**Sessions**:
8. **Session 8: Price Comparison Logic** (2h)

- Implement price history comparison
- Detect price drops from previous records
- Store raw API responses for audit trail
- Write tests for comparison logic

1. **Session 9: Scheduling** (2h)
   - Set up cron job for Tue/Wed checks
   - Implement alert output to stdout
   - Add graceful error handling for scheduled runs
   - Write tests for scheduler

### Phase 5: Polish & Documentation

**Goal**: Production-ready CLI tool

**Sessions**:
10. **Session 10: Error Handling & Logging** (3h)
    - Add structured logging (structlog)
    - Add comprehensive error messages
    - Handle API failures gracefully
    - Add retry logic with exponential backoff
    - Add request timeout configuration
    - Write error handling and logging tests

1. **Session 11: Documentation** (2h)
    - README with usage examples
    - API setup instructions
    - Docker run commands
    - Troubleshooting guide

2. **Session 12: E2E Testing** (3h)
    - End-to-end workflow tests
    - Real API integration tests
    - Performance testing
    - Bug fixes and polish

## Total Estimates

- **Total Sessions**: 12
- **Estimated Time**: 31-35 hours

## Success Criteria

- [ ] Interactive CLI search working
- [ ] Flexible date search (±N days)
- [ ] Results ranked by price in table format
- [ ] Weekly price tracking on Tue/Wed
- [ ] Price drop alerts to stdout
- [ ] SQLite data persisted via Docker volume
- [ ] 85%+ test coverage
- [ ] Documentation complete

## Testing Strategy

- **Unit Tests**: API client mocking, price comparison, date calculations
- **Integration Tests**: Real API calls with test credentials
- **E2E Tests**: Complete search and tracking workflows
- **Coverage Target**: 85%+

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| API rate limits | Exponential backoff, result caching, request timeouts |
| API changes | Abstract API client behind interface |
| Airport code ambiguity | Autocomplete API, input validation |
| Price data accuracy | Store raw API responses, timestamps |
| Duplicate scheduled runs | Job lock table with expiration |
| Secrets exposure | Never commit .env, validate on startup |
| Concurrent SQLite writes | WAL mode, job locking |

## Database Schema

### Overview

Four tables: searches, offers, history tracking, and alerts. Search grouping prevents duplicates, enables proper price comparison over time.

### Tables

```sql
-- Search metadata - tracks each search run
CREATE TABLE flight_searches (
    id INTEGER PRIMARY KEY,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    departure_date DATE NOT NULL,
    return_date DATE,
    flexible_days INTEGER DEFAULT 3,
    searched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Flight offers from a single search
CREATE TABLE flight_offers (
    id INTEGER PRIMARY KEY,
    search_id INTEGER NOT NULL REFERENCES flight_searches(id),
    airline TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stops INTEGER NOT NULL,
    duration_minutes INTEGER,
    raw_response JSON,
    UNIQUE(search_id, airline)
);

-- Price history for tracking changes over time
CREATE TABLE price_history (
    id INTEGER PRIMARY KEY,
    route_signature TEXT NOT NULL,  -- "MSP-NRT-2025-06-15"
    airline TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    first_seen_at TIMESTAMP NOT NULL,
    last_seen_at TIMESTAMP NOT NULL,
    lowest_price_cents INTEGER NOT NULL,
    UNIQUE(route_signature, airline)
);

-- Alert log - records when prices dropped
CREATE TABLE price_alerts (
    id INTEGER PRIMARY KEY,
    price_history_id INTEGER NOT NULL REFERENCES price_history(id),
    previous_price_cents INTEGER NOT NULL,
    new_price_cents INTEGER NOT NULL,
    drop_cents INTEGER NOT NULL,
    alerted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Job locks - prevent concurrent scheduled runs
CREATE TABLE job_locks (
    id INTEGER PRIMARY KEY,
    job_name TEXT NOT NULL UNIQUE,
    locked_at TIMESTAMP NOT NULL,
    locked_by TEXT NOT NULL,  -- container ID or hostname
    expires_at TIMESTAMP NOT NULL
);

-- Indexes for performance
CREATE INDEX idx_search_dates ON flight_searches(departure_date, return_date);
CREATE INDEX idx_offers_search ON flight_offers(search_id);
CREATE INDEX idx_price_route ON price_history(route_signature);
CREATE INDEX idx_alerts_date ON price_alerts(alerted_at);
CREATE INDEX idx_locks_expires ON job_locks(expires_at);
```

### Key Changes from Original

1. **Added `flight_searches`** - Groups offers by search run, prevents duplicate tracking issues
2. **Added `price_history`** - Proper time-series tracking with first/last seen and lowest price
3. **Added `job_locks`** - Prevents duplicate scheduled runs
4. **Route signature** - Composite key for efficient lookups (origin-dest-date)
5. **Indexes** - Added for common query patterns
