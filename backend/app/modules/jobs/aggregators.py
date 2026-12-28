"""India-Only Multi-Portal Job Aggregators & Timestamp Parsers."""
import asyncio
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx
import pybreaker

from app.core.logging import logger

# Circuit breakers prevent one failing external portal from blocking the sync pipeline
_aggregator_breaker = pybreaker.CircuitBreaker(fail_max=5, reset_timeout=60)

INDIA_LOCATIONS = (
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "mumbai",
    "navi mumbai",
    "thane",
    "delhi",
    "new delhi",
    "ncr",
    "noida",
    "greater noida",
    "gurgaon",
    "gurugram",
    "chennai",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "chandigarh",
    "kochi",
    "cochin",
    "thiruvananthapuram",
    "trivandrum",
    "indore",
    "bhopal",
    "nagpur",
    "surat",
    "vadodara",
    "coimbatore",
    "lucknow",
    "bhubaneswar",
    "visakhapatnam",
    "vizag",
    "mysuru",
    "mysore",
    "mohali",
    "patna",
    "guwahati",
    "pan india",
    "karnataka",
    "maharashtra",
    "tamil nadu",
    "telangana",
    "uttar pradesh",
    "haryana",
    "west bengal",
    "gujarat",
    "kerala",
    "rajasthan",
)

NON_INDIA_MARKERS = (
    "united states",
    "usa",
    "u.s.",
    "us-remote",
    "us remote",
    "remote-us",
    "us",
    "uk-remote",
    "eu-remote",
    "apac",
    "latam",
    "san francisco",
    "new york",
    "seattle",
    "austin",
    "boston",
    "los angeles",
    "chicago",
    "united kingdom",
    "london",
    "manchester",
    "canada",
    "toronto",
    "vancouver",
    "germany",
    "berlin",
    "munich",
    "france",
    "paris",
    "netherlands",
    "amsterdam",
    "australia",
    "sydney",
    "melbourne",
    "singapore",
    "dubai",
    "united arab emirates",
    "uae",
    "europe",
    "emea",
    "north america",
    "latin america",
    "us only",
    "uk only",
    "eu only",
    "canada only",
    "remote - us",
    "remote (us)",
)

GREENHOUSE_INDIA_BOARDS = (
    "razorpay",
    "browserstack",
    "postman",
    "chargebee",
    "databricks",
    "stripe",
    "phonepe",
    "groww",
    "urbancompany",
    "gitlab",
    "coinbase",
    "notion",
    "figma",
    "airbnb",
    "reddit",
    "scaleai",
    "vercel",
    "retool",
    "gusto",
    "brex",
    "rippling",
)

LEVER_INDIA_BOARDS = (
    "meesho",
    "cred",
    "hevodata",
    "palantir",
    "spotify",
    "wealthfront",
    "ro",
)

# Public Ashby job board slugs (keyless JSON API with compensation data)
ASHBY_BOARDS = (
    "linear",
    "ramp",
    "supabase",
    "langchain",
    "replit",
    "openai",
    "anthropic",
    "perplexity",
    "posthog",
    "resend",
    "cal",
    "coder",
    "neon",
    "modal",
    "cursor",
    "lovable",
)

# Official We Work Remotely public RSS feeds (attribution links retained in source_url)
WWR_RSS_FEEDS = (
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
    "https://weworkremotely.com/categories/remote-product-jobs.rss",
    "https://weworkremotely.com/categories/remote-design-jobs.rss",
    "https://weworkremotely.com/categories/remote-sales-and-marketing-jobs.rss",
    "https://weworkremotely.com/categories/remote-management-and-finance-jobs.rss",
    "https://weworkremotely.com/categories/remote-customer-support-jobs.rss",
)

WORLDWIDE_REMOTE_MARKERS = (
    "anywhere",
    "worldwide",
    "global",
    "work from anywhere",
    "remote - anywhere",
    "anywhere in the world",
    "all locations",
    "100% remote",
    "fully remote",
)

_DEFAULT_USER_AGENT = "Job360Aggregator/1.0 (+https://job360.ai)"

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"[ \t]+")
_NEWLINE_RE = re.compile(r"\n{3,}")
_RELATIVE_TIME_RE = re.compile(
    r"(\d+)\+?\s*(minute|min|hour|hr|day|week|month)s?\s*ago",
    re.IGNORECASE,
)


