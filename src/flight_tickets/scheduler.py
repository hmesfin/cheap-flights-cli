"""Scheduler service for automated price checking."""

import logging
from datetime import date as date_type
from datetime import datetime, timedelta

from flight_tickets.config import get_config
from flight_tickets.repositories import JobLockRepository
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
        """Run a price check job with locking.

        Args:
            origin: Origin airport code.
            destination: Destination airport code.
            departure_date: Departure date (defaults to 30 days out).
            locked_by: Identifier for lock owner.

        Returns:
            True if job ran successfully, False if skipped.
        """
        job_name = f"price_check_{origin}_{destination}"

        # Try to acquire lock
        lock = self.lock_repo.acquire_lock(job_name, locked_by)
        if lock is None:
            logger.info(f"Job {job_name} is already running, skipping")
            return False

        try:
            logger.info(f"Running price check job: {job_name}")

            # Import here to avoid circular imports
            from flight_tickets.api.client import FlightAPIClient
            from flight_tickets.api.serpapi import SerpApiClient
            from flight_tickets.config import get_config, get_settings
            from flight_tickets.search import SearchParams, search_flights

            # Set default departure date if not provided
            if departure_date is None:
                departure_date = datetime.now().date() + timedelta(days=30)

            # Create search params
            params = SearchParams(
                origin=origin,
                destination=destination,
                departure_date=departure_date,
                flexible_days=3,
            )

            # Create API client
            settings = get_settings()
            config = get_config()
            client: FlightAPIClient = SerpApiClient(
                api_key=settings.serpapi_api_key,
                timeout=config.api.timeout_seconds,
                cache_ttl_seconds=config.api.cache_ttl_seconds,
            )

            # Run search async
            import asyncio

            results = asyncio.run(search_flights(params, api_client=client))

            if not results:
                logger.warning(f"No results found for {job_name}")
                return False

            # Track results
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
            # Always release the lock
            self.lock_repo.release_lock(job_name, locked_by)


class Scheduler:
    """Manages scheduled price checking jobs."""

    def __init__(self, job_runner: JobRunner | None = None) -> None:
        """Initialize scheduler.

        Args:
            job_runner: Job runner instance.
        """
        self.job_runner = job_runner or JobRunner()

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
        """Run all scheduled price check jobs.

        Returns:
            Dictionary mapping job names to success status.
        """
        results = {}

        # Get tracked routes from price history
        # For now, we'll run a predefined set
        # In production, this would come from a tracked_searches table
        jobs = self._get_scheduled_jobs()

        for job_name, job_params in jobs:
            logger.info(f"Running scheduled job: {job_name}")
            success = self.job_runner.run_price_check_job(**job_params)
            results[job_name] = success

        return results

    def _get_scheduled_jobs(self) -> dict[str, dict]:
        """Get list of scheduled jobs.

        Returns:
            Dictionary mapping job names to parameters.
        """
        # TODO: Load from tracked_searches table
        # For now, return empty - jobs will be configured separately
        return {}
