"""
Retry utilities for LLM API calls with exponential backoff.
Handles rate limiting and transient errors.
"""

import asyncio
import time
from typing import Any, Callable, TypeVar

from config import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


async def retry_with_backoff(
    func: Callable[[], Any],
    max_retries: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    retryable_status_codes: set[int] | None = None,
    retryable_exceptions: tuple[type[Exception], ...] | None = None,
) -> Any:
    """
    Retry a function with exponential backoff.
    
    Args:
        func: Async function to retry
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay in seconds before first retry
        max_delay: Maximum delay in seconds between retries
        exponential_base: Base for exponential backoff calculation
        retryable_status_codes: HTTP status codes that should trigger retry (e.g., {429, 503})
        retryable_exceptions: Exception types that should trigger retry
        
    Returns:
        Result of the function call
        
    Raises:
        Last exception if all retries fail
    """
    if retryable_status_codes is None:
        retryable_status_codes = {429, 503, 502, 500}  # Rate limit, service unavailable, bad gateway, server error
    
    if retryable_exceptions is None:
        retryable_exceptions = (ConnectionError, TimeoutError, asyncio.TimeoutError)
    
    last_exception: Exception | None = None
    
    for attempt in range(max_retries + 1):
        try:
            result = await func()
            if attempt > 0:
                logger.info(
                    "Retry succeeded",
                    attempt=attempt,
                    total_attempts=attempt + 1,
                )
            return result
            
        except Exception as e:
            last_exception = e
            
            # Check if this is a retryable error
            should_retry = False
            retry_reason = None
            
            # Check for HTTP status errors
            if hasattr(e, 'response') and hasattr(e.response, 'status_code'):
                status_code = e.response.status_code
                if status_code in retryable_status_codes:
                    should_retry = True
                    if status_code == 429:
                        retry_reason = "Rate limit exceeded"
                        # Try to extract retry-after header or from error message
                        retry_after = None
                        if hasattr(e.response, 'headers'):
                            retry_after_str = e.response.headers.get('Retry-After')
                            if retry_after_str:
                                try:
                                    retry_after = int(retry_after_str)
                                except ValueError:
                                    pass
                        
                        # Also try to parse from error message (Groq format)
                        if not retry_after and hasattr(e, 'response') and hasattr(e.response, 'text'):
                            import re
                            match = re.search(r'Please try again in (\d+)m(\d+\.?\d*)s', e.response.text)
                            if match:
                                minutes = int(match.group(1))
                                seconds = float(match.group(2))
                                retry_after = minutes * 60 + seconds
                        
                        if retry_after:
                            # Use retry-after but cap at max_delay to prevent extremely long waits
                            delay = min(float(retry_after), max_delay)
                            # Skip the exponential backoff calculation for this attempt
                            logger.warning(
                                "Rate limit hit, waiting for retry-after period",
                                retry_after_seconds=retry_after,
                                actual_delay=delay,
                            )
                            await asyncio.sleep(delay)
                            continue  # Retry immediately after waiting
                    elif status_code == 503:
                        retry_reason = "Service unavailable"
                    elif status_code == 502:
                        retry_reason = "Bad gateway"
                    elif status_code == 500:
                        retry_reason = "Internal server error"
            
            # Check for retryable exceptions
            elif isinstance(e, retryable_exceptions):
                should_retry = True
                retry_reason = f"{type(e).__name__}: {str(e)}"
            
            # If not retryable or out of retries, raise
            if not should_retry or attempt >= max_retries:
                if attempt > 0:
                    logger.error(
                        "Retry failed after all attempts",
                        total_attempts=attempt + 1,
                        error=str(e),
                        error_type=type(e).__name__,
                    )
                raise
            
            # Calculate delay with exponential backoff
            delay = min(initial_delay * (exponential_base ** attempt), max_delay)
            
            logger.warning(
                "Retrying after error",
                attempt=attempt + 1,
                max_retries=max_retries,
                delay_seconds=round(delay, 2),
                reason=retry_reason,
                error=str(e),
                error_type=type(e).__name__,
            )
            
            await asyncio.sleep(delay)
    
    # Should never reach here, but just in case
    if last_exception:
        raise last_exception
    raise RuntimeError("Retry logic failed unexpectedly")