def strip_html(raw: Optional[str]) -> str:
    """Convert HTML (including double-escaped ATS entities) to clean plain text."""
    if not raw:
        return ""
    text = html.unescape(html.unescape(raw))
    text = re.sub(r"<(br|p|div|li|tr|h[1-6])[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = _HTML_TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _WHITESPACE_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    text = _NEWLINE_RE.sub("\n\n", text)
    return text.strip()


def _contains_word_or_phrase(haystack: str, phrases: Tuple[str, ...]) -> bool:
    for phrase in phrases:
        if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", haystack):
            return True
    return False


def is_india_job(location: str, title: str = "", description: str = "") -> bool:
    """Return True only when the job is located in India or explicitly hiring in India."""
    loc_low = (location or "").strip().lower()
    if not loc_low:
        return False

    if _contains_word_or_phrase(loc_low, INDIA_LOCATIONS):
        return True

    # Reject explicit non-India locations that do not mention India
    if _contains_word_or_phrase(loc_low, NON_INDIA_MARKERS):
        return False

    # For generic remote strings ("Remote", "Work from home"), check title (not footer boilerplate)
    if "remote" in loc_low or "work from home" in loc_low or "anywhere" in loc_low:
        title_low = (title or "").lower()
        return _contains_word_or_phrase(title_low, INDIA_LOCATIONS)

    return False


def is_india_or_global_remote_job(
    location: str,
    title: str = "",
    description: str = "",
    is_remote: bool = False,
) -> bool:
    """Return True for India-based jobs OR worldwide/unrestricted remote roles."""
    if is_india_job(location, title, description):
        return True

    loc_low = (location or "").strip().lower()
    if not loc_low:
        return bool(is_remote)

    # Explicitly reject region-locked remote roles that don't include India
    if _contains_word_or_phrase(loc_low, NON_INDIA_MARKERS):
        return False

    if _contains_word_or_phrase(loc_low, WORLDWIDE_REMOTE_MARKERS):
        return True

    if is_remote and loc_low in ("remote", "remote role", "work from home", "wfh", "global remote"):
        return True

    return False


def parse_posted_at(raw_value: Any) -> datetime:
    """Parse ISO-8601, RFC-2822, Unix epoch, or relative strings into UTC naive datetime."""
    now = datetime.utcnow()
    if raw_value is None or raw_value == "":
        return now

    # Numeric Unix timestamp (seconds or milliseconds)
    if isinstance(raw_value, (int, float)):
        ts = float(raw_value)
        if ts > 1e12:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            return now

    raw_str = str(raw_value).strip()
    if not raw_str:
        return now

    if raw_str.isdigit():
        return parse_posted_at(int(raw_str))

    # ISO-8601 (handles trailing Z or timezone offsets)
    iso_candidate = raw_str.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except ValueError:
        pass

    # RFC-2822 (RSS pubDate)
    try:
        dt = parsedate_to_datetime(raw_str)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except (TypeError, ValueError):
        pass

    # Relative time strings ("3 hours ago", "2 days ago", "today", "yesterday")
    low = raw_str.lower()
    if "just now" in low or "today" in low:
        return now
    if "yesterday" in low:
        return now - timedelta(days=1)

    match = _RELATIVE_TIME_RE.search(low)
    if match:
        qty = int(match.group(1))
        unit = match.group(2)
        if unit.startswith("min"):
            return now - timedelta(minutes=qty)
        if unit.startswith(("hour", "hr")):
            return now - timedelta(hours=qty)
        if unit == "day":
            return now - timedelta(days=qty)
        if unit == "week":
            return now - timedelta(weeks=qty)
        if unit == "month":
            return now - timedelta(days=qty * 30)

    return now


def _normalize_location(location: str) -> str:
    clean = (location or "").strip()
    if not clean:
        return "India"
    if "india" not in clean.lower() and _contains_word_or_phrase(clean.lower(), INDIA_LOCATIONS):
        return f"{clean}, India"
    return clean


async def fetch_jsearch_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via JSearch (aggregates Naukri, LinkedIn, Indeed, Glassdoor, Foundit, etc.)."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(
            "https://jsearch.p.rapidapi.com/search-v2",
            params={
                "query": f"{query} in India",
                "num_pages": "3",
                "country": "in",
                "date_posted": "all",
            },
            headers={
                "X-RapidAPI-Key": api_key,
                "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
            },
        )
        if resp.status_code != 200:
            logger.warning(
                f"JSearch India returned {resp.status_code}: {resp.text[:200]}"
            )
            return []
        raw_data = resp.json().get("data")
        jobs_list = (
            raw_data.get("jobs", [])
            if isinstance(raw_data, dict)
            else (raw_data if isinstance(raw_data, list) else [])
        )
        for j in jobs_list[:50]:
            city = j.get("job_city") or ""
            state = j.get("job_state") or ""
            raw_country = (j.get("job_country") or "India").strip()
            country = "India" if raw_country.upper() == "IN" else raw_country
            loc = ", ".join(part for part in (city, state, country) if part) or "India"
            title = j.get("job_title") or "Software Engineer"
            desc = strip_html(j.get("job_description") or title)
            if not is_india_job(loc, title, desc):
                continue

            posted_raw = j.get("job_posted_at_datetime_utc") or j.get("job_posted_at_timestamp")
            publisher = (j.get("job_publisher") or "Google Jobs India").strip()
            items.append(
                {
                    "company": j.get("employer_name") or "Company",
                    "domain": "",
                    "source_name": publisher,
                    "source_type": "API",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": bool(j.get("job_is_remote")),
                    "salary_min": j.get("job_min_salary"),
                    "salary_max": j.get("job_max_salary"),
                    "source_url": j.get("job_apply_link") or j.get("job_google_link") or "https://www.linkedin.com/jobs",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(posted_raw),
                }
            )
    except Exception as exc:
        logger.warning(f"JSearch India fetch error: {exc}")
    return items


