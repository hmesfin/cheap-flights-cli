"""Scheduler service for automated price checking."""

import asyncio
import logging
from datetime import date as date_type
from datetime import datetime, timedelta

from flight_tickets.api.serpapi import SerpApiClient
from flight_tickets.config import get_config, get_settings
from flight_tickets.repositories import JobLockRepository
from flight_tickets.search import SearchParams, fetch_flights
from flight_tickets.tracked import TrackedSearch, TrackedSearchRepository
from flight_tickets.tracking import PriceTracker

logger = logging.getLogger(__name__)


class JobRunner:
    """Runs scheduled jobs with locking support."""

    def __init__(
        self,
        lock_repo: JobLockRepository | None = None,
        tracker: PriceTracker | None = None,
    ) -> None:
        """Initialize job runner.

        Args:
            lock_repo: Job lock repository.
            tracker: Price tracker instance.
        """
        self.lock_repo = lock_repo or JobLockRepository()
        self.tracker = tracker or PriceTracker()

    def run_price_check_job(
        self,
        origin: str,
        destination: str,
        departure_date: date_type | None = None,
        locked_by: str = "scheduler",
    ) -> bool:
        """Run a one-way price check (defaults to 30 days out).

        Returns:
            True if job ran successfully, False if skipped.
        """
        if departure_date is None:
            departure_date = datetime.now().date() + timedelta(days=30)

        params = SearchParams(
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            flexible_days=3,
        )
        return self.run_search_job(
            params, f"price_check_{origin}_{destination}", locked_by
        )

    def run_search_job(
        self,
        params: SearchParams,
        job_name: str,
        locked_by: str = "scheduler",
    ) -> bool:
        """Run a search with locking and track its results.

        Returns:
            True if job ran successfully, False if skipped or failed.
        """
        lock = self.lock_repo.acquire_lock(job_name, locked_by)
        if lock is None:
            logger.info(f"Job {job_name} is already running, skipping")
            return False

        try:
            logger.info(f"Running price check job: {job_name}")

            settings = get_settings()
            config = get_config()
            client = SerpApiClient(
                api_key=settings.serpapi_api_key,
                timeout=config.api.timeout_seconds,
                cache_ttl_seconds=config.api.cache_ttl_seconds,
            )

            # Track every date pair unfiltered so stored prices stay current
            results = asyncio.run(fetch_flights(params, api_client=client))

            if not results:
                logger.warning(f"No results found for {job_name}")
                return False

            alerts = self.tracker.track_search_results(params, results)

            logger.info(
                f"Price check complete: {len(results)} routes, "
                f"{len(alerts)} alerts created"
            )
            return True

        except Exception as e:
            logger.exception(f"Error running price check job: {e}")
            return False

        finally:
            self.lock_repo.release_lock(job_name, locked_by)


class Scheduler:
    """Manages scheduled price checking jobs."""

    def __init__(
        self,
        job_runner: JobRunner | None = None,
        tracked_repo: TrackedSearchRepository | None = None,
    ) -> None:
        """Initialize scheduler.

        Args:
            job_runner: Job runner instance.
            tracked_repo: Source of saved searches to re-check.
        """
        self.job_runner = job_runner or JobRunner()
        self.tracked_repo = tracked_repo or TrackedSearchRepository()

    def should_run_today(self) -> bool:
        """Check if scheduler should run today based on config.

        Returns:
            True if scheduler should run today.
        """
        config = get_config()
        if not config.scheduler.enabled:
            return False

        today_name = datetime.now().strftime("%A").lower()
        return today_name in config.scheduler.days_of_week

    def get_scheduled_time(self) -> datetime:
        """Get the next scheduled run time for today.

        Returns:
            DateTime of next scheduled run.
        """
        config = get_config()
        now = datetime.now()

        # Create today's scheduled time
        scheduled = datetime(
            now.year, now.month, now.day,
            config.scheduler.hour,
            config.scheduler.minute,
        )

        # If time has passed, schedule for tomorrow
        if scheduled <= now:
            scheduled += timedelta(days=1)

        return scheduled

    def run_all_scheduled_jobs(self) -> dict[str, bool]:
        """Re-run every tracked search that hasn't departed yet.

        Returns:
            Dictionary mapping job names to success status.
        """
        removed = self.tracked_repo.delete_expired()
        if removed:
            logger.info(f"Stopped tracking {removed} search(es) whose dates have passed")

        results: dict[str, bool] = {}
        for tracked in self._get_scheduled_jobs():
            logger.info(f"Running scheduled job: {tracked.job_name}")
            results[tracked.job_name] = self.job_runner.run_search_job(
                tracked.params, tracked.job_name
            )
        return results

    def _get_scheduled_jobs(self) -> list[TrackedSearch]:
        """Tracked searches still worth checking."""
        return self.tracked_repo.list_active()
