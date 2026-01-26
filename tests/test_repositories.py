"""Tests for repository layer."""

from datetime import date, datetime, timedelta

import pytest

from flight_tickets.db import Database
from flight_tickets.models import (
    FlightOffer,
    FlightSearch,
    PriceAlert,
    route_signature,
)
from flight_tickets.repositories import (
    FlightOfferRepository,
    FlightSearchRepository,
    JobLockRepository,
    PriceAlertRepository,
    PriceHistoryRepository,
)
from flight_tickets.schema import init_schema


class TestFlightSearchRepository:
    """Tests for FlightSearchRepository."""

    @pytest.fixture
    def db(self, tmp_path):
        """Create test database."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        with db.connection:
            init_schema(db.connection.cursor())
        yield db
        db.close()

    @pytest.fixture
    def repo(self, db):
        """Create repository instance."""
        return FlightSearchRepository(db)

    def test_create_search(self, repo, db):
        """Test creating a flight search."""
        search = FlightSearch(
            origin="MSP",
            destination="JFK",
            departure_date=date(2025, 6, 15),
            return_date=date(2025, 6, 22),
            flexible_days=3,
        )
        created = repo.create_search(search)

        assert created.id is not None
        assert created.origin == "MSP"
        assert created.destination == "JFK"

    def test_get_search(self, repo):
        """Test retrieving a search by ID."""
        search = FlightSearch(
            origin="MSP",
            destination="LHR",
            departure_date=date(2025, 7, 1),
            return_date=None,
            flexible_days=5,
        )
        created = repo.create_search(search)

        retrieved = repo.get_search(created.id)

        assert retrieved is not None
        assert retrieved.id == created.id
        assert retrieved.origin == "MSP"
        assert retrieved.destination == "LHR"
        assert retrieved.flexible_days == 5

    def test_get_search_not_found(self, repo):
        """Test retrieving non-existent search returns None."""
        result = repo.get_search(99999)
        assert result is None


class TestFlightOfferRepository:
    """Tests for FlightOfferRepository."""

    @pytest.fixture
    def db(self, tmp_path):
        """Create test database with a search."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        with db.connection:
            init_schema(db.connection.cursor())
        # Create a search for offers to reference
        search_repo = FlightSearchRepository(db)
        search_repo.create_search(
            FlightSearch(
                origin="MSP",
                destination="JFK",
                departure_date=date(2025, 6, 15),
                return_date=date(2025, 6, 22),
            )
        )
        yield db
        db.close()

    @pytest.fixture
    def repo(self, db):
        """Create repository instance."""
        return FlightOfferRepository(db)

    @pytest.fixture
    def search_id(self, db):
        """Get a valid search ID."""
        search_repo = FlightSearchRepository(db)
        search = search_repo.create_search(
            FlightSearch(
                origin="MSP",
                destination="CDG",
                departure_date=date(2025, 7, 1),
                return_date=date(2025, 7, 10),
            )
        )
        return search.id

    def test_create_offer(self, repo, search_id):
        """Test creating a flight offer."""
        offer = FlightOffer(
            search_id=search_id,
            airline="Delta",
            price_cents=45_000,
            stops=1,
            duration_minutes=480,
        )
        created = repo.create_offer(offer)

        assert created.id is not None
        assert created.airline == "Delta"

    def test_get_offers_by_search(self, repo, search_id):
        """Test getting all offers for a search."""
        repo.create_offer(
            FlightOffer(
                search_id=search_id,
                airline="Delta",
                price_cents=45_000,
                stops=1,
            )
        )
        repo.create_offer(
            FlightOffer(
                search_id=search_id,
                airline="American",
                price_cents=42_000,
                stops=0,
            )
        )

        offers = repo.get_offers_by_search(search_id)

        assert len(offers) == 2
        # Should be sorted by price
        assert offers[0].airline == "American"
        assert offers[0].price_cents == 42_000
        assert offers[1].airline == "Delta"

    def test_get_cheapest_offer(self, repo, search_id):
        """Test getting cheapest offer."""
        repo.create_offer(
            FlightOffer(
                search_id=search_id,
                airline="Delta",
                price_cents=45_000,
                stops=1,
            )
        )
        repo.create_offer(
            FlightOffer(
                search_id=search_id,
                airline="United",
                price_cents=38_000,
                stops=2,
            )
        )

        cheapest = repo.get_cheapest_offer(search_id)

        assert cheapest is not None
        assert cheapest.airline == "United"
        assert cheapest.price_cents == 38_000