async def fetch_careerjet_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
    locale_code: str = "en_IN",
    user_ip: str = "127.0.0.1",
    location: str = "India",
    referer_url: str = "https://job360.ai/explore",
    page_size: int = 100,
    max_pages: int = 5,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Careerjet Public API v4 (HTTP Basic Auth)."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    headers = {
        "content-type": "application/json",
        "Referer": referer_url,
    }
    try:
        responses = await asyncio.gather(
            *(
                client.get(
                    "https://search.api.careerjet.net/v4/query",
                    params={
                        "locale_code": locale_code or "en_IN",
                        "keywords": query or "software engineer",
                        "location": location or "India",
                        "sort": "date",
                        "page": page,
                        "page_size": page_size,
                        "user_ip": user_ip or "127.0.0.1",
                        "user_agent": _DEFAULT_USER_AGENT,
                    },
                    auth=(api_key, ""),
                    headers=headers,
                    timeout=25.0,
                )
                for page in range(1, max_pages + 1)
            ),
            return_exceptions=True,
        )
        for resp in responses:
            if not isinstance(resp, httpx.Response):
                continue
            if resp.status_code != 200:
                logger.warning(
                    f"Careerjet v4 returned {resp.status_code}: {resp.text[:200]}"
                )
                continue
            jobs = resp.json().get("jobs", [])
            if not isinstance(jobs, list) or not jobs:
                continue
            for j in jobs:
                if not isinstance(j, dict):
                    continue
                loc = (j.get("locations") or "India").strip()
                title = strip_html(j.get("title") or "Software Engineer")
                desc = strip_html(j.get("description") or title)
                if not is_india_job(loc, title, desc):
                    continue
                items.append(
                    {
                        "company": (j.get("company") or "Company").strip()[:255],
                        "domain": "",
                        "source_name": "Careerjet India",
                        "source_type": "API",
                        "title": title[:255],
                        "location": _normalize_location(loc)[:255],
                        "is_remote": "remote" in f"{title} {loc} {desc}".lower(),
                        "salary_min": j.get("salary_min"),
                        "salary_max": j.get("salary_max"),
                        "source_url": j.get("url") or "https://www.careerjet.co.in",
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("date")),
                    }
                )
    except Exception as exc:
        logger.warning(f"Careerjet India fetch error: {exc}")
    return items


