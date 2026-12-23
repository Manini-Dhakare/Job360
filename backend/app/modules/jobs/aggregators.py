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
    "abnormalsecurity",
    "conviva",
    "coherehealth",
    "rubrik",
    "deepintent",
    "alphasense",
    "commerceiq",
    "sonicwall",
    "miq",
    "togetherai",
    "aviatrix",
    "cloudflare",
    "wiz",
    "capco",
    "devrev",
    "glg",
    "bitwarden",
    "bold",
    "tide",
    "zinnov",
    "mongodb",
    "zscaler",
    "elastic",
    "datadog",
    "druva",
    "icertis",
    "ensono",
)

LEVER_INDIA_BOARDS = (
    "meesho",
    "cred",
    "hevodata",
)

ASHBY_INDIA_BOARDS = (
    "sarvam",
    "aiprise",
    "commure",
    "secfix",
    "buildai",
    "certifyos",
    "levelai",
    "smallest",
    "trail",
    "coderabbit",
    "bjak",
    "openai",
    "plotline",
    "bolna",
    "axelera",
    "granica",
    "headout",
    "akomi",
    "wisdomai",
)

SMARTRECRUITERS_INDIA_BOARDS = (
    "Freshworks",
    "NielsenIQ",
    "WNSGlobalServices",
    "TSystemsICTIndiaPvtLtd",
    "LinkedIn",
    "Wise",
    "Konecranes",
    "BoschGroup",
    "ServiceNow",
    "Continental",
    "AveryDennison",
    "Sutherland",
    "ixigo",
    "CustomSoft",
    "IntegriChain",
    "TelliantSystemsIndiaPrivateLimited",
    "Miratech",
    "Datazymes",
    "SquircleITConsultingServices",
)