class TestPriceHistoryRepository:
    """Tests for PriceHistoryRepository."""

    @pytest.fixture
    def db(self, tmp_path):
        """Create test database."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        with db.connection:
            init_schema(db.connection.cursor())
        yield db
        db.close()

    @pytest.fixture
    def repo(self, db):
        """Create repository instance."""
        return PriceHistoryRepository(db)

    def test_create_history(self, repo):
        """Test creating price history."""
        sig = route_signature("MSP", "JFK", date(2025, 6, 15))
        history = repo.get_or_create_history(sig, "Delta", 45_000)

        assert history.id is not None
        assert history.route_signature == sig
        assert history.airline == "Delta"
        assert history.price_cents == 45_000

    def test_update_existing_history(self, repo):
        """Test updating existing price history."""
        sig = route_signature("MSP", "LHR", date(2025, 7, 1))
        history1 = repo.get_or_create_history(sig, "British", 50_000)
        history2 = repo.get_or_create_history(sig, "British", 48_000)

        assert history2.id == history1.id
        assert history2.price_cents == 48_000
        assert history2.lowest_price_cents == 48_000

    def test_check_price_drop(self, repo):
        """Test checking for price drops."""
        sig = route_signature("MSP", "CDG", date(2025, 8, 1))
        # Create initial history
        repo.get_or_create_history(sig, "Air France", 55_000)

        # Check same price - no drop
        is_drop, drop = repo.check_price_drop(sig, "Air France", 55_000)
        assert not is_drop
        assert drop == 0

        # Check lower price - drop detected
        is_drop, drop = repo.check_price_drop(sig, "Air France", 50_000)
        assert is_drop
        assert drop == 5_000

    def test_get_history_for_route(self, repo):
        """Test getting all history for a route."""
        sig = "MSP-JFK-2025-02-24"

        # Create multiple airline histories for same route
        repo.get_or_create_history(sig, "Delta", 15_000)
        repo.get_or_create_history(sig, "United", 18_000)
        repo.get_or_create_history(sig, "American", 12_000)

        # Get all history for route
        histories = repo.get_history_for_route(sig)

        assert len(histories) == 3
        airlines = {h.airline for h in histories}
        assert airlines == {"Delta", "United", "American"}

        # Should be sorted by lowest price
        prices = [h.lowest_price_cents for h in histories]
        assert prices == [12_000, 15_000, 18_000]

    def test_get_history_for_route_empty(self, repo):
        """Test getting history for non-existent route."""
        histories = repo.get_history_for_route("MSP-LAX-2025-03-01")
        assert histories == []


class TestPriceAlertRepository:
    """Tests for PriceAlertRepository."""

    @pytest.fixture
    def db(self, tmp_path):
        """Create test database."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        with db.connection:
            init_schema(db.connection.cursor())
        yield db
        db.close()

    @pytest.fixture
    def repo(self, db):
        """Create repository instance."""
        return PriceAlertRepository(db)

    def test_create_alert(self, repo):
        """Test creating a price alert."""
        alert = PriceAlert(
            price_history_id=1,
            previous_price_cents=50_000,
            new_price_cents=45_000,
            drop_cents=5_000,
        )
        created = repo.create_alert(alert)

        assert created.id is not None
        assert created.drop_cents == 5_000

    def test_get_recent_alerts(self, repo):
        """Test getting recent alerts."""
        repo.create_alert(
            PriceAlert(
                price_history_id=1,
                previous_price_cents=50_000,
                new_price_cents=45_000,
                drop_cents=5_000,
                alerted_at=datetime.utcnow() - timedelta(hours=1),
            )
        )
        repo.create_alert(
            PriceAlert(
                price_history_id=2,
                previous_price_cents=60_000,
                new_price_cents=55_000,
                drop_cents=5_000,
                alerted_at=datetime.utcnow() - timedelta(hours=25),
            )
        )

        recent = repo.get_recent_alerts(hours=24)

        assert len(recent) == 1
        assert recent[0].drop_cents == 5_000


class TestJobLockRepository:
    """Tests for JobLockRepository."""

    @pytest.fixture
    def db(self, tmp_path):
        """Create test database."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        with db.connection:
            init_schema(db.connection.cursor())
        yield db
        db.close()

    @pytest.fixture
    def repo(self, db):
        """Create repository instance."""
        return JobLockRepository(db)

    def test_acquire_lock(self, repo):
        """Test acquiring a job lock."""
        lock = repo.acquire_lock("test_job", "host1")

        assert lock is not None
        assert lock.job_name == "test_job"
        assert lock.locked_by == "host1"

    def test_acquire_lock_when_held(self, repo):
        """Test acquiring lock when already held."""
        lock1 = repo.acquire_lock("test_job", "host1")
        lock2 = repo.acquire_lock("test_job", "host2")

        assert lock1 is not None
        assert lock2 is None

    def test_release_lock(self, repo):
        """Test releasing a job lock."""
        repo.acquire_lock("test_job", "host1")
        released = repo.release_lock("test_job", "host1")

        assert released is True

        # Verify lock is gone
        lock = repo.get_lock("test_job")
        assert lock is None

    def test_release_lock_wrong_owner(self, repo):
        """Test releasing lock by non-owner fails."""
        repo.acquire_lock("test_job", "host1")
        released = repo.release_lock("test_job", "host2")

        assert released is False

        # Lock should still exist
        lock = repo.get_lock("test_job")
        assert lock is not None

    def test_cleanup_expired(self, repo):
        """Test cleaning up expired locks."""
        # Create an expired lock
        repo.acquire_lock("test_job", "host1")
        # Manually expire it
        repo.db.connection.execute(
            "UPDATE job_locks SET expires_at = ? WHERE job_name = ?",
            (datetime.utcnow() - timedelta(hours=1), "test_job"),
        )

        cleaned = repo.cleanup_expired()

        assert cleaned == 1

    def test_acquire_after_cleanup(self, repo):
        """Test acquiring lock after cleanup of expired lock."""
        # Create and expire lock
        repo.acquire_lock("test_job", "host1")
        repo.db.connection.execute(
            "UPDATE job_locks SET expires_at = ? WHERE job_name = ?",
            (datetime.utcnow() - timedelta(hours=1), "test_job"),
        )

        # Cleanup and acquire new lock
        repo.cleanup_expired()
        lock = repo.acquire_lock("test_job", "host2")

        assert lock is not None
        assert lock.locked_by == "host2"