async def fetch_adzuna_india(
    client: httpx.AsyncClient,
    query: str,
    app_id: str,
    app_key: str,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Adzuna India official API."""
    if not app_id or not app_key:
        return []
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(
            "https://api.adzuna.com/v1/api/jobs/in/search/1",
            params={
                "app_id": app_id,
                "app_key": app_key,
                "what": query,
                "where": "India",
                "results_per_page": 20,
                "content-type": "application/json",
            },
        )
        if resp.status_code != 200:
            return []
        for j in resp.json().get("results", []):
            company_obj = j.get("company") or {}
            loc_obj = j.get("location") or {}
            loc = loc_obj.get("display_name") or "India"
            title = strip_html(j.get("title") or "Software Engineer")
            desc = strip_html(j.get("description") or title)
            if not is_india_job(loc, title, desc):
                continue

            items.append(
                {
                    "company": company_obj.get("display_name") or "Company",
                    "domain": "",
                    "source_name": "Adzuna India",
                    "source_type": "API",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": "remote" in f"{title} {loc} {desc}".lower(),
                    "salary_min": j.get("salary_min"),
                    "salary_max": j.get("salary_max"),
                    "source_url": j.get("redirect_url") or "https://www.adzuna.in",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("created")),
                }
            )
    except Exception as exc:
        logger.warning(f"Adzuna India fetch error: {exc}")
    return items


async def fetch_jooble_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Jooble official API (pages 1 to 4)."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    try:
        responses = await asyncio.gather(
            *(
                client.post(
                    f"https://jooble.org/api/{api_key}",
                    json={"keywords": query, "location": "India", "page": str(p)},
                )
                for p in range(1, 5)
            ),
            return_exceptions=True,
        )
        for resp in responses:
            if not isinstance(resp, httpx.Response) or resp.status_code != 200:
                continue
            for j in resp.json().get("jobs", []):
                loc = j.get("location") or "India"
                title = strip_html(j.get("title") or "Software Engineer")
                desc = strip_html(j.get("snippet") or title)
                if not is_india_job(loc, title, desc):
                    continue

                items.append(
                    {
                        "company": j.get("company") or "Company",
                        "domain": "",
                        "source_name": j.get("source") or "Jooble India",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc),
                        "is_remote": "remote" in f"{title} {loc}".lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": j.get("link") or "https://in.jooble.org",
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("updated")),
                    }
                )
    except Exception as exc:
        logger.warning(f"Jooble India fetch error: {exc}")
    return items


def _location_allowed(
    location: str,
    title: str = "",
    description: str = "",
    is_remote: bool = False,
    include_global_remote: bool = False,
) -> bool:
    if include_global_remote:
        return is_india_or_global_remote_job(location, title, description, is_remote=is_remote)
    return is_india_job(location, title, description)


async def _fetch_single_greenhouse_board(
    client: httpx.AsyncClient,
    board: str,
    include_global_remote: bool = False,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
            params={"content": "true"},
        )
        if resp.status_code != 200:
            return []
        for j in resp.json().get("jobs", []):
            loc = (j.get("location") or {}).get("name") or ""
            title = j.get("title") or "Engineer"
            desc = strip_html(j.get("content") or f"{title} at {board.capitalize()} ({loc}).")
            is_rem = "remote" in loc.lower()
            if not _location_allowed(loc, title, desc, is_remote=is_rem, include_global_remote=include_global_remote):
                continue

            posted_raw = j.get("updated_at") or j.get("first_published")
            items.append(
                {
                    "company": board.capitalize(),
                    "domain": f"{board}.com",
                    "source_name": "Greenhouse ATS",
                    "source_type": "FEED",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": is_rem,
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("absolute_url") or f"https://boards.greenhouse.io/{board}",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(posted_raw),
                }
            )
            if len(items) >= 40:
                break
    except Exception as exc:
        logger.debug(f"Greenhouse board {board} skipped: {exc}")
    return items


async def fetch_greenhouse_india(
    client: httpx.AsyncClient,
    include_global_remote: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch India-based (and optionally global remote) roles from public Greenhouse portals."""
    batches = await asyncio.gather(
        *[_fetch_single_greenhouse_board(client, b, include_global_remote=include_global_remote) for b in GREENHOUSE_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_lever_board(
    client: httpx.AsyncClient,
    board: str,
    include_global_remote: bool = False,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(f"https://api.lever.co/v0/postings/{board}", params={"mode": "json"})
        if resp.status_code != 200:
            return []
        postings = resp.json()
        if not isinstance(postings, list):
            return []
        for j in postings:
            cats = j.get("categories") or {}
            loc = cats.get("location") or ""
            title = j.get("text") or "Engineer"
            desc = strip_html(j.get("descriptionPlain") or j.get("description") or title)
            is_rem = "remote" in loc.lower() or "remote" in (j.get("workplaceType") or "").lower()
            if not _location_allowed(loc, title, desc, is_remote=is_rem, include_global_remote=include_global_remote):
                continue

            items.append(
                {
                    "company": board.capitalize(),
                    "domain": f"{board}.com",
                    "source_name": "Lever ATS",
                    "source_type": "FEED",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": is_rem,
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("hostedUrl") or j.get("applyUrl") or f"https://jobs.lever.co/{board}",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("createdAt")),
                }
            )
            if len(items) >= 40:
                break
    except Exception as exc:
        logger.debug(f"Lever board {board} skipped: {exc}")
    return items


async def fetch_lever_india(
    client: httpx.AsyncClient,
    include_global_remote: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch India-based (and optionally global remote) roles from public Lever portals."""
    batches = await asyncio.gather(
        *[_fetch_single_lever_board(client, b, include_global_remote=include_global_remote) for b in LEVER_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_ashby_board(
    client: httpx.AsyncClient,
    board: str,
    include_global_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch jobs from a public keyless Ashby ATS job board JSON API."""
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(
            f"https://api.ashbyhq.com/posting-api/job-board/{board}",
            params={"includeCompensation": "true"},
        )
        if resp.status_code != 200:
            return []
        jobs = resp.json().get("jobs", [])
        if not isinstance(jobs, list):
            return []
        for j in jobs:
            loc = (j.get("location") or "").strip()
            workplace = (j.get("workplaceType") or "").strip().lower()
            is_rem = bool(j.get("isRemote")) or "remote" in workplace or "remote" in loc.lower()
            title = j.get("title") or "Engineer"
            desc = strip_html(
                j.get("descriptionPlain") or j.get("descriptionHtml") or f"{title} at {board.capitalize()}."
            )
            if not _location_allowed(loc, title, desc, is_remote=is_rem, include_global_remote=include_global_remote):
                continue

            sal_min = None
            sal_max = None
            comp = j.get("compensation") or {}
            tiers = comp.get("compensationTiers") or []
            if tiers and isinstance(tiers, list):
                components = (tiers[0] or {}).get("components") or []
                for c in components:
                    if isinstance(c, dict) and c.get("minValue") is not None:
                        sal_min = c.get("minValue")
                        sal_max = c.get("maxValue")
                        break

            items.append(
                {
                    "company": board.capitalize(),
                    "domain": f"{board}.com",
                    "source_name": "Ashby ATS",
                    "source_type": "FEED",
                    "title": title,
                    "location": _normalize_location(loc or ("Remote (Global)" if is_rem else "India")),
                    "is_remote": is_rem,
                    "salary_min": sal_min,
                    "salary_max": sal_max,
                    "source_url": j.get("jobUrl") or j.get("applyUrl") or f"https://jobs.ashbyhq.com/{board}",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("publishedAt")),
                }
            )
            if len(items) >= 40:
                break
    except Exception as exc:
        logger.debug(f"Ashby board {board} skipped: {exc}")
    return items


async def fetch_ashby_jobs(
    client: httpx.AsyncClient,
    include_global_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch roles from public keyless Ashby startup career portals."""
    batches = await asyncio.gather(
        *[_fetch_single_ashby_board(client, b, include_global_remote=include_global_remote) for b in ASHBY_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def fetch_india_remote_boards(
    client: httpx.AsyncClient,
    query: str,
    include_global_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch public Remotive & Arbeitnow listings filtered for India or global remote."""
    items: List[Dict[str, Any]] = []
    try:
        remotive = await client.get(
            "https://remotive.com/api/remote-jobs",
            params={"search": query, "limit": 50},
        )
        if remotive.status_code == 200:
            for j in remotive.json().get("jobs", []):
                loc = j.get("candidate_required_location") or ""
                title = j.get("title") or "Software Engineer"
                desc = strip_html(j.get("description") or title)
                if not _location_allowed(loc, title, desc, is_remote=True, include_global_remote=include_global_remote):
                    continue
                items.append(
                    {
                        "company": j.get("company_name") or "Remote Company",
                        "domain": "",
                        "source_name": "Remotive",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc or "Remote (Global)"),
                        "is_remote": True,
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": j.get("url") or "https://remotive.com",
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("publication_date")),
                    }
                )
    except Exception as exc:
        logger.debug(f"Remotive fetch skipped: {exc}")

    try:
        arbeit = await client.get("https://www.arbeitnow.com/api/job-board-api")
        if arbeit.status_code == 200:
            for j in arbeit.json().get("data", []):
                loc = j.get("location") or ""
                title = j.get("title") or "Software Engineer"
                desc = strip_html(j.get("description") or title)
                is_rem = bool(j.get("remote"))
                if not _location_allowed(loc, title, desc, is_remote=is_rem, include_global_remote=include_global_remote):
                    continue
                items.append(
                    {
                        "company": j.get("company_name") or "Company",
                        "domain": "",
                        "source_name": "Arbeitnow",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc),
                        "is_remote": is_rem,
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": j.get("url") or "https://www.arbeitnow.com",
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("created_at")),
                    }
                )
    except Exception as exc:
        logger.debug(f"Arbeitnow fetch skipped: {exc}")

    return items


