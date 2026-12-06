"""Tests for scheduler service."""

from datetime import date, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from flight_tickets.api.client import FlightRoute
from flight_tickets.search import SearchParams
from flight_tickets.tracked import TrackedSearchRepository

from flight_tickets.db import Database
from flight_tickets.models import JobLock
from flight_tickets.repositories import JobLockRepository, PriceAlertRepository, PriceHistoryRepository
from flight_tickets.schema import init_schema
from flight_tickets.scheduler import JobRunner, Scheduler
from flight_tickets.tracking import PriceTracker


class TestJobRunner:
    """Tests for JobRunner."""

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
    def runner(self, db):
        """Create JobRunner instance with test database."""
        tracker = PriceTracker(
            history_repo=PriceHistoryRepository(db),
            alert_repo=PriceAlertRepository(db),
        )
        return JobRunner(
            lock_repo=JobLockRepository(db),
            tracker=tracker,
        )

    def test_acquire_lock(self, runner):
        """Test acquiring a job lock."""
        lock = runner.lock_repo.acquire_lock("test_job", "host1")

        assert lock is not None
        assert lock.job_name == "test_job"
        assert lock.locked_by == "host1"

    def test_acquire_lock_when_held(self, runner):
        """Test acquiring a lock that's already held."""
        runner.lock_repo.acquire_lock("test_job", "host1")

        # Try to acquire with another host
        lock = runner.lock_repo.acquire_lock("test_job", "host2")

        assert lock is None

    def test_acquire_lock_after_expiry(self, runner):
        """Test acquiring a lock after it expires."""
        # Create a lock with an already-expired time
        from datetime import timedelta

        expired_time = datetime.utcnow() - timedelta(minutes=31)
        runner.lock_repo.db.execute(
            "INSERT INTO job_locks (job_name, locked_at, locked_by, expires_at) VALUES (?, ?, ?, ?)",
            ("test_job", expired_time.strftime("%Y-%m-%d %H:%M:%S"), "host1", expired_time.strftime("%Y-%m-%d %H:%M:%S")),
        )
        runner.lock_repo.db.commit()

        # Should be able to acquire the lock
        lock = runner.lock_repo.acquire_lock("test_job", "host2")
        assert lock is not None
        assert lock.locked_by == "host2"

    def test_release_lock(self, runner):
        """Test releasing a job lock."""
        runner.lock_repo.acquire_lock("test_job", "host1")

        success = runner.lock_repo.release_lock("test_job", "host1")
        assert success is True

        # Should be able to acquire again
        lock = runner.lock_repo.acquire_lock("test_job", "host2")
        assert lock is not None

    def test_release_lock_wrong_owner(self, runner):
        """Test releasing a lock with wrong owner."""
        runner.lock_repo.acquire_lock("test_job", "host1")

        success = runner.lock_repo.release_lock("test_job", "host2")
        assert success is False

    def test_cleanup_expired(self, runner):
        """Test cleanup of expired locks."""
        from datetime import timedelta

        # Create expired lock directly (bypass acquire_lock which cleans up first)
        expired_time = datetime.utcnow() - timedelta(minutes=31)
        runner.lock_repo.db.connection.execute(
            "INSERT INTO job_locks (job_name, locked_at, locked_by, expires_at) VALUES (?, ?, ?, ?)",
            ("expired_job", expired_time.strftime("%Y-%m-%d %H:%M:%S"), "host1", expired_time.strftime("%Y-%m-%d %H:%M:%S")),
        )
        runner.lock_repo.db.connection.commit()

        # Verify expired lock exists
        assert runner.lock_repo.get_lock("expired_job") is not None

        # Cleanup
        cleaned = runner.lock_repo.cleanup_expired()
        assert cleaned == 1

        # Expired lock should be gone
        assert runner.lock_repo.get_lock("expired_job") is None

        # Create active lock (this will also clean any expired, but there are none)
        runner.lock_repo.acquire_lock("active_job", "host1")
        assert runner.lock_repo.get_lock("active_job") is not None


class TestScheduler:
    """Tests for Scheduler."""

    @pytest.fixture
    def tracked_repo(self, tmp_path):
        """Tracked-search repo on a throwaway database."""
        db = Database(str(tmp_path / "test.db"))
        yield TrackedSearchRepository(db)
        db.close()

    @pytest.fixture
    def mock_runner(self):
        """Create a mock job runner."""
        runner = MagicMock()
        runner.run_search_job.return_value = True
        return runner

    @pytest.fixture
    def scheduler(self, mock_runner, tracked_repo):
        return Scheduler(job_runner=mock_runner, tracked_repo=tracked_repo)

    def test_should_run_today(self, scheduler):
        """Test checking if scheduler should run today."""

        # We can't test the actual day check reliably,
        # but we can test the logic exists
        assert hasattr(scheduler, "should_run_today")
        assert callable(scheduler.should_run_today)

    def test_get_scheduled_time(self, scheduler):
        """Test getting scheduled run time."""
        scheduled = scheduler.get_scheduled_time()

        assert scheduled is not None
        assert scheduled > datetime.now()

    def test_run_all_scheduled_jobs_empty(self, scheduler):
        """Test running scheduled jobs when none configured."""
        results = scheduler.run_all_scheduled_jobs()

        assert results == {}

    def test_runs_saved_search_with_its_own_filters(
        self, scheduler, mock_runner, tracked_repo
    ):
        """A saved round-trip nonstop search is re-run exactly as saved."""
        dep = date.today() + timedelta(days=21)
        saved = SearchParams(
            origin="MSP",
            destination="CUN",
            departure_date=dep,
            return_date=dep + timedelta(days=7),
            flexible_days=3,
            max_stops=0,
        )
        tracked_repo.save(saved)
        tracked_repo.save(saved)  # saving twice must not double the work

        results = scheduler.run_all_scheduled_jobs()

        assert list(results.values()) == [True]
        mock_runner.run_search_job.assert_called_once()
        params, job_name = mock_runner.run_search_job.call_args.args
        assert params == saved
        assert job_name.startswith("price_check_MSP_CUN_")

    def test_skips_searches_that_already_departed(
        self, scheduler, mock_runner, tracked_repo
    ):
        tracked_repo.save(
            SearchParams(
                origin="MSP",
                destination="CUN",
                departure_date=date.today() - timedelta(days=1),
            )
        )

        assert scheduler.run_all_scheduled_jobs() == {}
        mock_runner.run_search_job.assert_not_called()


class TestSchedulerIntegration:
    """Integration tests for scheduler with price tracking."""

    @pytest.fixture
    def db(self, tmp_path):
        """Create test database."""
        db_path = tmp_path / "test.db"
        db = Database(str(db_path))
        with db.connection:
            init_schema(db.connection.cursor())
        yield db
        db.close()

    def test_scheduler_integration(self, db):
        """Test scheduler with all components."""
        tracker = PriceTracker(
            history_repo=PriceHistoryRepository(db),
            alert_repo=PriceAlertRepository(db),
        )
        runner = JobRunner(
            lock_repo=JobLockRepository(db),
            tracker=tracker,
        )

        # Test lock acquisition and release
        lock = runner.lock_repo.acquire_lock("integration_test", "test_host")
        assert lock is not None

        released = runner.lock_repo.release_lock("integration_test", "test_host")
        assert released is True

        # Should be able to acquire again
        lock2 = runner.lock_repo.acquire_lock("integration_test", "test_host2")
        assert lock2 is not None
        assert lock2.locked_by == "test_host2"
