"""Retry decorator for handling transient errors."""

import functools
import logging
from typing import Callable, TypeVar

from flight_tickets.exceptions import APIError, RateLimitError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=Callable)


def retry_on_retries(
    max_retries: int = 3,
    backoff_factor: float = 1.5,
) -> Callable[[T], T]:
    """Decorator to retry function on transient errors.

    Args:
        max_retries: Maximum number of retry attempts.
        backoff_factor: Multiplier for delay between retries.

    Returns:
        Decorated function that retries on transient errors.
    """

    def decorator(func: T) -> T:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):  # type: ignore
            import asyncio

            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except RateLimitError as e:
                    last_exception = e
                    if attempt == max_retries:
                        raise
                    wait_time = e.retry_after or (2**attempt * backoff_factor)
                    logger.warning(
                        f"Rate limited, waiting {wait_time}s before retry (attempt {attempt + 1}/{max_retries})"
                    )
                    await asyncio.sleep(wait_time)

                except APIError as e:
                    last_exception = e
                    # Don't retry client errors (4xx)
                    if e.status_code and 400 <= e.status_code < 500:
                        raise
                    if attempt == max_retries:
                        raise
                    wait_time = 2**attempt * backoff_factor
                    logger.warning(
                        f"API error, retrying in {wait_time}s (attempt {attempt + 1}/{max_retries}): {e}"
                    )
                    await asyncio.sleep(wait_time)

                except Exception as e:
                    # Don't retry on other exceptions
                    last_exception = e
                    raise

            raise last_exception  # type: ignore

        return wrapper  # type: ignore

    return decorator


def log_errors(message: str | None = None) -> Callable[[T], T]:
    """Decorator to log and re-raise exceptions.

    Args:
        message: Custom message prefix. If None, uses function name.

    Returns:
        Decorated function that logs exceptions.
    """

    def decorator(func: T) -> T:
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):  # type: ignore
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                prefix = message or func.__name__
                logger.error(f"{prefix}: {e}", exc_info=True)
                raise

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):  # type: ignore
            try:
                return func(*args, **kwargs)
            except Exception as e:
                prefix = message or func.__name__
                logger.error(f"{prefix}: {e}", exc_info=True)
                raise

        # Check if function is async
        if asyncio.iscoroutinefunction(func):
            return async_wrapper  # type: ignore
        else:
            return sync_wrapper

    return decorator
