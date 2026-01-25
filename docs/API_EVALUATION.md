# Flight API Evaluation

## Executive Summary

| API | Free Tier | Paid From | Real Data | MSP Coverage | Recommendation |
|-----|-----------|-----------|-----------|--------------|----------------|
| **SerpApi** | 100 searches/month | $50-75/month | Yes (Google) | Excellent | **Primary** |
| Amadeus | Test API (dummy data) | Usage-based | Test only | Good (32.8 avg) | Dev only |
| Duffel | None | Per-order | Yes | Good | Not suitable |
| Kiwi | Unclear | Unclear | Yes | Unknown | Backup |

---

## SerpApi (Google Flights) ⭐ Primary Choice

### Pros
- **Free tier**: 100 searches/month (some sources say 250)
- **Real prices**: Scrapes Google Flights directly
- **Simple auth**: API key only
- **Excellent documentation**: Comprehensive parameter support
- **Rich features**: Price insights, history, airlines filtering, stops
- **No booking required**: Search-only use case supported

### Cons
- Rate limits on free tier
- Scraping-based (could break if Google changes structure)
- Cached results expire after 1h (cached searches are free)

### Pricing (2025)
- Free: 100-250 searches/month
- Base plan: $50-75/month for 5,000 searches
- Additional: ~$0.015 per search at higher tiers

### API Details
- Endpoint: `https://serpapi.com/search?engine=google_flights`
- Auth: `api_key` parameter
- Parameters:
  - `departure_id`: Airport code (e.g., "MSP")
  - `arrival_id`: Airport code (e.g., "JFK")
  - `outbound_date`: YYYY-MM-DD
  - `return_date`: YYYY-MM-DD (for round-trip)
  - `type`: 1=round-trip, 2=one-way, 3=multi-city
  - `stops`: 0=any, 1=nonstop, 2=1-stop max, 3=2-stops max
  - `max_price`: Filter by price
  - `exclude_basic`: Exclude basic economy (US only)

---

## Amadeus API

### Pros
- **Test API free**: No cost for development
- **Good coverage**: 32.8 avg results per MSP search
- **Official GDS access**: Real airline data in production
- **OAuth2**: Standard authentication flow

### Cons
- **Test data only**: Prices are fake (e.g., $11,353 MSP→JFK)
- Production pricing not publicly listed
- Complex response structure
- Test API has limitations (e.g., `max` parameter causes 400)

### Test Results
```
Test 1: Airport autocomplete for MSP
  Found 1 airports (AMSP: ST PAUL INTL)

Test 2: MSP to popular destinations (one-way)
  MSP -> JFK: 2 offers
  MSP -> LHR: 50 offers
  MSP -> CDG: 50 offers
  MSP -> LAX: 24 offers
  MSP -> HND: 38 offers

Test 3: Round-trip MSP -> JFK
  Found 10 round-trip offers

Tests passed: 7/7
Average results per MSP search: 32.8
```

### Known Quirks
- Duration format: ISO 8601 string ("PT14H51M" = 14h 51m)
- Price format: String "11353.62" (EUR in test, multiply by 100 for cents)
- Autocomplete: `max` parameter causes 400 in test API
- Currency: Test API returns EUR, production will vary

---

## Duffel API

### Pros
- Real airline data (300+ airlines via NDC, GDS, LCC)
- Modern Python SDK
- Good documentation

### Cons
- **No free tier**
- **Booking-focused business model**: Charges per order
- **Excess search fee**: $0.005 per search over 1500:1 search-to-book ratio
- Not suitable for search-only/price-tracking use case

### Pricing
- Charges: Per confirmed order
- Excess search: $0.005 per search beyond 1500 searches per order
- Example: 10 orders/month = 15,000 free searches. 25,000 searches = $50 excess fee

**Verdict**: Not suitable for personal price tracking tool.

---

## Kiwi API

### Status
- Pricing unclear from available sources
- Some mentions of "unbeatable rates"
- Has an MCP server with free public endpoint (`https://mcp.kiwi.com`)
- Focus on virtual interlining (self-transfer combinations)

### Concerns
- Pricing model not transparent
- Less documentation than Amadeus/Duffel
- May require booking through Kiwi

**Verdict**: Research further if SerpApi doesn't work out.

---

## Recommendation

### Primary: SerpApi (Google Flights)

**For personal use, SerpApi is the clear winner:**
1. Free tier covers typical personal search volume
2. Real prices from Google Flights
3. No API complexity - just GET requests
4. Rich filtering options (stops, airlines, price, times)
5. Price insights included (history, typical range)

### Fallback: Amadeus (Production API)

If SerpApi rate limits become an issue:
1. Contact Amadeus for production pricing
2. Real GDS data with better airline coverage
3. More stable than scraping-based solutions

### Implementation Plan

1. **Phase 1**: Implement SerpApi client
   - Start with free tier
   - Monitor usage
   - Implement caching to minimize API calls

2. **Phase 2**: Add Amadeus support if needed
   - Switch to production API (not test)
   - Use as backup when SerpApi is rate-limited

---

## Usage Estimate

For personal price tracking (MSP-based):
- Weekly checks: 4 searches/month
- Flexible date searches (±3 days): ~7 searches/week
- Multiple destinations: ~50 searches/month
- Price tracking updates: ~100 searches/month

**SerpApi free tier (100-250 searches/month) should cover initial usage.**

If volume grows, the $50-75/month plan for 5,000 searches is reasonable.

---

## Next Steps

1. Implement `SerpApiClient` in `src/flight_tickets/api/serpapi.py`
2. Add SerpApi credentials to `.env` template
3. Update `evaluate.py` to test SerpApi
4. Consider hybrid approach: SerpApi for searches, Amadeus as backup