def parse_wwr_rss(
    xml_text: str,
    include_global_remote: bool = True,
    max_items: int = 40,
) -> List[Dict[str, Any]]:
    """Parse We Work Remotely RSS feed into normalized job dicts."""
    items: List[Dict[str, Any]] = []
    if not xml_text:
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    for elem in root.findall(".//item")[:max_items]:
        raw_title = (elem.findtext("title") or "").strip()
        if not raw_title:
            continue

        # WWR format is typically "Company Name: Job Title"
        if ":" in raw_title:
            company_part, title_part = raw_title.split(":", 1)
            company = company_part.strip() or "Remote Company"
            title = title_part.strip() or raw_title
        else:
            company = "Remote Company"
            title = raw_title

        region = (elem.findtext("region") or "").strip()
        loc = region or "Anywhere in the World"
        link = (elem.findtext("link") or "https://weworkremotely.com").strip()
        desc = strip_html(elem.findtext("description") or title)
        pub_date = elem.findtext("pubDate")

        if not _location_allowed(loc, title, desc, is_remote=True, include_global_remote=include_global_remote):
            continue

        items.append(
            {
                "company": company[:255],
                "domain": "",
                "source_name": "We Work Remotely",
                "source_type": "FEED",
                "title": title[:255],
                "location": _normalize_location(loc),
                "is_remote": True,
                "salary_min": None,
                "salary_max": None,
                "source_url": link,
                "description": desc[:3500],
                "posted_at": parse_posted_at(pub_date),
            }
        )
    return items


async def fetch_weworkremotely_jobs(
    client: httpx.AsyncClient,
    include_global_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch remote jobs from official We Work Remotely public RSS feeds."""
    responses = await asyncio.gather(
        *(
            client.get(url, headers={"User-Agent": _DEFAULT_USER_AGENT})
            for url in WWR_RSS_FEEDS
        ),
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for resp in responses:
        if isinstance(resp, httpx.Response) and resp.status_code == 200:
            items.extend(parse_wwr_rss(resp.text, include_global_remote=include_global_remote))
    return items


async def fetch_remoteok_jobs(
    client: httpx.AsyncClient,
    include_global_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch remote tech jobs from the public keyless RemoteOK JSON API."""
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(
            "https://remoteok.com/api",
            headers={"User-Agent": _DEFAULT_USER_AGENT},
        )
        if resp.status_code != 200:
            return []
        payload = resp.json()
        if not isinstance(payload, list):
            return []
        # First entry is RemoteOK legal/metadata notice
        for j in payload[1:80]:
            if not isinstance(j, dict):
                continue
            title = (j.get("position") or "").strip()
            if not title:
                continue
            loc = (j.get("location") or "").strip() or "Remote (Global)"
            desc = strip_html(j.get("description") or title)
            if not _location_allowed(loc, title, desc, is_remote=True, include_global_remote=include_global_remote):
                continue

            sal_min = j.get("salary_min") or None
            sal_max = j.get("salary_max") or None
            items.append(
                {
                    "company": (j.get("company") or "Remote Company").strip()[:255],
                    "domain": "",
                    "source_name": "RemoteOK",
                    "source_type": "API",
                    "title": title[:255],
                    "location": _normalize_location(loc),
                    "is_remote": True,
                    "salary_min": sal_min if sal_min else None,
                    "salary_max": sal_max if sal_max else None,
                    "source_url": j.get("apply_url") or j.get("url") or "https://remoteok.com",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("date") or j.get("epoch")),
                }
            )
    except Exception as exc:
        logger.debug(f"RemoteOK fetch skipped: {exc}")
    return items


async def fetch_jobicy_jobs(
    client: httpx.AsyncClient,
    include_global_remote: bool = True,
) -> List[Dict[str, Any]]:
    """Fetch remote jobs from the public keyless Jobicy JSON API."""
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(
            "https://jobicy.com/api/jobs",
            params={"count": 50, "geo": "anywhere"},
            headers={"User-Agent": _DEFAULT_USER_AGENT},
        )
        if resp.status_code != 200:
            return []
        jobs = resp.json().get("jobs", [])
        if not isinstance(jobs, list):
            return []
        for j in jobs:
            title = (j.get("jobTitle") or "").strip()
            if not title:
                continue
            loc = (j.get("jobGeo") or "Anywhere").strip()
            desc = strip_html(j.get("jobDescription") or j.get("jobExcerpt") or title)
            if not _location_allowed(loc, title, desc, is_remote=True, include_global_remote=include_global_remote):
                continue

            sal_min = j.get("annualSalaryMin") or j.get("salaryMin") or None
            sal_max = j.get("annualSalaryMax") or j.get("salaryMax") or None
            items.append(
                {
                    "company": (j.get("companyName") or "Remote Company").strip()[:255],
                    "domain": "",
                    "source_name": "Jobicy",
                    "source_type": "API",
                    "title": title[:255],
                    "location": _normalize_location(loc),
                    "is_remote": True,
                    "salary_min": sal_min,
                    "salary_max": sal_max,
                    "source_url": j.get("url") or "https://jobicy.com",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("pubDate")),
                }
            )
    except Exception as exc:
        logger.debug(f"Jobicy fetch skipped: {exc}")
    return items


