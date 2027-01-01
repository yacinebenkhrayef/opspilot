import time
from collections.abc import Callable

from app.config import settings


def backoff(attempt: int) -> None:
    time.sleep(settings.retry_base_delay * 2 ** (attempt - 1))


def with_retry[T](fn: Callable[[], T], should_retry: Callable[[Exception], bool]) -> T:
    for attempt in range(1, settings.max_attempts):
        try:
            return fn()
        except Exception as exc:
            if not should_retry(exc):
                raise
            backoff(attempt)
    return fn()  # last attempt: let any error through