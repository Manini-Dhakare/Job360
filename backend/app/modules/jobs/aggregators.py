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
    "visakhapatnam",
    "vizag",
    "vijayawada",
    "mysore",
    "mysuru",
    "mangalore",
    "mangaluru",
    "madurai",
    "salem",
    "tiruchirappalli",
    "trichy",
    "patna",
    "raipur",
    "ranchi",
    "guwahati",
    "dehradun",
    "jodhpur",
    "udaipur",
    "mohali",
    "panchkula",
    "faridabad",
    "ghaziabad",
    "gandhinagar",
    "surat",
    "vadodara",
    "rajkot",
    "hubli",
    "belgaum",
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
)

LEVER_INDIA_BOARDS = (
    "meesho",
    "cred",
    "hevodata",
)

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


def parse_deadline(raw_value: Any) -> Optional[datetime]:
    """Parse an explicit application deadline from a job source; return None if absent/invalid."""
    if raw_value is None or raw_value == "":
        return None
    if isinstance(raw_value, datetime):
        return raw_value.replace(tzinfo=None) if raw_value.tzinfo else raw_value
    if isinstance(raw_value, (int, float)):
        ts = float(raw_value)
        if ts > 1e12:
            ts = ts / 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            return None
    text = str(raw_value).strip()
    if not text:
        return None
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(text)
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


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
    location: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via JSearch (aggregates Naukri, LinkedIn, Indeed, Glassdoor, Foundit, etc.)."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    loc_clean = (location or "").strip()
    search_query = f"{query} in {loc_clean}, India" if loc_clean and "india" not in loc_clean.lower() else (f"{query} in {loc_clean}" if loc_clean else f"{query} in India")
    try:
        resp = await client.get(
            "https://jsearch.p.rapidapi.com/search-v2",
            params={
                "query": search_query,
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
            deadline_raw = j.get("job_offer_expiration_datetime_utc") or j.get("job_offer_expiration_timestamp")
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
                    "application_deadline": parse_deadline(deadline_raw),
                }
            )
    except Exception as exc:
        logger.warning(f"JSearch India fetch error: {exc}")
    return items


async def fetch_adzuna_india(
    client: httpx.AsyncClient,
    query: str,
    app_id: str,
    app_key: str,
    location: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Adzuna India official API."""
    if not app_id or not app_key:
        return []
    items: List[Dict[str, Any]] = []
    where_loc = (location or "").strip() or "India"
    try:
        resp = await client.get(
            "https://api.adzuna.com/v1/api/jobs/in/search/1",
            params={
                "app_id": app_id,
                "app_key": app_key,
                "what": query,
                "where": where_loc,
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
    location: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Jooble official API (pages 1 to 4)."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    jooble_loc = (location or "").strip() or "India"
    try:
        responses = await asyncio.gather(
            *(
                client.post(
                    f"https://jooble.org/api/{api_key}",
                    json={"keywords": query, "location": jooble_loc, "page": str(p)},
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


async def _fetch_single_greenhouse_board(client: httpx.AsyncClient, board: str) -> List[Dict[str, Any]]:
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
            if not is_india_job(loc, title, desc):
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
                    "is_remote": "remote" in loc.lower(),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("absolute_url") or f"https://boards.greenhouse.io/{board}",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(posted_raw),
                }
            )
            if len(items) >= 30:
                break
    except Exception as exc:
        logger.debug(f"Greenhouse board {board} skipped: {exc}")
    return items


async def fetch_greenhouse_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public Greenhouse company career portals."""
    batches = await asyncio.gather(
        *[_fetch_single_greenhouse_board(client, b) for b in GREENHOUSE_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_lever_board(client: httpx.AsyncClient, board: str) -> List[Dict[str, Any]]:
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
            if not is_india_job(loc, title, desc):
                continue

            items.append(
                {
                    "company": board.capitalize(),
                    "domain": f"{board}.com",
                    "source_name": "Lever ATS",
                    "source_type": "FEED",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": "remote" in loc.lower() or "remote" in (j.get("workplaceType") or "").lower(),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("hostedUrl") or j.get("applyUrl") or f"https://jobs.lever.co/{board}",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("createdAt")),
                }
            )
            if len(items) >= 30:
                break
    except Exception as exc:
        logger.debug(f"Lever board {board} skipped: {exc}")
    return items


async def fetch_lever_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public Lever company career portals."""
    batches = await asyncio.gather(
        *[_fetch_single_lever_board(client, b) for b in LEVER_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def fetch_india_remote_boards(client: httpx.AsyncClient, query: str) -> List[Dict[str, Any]]:
    """Fetch public Remotive & Arbeitnow listings strictly filtered for India."""
    items: List[Dict[str, Any]] = []
    try:
        remotive = await client.get(
            "https://remotive.com/api/remote-jobs",
            params={"search": query, "limit": 25},
        )
        if remotive.status_code == 200:
            for j in remotive.json().get("jobs", []):
                loc = j.get("candidate_required_location") or ""
                title = j.get("title") or "Software Engineer"
                desc = strip_html(j.get("description") or title)
                if not is_india_job(loc, title, desc):
                    continue
                items.append(
                    {
                        "company": j.get("company_name") or "Remote Company",
                        "domain": "",
                        "source_name": "Remotive India",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc),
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
                if not is_india_job(loc, title, desc):
                    continue
                items.append(
                    {
                        "company": j.get("company_name") or "Company",
                        "domain": "",
                        "source_name": "Arbeitnow India",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc),
                        "is_remote": bool(j.get("remote")),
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


async def collect_all_india_jobs(
    query: str,
    jsearch_key: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    jooble_key: str = "",
    location: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Concurrently collect and normalize India-only jobs across all configured providers."""
    async def _with_retry(coro_fn):
        for attempt in range(2):
            try:
                return await coro_fn()
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                if attempt == 0:
                    await asyncio.sleep(0.4)
                    continue
                logger.warning(f"Aggregator provider timed out after retry: {exc}")
                return []
        return []

    async with httpx.AsyncClient(timeout=18.0, follow_redirects=True) as client:
        tasks = [
            _with_retry(lambda: fetch_greenhouse_india(client)),
            _with_retry(lambda: fetch_lever_india(client)),
            _with_retry(lambda: fetch_india_remote_boards(client, query)),
            _with_retry(lambda: fetch_jsearch_india(client, query, jsearch_key, location=location)),
            _with_retry(lambda: fetch_adzuna_india(client, query, adzuna_app_id, adzuna_app_key, location=location)),
            _with_retry(lambda: fetch_jooble_india(client, query, jooble_key, location=location)),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    collected: List[Dict[str, Any]] = []
    for batch in results:
        if isinstance(batch, list):
            collected.extend(batch)
    return collected