def parse_rss_jobs(xml_text: str, source_name: str, default_url: str) -> List[Dict[str, Any]]:
    """Parse standard RSS 2.0 or Atom job feeds into normalized India job dicts."""
    items: List[Dict[str, Any]] = []
    if not xml_text:
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    for elem in root.findall(".//item")[:15]:
        title = (elem.findtext("title") or "").strip()
        link = (elem.findtext("link") or default_url).strip()
        desc = strip_html(elem.findtext("description") or title)
        pub_date = elem.findtext("pubDate") or elem.findtext("dc:date")
        if not title:
            continue
        items.append(
            {
                "company": source_name,
                "domain": "",
                "source_name": source_name,
                "source_type": "FEED",
                "title": title[:255],
                "location": "India",
                "is_remote": "remote" in f"{title} {desc}".lower(),
                "salary_min": None,
                "salary_max": None,
                "source_url": link,
                "description": desc[:3500],
                "posted_at": parse_posted_at(pub_date),
            }
        )
    return items


async def fetch_themuse_jobs(
    client: httpx.AsyncClient,
    api_key: str = "",
    include_global_remote: bool = True,
    max_pages: int = 3,
) -> List[Dict[str, Any]]:
    """Fetch jobs from The Muse public API (works free; optional API key raises rate limit)."""
    items: List[Dict[str, Any]] = []
    headers: Dict[str, str] = {"User-Agent": _DEFAULT_USER_AGENT}
    if api_key:
        headers["X-Muse-Api-Key"] = api_key

    try:
        for page in range(1, max_pages + 1):
            params: Dict[str, Any] = {"page": page}
            if api_key:
                params["api_key"] = api_key
            resp = await client.get(
                "https://www.themuse.com/api/public/jobs",
                params=params,
                headers=headers,
            )
            if resp.status_code != 200:
                break
            results = resp.json().get("results", [])
            if not isinstance(results, list) or not results:
                break
            for j in results:
                title = (j.get("name") or "").strip()
                if not title:
                    continue
                locations = j.get("locations") or []
                loc_names = [
                    (l.get("name") or "").strip()
                    for l in locations
                    if isinstance(l, dict) and l.get("name")
                ]
                loc = ", ".join(loc_names) or "Remote"
                is_rem = "remote" in loc.lower() or "flexible" in loc.lower()
                desc = strip_html(j.get("contents") or title)
                if not _location_allowed(
                    loc,
                    title,
                    desc,
                    is_remote=is_rem,
                    include_global_remote=include_global_remote,
                ):
                    continue

                company_obj = j.get("company") or {}
                refs = j.get("refs") or {}
                items.append(
                    {
                        "company": (company_obj.get("name") or "Company").strip()[:255],
                        "domain": "",
                        "source_name": "The Muse",
                        "source_type": "API",
                        "title": title[:255],
                        "location": _normalize_location(loc)[:255],
                        "is_remote": is_rem,
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": refs.get("landing_page") or "https://www.themuse.com/jobs",
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("publication_date")),
                    }
                )
    except Exception as exc:
        logger.debug(f"The Muse fetch skipped: {exc}")
    return items


async def fetch_apify_naukri_jobs(
    client: httpx.AsyncClient,
    query: str,
    api_token: str = "",
    actor_id: str = "blackfalcondata~naukri-jobs-feed",
    max_results: int = 30,
) -> List[Dict[str, Any]]:
    """Fetch India jobs from Naukri via Apify Actor (low-cost pay-per-result)."""
    if not api_token or not actor_id:
        return []
    items: List[Dict[str, Any]] = []
    try:
        actor_timeout = "120" if max_results > 50 else "45"
        http_timeout = 135.0 if max_results > 50 else 50.0
        resp = await client.post(
            f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items",
            params={"token": api_token, "timeout": actor_timeout},
            json={
                "keyword": query or "software engineer",
                "location": "India",
                "maxResults": max_results,
                "fetchDetails": False,
            },
            timeout=http_timeout,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"Apify Naukri returned {resp.status_code}: {resp.text[:200]}")
            return []
        rows = resp.json()
        if not isinstance(rows, list):
            return []
        for j in rows:
            if not isinstance(j, dict):
                continue
            title = (j.get("title") or "").strip()
            if not title:
                continue
            loc = (j.get("location") or "India").strip()
            skills_list = j.get("skills") or []
            skills_str = ", ".join(str(s) for s in skills_list if s)
            exp_text = (j.get("experienceText") or "").strip()
            desc_parts = [f"{title} at {j.get('companyName') or 'Company'} ({loc})."]
            if exp_text:
                desc_parts.append(f"Experience: {exp_text}.")
            if skills_str:
                desc_parts.append(f"Skills: {skills_str}.")
            if j.get("description"):
                desc_parts.append(strip_html(str(j.get("description"))))
            desc = " ".join(desc_parts)

            if not is_india_job(loc, title, desc):
                continue

            items.append(
                {
                    "company": (j.get("companyName") or "Company").strip()[:255],
                    "domain": "",
                    "source_name": "Naukri",
                    "source_type": "API",
                    "title": title[:255],
                    "location": _normalize_location(loc)[:255],
                    "is_remote": "remote" in f"{title} {loc} {desc}".lower(),
                    "salary_min": j.get("salaryMin"),
                    "salary_max": j.get("salaryMax"),
                    "source_url": j.get("portalUrl") or "https://www.naukri.com",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("createdDate")),
                }
            )
    except Exception as exc:
        logger.warning(f"Apify Naukri fetch skipped: {exc}")
    return items


