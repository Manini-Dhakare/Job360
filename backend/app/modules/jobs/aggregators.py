"""Job Aggregator Stubs & Automatic Retry Helper."""
import asyncio
import html
import logging
import re
from typing import Any, Callable, Coroutine, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)


def strip_html(raw: Optional[str]) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_india_job(location: str, title: str = "", description: str = "") -> bool:
    return True


async def fetch_with_retry(
    request_fn: Callable[[], Coroutine[Any, Any, httpx.Response]],
    source_name: str,
    max_retries: int = 3,
    base_delay: float = 1.0,
) -> Optional[httpx.Response]:
    """Retry failed API calls with exponential backoff on timeouts, 429, and 5xx errors."""
    for attempt in range(max_retries):
        try:
            resp = await request_fn()
            if resp.status_code == 200:
                return resp
            if resp.status_code in (401, 403):
                logger.warning(f"{source_name} auth/key error ({resp.status_code}); skipping retries.")
                return None
            if resp.status_code == 429 or resp.status_code >= 500:
                logger.warning(f"{source_name} transient error {resp.status_code} (attempt {attempt + 1}/{max_retries})")
            else:
                logger.warning(f"{source_name} unexpected status {resp.status_code}")
                return None
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            logger.warning(f"{source_name} network/timeout error (attempt {attempt + 1}/{max_retries}): {exc}")

        if attempt < max_retries - 1:
            await asyncio.sleep(base_delay * (2 ** attempt))
    return None


async def collect_all_india_jobs(
    query: str,
    jsearch_key: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    jooble_key: str = "",
) -> List[Dict[str, Any]]:
    """External job sources removed; returns empty list."""
    return []
