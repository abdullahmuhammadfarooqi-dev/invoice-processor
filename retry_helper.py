import time
import logging
import httpx
from typing import Callable, Any

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def execute_with_retry(func: Callable[[], Any], max_attempts: int = 3) -> Any:
    """
    Executes a function with exponential backoff.
    - Retries on connection errors, timeouts, and 5xx responses.
    - Fails immediately on 4xx responses (except 429).
    - Respects Retry-After header for 429 Rate Limit responses.
    """
    base_delays = [1, 2, 4] # Exponential backoff delays
    
    for attempt in range(max_attempts):
        try:
            return func()
            
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            
            # Handle Rate Limiting (429)
            if status == 429:
                retry_after = e.response.headers.get("Retry-After")
                wait_time = int(retry_after) if retry_after and retry_after.isdigit() else base_delays[attempt]
                logger.warning(f"Attempt {attempt + 1}: Rate limited, waiting {wait_time}s")
                time.sleep(wait_time)
                continue
                
            # Fail immediately on other 4xx client errors (400, 401, 404, etc.)
            if 400 <= status < 500:
                logger.error(f"Attempt {attempt + 1}: Client error {status}. Permanent failure, giving up.")
                raise e
                
            # Handle 5xx server errors (retryable)
            if status >= 500:
                delay = base_delays[attempt] if attempt < len(base_delays) else base_delays[-1]
                logger.warning(f"Attempt {attempt + 1}: Server error {status}. Retrying in {delay}s...")
                time.sleep(delay)
                continue
                
        except (httpx.RequestError, httpx.TimeoutException) as e:
            # Handle network/connection errors (retryable)
            delay = base_delays[attempt] if attempt < len(base_delays) else base_delays[-1]
            logger.warning(f"Attempt {attempt + 1}: Network error ({type(e).__name__}). Retrying in {delay}s...")
            time.sleep(delay)
            continue
            
    # If we exhaust all attempts
    logger.error("All retry attempts exhausted.")
    raise Exception("Max retries exceeded for external call.")