async def fetch_apify_linkedin_jobs(
    client: httpx.AsyncClient,
    query: str,
    api_token: str = "",
    actor_id: str = "valig~linkedin-jobs-scraper",
    limit: int = 30,
) -> List[Dict[str, Any]]:
    """Fetch India jobs from LinkedIn via Apify Actor (low-cost pay-per-result)."""
    if not api_token or not actor_id:
        return []
    items: List[Dict[str, Any]] = []
    try:
        actor_timeout = "120" if limit > 50 else "60"
        http_timeout = 135.0 if limit > 50 else 75.0
        resp = await client.post(
            f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items",
            params={"token": api_token, "timeout": actor_timeout},
            json={
                "keywords": query or "software engineer",
                "location": "India",
                "limit": limit,
            },
            timeout=http_timeout,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"Apify LinkedIn returned {resp.status_code}: {resp.text[:200]}")
            return []
        rows = resp.json()
        if not isinstance(rows, list):
            return []
        for j in rows:
            if not isinstance(j, dict):
                continue
            title = (j.get("title") or "").strip()
            if not title:
                continue
            loc = (j.get("location") or "India").strip()
            desc = strip_html(str(j.get("description") or title))
            if not is_india_job(loc, title, desc):
                continue

            items.append(
                {
                    "company": (j.get("companyName") or "Company").strip()[:255],
                    "domain": "",
                    "source_name": "LinkedIn",
                    "source_type": "API",
                    "title": title[:255],
                    "location": _normalize_location(loc)[:255],
                    "is_remote": "remote" in f"{title} {loc} {desc}".lower(),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("url") or "https://in.linkedin.com/jobs",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("postedDate") or j.get("postedTimeAgo")),
                }
            )
    except Exception as exc:
        logger.warning(f"Apify LinkedIn fetch skipped: {exc}")
    return items


async def fetch_brightdata_jobs(
    client: httpx.AsyncClient,
    query: str,
    api_key: str = "",
    dataset_id: str = "",
    source_name: str = "LinkedIn",
    limit_per_input: int = 30,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Bright Data Web Scraper API v3 (keyword discovery)."""
    if not api_key or not dataset_id:
        return []
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.post(
            "https://api.brightdata.com/datasets/v3/scrape",
            params={
                "dataset_id": dataset_id,
                "format": "json",
                "type": "discover_new",
                "discover_by": "keyword",
                "limit_per_input": str(limit_per_input),
            },
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=[
                {
                    "location": "India",
                    "keyword": query or "software engineer",
                }
            ],
            timeout=65.0,
        )
        if resp.status_code == 202:
            snapshot_id = (resp.json() or {}).get("snapshot_id")
            logger.info(f"Bright Data {source_name} queued async snapshot={snapshot_id}")
            return []
        if resp.status_code != 200:
            logger.warning(f"Bright Data {source_name} returned {resp.status_code}: {resp.text[:200]}")
            return []
        rows = resp.json()
        if not isinstance(rows, list):
            return []
        for j in rows:
            if not isinstance(j, dict):
                continue
            title = (j.get("job_title") or j.get("title") or "").strip()
            if not title:
                continue
            loc = (j.get("job_location") or j.get("location") or "India").strip()
            desc = strip_html(str(j.get("job_summary") or j.get("description") or title))
            if not is_india_job(loc, title, desc):
                continue
            company_name = (j.get("company_name") or j.get("company") or "Company").strip()[:255]
            items.append(
                {
                    "company": company_name,
                    "domain": "",
                    "source_name": source_name,
                    "source_type": "API",
                    "title": title[:255],
                    "location": _normalize_location(loc)[:255],
                    "is_remote": "remote" in f"{title} {loc} {desc}".lower(),
                    "salary_min": j.get("salary_min") or None,
                    "salary_max": j.get("salary_max") or None,
                    "source_url": j.get("url") or j.get("apply_link") or "",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("job_posted_date") or j.get("posted_date") or j.get("date")),
                }
            )
    except Exception as exc:
        logger.warning(f"Bright Data {source_name} fetch skipped: {exc}")
    return items


async def fetch_reefapi_naukri_jobs(
    client: httpx.AsyncClient,
    query: str,
    api_key: str = "",
    location: str = "India",
    max_pages: int = 2,
) -> List[Dict[str, Any]]:
    """Fetch India jobs from Naukri via ReefAPI (1 credit per 20 jobs)."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    headers = {"x-api-key": api_key, "content-type": "application/json"}
    try:
        responses = await asyncio.gather(
            *(
                client.post(
                    "https://api.reefapi.com/naukri/v1/search",
                    headers=headers,
                    json={
                        "keyword": query or "software engineer",
                        "location": location or "India",
                        "page": page,
                    },
                    timeout=20.0,
                )
                for page in range(1, max_pages + 1)
            ),
            return_exceptions=True,
        )
        for resp in responses:
            if not isinstance(resp, httpx.Response) or resp.status_code != 200:
                continue
            jobs = (resp.json().get("data") or {}).get("jobs") or []
            if not isinstance(jobs, list):
                continue
            for j in jobs:
                if not isinstance(j, dict):
                    continue
                title = (j.get("title") or "").strip()
                if not title:
                    continue
                comp_obj = j.get("company") or {}
                company_name = (
                    comp_obj.get("name") if isinstance(comp_obj, dict) else str(comp_obj or "Company")
                ) or "Company"
                locs = j.get("locations") or j.get("location") or []
                if isinstance(locs, list):
                    loc = ", ".join(
                        (x.get("label") or x.get("city") or str(x)) if isinstance(x, dict) else str(x)
                        for x in locs
                        if x
                    )
                else:
                    loc = str(locs or "India")
                loc = loc.strip() or "India"
                exp_obj = j.get("experience") or {}
                exp_txt = exp_obj.get("printed") if isinstance(exp_obj, dict) else ""
                sal_obj = j.get("salary") or {}
                sal_min = sal_obj.get("min_inr_per_year") if isinstance(sal_obj, dict) else None
                sal_max = sal_obj.get("max_inr_per_year") if isinstance(sal_obj, dict) else None
                skills = j.get("skills") or j.get("tags") or []
                skills_txt = ", ".join(str(s) for s in skills if s) if isinstance(skills, list) else ""
                desc_parts = [f"{title} at {company_name} ({loc})."]
                if exp_txt:
                    desc_parts.append(f"Experience: {exp_txt}.")
                if skills_txt:
                    desc_parts.append(f"Skills: {skills_txt}.")
                if j.get("description") or j.get("snippet"):
                    desc_parts.append(strip_html(str(j.get("description") or j.get("snippet"))))
                desc = " ".join(desc_parts)
                if not is_india_job(loc, title, desc):
                    continue
                items.append(
                    {
                        "company": company_name.strip()[:255],
                        "domain": "",
                        "source_name": "Naukri",
                        "source_type": "API",
                        "title": title[:255],
                        "location": _normalize_location(loc)[:255],
                        "is_remote": "remote" in f"{title} {loc} {desc}".lower(),
                        "salary_min": sal_min,
                        "salary_max": sal_max,
                        "source_url": j.get("url") or "https://www.naukri.com",
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("created_date") or j.get("posted_at") or j.get("date")),
                    }
                )
    except Exception as exc:
        logger.warning(f"ReefAPI Naukri fetch skipped: {exc}")
    return items