WORKABLE_INDIA_BOARDS = (
    "innovaccer-analytics",
    "youtrip",
    "keywordsstudios",
    "lokal-app",
    "rentokil-initial",
    "apna",
    "seekho",
    "breachlock",
    "flosum",
    "blue-altair",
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


async def fetch_adzuna_india(
    client: httpx.AsyncClient,
    query: str,
    app_id: str,
    app_key: str,
    page_start: int = 1,
    num_pages: int = 4,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Adzuna India official API across multiple pages (50 per page)."""
    if not app_id or not app_key:
        return []
    items: List[Dict[str, Any]] = []
    try:
        responses = await asyncio.gather(
            *(
                client.get(
                    f"https://api.adzuna.com/v1/api/jobs/in/search/{p}",
                    params={
                        "app_id": app_id,
                        "app_key": app_key,
                        "what": query,
                        "where": "India",
                        "results_per_page": 50,
                        "content-type": "application/json",
                    },
                )
                for p in range(max(1, page_start), max(1, page_start) + max(1, num_pages))
            ),
            return_exceptions=True,
        )
        for resp in responses:
            if not isinstance(resp, httpx.Response) or resp.status_code != 200:
                if isinstance(resp, httpx.Response):
                    logger.warning(f"Adzuna India returned {resp.status_code} for '{query}'")
                continue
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
    page_start: int = 1,
    num_pages: int = 6,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via Jooble official API (tries in.jooble.org first, falls back to jooble.org)."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    pages = list(range(max(1, page_start), max(1, page_start) + max(1, num_pages)))
    endpoints = (
        f"https://in.jooble.org/api/{api_key}",
        f"https://jooble.org/api/{api_key}",
    )
    try:
        responses: List[Any] = []
        for endpoint in endpoints:
            responses = await asyncio.gather(
                *(
                    client.post(
                        endpoint,
                        json={"keywords": query, "location": "India", "page": str(p)},
                    )
                    for p in pages
                ),
                return_exceptions=True,
            )
            if any(isinstance(r, httpx.Response) and r.status_code == 200 for r in responses):
                break
        if not any(isinstance(r, httpx.Response) and r.status_code == 200 for r in responses):
            statuses = [r.status_code if isinstance(r, httpx.Response) else type(r).__name__ for r in responses]
            logger.warning(f"Jooble India returned no 200 responses for '{query}': {statuses}")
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
            if len(items) >= 1000:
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
            if len(items) >= 1000:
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


async def fetch_freshersworld_india(client: httpx.AsyncClient, query: str) -> List[Dict[str, Any]]:
    """Fetch India jobs from Freshersworld."""
    items: List[Dict[str, Any]] = []
    slug = re.sub(r"[^a-z0-9]+", "-", (query or "software engineer").lower()).strip("-") or "software-engineer"
    urls = [
        f"https://www.freshersworld.com/jobs/jobsearch/{slug}-jobs-in-india",
        "https://www.freshersworld.com/jobs",
    ]
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    for url in urls:
        try:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                continue
            html_text = resp.text
            # Match job links on Freshersworld job cards
            for match in re.finditer(
                r'<a[^>]+href="(https://www\.freshersworld\.com/jobs/[^"]+)"[^>]*>(.*?)</a>',
                html_text,
                re.IGNORECASE | re.DOTALL,
            ):
                job_url, raw_title = match.group(1), strip_html(match.group(2))
                if not raw_title or len(raw_title) < 4 or "jobsearch" in job_url:
                    continue
                items.append(
                    {
                        "company": "Freshersworld Employer",
                        "domain": "freshersworld.com",
                        "source_name": "Freshersworld",
                        "source_type": "FEED",
                        "title": raw_title[:180],
                        "location": "India",
                        "is_remote": "remote" in raw_title.lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": job_url,
                        "description": f"{raw_title} — sourced from Freshersworld India.",
                        "posted_at": datetime.utcnow(),
                    }
                )
            if items:
                break
        except Exception as exc:
            logger.warning(f"Freshersworld fetch error: {exc}")
    return items[:200]


async def fetch_wellfound_india(client: httpx.AsyncClient, query: str) -> List[Dict[str, Any]]:
    """Fetch India jobs from Wellfound."""
    items: List[Dict[str, Any]] = []
    slug = re.sub(r"[^a-z0-9]+", "-", (query or "software-engineer").lower()).strip("-") or "software-engineer"
    urls = [
        f"https://wellfound.com/role/l/{slug}/india",
        "https://wellfound.com/jobs",
    ]
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    for url in urls:
        try:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                continue
            html_text = resp.text
            for match in re.finditer(
                r'<a[^>]+href="(/jobs/[^"]+)"[^>]*>(.*?)</a>',
                html_text,
                re.IGNORECASE | re.DOTALL,
            ):
                path, raw_title = match.group(1), strip_html(match.group(2))
                if not raw_title or len(raw_title) < 4:
                    continue
                items.append(
                    {
                        "company": "Wellfound Startup",
                        "domain": "wellfound.com",
                        "source_name": "Wellfound",
                        "source_type": "FEED",
                        "title": raw_title[:180],
                        "location": "India",
                        "is_remote": "remote" in raw_title.lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": f"https://wellfound.com{path}",
                        "description": f"{raw_title} — sourced from Wellfound.",
                        "posted_at": datetime.utcnow(),
                    }
                )
            if items:
                break
        except Exception as exc:
            logger.warning(f"Wellfound fetch error: {exc}")
    return items[:200]


APIFY_ACTORS: List[Tuple[str, str]] = [
    ("data_daemon~foundit-jobs-scraper", "Foundit"),
    ("shahidirfan~Wellfound-Jobs-Scraper", "Wellfound"),
    ("shahidirfan~freshersworld-jobs-scraper", "Freshersworld"),
    ("blackfalcondata~naukri-jobs-feed", "Naukri"),
    ("valig~indeed-jobs-scraper", "Indeed"),
    ("valig~linkedin-jobs-scraper", "LinkedIn"),
]


async def fetch_foundit_apify_india(
    client: httpx.AsyncClient,
    api_token: str,
    queries: Optional[List[str]] = None,
    max_items: int = 5000,
    use_all_jobs: bool = True,
    posted_within_days: int = 30,
    state_name: str = "job360-foundit-all",
    skip_job_ids: Optional[List[str]] = None,
    poll_interval: float = 10.0,
    max_wait_seconds: int = 1500,
) -> List[Dict[str, Any]]:
    """Run data_daemon/foundit-jobs-scraper asynchronously to collect up to 5,000 new unique Foundit India jobs."""
    if not api_token:
        return []
    safe_max = max(1, min(5000, int(max_items)))
    actor_slug = "data_daemon~foundit-jobs-scraper"
    payload: Dict[str, Any] = {
        "includeDescription": True,
        "sort": "newest",
        "maxJobs": safe_max,
        "onlyNewSinceLastRun": True,
        "stateName": state_name,
    }
    if skip_job_ids:
        payload["skipJobIds"] = [str(x) for x in skip_job_ids[:5000] if str(x).strip()]

    if use_all_jobs:
        payload["allJobs"] = True
        payload["postedWithinDays"] = max(1, min(365, int(posted_within_days)))
    else:
        clean_queries = [q.strip() for q in (queries or []) if (q or "").strip()] or ["Software Engineer"]
        per_query = max(1, min(safe_max, (safe_max + len(clean_queries) - 1) // len(clean_queries)))
        payload["queries"] = clean_queries
        payload["maxJobsPerQuery"] = per_query

    try:
        start_resp = await client.post(
            f"https://api.apify.com/v2/acts/{actor_slug}/runs",
            params={"token": api_token},
            json=payload,
            timeout=30.0,
        )
        if start_resp.status_code not in (200, 201):
            logger.warning(
                f"Apify Foundit ({actor_slug}) start failed {start_resp.status_code}: {start_resp.text[:300]}"
            )
            return []
        run_data = (start_resp.json() or {}).get("data") or {}
        run_id = run_data.get("id")
        dataset_id = run_data.get("defaultDatasetId")
        if not run_id or not dataset_id:
            logger.warning(f"Apify Foundit ({actor_slug}) missing run/dataset id: {str(run_data)[:300]}")
            return []
        logger.info(
            f"Started Foundit Apify run id={run_id} (actor={actor_slug}, allJobs={use_all_jobs}, maxJobs={safe_max}, state={state_name}, skipIds={len(payload.get('skipJobIds', []))})"
        )

        status_val = run_data.get("status") or "RUNNING"
        elapsed = 0.0
        while status_val in ("READY", "RUNNING") and elapsed < max_wait_seconds:
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval
            poll_resp = await client.get(
                f"https://api.apify.com/v2/actor-runs/{run_id}",
                params={"token": api_token},
                timeout=20.0,
            )
            if poll_resp.status_code != 200:
                logger.warning(f"Apify Foundit poll returned {poll_resp.status_code} for run={run_id}")
                continue
            poll_data = (poll_resp.json() or {}).get("data") or {}
            status_val = poll_data.get("status") or status_val
            dataset_id = poll_data.get("defaultDatasetId") or dataset_id

        # Fetch dataset items even if the run stopped early (TIMED-OUT / ABORTED / FAILED at credit cap)
        data: List[Any] = []
        offset = 0
        page_size = 1000
        while offset < safe_max:
            fetch_limit = min(page_size, safe_max - offset)
            items_resp = await client.get(
                f"https://api.apify.com/v2/datasets/{dataset_id}/items",
                params={"token": api_token, "clean": "true", "offset": offset, "limit": fetch_limit},
                timeout=60.0,
            )
            if items_resp.status_code != 200:
                logger.warning(
                    f"Apify Foundit dataset fetch failed {items_resp.status_code} (offset={offset}): {items_resp.text[:300]}"
                )
                break
            page = items_resp.json()
            if not isinstance(page, list) or not page:
                break
            data.extend(page)
            if len(page) < fetch_limit:
                break
            offset += len(page)

        if not data:
            logger.warning(f"Apify Foundit run={run_id} ended with status={status_val} and 0 items")
            return []

        items: List[Dict[str, Any]] = []
        for j in data:
            if not isinstance(j, dict):
                continue
            title = strip_html(j.get("title") or j.get("jobTitle") or j.get("positionName") or "")
            if not title:
                continue

            raw_comp = j.get("company")
            if isinstance(raw_comp, dict):
                comp = str(raw_comp.get("name") or j.get("companyName") or "Foundit Employer").strip() or "Foundit Employer"
            else:
                comp = str(raw_comp or j.get("companyName") or "Foundit Employer").strip() or "Foundit Employer"

            loc_details = j.get("locationDetails")
            if isinstance(loc_details, list) and loc_details and isinstance(loc_details[0], dict):
                ld = loc_details[0]
                loc_str = ", ".join(
                    str(ld.get(k) or "").strip() for k in ("city", "state", "country") if str(ld.get(k) or "").strip()
                )
            else:
                raw_loc = j.get("locations") or j.get("location") or j.get("jobLocation") or "India"
                if isinstance(raw_loc, list):
                    loc_str = ", ".join(str(x).strip() for x in raw_loc if str(x).strip())
                else:
                    loc_str = str(raw_loc).strip()
            if not loc_str:
                loc_str = "India"

            salary_min = j.get("salaryMinInr")
            salary_max = j.get("salaryMaxInr")
            if salary_min is None and isinstance(j.get("salaryMinLpa"), (int, float)):
                salary_min = float(j["salaryMinLpa"]) * 100000.0
            if salary_max is None and isinstance(j.get("salaryMaxLpa"), (int, float)):
                salary_max = float(j["salaryMaxLpa"]) * 100000.0

            raw_skills = j.get("skills") or []
            if isinstance(raw_skills, list):
                skills_list = [str(s).strip() for s in raw_skills if str(s).strip()]
            else:
                skills_list = [str(raw_skills).strip()] if str(raw_skills).strip() else []

            raw_desc = j.get("description") or j.get("descriptionHtml") or j.get("jobDescription") or ""
            desc = strip_html(str(raw_desc)) if raw_desc else f"{title} at {comp} ({loc_str})"
            if skills_list and "skills:" not in desc.lower():
                desc = f"{desc}\n\nSkills: {', '.join(skills_list)}"

            posted_raw = (
                j.get("postedAt")
                or j.get("createdAt")
                or j.get("updatedAt")
                or j.get("postedDate")
                or j.get("scrapedAt")
            )
            items.append(
                {
                    "company": comp,
                    "domain": "",
                    "source_name": "Foundit",
                    "source_type": "API",
                    "title": title[:180],
                    "location": _normalize_location(loc_str),
                    "is_remote": bool(j.get("remote")) or "remote" in f"{title} {loc_str}".lower(),
                    "salary_min": salary_min,
                    "salary_max": salary_max,
                    "source_url": j.get("applyUrl") or j.get("url") or j.get("jobUrl") or j.get("link") or "",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(posted_raw),
                }
            )
        logger.info(f"Foundit Apify run={run_id} status={status_val} fetched={len(items)} items")
        return items[:safe_max]
    except Exception as exc:
        logger.warning(f"Apify Foundit fetch error: {exc}")
        return []


async def fetch_apify_actor_jobs(
    client: httpx.AsyncClient,
    actor_id: str,
    source_name: str,
    api_token: str,
    query: str,
) -> List[Dict[str, Any]]:
    """Run an Apify Actor synchronously and normalize its dataset items."""
    if not api_token:
        return []
    items: List[Dict[str, Any]] = []
    actor_slug = actor_id.replace("/", "~")
    url = f"https://api.apify.com/v2/acts/{actor_slug}/run-sync-get-dataset-items"
    payload: Dict[str, Any] = {
        "keyword": query,
        "query": query,
        "search": query,
        "location": "India",
        "country": "India",
        "maxItems": 100,
    }
    if source_name == "Foundit":
        from urllib.parse import quote_plus

        encoded_q = quote_plus(query or "Software Engineer")
        payload["searchUrls"] = [f"https://www.foundit.in/srp/results?query={encoded_q}&locations=India"]
    try:
        resp = await client.post(
            url,
            params={"token": api_token, "timeout": 55, "memory": 512},
            json=payload,
            timeout=60.0,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"Apify {source_name} ({actor_slug}) returned {resp.status_code}")
            return []
        data = resp.json()
        if not isinstance(data, list):
            return []
        for j in data:
            if not isinstance(j, dict):
                continue
            title = strip_html(j.get("title") or j.get("jobTitle") or j.get("positionName") or "")
            if not title:
                continue
            loc = j.get("location") or j.get("jobLocation") or "India"
            desc = strip_html(j.get("description") or j.get("jobDescription") or title)
            items.append(
                {
                    "company": j.get("company") or j.get("companyName") or f"{source_name} Employer",
                    "domain": "",
                    "source_name": source_name,
                    "source_type": "API",
                    "title": title[:180],
                    "location": _normalize_location(str(loc)),
                    "is_remote": "remote" in f"{title} {loc}".lower(),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("url") or j.get("jobUrl") or j.get("link") or "",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("postedAt") or j.get("datePosted") or j.get("publishedAt")),
                }
            )
    except Exception as exc:
        logger.warning(f"Apify {source_name} fetch error: {exc}")
    return items


# Public career-board URLs for staffing/recruiting ATS platforms.
# Add real company/agency career board URLs under each ATS to fetch their jobs.
ATS_BOARD_URLS: Dict[str, List[str]] = {
    "Bullhorn": [],
    "CEIPAL": [],
    "Recruit CRM": [],
    "iSmartRecruit": [],
    "Vincere": [],
    "JobAdder": [],
    "Crelate": [
        "https://jobs.crelate.com/portal/agilysis",
        "https://jobs.crelate.com/portal/geniusbsi",
        "https://jobs.crelate.com/cpgtalentmanagement",
    ],
    "Recruiterflow": [
        "https://recruiterflow.com/wishup/jobs",
        "https://recruiterflow.com/instamojo/jobs",
        "https://recruiterflow.com/vitanaprivatelimited/jobs",
    ],
    "Manatal": [
        "https://endowus.careers-page.com",
        "https://syfe.careers-page.com",
        "https://komforce.careers-page.com",
    ],
    "PCRecruiter": [],
    "RecruitBPM": [],
    "Oorwin": [],
    "Loxo": [],
    "TrackerRMS": [],
    "JobDiva": [],
    "TempWorks": [],
    "Erecruit": [],
    "AkkenCloud": [],
    "CATS": [
        "https://cbsinfosys.catsone.com/careers",
    ],
    "Recruiterbox": [
        "https://exotel.hire.trakstar.com",
        "https://bookmyshow.hire.trakstar.com",
        "https://hackerearth.hire.trakstar.com",
        "https://loginext.hire.trakstar.com",
        "https://egov.hire.trakstar.com",
    ],
    "Placement Partner": [],
    "TargetRecruit": [],
    "Zoho Recruit": [
        "https://indiamarketentry.zohorecruit.in/jobs/Careers",
        "https://moneyforward.zohorecruit.in/jobs/Careers",
        "https://jgc.zohorecruit.in/jobs/Careers",
        "https://snsin.zohorecruit.in/jobs/Careers",
        "https://lendahandindia.zohorecruit.in/jobs/Careers",
    ],
}


async def _fetch_single_ats_board(
    client: httpx.AsyncClient,
    ats_name: str,
    board_url: str,
) -> List[Dict[str, Any]]:
    """Fetch public job listings from a single ATS career board (JSON, RSS/XML, or HTML)."""
    items: List[Dict[str, Any]] = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        resp = await client.get(board_url, headers=headers, timeout=15.0)
        if resp.status_code != 200:
            logger.warning(f"ATS {ats_name} ({board_url}) returned {resp.status_code}")
            return []

        ctype = (resp.headers.get("content-type") or "").lower()
        body = resp.text

        # 1. XML / RSS feed
        if "xml" in ctype or body.lstrip().startswith(("<?xml", "<rss", "<feed")):
            return parse_rss_jobs(body, ats_name, board_url)

        # 2. JSON feed
        if "json" in ctype or body.lstrip().startswith(("[", "{")):
            try:
                payload = resp.json()
                raw_jobs = payload if isinstance(payload, list) else (
                    payload.get("jobs") or payload.get("data") or payload.get("results") or []
                )
                for j in raw_jobs if isinstance(raw_jobs, list) else []:
                    if not isinstance(j, dict):
                        continue
                    title = strip_html(j.get("title") or j.get("jobTitle") or j.get("name") or "")
                    if not title:
                        continue
                    loc = str(j.get("location") or j.get("city") or "India")
                    desc = strip_html(j.get("description") or j.get("summary") or title)
                    if not is_india_job(loc, title, desc):
                        continue
                    items.append(
                        {
                            "company": j.get("company") or j.get("companyName") or f"{ats_name} Client",
                            "domain": "",
                            "source_name": ats_name,
                            "source_type": "FEED",
                            "title": title[:180],
                            "location": _normalize_location(loc),
                            "is_remote": "remote" in f"{title} {loc}".lower(),
                            "salary_min": None,
                            "salary_max": None,
                            "source_url": j.get("url") or j.get("applyUrl") or j.get("link") or board_url,
                            "description": desc[:3500],
                            "posted_at": parse_posted_at(j.get("postedAt") or j.get("datePosted") or j.get("publishedAt")),
                        }
                    )
                return items[:1000]
            except Exception:
                pass

        # 3. HTML career page fallback
        for match in re.finditer(
            r'<a[^>]+href="([^"]*(?:/job|/jobs|/career|/position|/opening)[^"]*)"[^>]*>(.*?)</a>',
            body,
            re.IGNORECASE | re.DOTALL,
        ):
            href, raw_title = match.group(1), strip_html(match.group(2))
            if not raw_title or len(raw_title) < 4:
                continue
            full_url = href if href.startswith("http") else f"{board_url.rstrip('/')}/{href.lstrip('/')}"
            items.append(
                {
                    "company": f"{ats_name} Client",
                    "domain": "",
                    "source_name": ats_name,
                    "source_type": "FEED",
                    "title": raw_title[:180],
                    "location": "India",
                    "is_remote": "remote" in raw_title.lower(),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": full_url,
                    "description": f"{raw_title} — sourced from {ats_name}.",
                    "posted_at": datetime.utcnow(),
                }
            )
    except Exception as exc:
        logger.warning(f"ATS {ats_name} fetch error ({board_url}): {exc}")
    return items[:1000]


async def fetch_ats_boards_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Concurrently fetch India jobs across all configured ATS boards."""
    tasks = [
        _fetch_single_ats_board(client, ats_name, url)
        for ats_name, urls in ATS_BOARD_URLS.items()
        for url in urls
        if url
    ]
    if not tasks:
        return []
    results = await asyncio.gather(*tasks, return_exceptions=True)
    collected: List[Dict[str, Any]] = []
    for batch in results:
        if isinstance(batch, list):
            collected.extend(batch)
    return collected


async def _fetch_single_ashby_board(client: httpx.AsyncClient, board: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
        if resp.status_code != 200:
            return []
        jobs = resp.json().get("jobs", [])
        if not isinstance(jobs, list):
            return []
        for j in jobs:
            loc = j.get("location") or ""
            sec_locs = " ".join(
                (sl.get("location") or "") for sl in (j.get("secondaryLocations") or []) if isinstance(sl, dict)
            )
            full_loc = f"{loc} {sec_locs}".strip()
            title = j.get("title") or "Engineer"
            desc = strip_html(j.get("descriptionPlain") or j.get("descriptionHtml") or title)
            if not is_india_job(full_loc, title, desc):
                continue
            items.append(
                {
                    "company": board.capitalize(),
                    "domain": f"{board}.com",
                    "source_name": "Ashby ATS",
                    "source_type": "FEED",
                    "title": title[:180],
                    "location": _normalize_location(loc or "India"),
                    "is_remote": bool(j.get("isRemote")) or "remote" in full_loc.lower(),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("jobUrl") or f"https://jobs.ashbyhq.com/{board}",
                    "description": desc[:3500],
                    "posted_at": parse_posted_at(j.get("publishedAt")),
                }
            )
            if len(items) >= 500:
                break
    except Exception as exc:
        logger.debug(f"Ashby board {board} skipped: {exc}")
    return items


async def fetch_ashby_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public Ashby company job boards."""
    batches = await asyncio.gather(
        *[_fetch_single_ashby_board(client, b) for b in ASHBY_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_smartrecruiters_board(
    client: httpx.AsyncClient,
    company_slug: str,
    max_pages: int = 10,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        for page in range(max_pages):
            offset = page * 100
            resp = await client.get(
                f"https://api.smartrecruiters.com/v1/companies/{company_slug}/postings",
                params={"limit": 100, "offset": offset},
            )
            if resp.status_code != 200:
                break
            data = resp.json()
            postings = data.get("content", [])
            if not isinstance(postings, list) or not postings:
                break
            for j in postings:
                loc_obj = j.get("location") or {}
                country = (loc_obj.get("country") or "").lower()
                city = loc_obj.get("city") or ""
                region = loc_obj.get("region") or ""
                loc = ", ".join(p for p in (city, region, "India" if country == "in" else country.upper()) if p)
                title = j.get("name") or "Role"
                if country != "in" and not is_india_job(loc, title, ""):
                    continue
                comp_name = (j.get("company") or {}).get("name") or company_slug
                post_id = j.get("id") or ""
                items.append(
                    {
                        "company": comp_name,
                        "domain": "",
                        "source_name": "SmartRecruiters ATS",
                        "source_type": "FEED",
                        "title": title[:180],
                        "location": _normalize_location(loc or "India"),
                        "is_remote": bool(loc_obj.get("remote")) or "remote" in f"{title} {loc}".lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": f"https://jobs.smartrecruiters.com/{company_slug}/{post_id}" if post_id else f"https://jobs.smartrecruiters.com/{company_slug}",
                        "description": f"{title} at {comp_name} ({loc or 'India'}) — sourced from SmartRecruiters ATS.",
                        "posted_at": parse_posted_at(j.get("releasedDate")),
                    }
                )
            if len(postings) < 100 or len(items) >= 1000:
                break
    except Exception as exc:
        logger.debug(f"SmartRecruiters board {company_slug} skipped: {exc}")
    return items[:1000]


async def fetch_smartrecruiters_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public SmartRecruiters enterprise ATS feeds."""
    batches = await asyncio.gather(
        *[_fetch_single_smartrecruiters_board(client, s) for s in SMARTRECRUITERS_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_workable_board(client: httpx.AsyncClient, slug: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        resp = await client.get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}")
        if resp.status_code != 200:
            return []
        jobs = resp.json().get("jobs", [])
        if not isinstance(jobs, list):
            return []
        for j in jobs:
            country = j.get("country") or ""
            city = j.get("city") or ""
            state = j.get("state") or ""
            loc = ", ".join(p for p in (city, state, country) if p)
            title = j.get("title") or "Engineer"
            if country.lower() != "india" and not is_india_job(loc, title, ""):
                continue
            items.append(
                {
                    "company": slug.replace("-", " ").title(),
                    "domain": "",
                    "source_name": "Workable ATS",
                    "source_type": "FEED",
                    "title": title[:180],
                    "location": _normalize_location(loc or "India"),
                    "is_remote": bool(j.get("telecommuting")) or "remote" in f"{title} {loc}".lower(),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": j.get("url") or f"https://apply.workable.com/{slug}/",
                    "description": f"{title} ({loc or 'India'}) — sourced from Workable ATS.",
                    "posted_at": parse_posted_at(j.get("published_on")),
                }
            )
            if len(items) >= 500:
                break
    except Exception as exc:
        logger.debug(f"Workable board {slug} skipped: {exc}")
    return items


async def fetch_workable_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public Workable company job boards."""
    batches = await asyncio.gather(
        *[_fetch_single_workable_board(client, s) for s in WORKABLE_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def collect_all_india_jobs(
    query: str,
    jsearch_key: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    jooble_key: str = "",
    apify_token: str = "",
    page_start: int = 1,
    include_static_boards: bool = True,
    foundit_queries: Optional[List[str]] = None,
    foundit_all_jobs: bool = True,
    foundit_skip_ids: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Collect India-only jobs exclusively from Foundit (via JSearch Foundit query, or Apify if credited)."""
    if not jsearch_key:
        return []
    async with httpx.AsyncClient(timeout=35.0, follow_redirects=True) as client:
        raw_items = await fetch_jsearch_india(client, f"{query or 'Software Engineer'} Foundit", jsearch_key)
    foundit_items: List[Dict[str, Any]] = []
    for item in raw_items:
        src_low = (item.get("source_name") or "").lower()
        url_low = (item.get("source_url") or "").lower()
        if "foundit" in src_low or "foundit.in" in url_low:
            item["source_name"] = "Foundit"
            foundit_items.append(item)
    logger.info(
        f"Sync batch '{query}' (Foundit-only via JSearch) fetched: {len(foundit_items)} Foundit of {len(raw_items)} JSearch items"
    )
    return foundit_items