async def collect_all_india_jobs(
    query: str,
    jsearch_key: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    jooble_key: str = "",
    careerjet_key: str = "",
    careerjet_locale: str = "en_IN",
    careerjet_user_ip: str = "127.0.0.1",
    careerjet_location: str = "India",
    themuse_key: str = "",
    apify_token: str = "",
    apify_naukri_actor_id: str = "",
    apify_linkedin_actor_id: str = "",
    brightdata_api_key: str = "",
    brightdata_linkedin_dataset_id: str = "",
    brightdata_naukri_dataset_id: str = "",
    reefapi_key: str = "",
    include_global_remote: bool = True,
    include_static_sources: bool = True,
) -> List[Dict[str, Any]]:
    """Concurrently collect and normalize India + global-remote jobs across all providers."""
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        tasks = [
            fetch_jsearch_india(client, query, jsearch_key),
            fetch_adzuna_india(client, query, adzuna_app_id, adzuna_app_key),
            fetch_jooble_india(client, query, jooble_key),
            fetch_careerjet_india(
                client,
                query,
                careerjet_key,
                locale_code=careerjet_locale,
                user_ip=careerjet_user_ip,
                location=careerjet_location,
            ),
        ]
        if include_static_sources:
            tasks.extend(
                [
                    fetch_greenhouse_india(client, include_global_remote=include_global_remote),
                    fetch_lever_india(client, include_global_remote=include_global_remote),
                    fetch_ashby_jobs(client, include_global_remote=include_global_remote),
                    fetch_india_remote_boards(client, query, include_global_remote=include_global_remote),
                    fetch_weworkremotely_jobs(client, include_global_remote=include_global_remote),
                    fetch_remoteok_jobs(client, include_global_remote=include_global_remote),
                    fetch_jobicy_jobs(client, include_global_remote=include_global_remote),
                    fetch_themuse_jobs(
                        client,
                        api_key=themuse_key,
                        include_global_remote=include_global_remote,
                    ),
                    fetch_apify_naukri_jobs(
                        client,
                        query=query,
                        api_token=apify_token,
                        actor_id=apify_naukri_actor_id,
                    ),
                    fetch_brightdata_jobs(
                        client,
                        query=query,
                        api_key=brightdata_api_key,
                        dataset_id=brightdata_linkedin_dataset_id,
                        source_name="LinkedIn",
                    ),
                    fetch_brightdata_jobs(
                        client,
                        query=query,
                        api_key=brightdata_api_key,
                        dataset_id=brightdata_naukri_dataset_id,
                        source_name="Naukri",
                    ),
                    fetch_reefapi_naukri_jobs(
                        client,
                        query=query,
                        api_key=reefapi_key,
                        location=careerjet_location,
                    ),
                ]
            )
        results = await asyncio.gather(*tasks, return_exceptions=True)

    collected: List[Dict[str, Any]] = []
    for batch in results:
        if isinstance(batch, list):
            collected.extend(batch)
    return collected
