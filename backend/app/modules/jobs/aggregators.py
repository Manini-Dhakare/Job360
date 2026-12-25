"""India-Only Multi-Portal Job Aggregators & Timestamp Parsers."""
import asyncio
import hashlib
import html
import json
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
    r"(\d+)\+?\s*(minute|min|hour|hr|day|week|month|year)s?\s*ago",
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


_MAX_JOB_AGE_DAYS = 90
_STATE_AND_COUNTRY_TOKENS = frozenset(
    {
        "india",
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
        "madhya pradesh",
        "punjab",
        "bihar",
        "odisha",
        "andhra pradesh",
        "ka",
        "mh",
        "tn",
        "dl",
        "up",
        "ts",
        "gj",
        "rj",
        "mp",
        "wb",
    }
)
_CITY_ALIASES = {
    "bangalore": "bengaluru",
    "gurgaon": "gurugram",
    "trivandrum": "thiruvananthapuram",
    "cochin": "kochi",
    "mysore": "mysuru",
    "bombay": "mumbai",
    "calcutta": "kolkata",
    "madras": "chennai",
    "new delhi": "delhi",
    "delhi ncr": "delhi",
    "ncr": "delhi",
}


def clean_company_name(raw_company: Optional[str]) -> str:
    """Normalize whitespace and strip redundant repeated parenthetical company names."""
    clean = re.sub(r"\s+", " ", strip_html(raw_company or "")).strip()
    if not clean or clean.lower() in ("none", "null", "n/a", "na", "-"):
        return "Company"
    m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", clean)
    if m:
        outer = m.group(1).strip()
        inner = m.group(2).strip()
        o_norm = re.sub(r"[^a-z0-9]+", "", outer.lower())
        i_norm = re.sub(r"[^a-z0-9]+", "", inner.lower())
        if o_norm and i_norm and (o_norm == i_norm or o_norm in i_norm or i_norm in o_norm):
            clean = outer
    return clean[:255]


def extract_canonical_city(location: Optional[str]) -> str:
    """Extract canonical city/region token so neighborhood duplicates collapse cleanly."""
    loc_low = re.sub(r"\s+", " ", (location or "").strip().lower())
    if not loc_low:
        return "india"
    if any(m in loc_low for m in ("anywhere", "worldwide", "global")) and "india" not in loc_low:
        return "remote"
    parts = [p.strip() for p in loc_low.split(",") if p.strip()]
    filtered = [
        p
        for p in parts
        if p not in _STATE_AND_COUNTRY_TOKENS and not p.startswith("india ")
    ]
    if not filtered:
        if "remote" in loc_low or "work from home" in loc_low or "wfh" in loc_low:
            return "remote"
        return "india"
    candidate = re.sub(r"\s*\([^)]*\)", "", filtered[-1]).strip()
    if not candidate:
        candidate = filtered[-1]
    return _CITY_ALIASES.get(candidate, candidate)


_CORP_SUFFIX_RE_1 = re.compile(r"\b(?:private\s+limited|private\s+ltd|pvt\.?\s+limited|pvt\.?\s+ltd)\b")
_CORP_SUFFIX_RE_2 = re.compile(r"\blimited\b")


def make_canonical_job_key(company: Optional[str], title: Optional[str], location: Optional[str]) -> str:
    """Build a normalized (company|title|city) key for cross-neighborhood/portal deduplication."""
    comp_norm = re.sub(r"[^a-z0-9\u0080-\uffff]+", " ", clean_company_name(company).lower()).strip()
    comp_norm = _CORP_SUFFIX_RE_1.sub("pvt ltd", comp_norm)
    comp_norm = _CORP_SUFFIX_RE_2.sub("ltd", comp_norm)
    comp_norm = re.sub(r"\s+", " ", comp_norm).strip()
    title_norm = re.sub(r"[^a-z0-9\u0080-\uffff]+", " ", strip_html(title or "").lower()).strip()
    city_norm = extract_canonical_city(location)
    return f"{comp_norm}|{title_norm}|{city_norm}"


def normalize_source_url(url: Optional[str]) -> str:
    """Return a canonical URL key for exact-listing dedup, ignoring generic root URLs."""
    raw = (url or "").strip()
    if not raw:
        return ""
    wi_match = re.search(r"workindia\.in/jobs/(?:[^/]*-)?(\d+)/?", raw, re.I)
    if wi_match:
        return f"workindia:{wi_match.group(1)}"
    jh_match = re.search(r"jobhai\.com/.*-(\d+)-jid(?:/|\?|$)", raw, re.I)
    if jh_match:
        return f"jobhai:{jh_match.group(1)}"
    clean = raw.split("#", 1)[0]
    if "utm_" in clean.lower():
        base, _, qs = clean.partition("?")
        kept = [p for p in qs.split("&") if p and not p.lower().startswith("utm_")]
        clean = f"{base}?{'&'.join(kept)}" if kept else base
    clean = clean.rstrip("/").lower()
    if clean.endswith(("/jobs", "/careers", ".com", ".in", ".co.in", ".io")):
        return ""
    return clean


_NON_ENGLISH_SCRIPT_RE = re.compile(r"[\u0900-\u0DFF\u0600-\u06FF\u4E00-\u9FFF]")
_LOCALIZED_JOBHAI_PATH_RE = re.compile(
    r"jobhai\.com/(?:hi|te|ta|kn|ml|bn|gu|mr|pa|or|as)/",
    re.IGNORECASE,
)


def has_non_english_script(text: Optional[str]) -> bool:
    """Return True if text contains Indic, Arabic, or CJK non-Latin scripts."""
    return bool(_NON_ENGLISH_SCRIPT_RE.search(text or ""))


def is_english_job_listing(
    title: Optional[str] = "",
    company: Optional[str] = "",
    description: Optional[str] = "",
    source_url: Optional[str] = "",
) -> bool:
    """Return True only when the job's text and URL are in English (no regional scripts/locale paths)."""
    if _LOCALIZED_JOBHAI_PATH_RE.search(source_url or ""):
        return False
    combined = f"{title or ''} {company or ''} {description or ''}"
    if _NON_ENGLISH_SCRIPT_RE.search(combined):
        return False
    return True


def fallback_english_title_from_url(source_url: Optional[str]) -> str:
    """Derive a clean English role title from a JobHai/WorkIndia URL slug when needed."""
    raw = (source_url or "").strip().split("?", 1)[0].split("#", 1)[0].rstrip("/")
    if not raw or "/" not in raw:
        return ""
    slug = raw.rsplit("/", 1)[-1].lower()
    if not slug:
        return ""
    # JobHai slugs: `<category>-<role>-job-in-<company>-<locality>-<city>-<id>`
    if "-job-in-" in slug:
        slug = slug.split("-job-in-", 1)[0]
    elif "workindia.in/jobs/" in raw.lower():
        slug = re.sub(r"-\d+$", "", slug)
    else:
        slug = re.sub(r"-[a-z0-9]{4,}$", "", slug)
    words = [w for w in re.split(r"[-_]+", slug) if w and not w.isdigit()]
    if not words:
        return ""
    # Trim repeated category prefix words when JobHai prepends category before exact role
    if len(words) >= 4 and words[-2:] == words[:2]:
        words = words[2:]
    elif len(words) >= 3 and words[-1] == words[0]:
        words = words[1:]
    title = " ".join(w.title() for w in words[-5:])
    return title[:120]


def clean_english_ui_text(text: Optional[str], fallback: str = "") -> str:
    """Strip regional non-Latin runs while preserving English words and punctuation."""
    raw = str(text or "")
    if not raw.strip():
        return fallback
    if not has_non_english_script(raw):
        return raw.strip()
    cleaned = _NON_ENGLISH_SCRIPT_RE.sub(" ", raw)
    cleaned = re.sub(r"(?:^|\s)/+\s*|\s*/+(?=\s|$)", " ", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip(" \t\r\n-–•|:,;")
    return cleaned or fallback


def ensure_english_ui_job_fields(
    title: Optional[str],
    company: Optional[str],
    location: Optional[str],
    description: Optional[str],
    source_url: Optional[str] = "",
) -> Tuple[str, str, str, str]:
    """Guarantee all four user-facing job fields are clean English with zero regional scripts."""
    t_str = (title or "").strip()
    c_str = (company or "Company").strip()
    l_str = (location or "India").strip()
    d_str = (description or "").strip()
    if not (
        has_non_english_script(t_str)
        or has_non_english_script(c_str)
        or has_non_english_script(l_str)
        or has_non_english_script(d_str)
    ):
        return (t_str or "Open Role", c_str or "Company", l_str or "India", d_str or t_str or "Open Role")

    slug_title = fallback_english_title_from_url(source_url)
    clean_title = clean_english_ui_text(t_str, fallback=slug_title or "Open Role")
    if len(clean_title) < 3 and slug_title:
        clean_title = slug_title
    clean_company = clean_english_ui_text(c_str, fallback="Hiring Company")
    clean_location = clean_english_ui_text(l_str, fallback="India")
    clean_desc = clean_english_ui_text(
        d_str,
        fallback=f"{clean_title} opening at {clean_company} in {clean_location}.",
    )
    return (clean_title[:255], clean_company[:255], clean_location[:255], clean_desc[:3500])


async def translate_job_items_to_english(
    items: List[Dict[str, Any]],
    batch_size: int = 12,
) -> List[Dict[str, Any]]:
    """Keep all fetched jobs, translating any non-English titles/descriptions cleanly to English."""
    if not items:
        return items

    needs_indices: List[int] = []
    for idx, item in enumerate(items):
        if any(
            has_non_english_script(item.get(field))
            for field in ("title", "company", "location", "description")
        ):
            needs_indices.append(idx)

    if not needs_indices:
        return items

    try:
        from app.ai.groq_client import generate_groq_completion

        for start in range(0, len(needs_indices), max(1, batch_size)):
            chunk_idxs = needs_indices[start : start + max(1, batch_size)]
            payload_rows = [
                {
                    "id": i,
                    "title": (items[i].get("title") or "")[:200],
                    "company": (items[i].get("company") or "")[:120],
                    "location": (items[i].get("location") or "")[:120],
                    "description": (items[i].get("description") or "")[:900],
                }
                for i in chunk_idxs
            ]
            prompt = (
                "Translate each job object's fields (`title`, `company`, `location`, `description`) "
                "into clear, natural English. Preserve brand/company names, numbers, salaries (INR), "
                "and bullet structure. Respond ONLY with a valid JSON array matching the same `id` values:\n"
                + json.dumps(payload_rows, ensure_ascii=False)
            )
            raw_reply = await generate_groq_completion(
                prompt=prompt,
                temperature=0.0,
                max_tokens=min(3500, 320 * len(chunk_idxs)),
                timeout=20.0,
            )
            if not raw_reply:
                continue
            cleaned_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_reply.strip(), flags=re.I)
            match_arr = re.search(r"\[.*\]", cleaned_json, re.DOTALL)
            if not match_arr:
                continue
            try:
                translated_list = json.loads(match_arr.group(0))
            except Exception:
                continue
            if not isinstance(translated_list, list):
                continue
            for tr in translated_list:
                if not isinstance(tr, dict):
                    continue
                target_idx = tr.get("id")
                if not isinstance(target_idx, int) or target_idx < 0 or target_idx >= len(items):
                    continue
                target = items[target_idx]
                for field, limit in (("title", 255), ("company", 255), ("location", 255), ("description", 3500)):
                    val = strip_html(str(tr.get(field) or "")).strip()
                    if val and not has_non_english_script(val):
                        target[field] = val[:limit]
    except Exception as exc:
        logger.warning(f"English job translation fallback engaged: {exc}")

    # Guarantee zero non-Latin script characters remain and collapse newly-matched duplicates
    deduped: List[Dict[str, Any]] = []
    seen_canon: set[str] = set()
    seen_urls: set[str] = set()
    for item in items:
        t_clean, c_clean, l_clean, d_clean = ensure_english_ui_job_fields(
            item.get("title"),
            item.get("company"),
            item.get("location"),
            item.get("description"),
            item.get("source_url"),
        )
        item["title"] = t_clean
        item["company"] = clean_company_name(c_clean)
        item["location"] = _normalize_location(l_clean)[:255]
        item["description"] = d_clean
        ck = make_canonical_job_key(item["company"], item["title"], item["location"])
        uk = normalize_source_url(item.get("source_url"))
        if ck in seen_canon or (uk and uk in seen_urls):
            continue
        seen_canon.add(ck)
        if uk:
            seen_urls.add(uk)
        deduped.append(item)

    items[:] = deduped
    return items


def is_job_expired_or_stale(
    posted_at: Optional[datetime],
    expiry: Any = None,
    max_age_days: int = _MAX_JOB_AGE_DAYS,
) -> bool:
    """Return True if a job listing has passed its expiry date or exceeds `max_age_days`."""
    now = datetime.utcnow()
    if expiry not in (None, ""):
        exp_str = str(expiry).strip()
        if exp_str:
            try:
                exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
                if exp_dt.tzinfo is not None:
                    exp_dt = exp_dt.astimezone(timezone.utc).replace(tzinfo=None)
                # Date-only strings parse to 00:00:00; expire once that day ends
                if len(exp_str) <= 10:
                    exp_dt = exp_dt + timedelta(days=1)
                if exp_dt < now:
                    return True
            except ValueError:
                pass
    if posted_at is not None and posted_at < (now - timedelta(days=max_age_days)):
        return True
    return False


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


def parse_posted_at(
    raw_value: Any,
    reference_now: Optional[datetime] = None,
) -> datetime:
    """Parse ISO-8601, RFC-2822, Unix epoch, or relative strings into UTC naive datetime."""
    now = reference_now or datetime.utcnow()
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
        if unit.startswith("month"):
            return now - timedelta(days=qty * 30)
        if unit.startswith("year"):
            return now - timedelta(days=qty * 365)

    art_match = re.search(r"\b(?:a|an)\s+(minute|min|hour|hr|day|week|month|year)\s+ago\b", low)
    if art_match:
        unit = art_match.group(1)
        if unit.startswith("min"):
            return now - timedelta(minutes=1)
        if unit.startswith(("hour", "hr")):
            return now - timedelta(hours=1)
        if unit == "day":
            return now - timedelta(days=1)
        if unit == "week":
            return now - timedelta(weeks=1)
        if unit == "month":
            return now - timedelta(days=30)
        if unit == "year":
            return now - timedelta(days=365)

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
    referer_url: str = "https://job360.ai/explore",
    page_size: int = 100,
    max_pages: int = 2,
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
        for page in range(1, max_pages + 1):
            resp = await client.get(
                "https://search.api.careerjet.net/v4/query",
                params={
                    "locale_code": locale_code or "en_IN",
                    "keywords": query or "software engineer",
                    "location": "India",
                    "sort": "date",
                    "page": page,
                    "page_size": page_size,
                    "user_ip": user_ip or "127.0.0.1",
                    "user_agent": _DEFAULT_USER_AGENT,
                },
                auth=(api_key, ""),
                headers=headers,
            )
            if resp.status_code != 200:
                logger.warning(
                    f"Careerjet v4 returned {resp.status_code}: {resp.text[:200]}"
                )
                break
            jobs = resp.json().get("jobs", [])
            if not isinstance(jobs, list) or not jobs:
                break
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


async def fetch_searchapi_indeed_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
    cities: Optional[List[str]] = None,
    max_pages_per_city: int = 2,
    max_requests: int = 6,
) -> List[Dict[str, Any]]:
    """Fetch India Indeed jobs via SearchApi.io with pagination, deduplication, and API usage tracking."""
    if not api_key:
        return []

    target_cities = cities or ["Bengaluru, India", "Hyderabad, India", "Pune, India"]
    results: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    requests_used = 0
    total_fetched = 0
    duplicates = 0

    for city in target_cities:
        for page in range(1, max_pages_per_city + 1):
            if requests_used >= max_requests:
                break
            try:
                requests_used += 1
                resp = await client.get(
                    "https://www.searchapi.io/api/v1/search",
                    params={
                        "engine": "indeed",
                        "q": query,
                        "location": city,
                        "page": page,
                        "api_key": api_key,
                    },
                )
                if resp.status_code != 200:
                    logger.warning(f"SearchApi Indeed HTTP {resp.status_code} for {query} @ {city} p{page}")
                    break
                payload = resp.json()
                jobs = payload.get("jobs") or payload.get("organic_results") or []
                if not jobs:
                    break
                total_fetched += len(jobs)
                for item in jobs:
                    title = (item.get("title") or "").strip()
                    company = (item.get("company") or "Company").strip()
                    loc = (item.get("location") or city).strip()
                    link = (item.get("link") or item.get("apply_link") or item.get("url") or "").strip()
                    if not title or not link:
                        continue
                    if link in seen_urls:
                        duplicates += 1
                        continue
                    seen_urls.add(link)
                    desc = (item.get("snippet") or item.get("description") or "").strip()
                    is_rem = "remote" in f"{title} {loc}".lower()
                    results.append(
                        {
                            "title": title,
                            "company": company,
                            "location": loc,
                            "source_name": "Indeed",
                            "source_url": link,
                            "description": desc,
                            "is_remote": is_rem,
                            "salary_min": None,
                            "salary_max": None,
                            "min_yoe": 0,
                            "posted_at": datetime.utcnow(),
                            "content_hash": hashlib.sha256(
                                f"{title.lower()}|{company.lower()}|{loc.lower()}".encode("utf-8")
                            ).hexdigest(),
                        }
                    )
                if len(jobs) < 10:
                    break
            except Exception as exc:
                logger.warning(f"SearchApi Indeed error ({query} @ {city} p{page}): {exc}")
                break
        if requests_used >= max_requests:
            break

    logger.info(
        f"SearchApi Indeed summary: query={query!r} fetched={total_fetched} unique={len(results)} duplicates={duplicates} requests={requests_used}"
    )
    return results


_WORKINDIA_CITIES = (
    "bengaluru",
    "mumbai",
    "delhi",
    "hyderabad",
    "pune",
    "chennai",
)

WORKINDIA_ALL_CITIES = (
    "bengaluru",
    "mumbai",
    "delhi",
    "hyderabad",
    "pune",
    "chennai",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "surat",
    "lucknow",
    "indore",
    "chandigarh",
    "coimbatore",
    "kochi",
    "nagpur",
    "vadodara",
    "visakhapatnam",
    "bhopal",
    "patna",
    "bhubaneswar",
    "thiruvananthapuram",
    "nashik",
    "rajkot",
    "ludhiana",
    "agra",
    "kanpur",
    "varanasi",
    "guwahati",
    "raipur",
    "ranchi",
    "mysuru",
    "madurai",
    "vijayawada",
    "dehradun",
)

WORKINDIA_ALL_INDUSTRIES = (
    "programmer",
    "online-marketing",
    "marketing",
    "business-development",
    "field-sales",
    "back-office",
    "accounts",
    "hr",
    "content-writing",
    "graphic-designer",
    "hardware-engineer",
    "engineer",
    "telecalling",
    "retail",
    "receptionist",
    "counsellor",
    "dtp",
    "typist",
    "architect",
    "teacher",
    "trainer",
    "event-management",
    "legal",
    "photographer",
    "fashion-designer",
    "technician",
    "machine-operator",
    "vehicle-service",
    "delivery",
    "driver",
    "hospitality",
    "hotel",
    "cook",
    "beautician",
    "medical",
    "nurse",
    "lab-technician",
    "chemist",
    "ward-boy",
    "security-guard",
    "housekeeping",
    "tailor",
    "office-boy-peon",
    "labourer",
    "maid",
    "other",
)

_WORKINDIA_DEFAULT_CATEGORIES = (
    "programmer",
    "online-marketing",
    "hr",
    "accounts",
    "business-development",
    "back-office",
)

_WORKINDIA_QUERY_CATEGORY_MAP: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("software", "developer", "programmer", "python", "java", "node", "react", "frontend", "backend", "full-stack", "fullstack", "ai", "ml", "devops", "cloud", "qa", "sdet", "data"), "programmer"),
    (("marketing", "seo", "digital", "growth", "social", "brand"), "online-marketing"),
    (("hr", "recruit", "talent", "people"), "hr"),
    (("finance", "account", "audit", "tax"), "accounts"),
    (("sales", "business development", "bde", "bdr", "customer"), "business-development"),
    (("back office", "operations", "analyst", "admin"), "back-office"),
    (("design", "ui", "ux", "graphic"), "graphic-designer"),
    (("content", "writer", "editor"), "content-writing"),
    (("hardware", "network", "security"), "hardware-engineer"),
    (("engineer", "mechanical", "civil", "electrical"), "engineer"),
    (("telecall", "bpo", "support"), "telecalling"),
    (("delivery", "driver", "logistics"), "delivery"),
)


def _annualize_workindia_salary(raw_val: Any) -> Optional[float]:
    """Convert WorkIndia monthly INR salary values to annual INR for Job360 consistency."""
    if raw_val in (None, "", 0):
        return None
    try:
        val = float(raw_val)
    except (TypeError, ValueError):
        return None
    if val <= 0:
        return None
    # WorkIndia reports monthly salaries (e.g. 15000 - 55000); annualize values under 2L/mo
    return val * 12.0 if val < 200000 else val


def parse_workindia_html(
    html_text: str,
    default_city: str = "India",
    page_url: str = "",
) -> List[Dict[str, Any]]:
    """Extract normalized India job postings from WorkIndia SSR listing or JD HTML."""
    if not html_text:
        return []

    url_by_id: Dict[str, str] = {}
    for ld_raw in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_text,
        re.S | re.I,
    ):
        try:
            ld_obj = json.loads(ld_raw.strip())
        except Exception:
            continue
        if isinstance(ld_obj, dict) and ld_obj.get("@type") == "ItemList":
            for el in ld_obj.get("itemListElement") or []:
                if not isinstance(el, dict):
                    continue
                item_url = (el.get("url") or "").strip()
                m_id = re.search(r"-(\d+)/?$", item_url)
                if m_id:
                    url_by_id[m_id.group(1)] = item_url

    marker = "window.__ROUTE_DATA__="
    start_idx = html_text.find(marker)
    if start_idx == -1:
        return []

    json_start = html_text.find("{", start_idx + len(marker))
    if json_start == -1:
        return []

    try:
        route_data, _ = json.JSONDecoder().raw_decode(html_text, json_start)
    except Exception:
        return []

    raw_jobs = None
    if isinstance(route_data, dict):
        if isinstance(route_data.get("data"), list):
            raw_jobs = route_data.get("data")
        elif route_data.get("id") and route_data.get("profile_job_title"):
            raw_jobs = [route_data]
            if page_url:
                url_by_id[str(route_data.get("id"))] = page_url
    if not isinstance(raw_jobs, list):
        return []

    items: List[Dict[str, Any]] = []
    seen_canonical: set[str] = set()
    for j in raw_jobs:
        if not isinstance(j, dict) or j.get("is_expired"):
            continue
        title = strip_html(j.get("profile_job_title") or "").strip()
        if not title or "expired" in title.lower():
            continue

        posted_at = parse_posted_at(j.get("created_at") or j.get("original_created_at"))
        if is_job_expired_or_stale(posted_at, expiry=j.get("expiry")):
            continue

        job_id = str(j.get("id") or "").strip()
        company = clean_company_name(j.get("branch_company_name") or "Company")
        area = strip_html(j.get("branch_location_name") or "").strip()
        city_raw = strip_html(j.get("branch_location_city_name") or default_city or "").strip()
        city = city_raw.title() if city_raw else ""

        loc_parts = []
        for part in (area, city, "India"):
            if part and part.lower() not in {p.lower() for p in loc_parts}:
                loc_parts.append(part)
        loc = ", ".join(loc_parts) if loc_parts else "India"

        canon_key = make_canonical_job_key(company, title, loc)
        if canon_key in seen_canonical:
            continue

        desc_body = strip_html(
            j.get("profile_html_description")
            or j.get("profile_job_description")
            or j.get("profile_short_description")
            or title
        )
        extra_bits = []
        if j.get("profile_qualification_required"):
            extra_bits.append(f"Qualification: {strip_html(str(j['profile_qualification_required']))}")
        if j.get("profile_requirement_checklist"):
            extra_bits.append(strip_html(str(j["profile_requirement_checklist"])))
        if j.get("job_timings"):
            extra_bits.append(f"Timings: {strip_html(str(j['job_timings']))}")
        skills_list = [str(s).strip() for s in (j.get("skills") or []) if str(s).strip()]
        if skills_list:
            extra_bits.append(f"Skills: {', '.join(skills_list)}")
        if j.get("profile_industry_display_name"):
            extra_bits.append(f"Category: {strip_html(str(j['profile_industry_display_name']))}")

        full_desc = " | ".join(part for part in [desc_body, *extra_bits] if part) or title
        is_rem = any(
            marker_kw in f"{title} {loc}".lower()
            for marker_kw in ("work from home", "wfh", "remote")
        )
        if not is_india_job(loc, title, full_desc):
            continue

        seen_canonical.add(canon_key)
        fallback_url = f"https://www.workindia.in/jobs/{job_id}/" if job_id else "https://www.workindia.in/jobs/"
        source_url = url_by_id.get(job_id) or (j.get("link") if str(j.get("link") or "").startswith("http") else "") or fallback_url

        items.append(
            {
                "company": company,
                "domain": "workindia.in",
                "source_name": "WorkIndia",
                "source_type": "FEED",
                "title": title[:255],
                "location": _normalize_location(loc)[:255],
                "is_remote": is_rem,
                "salary_min": _annualize_workindia_salary(j.get("min_salary")),
                "salary_max": _annualize_workindia_salary(j.get("max_salary")),
                "source_url": source_url[:1000],
                "description": full_desc[:3500],
                "posted_at": posted_at,
                "expiry": j.get("expiry"),
            }
        )
    return items


def _select_workindia_urls(
    query: str = "",
    cities: Optional[Tuple[str, ...]] = None,
    categories: Optional[Tuple[str, ...]] = None,
    max_pages: int = 1,
) -> List[Tuple[str, str]]:
    """Build prioritized (url, default_city) targets for WorkIndia public job pages."""
    target_cities = cities or _WORKINDIA_CITIES
    q_low = (query or "").strip().lower()

    matched_cats: List[str] = []
    if categories:
        matched_cats = list(categories)
    else:
        for tokens, cat_slug in _WORKINDIA_QUERY_CATEGORY_MAP:
            if any(tok in q_low for tok in tokens) and cat_slug not in matched_cats:
                matched_cats.append(cat_slug)
        for cat_slug in _WORKINDIA_DEFAULT_CATEGORIES:
            if cat_slug not in matched_cats:
                matched_cats.append(cat_slug)

    url_targets: List[Tuple[str, str]] = []
    seen_urls: set[str] = set()

    def _add(base_url: str, city_label: str) -> None:
        for page in range(1, max(1, max_pages) + 1):
            page_url = base_url if page == 1 else f"{base_url}?page={page}"
            if page_url not in seen_urls:
                seen_urls.add(page_url)
                url_targets.append((page_url, city_label))

    # Query-aligned role category pages across target cities first
    cat_limit = len(matched_cats) if (categories or len(target_cities) > len(_WORKINDIA_CITIES)) else 4
    city_limit = len(target_cities) if (categories or len(target_cities) > len(_WORKINDIA_CITIES)) else 4
    for cat_slug in matched_cats[:cat_limit]:
        for city in target_cities[:city_limit]:
            _add(f"https://www.workindia.in/{cat_slug}-jobs-in-{city}/", city)

    # Work-from-home feed + general city feeds
    _add("https://www.workindia.in/work-from-home-jobs/", "India")
    for city in target_cities:
        _add(f"https://www.workindia.in/jobs-in-{city}/", city)

    return url_targets


async def fetch_workindia_urls(
    client: httpx.AsyncClient,
    url_targets: List[Tuple[str, str]],
    concurrency: int = 10,
) -> List[Dict[str, Any]]:
    """Concurrently fetch and normalize a batch of WorkIndia listing or JD URLs."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }

    sem = asyncio.Semaphore(max(1, concurrency))
    rate_limited = False

    async def _fetch_one(url: str, default_city: str) -> List[Dict[str, Any]]:
        nonlocal rate_limited
        if rate_limited:
            return []
        async with sem:
            if rate_limited:
                return []
            try:
                resp = await client.get(url, headers=headers)
                if resp.status_code in (403, 429):
                    rate_limited = True
                    logger.warning(f"WorkIndia HTTP {resp.status_code} rate-limit/block on {url}; stopping batch politely.")
                    return []
                if resp.status_code != 200:
                    logger.debug(f"WorkIndia HTTP {resp.status_code} for {url}")
                    return []
                return parse_workindia_html(
                    resp.text,
                    default_city=default_city,
                    page_url=str(resp.url),
                )
            except Exception as exc:
                logger.debug(f"WorkIndia fetch skipped for {url}: {exc}")
                return []

    batches = await asyncio.gather(
        *[_fetch_one(url, city) for url, city in url_targets],
        return_exceptions=True,
    )

    items: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()
    for batch in batches:
        if not isinstance(batch, list):
            continue
        for item in batch:
            url_key = normalize_source_url(item.get("source_url"))
            canon_key = make_canonical_job_key(
                item.get("company"), item.get("title"), item.get("location")
            )
            if (url_key and url_key in seen_keys) or canon_key in seen_keys:
                continue
            if url_key:
                seen_keys.add(url_key)
            seen_keys.add(canon_key)
            items.append(item)
    return items


async def fetch_workindia_india(
    client: httpx.AsyncClient,
    query: str = "",
    cities: Optional[Tuple[str, ...]] = None,
    categories: Optional[Tuple[str, ...]] = None,
    max_pages: int = 1,
    max_urls: int = 14,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    """Fetch live India jobs directly from WorkIndia public SSR job pages."""
    effective_cities = cities or (WORKINDIA_ALL_CITIES if offset > 0 else None)
    effective_cats = categories or (WORKINDIA_ALL_INDUSTRIES if offset > 0 else None)
    all_targets = _select_workindia_urls(
        query=query,
        cities=effective_cities,
        categories=effective_cats,
        max_pages=max_pages,
    )
    if not all_targets:
        return []
    if offset > 0:
        start = offset % len(all_targets)
        rotated = all_targets[start:] + all_targets[:start]
        url_targets = rotated[:max_urls]
    else:
        url_targets = all_targets[:max_urls]
    return await fetch_workindia_urls(client, url_targets, concurrency=8)


_WORKINDIA_ENGLISH_LEVEL_RE = re.compile(
    r"^(.*?)\s+(?:No English Required|Speak\s+\w+\s+English)\b(.*)$",
    re.IGNORECASE,
)
_WORKINDIA_QUAL_TRAIL_RE = re.compile(
    r"\s*(?:<\s*10th\s*Pass|Tenth\s*Pass|Below\s*10th|10th\s*Pass|12th\s*Pass|"
    r"Graduate|Post\s*Graduate|Diploma|ITI|All\s*Genders|Male\s*Only|Female\s*Only|"
    r"\s*/\s*(?:Male|Female|Both)\b).*$",
    re.IGNORECASE,
)


def _parse_workindia_exa_listing_markdown(
    page_url: str,
    markdown_text: str,
    links: Optional[List[str]] = None,
    default_city: str = "India",
) -> List[Dict[str, Any]]:
    """Parse WorkIndia Markdown cards and exact /jobs/<slug>-<id>/ links extracted via Exa /contents."""
    if not markdown_text:
        return []
    now = datetime.utcnow()
    job_links = [
        str(lnk).strip()
        for lnk in (links or [])
        if re.search(r"workindia\.in/jobs/(?:[^/]*-)?\d+/?$", str(lnk).strip(), re.I)
    ]

    blocks = [
        b
        for b in re.split(r"(?=^##\s+)", markdown_text, flags=re.MULTILINE)
        if b.startswith("## ") and "posted on:" in b.lower()
    ]
    if not blocks:
        return []

    base_listing_url = (page_url or "https://www.workindia.in/jobs/").split("#", 1)[0].split("?", 1)[0].rstrip("/") + "/"
    city_hint = default_city.strip().title() if default_city and default_city.strip() else "India"
    if not city_hint or city_hint.lower() == "india":
        m_c = re.search(r"-jobs-in-([a-z0-9-]+?)/?$", base_listing_url.lower()) or re.search(
            r"jobs-in-([a-z0-9-]+?)/?$", base_listing_url.lower()
        )
        if m_c:
            city_hint = m_c.group(1).split("-")[-1].title()

    items: List[Dict[str, Any]] = []
    seen_canon: set[str] = set()
    used_links: set[str] = set()

    for idx, block in enumerate(blocks):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        raw_title = strip_html(lines[0][3:]).lstrip(".-• ").strip()
        if not raw_title or "expired" in raw_title.lower():
            continue

        body_lines = lines[1:]
        full_body = " ".join(body_lines)
        body_low = full_body.lower()
        if any(cue in body_low for cue in _GOOGLE_JOBS_EXPIRED_CUES):
            continue

        m_post = re.search(r"posted\s+on:\s*(\d{1,2}/\d{1,2}/20\d{2})", body_low)
        posted_at = now
        if m_post:
            try:
                posted_at = min(datetime.strptime(m_post.group(1), "%m/%d/%Y"), now)
            except ValueError:
                posted_at = now
        if is_job_expired_or_stale(posted_at, max_age_days=90):
            continue

        # Parse monthly salary line (Rs. 15000 - Rs. 20000)
        sal_min: Optional[float] = None
        sal_max: Optional[float] = None
        salary_raw = ""
        cursor = 0
        if cursor < len(body_lines) and ("rs." in body_lines[cursor].lower() or "₹" in body_lines[cursor]):
            salary_raw = body_lines[cursor]
            nums = [float(n.replace(",", "")) for n in re.findall(r"(\d[\d,]*)", salary_raw) if float(n.replace(",", "")) > 0]
            if len(nums) == 1:
                sal_min = _annualize_workindia_salary(nums[0])
            elif len(nums) >= 2:
                sal_min = _annualize_workindia_salary(min(nums[0], nums[1]))
                sal_max = _annualize_workindia_salary(max(nums[0], nums[1]))
            cursor += 1

        loc_raw = ""
        if cursor < len(body_lines) and "posted on:" not in body_lines[cursor].lower() and "english" not in body_lines[cursor].lower():
            loc_raw = body_lines[cursor].strip()
            cursor += 1

        rest_text = " ".join(body_lines[cursor:])
        rest_clean = re.sub(r"\bPosted\s+on:.*$", "", rest_text, flags=re.IGNORECASE).strip()

        cat_exp_part = ""
        comp_part = rest_clean
        m_eng = _WORKINDIA_ENGLISH_LEVEL_RE.search(rest_clean)
        if m_eng:
            cat_exp_part = m_eng.group(1).strip()
            comp_part = m_eng.group(2).strip()

        comp_part = re.sub(r"\b(?:New|Experienced)\s*$", "", comp_part, flags=re.IGNORECASE).strip()
        comp_part = _WORKINDIA_QUAL_TRAIL_RE.sub("", comp_part).strip()
        company = clean_company_name(comp_part or "Company")

        loc = loc_raw or city_hint or "India"
        if _contains_word_or_phrase(loc.lower(), NON_INDIA_MARKERS):
            continue
        if not is_india_job(loc, raw_title, full_body):
            loc = f"{loc}, {city_hint}, India" if city_hint and city_hint.lower() not in loc.lower() and city_hint != "India" else f"{loc}, India"
        if not is_india_job(loc, raw_title, full_body):
            continue
        loc_norm = _normalize_location(loc)[:255]
        title_clean = raw_title[:255]

        canon_key = make_canonical_job_key(company, title_clean, loc_norm)
        if canon_key in seen_canon:
            continue
        seen_canon.add(canon_key)

        # Pair card directly with WorkIndia's ordered /jobs/<slug>-<id>/ link when aligned
        matched_url = ""
        if len(blocks) == len(job_links) and idx < len(job_links):
            matched_url = job_links[idx]
        elif job_links:
            title_words = [w for w in re.split(r"[^a-z0-9]+", title_clean.lower()) if len(w) >= 3][:3]
            for jl in job_links:
                if jl not in used_links and title_words and all(w in jl.lower() for w in title_words[:2]):
                    matched_url = jl
                    break
        if matched_url:
            used_links.add(matched_url)
        else:
            wi_hash = hashlib.md5(canon_key.encode("utf-8")).hexdigest()[:12]
            matched_url = f"{base_listing_url}?wi={wi_hash}"

        desc_parts = [f"{title_clean} at {company} ({loc_norm})."]
        if cat_exp_part:
            desc_parts.append(f"Category & Experience: {cat_exp_part}.")
        if salary_raw:
            desc_parts.append(f"Salary: {salary_raw}.")
        full_desc = " ".join(desc_parts)

        is_rem = any(m in f"{title_clean} {loc_norm} {cat_exp_part}".lower() for m in ("work from home", "wfh", "remote", "online"))
        items.append(
            {
                "company": company,
                "domain": "workindia.in",
                "source_name": "WorkIndia",
                "source_type": "API",
                "title": title_clean,
                "location": loc_norm,
                "is_remote": is_rem,
                "salary_min": sal_min,
                "salary_max": sal_max,
                "source_url": matched_url[:1000],
                "description": full_desc[:3500],
                "posted_at": posted_at,
                "expiry": None,
            }
        )
    return items


async def fetch_exa_workindia_jobs(
    client: httpx.AsyncClient,
    url_targets: Optional[List[Tuple[str, str]]] = None,
    query: str = "",
    api_key: str = "",
    max_pages: int = 14,
    offset: int = 0,
    max_age_hours: int = 720,
    status_out: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Fetch live WorkIndia listings via Exa /contents with extras.links when direct SSR is throttled."""
    meta: Dict[str, Any] = {
        "pages_requested": 0,
        "pages_succeeded": 0,
        "cost_usd": 0.0,
        "stopped_reason": "",
    }
    if not api_key or max_pages <= 0:
        if status_out is not None:
            status_out.update(meta)
        return []

    if url_targets:
        targets = list(url_targets)[:max_pages]
    else:
        all_targets = _select_workindia_urls(
            query=query,
            cities=WORKINDIA_ALL_CITIES,
            categories=WORKINDIA_ALL_INDUSTRIES,
        )
        start = offset % max(1, len(all_targets))
        rotated = all_targets[start:] + all_targets[:start]
        targets = rotated[:max_pages]

    city_by_url = {u.rstrip("/"): c for u, c in targets}
    headers = {"x-api-key": api_key, "Content-Type": "application/json"}
    items: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()
    batch_size = 20

    for i in range(0, len(targets), batch_size):
        chunk_urls = [u for u, _ in targets[i : i + batch_size]]
        payload_body: Dict[str, Any] = {
            "urls": chunk_urls,
            "text": {"maxCharacters": 25000},
            "extras": {"links": 100},
            "maxAgeHours": max_age_hours,
            "livecrawlTimeout": 8000,
        }
        try:
            resp = await client.post(
                "https://api.exa.ai/contents",
                headers=headers,
                json=payload_body,
                timeout=50.0,
            )
            meta["pages_requested"] += len(chunk_urls)
            if resp.status_code in (401, 402, 403, 429):
                meta["stopped_reason"] = f"http_{resp.status_code}"
                logger.warning(f"Exa WorkIndia stopped HTTP {resp.status_code}: {resp.text[:200]}")
                break
            if resp.status_code != 200:
                logger.warning(f"Exa WorkIndia HTTP {resp.status_code}: {resp.text[:200]}")
                continue
            body = resp.json()
            meta["cost_usd"] += float((body.get("costDollars") or {}).get("total") or 0.0)
            for res in body.get("results") or []:
                if not isinstance(res, dict):
                    continue
                res_url = str(res.get("url") or res.get("id") or "").strip()
                res_txt = str(res.get("text") or "")
                if not res_url or not res_txt:
                    continue
                meta["pages_succeeded"] += 1
                links = (res.get("extras") or {}).get("links") or []
                default_c = city_by_url.get(res_url.rstrip("/"), "India")
                for item in _parse_workindia_exa_listing_markdown(
                    res_url,
                    res_txt,
                    links=links,
                    default_city=default_c,
                ):
                    uk = normalize_source_url(item.get("source_url"))
                    ck = make_canonical_job_key(item["company"], item["title"], item["location"])
                    if ck in seen_keys or (uk and uk in seen_keys):
                        continue
                    seen_keys.add(ck)
                    if uk:
                        seen_keys.add(uk)
                    items.append(item)
        except Exception as exc:
            logger.warning(f"Exa WorkIndia batch error (chunk {i}): {exc}")

    if status_out is not None:
        status_out.update(meta)
    return await translate_job_items_to_english(items)


async def check_workindia_job_live(
    client: httpx.AsyncClient,
    source_url: str,
) -> str:
    """Verify whether a stored WorkIndia listing is still active ('ACTIVE', 'REMOVED', or 'UNKNOWN')."""
    url = (source_url or "").strip()
    if not re.search(r"workindia\.in/jobs/(?:[^/]*-)?\d+/?$", url, re.I):
        return "UNKNOWN"

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }
    try:
        resp = await client.get(url, headers=headers, follow_redirects=True)
        if resp.status_code in (404, 410):
            return "REMOVED"
        if resp.status_code in (403, 429) or resp.status_code >= 500:
            return "UNKNOWN"
        if resp.status_code != 200:
            return "UNKNOWN"

        final_url = str(resp.url)
        if not re.search(r"/jobs/(?:[^/]*-)?\d+/?$", final_url, re.I):
            return "REMOVED"

        marker = "window.__ROUTE_DATA__="
        idx = resp.text.find(marker)
        if idx == -1:
            return "REMOVED"
        json_start = resp.text.find("{", idx + len(marker))
        if json_start == -1:
            return "REMOVED"
        try:
            rd, _ = json.JSONDecoder().raw_decode(resp.text, json_start)
        except Exception:
            return "UNKNOWN"

        if not isinstance(rd, dict) or not rd.get("id") or rd.get("is_expired"):
            return "REMOVED"

        posted_at = parse_posted_at(rd.get("created_at") or rd.get("original_created_at"))
        if is_job_expired_or_stale(posted_at, expiry=rd.get("expiry")):
            return "REMOVED"
        return "ACTIVE"
    except Exception:
        return "UNKNOWN"


async def check_portal_job_live(
    client: httpx.AsyncClient,
    source_name: str,
    source_url: str,
) -> str:
    """Check whether a stored listing URL is still active on its source portal."""
    s_low = (source_name or "").lower()
    u_low = (source_url or "").lower()
    if "workindia" in s_low or "workindia.in/jobs/" in u_low:
        return await check_workindia_job_live(client, source_url)

    # Verify direct ATS posting pages (Greenhouse, Lever, Ashby)
    is_ats_url = (
        ("boards.greenhouse.io/" in u_low and "/jobs/" in u_low)
        or ("job-boards.greenhouse.io/" in u_low and "/jobs/" in u_low)
        or ("jobs.lever.co/" in u_low and len(u_low.rstrip("/").split("/")) >= 5)
        or ("jobs.ashbyhq.com/" in u_low and len(u_low.rstrip("/").split("/")) >= 5)
    )
    if is_ats_url:
        try:
            resp = await client.get(
                source_url,
                headers={"User-Agent": _DEFAULT_USER_AGENT},
                follow_redirects=True,
            )
            if resp.status_code in (404, 410):
                return "REMOVED"
            if resp.status_code == 200:
                if "greenhouse.io" in u_low and "/jobs/" not in str(resp.url).lower():
                    return "REMOVED"
                return "ACTIVE"
            return "UNKNOWN"
        except Exception:
            return "UNKNOWN"

    return "UNKNOWN"


_GOOGLE_JOBS_EXPIRED_CUES = (
    "this job is no longer",
    "no longer accepting applications",
    "job has expired",
    "posting has expired",
    "position has been closed",
)

_JOBHAI_DEFAULT_CITIES = (
    "Bengaluru, India",
    "Delhi, India",
    "Mumbai, India",
    "Hyderabad, India",
    "Pune, India",
    "Chennai, India",
    "Kolkata, India",
    "Ahmedabad, India",
    "Jaipur, India",
    "Noida, India",
    "Gurugram, India",
    "Lucknow, India",
    "Surat, India",
    "Indore, India",
    "Chandigarh, India",
    "Kochi, India",
    "Coimbatore, India",
    "Nagpur, India",
    "Bhopal, India",
    "Patna, India",
    "Visakhapatnam, India",
    "Vadodara, India",
    "Faridabad, India",
    "Ghaziabad, India",
    "Ludhiana, India",
    "Agra, India",
    "Nashik, India",
    "Rajkot, India",
    "Kanpur, India",
    "Thane, India",
    "Navi Mumbai, India",
    "Bhubaneswar, India",
    "Ranchi, India",
    "Raipur, India",
    "Guwahati, India",
    "Mysuru, India",
)

_JOBHAI_REEFAPI_QUERIES = (
    "jobhai jobs bangalore",
    "jobhai jobs delhi",
    "jobhai jobs mumbai",
    "jobhai jobs hyderabad",
    "jobhai jobs pune",
    "jobhai jobs chennai",
    "jobhai jobs kolkata",
    "jobhai jobs ahmedabad",
    "jobhai jobs jaipur",
    "jobhai jobs noida",
    "jobhai jobs gurugram",
    "jobhai jobs lucknow",
    "jobhai jobs surat",
    "jobhai jobs indore",
    "jobhai jobs chandigarh",
    "telecaller jobhai jobs india",
    "delivery jobhai jobs india",
    "back office jobhai jobs india",
    "sales jobhai jobs india",
    "data entry jobhai jobs india",
    "driver jobhai jobs india",
    "accountant jobhai jobs india",
    "warehouse jobhai jobs india",
    "field executive jobhai jobs india",
    "customer support jobhai jobs india",
    "receptionist jobhai jobs india",
    "helper labour jobhai jobs india",
    "technician electrician jobhai jobs india",
    "hr recruiter jobhai jobs india",
    "retail store jobhai jobs india",
    "telesales jobhai jobs bangalore",
    "telesales jobhai jobs delhi",
    "delivery jobhai jobs bangalore",
    "delivery jobhai jobs mumbai",
    "back office jobhai jobs bangalore",
    "back office jobhai jobs mumbai",
    "sales executive jobhai jobs bangalore",
    "sales executive jobhai jobs delhi",
    "accountant jobhai jobs mumbai",
    "data entry jobhai jobs delhi",
)

_JOBHAI_EXTRA_CITY_SLUGS = (
    "kochi",
    "coimbatore",
    "nagpur",
    "bhopal",
    "patna",
    "visakhapatnam",
    "vadodara",
    "faridabad",
    "ghaziabad",
    "ludhiana",
    "agra",
    "nashik",
    "rajkot",
    "varanasi",
    "kanpur",
    "meerut",
    "thane",
    "navi mumbai",
    "mysore",
    "guwahati",
    "bhubaneswar",
    "ranchi",
    "raipur",
    "dehradun",
    "jodhpur",
    "kota",
    "vijayawada",
    "madurai",
    "tiruchirappalli",
    "jalandhar",
    "amritsar",
)

_JOBHAI_SWEEP_ROLES = (
    "telecaller",
    "delivery",
    "back office",
    "sales executive",
    "field sales",
    "telesales",
    "data entry",
    "driver",
    "accountant",
    "warehouse",
    "picker packer",
    "helper",
    "customer support",
    "receptionist",
    "technician",
    "electrician",
    "hr recruiter",
    "marketing",
    "retail store",
    "security guard",
    "waiter",
    "cook",
    "housekeeping",
    "computer operator",
    "office boy",
    "cashier",
    "billing executive",
    "supervisor",
    "bpo",
    "business development",
    "work from home",
    "fresher",
    "part time",
    "nurse",
    "pharmacist",
)

_JOBHAI_SWEEP_CITIES = (
    "bangalore",
    "delhi",
    "mumbai",
    "hyderabad",
    "pune",
    "chennai",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "noida",
    "gurugram",
    "lucknow",
    "surat",
    "indore",
    "chandigarh",
)


def build_jobhai_reefapi_queries() -> List[str]:
    """Build ordered, deduplicated India-wide JobHai query plan across cities and job roles."""
    ordered: List[str] = []
    seen: set[str] = set()

    def _add(q_val: str) -> None:
        key = q_val.strip().lower()
        if key and key not in seen:
            seen.add(key)
            ordered.append(q_val.strip())

    for q0 in _JOBHAI_REEFAPI_QUERIES:
        _add(q0)
    for city in _JOBHAI_EXTRA_CITY_SLUGS:
        _add(f"jobhai jobs {city}")
    for role in _JOBHAI_SWEEP_ROLES:
        _add(f"{role} jobhai jobs india")
    for role in _JOBHAI_SWEEP_ROLES:
        for city in _JOBHAI_SWEEP_CITIES:
            _add(f"{role} jobhai jobs {city}")
    return ordered


def _parse_jobhai_salary_range(raw_salary: Any) -> Tuple[Optional[float], Optional[float]]:
    """Parse JobHai salary strings like '₹15K–₹18K a month' or '₹ 15,000 - 20,000 Per Month' into annual INR."""
    if not raw_salary:
        return None, None
    text = str(raw_salary).strip()
    multipliers = {
        "k": 1_000.0,
        "l": 100_000.0,
        "lac": 100_000.0,
        "lacs": 100_000.0,
        "lakh": 100_000.0,
        "lakhs": 100_000.0,
        "lpa": 100_000.0,
        "cr": 10_000_000.0,
    }
    nums: List[float] = []
    for raw_num, suffix in re.findall(
        r"(\d[\d,]*(?:\.\d+)?)\s*(k|lacs?|lakhs?|lpa|l|cr)?(?![a-z])",
        text.lower(),
    ):
        try:
            val = float(raw_num.replace(",", ""))
        except ValueError:
            continue
        if val <= 0:
            continue
        if suffix:
            val *= multipliers.get(suffix, 1.0)
        nums.append(val)
    if not nums:
        return None, None
    low_txt = text.lower()
    is_annual = "year" in low_txt or "annum" in low_txt or "lpa" in low_txt
    is_monthly = (not is_annual) and ("month" in low_txt or "pm" in low_txt or max(nums) < 200_000)
    factor = 12.0 if is_monthly else 1.0
    if len(nums) == 1:
        return nums[0] * factor, None
    return min(nums[0], nums[1]) * factor, max(nums[0], nums[1]) * factor


def _parse_google_jobs_jobhai_items(
    raw_jobs: List[Any],
    seen_keys: set[str],
    default_city: str = "India",
) -> List[Dict[str, Any]]:
    """Normalize Google Jobs records (ReefAPI or SearchApi) filtered strictly to JobHai listings."""
    parsed: List[Dict[str, Any]] = []
    for j in raw_jobs:
        if not isinstance(j, dict):
            continue
        if j.get("isExpired") or j.get("is_expired"):
            continue
        via = (j.get("via") or "").lower()
        apply_links = j.get("apply_options") or j.get("apply_links") or []
        jobhai_link = ""
        if isinstance(apply_links, list):
            for opt in apply_links:
                if not isinstance(opt, dict):
                    continue
                opt_title = str(opt.get("title") or "").lower()
                opt_link = str(opt.get("link") or "").strip()
                if "jobhai" in opt_title or "job hai" in opt_title or "jobhai.com" in opt_link.lower():
                    jobhai_link = opt_link
                    break
        direct_link = str(j.get("source_link") or j.get("link") or "").strip()
        if not jobhai_link and "jobhai.com" in direct_link.lower():
            jobhai_link = direct_link
        if "jobhai" not in via and "job hai" not in via and not jobhai_link:
            continue

        title = strip_html(j.get("title") or "").strip()
        if not title or "expired" in title.lower():
            continue
        company = strip_html(j.get("company") or j.get("company_name") or "Company").strip()[:255] or "Company"
        loc_raw = strip_html(j.get("location") or default_city or "India").strip()

        detected = j.get("detected_extensions") or {}
        desc_chunks: List[str] = []
        raw_desc = strip_html(j.get("description") or "")
        if raw_desc:
            desc_chunks.append(raw_desc)
        for label, val_raw in (
            ("Schedule", j.get("schedule_type") or detected.get("schedule_type")),
            ("Qualification", j.get("qualification") or detected.get("qualification")),
        ):
            val = strip_html(str(val_raw or "")).strip()
            if val and val.lower() not in raw_desc.lower():
                desc_chunks.append(f"{label}: {val}")
        for hl in (j.get("highlights") or j.get("job_highlights") or []):
            if isinstance(hl, dict):
                hl_items = [strip_html(str(x)) for x in (hl.get("items") or []) if str(x).strip()]
                if hl_items:
                    hl_title = strip_html(str(hl.get("title") or "Highlights")).strip()
                    desc_chunks.append(f"{hl_title}: {'; '.join(hl_items[:5])}")
        desc = "\n".join(desc_chunks).strip() or title
        desc_low = desc.lower()
        if any(cue in desc_low for cue in _GOOGLE_JOBS_EXPIRED_CUES):
            continue

        # Normalize neighborhood-only Indian localities returned for JobHai (e.g. "Kachohalli")
        if _contains_word_or_phrase(loc_raw.lower(), NON_INDIA_MARKERS):
            continue
        if not is_india_job(loc_raw, title, desc):
            hint = default_city.strip() if default_city and default_city.strip() else "India"
            if hint.lower() not in loc_raw.lower():
                loc_raw = f"{loc_raw}, {hint}" if loc_raw else hint
            elif "india" not in loc_raw.lower():
                loc_raw = f"{loc_raw}, India"
        if not is_india_job(loc_raw, title, desc):
            continue

        primary_link = str(
            jobhai_link
            or j.get("source_link")
            or j.get("link")
            or j.get("apply_link")
            or j.get("share_link")
            or "https://www.jobhai.com"
        )[:1000]
        canon_key = make_canonical_job_key(company, title, loc_raw)
        url_key = normalize_source_url(primary_link)
        if canon_key in seen_keys or (url_key and url_key in seen_keys):
            continue
        seen_keys.add(canon_key)
        if url_key:
            seen_keys.add(url_key)

        raw_posted = j.get("posted_at") or detected.get("posted_at")
        posted_at = parse_posted_at(raw_posted)
        expiry = j.get("expiry") or j.get("validThrough")
        if is_job_expired_or_stale(posted_at, expiry=expiry):
            continue

        raw_salary = j.get("salary") or detected.get("salary")
        sal_min, sal_max = _parse_jobhai_salary_range(raw_salary)
        ext_text = " ".join(str(x) for x in (j.get("extensions") or []))
        is_rem = (
            bool(detected.get("work_from_home"))
            or "remote" in f"{title} {loc_raw} {ext_text}".lower()
            or "work from home" in f"{title} {loc_raw} {ext_text}".lower()
        )
        parsed.append(
            {
                "company": clean_company_name(company),
                "domain": "jobhai.com",
                "source_name": "JobHai",
                "source_type": "API",
                "title": title[:255],
                "location": _normalize_location(loc_raw)[:255],
                "is_remote": is_rem,
                "salary_min": sal_min,
                "salary_max": sal_max,
                "source_url": primary_link,
                "description": desc[:3500],
                "posted_at": posted_at,
                "expiry": expiry,
            }
        )
    return parsed


_JOBHAI_APIFY_DEFAULT_URLS = (
    "https://www.jobhai.com/jobs-in-bangalore-cty",
    "https://www.jobhai.com/jobs-in-delhi-cty",
    "https://www.jobhai.com/jobs-in-mumbai-cty",
    "https://www.jobhai.com/jobs-in-hyderabad-cty",
    "https://www.jobhai.com/jobs-in-pune-cty",
    "https://www.jobhai.com/jobs-in-chennai-cty",
    "https://www.jobhai.com/jobs-in-kolkata-cty",
    "https://www.jobhai.com/jobs-in-ahmedabad-cty",
    "https://www.jobhai.com/jobs-in-jaipur-cty",
    "https://www.jobhai.com/jobs-in-noida-cty",
    "https://www.jobhai.com/jobs-in-gurgaon-cty",
    "https://www.jobhai.com/jobs-in-lucknow-cty",
)


async def fetch_apify_jobhai_jobs(
    client: httpx.AsyncClient,
    query: str = "software",
    api_token: str = "",
    actor_id: str = "getdataforme~job-hai-job-urls-listing",
    max_results: int = 30,
    urls: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Fetch India jobs from JobHai via Apify Actor (required because jobhai.com is Akamai-gated)."""
    if not api_token or not actor_id or max_results <= 0:
        return []

    if urls:
        start_urls = list(urls)
    else:
        q_slug = re.sub(r"[^a-z0-9]+", "-", (query or "").strip().lower()).strip("-")
        start_urls = list(_JOBHAI_APIFY_DEFAULT_URLS[:6])
        if q_slug and q_slug not in ("software-engineer", "software", "jobs"):
            start_urls.insert(0, f"https://www.jobhai.com/{q_slug}-jobs-in-bangalore-cty")

    items: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()
    try:
        actor_timeout = "240" if max_results > 50 else "90"
        http_timeout = 260.0 if max_results > 50 else 105.0
        resp = await client.post(
            f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items",
            params={"token": api_token, "timeout": actor_timeout, "memory": "1024"},
            json={
                "Urls": start_urls,
                "item_limit": max_results,
            },
            timeout=http_timeout,
        )
        if resp.status_code not in (200, 201):
            logger.warning(f"Apify JobHai returned {resp.status_code}: {resp.text[:200]}")
            return []
        rows = resp.json()
        if not isinstance(rows, list):
            return []
        for j in rows:
            if not isinstance(j, dict):
                continue
            if j.get("isExpired") or j.get("is_expired"):
                continue
            title = strip_html(j.get("title") or j.get("jobTitle") or "").strip()
            if not title or "expired" in title.lower():
                continue
            loc = strip_html(j.get("location") or "").strip()
            if not loc:
                loc = "India"
            company = clean_company_name(j.get("company") or j.get("companyName") or "Company")
            job_type = strip_html(str(j.get("job_type") or j.get("jobType") or "")).strip()
            sal_min, sal_max = _parse_jobhai_salary_range(j.get("salary"))
            desc_parts = [f"{title} at {company} ({loc})."]
            if j.get("experience"):
                desc_parts.append(f"Experience: {strip_html(str(j['experience']))}.")
            if j.get("qualification"):
                desc_parts.append(f"Qualification: {strip_html(str(j['qualification']))}.")
            if job_type:
                desc_parts.append(f"Job Type: {job_type}.")
            if j.get("salary"):
                desc_parts.append(f"Salary: {strip_html(str(j['salary']))}.")
            if j.get("description"):
                desc_parts.append(strip_html(str(j["description"])))
            desc = " ".join(desc_parts)

            if _contains_word_or_phrase(loc.lower(), NON_INDIA_MARKERS):
                continue
            if not is_india_job(loc, title, desc):
                src_hint = str(j.get("input_source_key") or "").lower()
                inferred_city = ""
                m_city = re.search(r"jobs-in-([a-z-]+?)(?:-page-\d+)?-cty", src_hint)
                if m_city:
                    slug_c = m_city.group(1).replace("-", " ").strip()
                    inferred_city = _CITY_ALIASES.get(slug_c, slug_c).title()
                suffix = f"{inferred_city}, India" if inferred_city else "India"
                if suffix.lower() not in loc.lower():
                    loc = f"{loc}, {suffix}" if loc != "India" else suffix
            if not is_india_job(loc, title, desc):
                continue

            posted_at = parse_posted_at(j.get("posted_on") or j.get("posted") or j.get("postedAt"))
            expiry = j.get("expiry") or j.get("validThrough")
            if is_job_expired_or_stale(posted_at, expiry=expiry):
                continue

            source_url = (j.get("jobUrl") or j.get("url") or "https://www.jobhai.com")[:1000]
            canon_key = make_canonical_job_key(company, title, loc)
            url_key = normalize_source_url(source_url)
            if canon_key in seen_keys or (url_key and url_key in seen_keys):
                continue
            seen_keys.add(canon_key)
            if url_key:
                seen_keys.add(url_key)

            items.append(
                {
                    "company": company,
                    "domain": "jobhai.com",
                    "source_name": "JobHai",
                    "source_type": "API",
                    "title": title[:255],
                    "location": _normalize_location(loc)[:255],
                    "is_remote": any(m in f"{title} {loc} {job_type}".lower() for m in ("remote", "work from home", "wfh")),
                    "salary_min": sal_min,
                    "salary_max": sal_max,
                    "source_url": source_url,
                    "description": desc[:3500],
                    "posted_at": posted_at,
                    "expiry": expiry,
                }
            )
    except Exception as exc:
        logger.warning(f"Apify JobHai fetch skipped: {exc}")
    return await translate_job_items_to_english(items)


async def fetch_searchapi_jobhai_jobs(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
    cities: Optional[List[str]] = None,
    max_requests: int = 3,
) -> List[Dict[str, Any]]:
    """Fetch India JobHai listings via SearchApi Google Jobs engine."""
    if not api_key:
        return []

    target_cities = cities or ["Bengaluru, India", "Delhi, India", "Mumbai, India"]
    items: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    for city in target_cities[:max_requests]:
        try:
            resp = await client.get(
                "https://www.searchapi.io/api/v1/search",
                params={
                    "engine": "google_jobs",
                    "q": f"{query or 'jobs'} jobhai",
                    "location": city,
                    "gl": "in",
                    "hl": "en",
                    "api_key": api_key,
                },
            )
            if resp.status_code != 200:
                logger.warning(f"SearchApi JobHai HTTP {resp.status_code} for {query} @ {city}")
                continue
            payload = resp.json()
            jobs = payload.get("jobs") or payload.get("jobs_results") or []
            if not isinstance(jobs, list):
                continue
            items.extend(_parse_google_jobs_jobhai_items(jobs, seen_keys=seen_keys, default_city=city))
        except Exception as exc:
            logger.warning(f"SearchApi JobHai error ({query} @ {city}): {exc}")

    return await translate_job_items_to_english(items)


async def fetch_reefapi_jobhai_jobs(
    client: httpx.AsyncClient,
    query: str = "",
    api_key: str = "",
    queries: Optional[List[str]] = None,
    max_requests: int = 2,
    offset: int = 0,
    status_out: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Fetch live India JobHai listings via ReefAPI Google Jobs gateway."""
    if not api_key or max_requests <= 0:
        return []

    clean_q = (query or "").strip()
    if queries:
        planned = list(queries)
    elif clean_q and clean_q.lower() not in ("software engineer", "software", "jobs"):
        planned = [
            f"{clean_q} jobhai jobs india",
            f"{clean_q} jobhai jobs bangalore",
            f"jobhai jobs {clean_q}",
        ]
    else:
        planned = build_jobhai_reefapi_queries()

    items: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()
    headers = {"x-api-key": api_key, "Content-Type": "application/json"}
    meta_info: Dict[str, Any] = {
        "requests": 0,
        "credits_charged": 0,
        "empty_responses": 0,
        "stopped_reason": "",
    }
    if status_out is not None:
        status_out.update(meta_info)

    start_idx = max(0, offset)
    slice_queries = planned[start_idx : start_idx + max_requests]

    for idx_q, q_text in enumerate(slice_queries):
        if idx_q > 0 and len(slice_queries) > 4:
            await asyncio.sleep(0.35)
        city_hint = "India"
        q_low = q_text.lower()
        for city_label in _JOBHAI_DEFAULT_CITIES:
            city_token = city_label.split(",")[0].strip().lower()
            if city_token in q_low:
                city_hint = city_label
                break
        if city_hint == "India":
            for alias_k, alias_canon in _CITY_ALIASES.items():
                if alias_k in q_low:
                    city_hint = f"{alias_canon.title()}, India"
                    break
        try:
            payload = None
            max_attempts = 4 if len(slice_queries) > 4 else 2
            for attempt in range(max_attempts):
                resp = await client.post(
                    "https://api.reefapi.com/google-jobs/v1/search",
                    headers=headers,
                    json={"q": q_text, "country": "in", "language": "en"},
                    timeout=30.0,
                )
                meta_info["requests"] += 1
                if resp.status_code in (401, 402, 403):
                    meta_info["stopped_reason"] = f"http_{resp.status_code}"
                    logger.warning(f"ReefAPI JobHai stopped with HTTP {resp.status_code}: {resp.text[:200]}")
                    if status_out is not None:
                        status_out.update(meta_info)
                    return items
                if resp.status_code == 429:
                    retry_after = 0.0
                    try:
                        retry_after = float(resp.headers.get("retry-after") or 0)
                    except (TypeError, ValueError):
                        retry_after = 0.0
                    try:
                        err_body = resp.json().get("error") or {}
                    except Exception:
                        err_body = {}
                    err_code = str(err_body.get("code") or "").lower()
                    is_retryable = bool(err_body.get("retryable")) or "warming up" in str(err_body.get("message") or "").lower()
                    if is_retryable and err_code not in ("quota_exceeded", "insufficient_credits") and attempt < (max_attempts - 1):
                        wait_s = max(retry_after, 4.0 * (attempt + 1))
                        logger.info(f"ReefAPI JobHai transient 429 ({err_body.get('message')}); retrying in {wait_s:.1f}s")
                        await asyncio.sleep(wait_s)
                        continue
                    meta_info["stopped_reason"] = f"http_429:{err_code or 'rate_limited'}"
                    logger.warning(f"ReefAPI JobHai stopped with HTTP 429: {resp.text[:200]}")
                    if status_out is not None:
                        status_out.update(meta_info)
                    return items
                if resp.status_code != 200:
                    logger.warning(f"ReefAPI JobHai HTTP {resp.status_code} for {q_text!r}")
                    break
                payload = resp.json()
                meta_info["credits_charged"] += int((payload.get("meta") or {}).get("charged_credits") or 0)
                if payload.get("ok"):
                    break
                err = payload.get("error") or {}
                err_code = str(err.get("code") or "").lower()
                if err_code in (
                    "unauthorized",
                    "quota_exceeded",
                    "insufficient_credits",
                    "payment_required",
                ):
                    meta_info["stopped_reason"] = err_code
                    logger.warning(f"ReefAPI JobHai stopped ({err_code}) for {q_text!r}: {err}")
                    if status_out is not None:
                        status_out.update(meta_info)
                    return items
                if err.get("retryable") and attempt < (max_attempts - 1):
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                logger.warning(f"ReefAPI JobHai ok=false for {q_text!r}: {err}")
                break
            if not payload or not payload.get("ok"):
                meta_info["empty_responses"] += 1
                continue
            jobs = (payload.get("data") or {}).get("jobs") or []
            if not isinstance(jobs, list) or not jobs:
                meta_info["empty_responses"] += 1
                continue
            items.extend(_parse_google_jobs_jobhai_items(jobs, seen_keys=seen_keys, default_city=city_hint))
        except Exception as exc:
            logger.warning(f"ReefAPI JobHai error ({q_text!r}): {exc}")

    if status_out is not None:
        status_out.update(meta_info)
    return await translate_job_items_to_english(items)


async def fetch_serpapi_jobhai_jobs(
    client: httpx.AsyncClient,
    query: str = "",
    api_key: str = "",
    queries: Optional[List[str]] = None,
    max_requests: int = 2,
    offset: int = 0,
    paginate_pages: int = 1,
    status_out: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Fetch live India JobHai listings via SerpApi Google Jobs engine with next_page_token pagination."""
    if not api_key or max_requests <= 0:
        return []

    clean_q = (query or "").strip()
    if queries:
        planned = list(queries)
    elif clean_q and clean_q.lower() not in ("software engineer", "software", "jobs"):
        planned = [
            f"{clean_q} jobhai jobs india",
            f"jobhai {clean_q} jobs",
        ]
    else:
        planned = build_jobhai_reefapi_queries()

    items: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()
    meta_info: Dict[str, Any] = {"requests": 0, "queries_processed": 0, "stopped_reason": ""}
    start_idx = max(0, offset)
    slice_queries = planned[start_idx:]

    for q_text in slice_queries:
        if meta_info["requests"] >= max_requests:
            break
        meta_info["queries_processed"] += 1
        city_hint = "India"
        q_low = q_text.lower()
        for city_label in _JOBHAI_DEFAULT_CITIES:
            if city_label.split(",")[0].strip().lower() in q_low:
                city_hint = city_label
                break
        if city_hint == "India":
            for alias_k, alias_canon in _CITY_ALIASES.items():
                if alias_k in q_low:
                    city_hint = f"{alias_canon.title()}, India"
                    break

        next_token: Optional[str] = None
        for page_idx in range(max(1, paginate_pages)):
            if meta_info["requests"] >= max_requests:
                break
            params: Dict[str, Any] = {
                "engine": "google_jobs",
                "q": q_text,
                "gl": "in",
                "hl": "en",
                "api_key": api_key,
            }
            if next_token:
                params["next_page_token"] = next_token
            try:
                resp = await client.get(
                    "https://serpapi.com/search.json",
                    params=params,
                    timeout=25.0,
                )
                meta_info["requests"] += 1
                if resp.status_code in (401, 402, 403, 429):
                    meta_info["stopped_reason"] = f"http_{resp.status_code}"
                    logger.warning(f"SerpApi JobHai stopped HTTP {resp.status_code}: {resp.text[:200]}")
                    if status_out is not None:
                        status_out.update(meta_info)
                    return await translate_job_items_to_english(items)
                if resp.status_code != 200:
                    logger.warning(f"SerpApi JobHai HTTP {resp.status_code} for {q_text!r}")
                    break
                payload = resp.json()
                if payload.get("error"):
                    err_txt = str(payload.get("error"))
                    if "run out" in err_txt.lower() or "credit" in err_txt.lower() or "invalid api key" in err_txt.lower():
                        meta_info["stopped_reason"] = err_txt[:80]
                        if status_out is not None:
                            status_out.update(meta_info)
                        return await translate_job_items_to_english(items)
                    break
                jobs = payload.get("jobs_results") or payload.get("jobs") or []
                if not isinstance(jobs, list) or not jobs:
                    break
                page_items = _parse_google_jobs_jobhai_items(
                    jobs, seen_keys=seen_keys, default_city=city_hint
                )
                items.extend(page_items)
                next_token = ((payload.get("serpapi_pagination") or {}).get("next_page_token") or "").strip() or None
                if not next_token or len(page_items) < 6:
                    break
            except Exception as exc:
                logger.warning(f"SerpApi JobHai error ({q_text!r} page {page_idx + 1}): {exc}")
                break

    if status_out is not None:
        status_out.update(meta_info)
    return await translate_job_items_to_english(items)


_JOBHAI_EXA_CITY_SLUGS = (
    "mumbai",
    "bangalore",
    "delhi",
    "pune",
    "hyderabad",
    "chennai",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "noida",
    "gurgaon",
    "lucknow",
    "surat",
    "indore",
    "chandigarh",
    "kochi",
    "coimbatore",
    "nagpur",
    "bhopal",
    "patna",
    "visakhapatnam",
    "vadodara",
    "faridabad",
    "ghaziabad",
    "ludhiana",
    "thane",
    "navi-mumbai",
    "agra",
    "nashik",
    "rajkot",
    "kanpur",
    "varanasi",
    "meerut",
    "bhubaneswar",
    "ranchi",
    "raipur",
    "guwahati",
    "dehradun",
    "jodhpur",
    "kota",
    "vijayawada",
    "madurai",
    "tiruchirappalli",
    "mysore",
    "jalandhar",
    "amritsar",
    "aurangabad",
    "gwalior",
    "jabalpur",
    "hubli",
    "mangalore",
    "thiruvananthapuram",
    "salem",
    "tiruppur",
    "warangal",
    "guntur",
    "udaipur",
    "jamshedpur",
    "dhanbad",
    "asansol",
    "siliguri",
    "allahabad",
    "bareilly",
    "moradabad",
    "aligarh",
    "gorakhpur",
    "bhiwandi",
    "kalyan",
    "vasai-virar",
    "kolhapur",
    "solapur",
    "amravati",
    "bikaner",
    "ajmer",
    "cuddalore",
    "vellore",
    "erode",
    "nellore",
    "kakinada",
    "rajahmundry",
    "tirupati",
    "bilaspur",
    "durgapur",
    "panipat",
    "karnal",
    "rohtak",
    "hisar",
    "sonipat",
    "ambala",
    "panchkula",
    "mohali",
    "jammu",
    "srinagar",
    "shimla",
    "haridwar",
    "roorkee",
    "haldwani",
    "bhilai",
    "korba",
    "ujjain",
    "sagar",
    "rewa",
    "muzaffarpur",
    "gaya",
    "bhagalpur",
    "darbhanga",
    "cuttack",
    "rourkela",
    "berhampur",
    "jamnagar",
    "bhavnagar",
    "anand",
    "gandhinagar",
    "bharuch",
    "vapi",
    "belgaum",
    "kalaburagi",
    "davanagere",
    "bellary",
    "shimoga",
    "thrissur",
    "kozhikode",
    "kollam",
    "kannur",
    "kottayam",
    "palakkad",
    "pondicherry",
    "goa",
    "panaji",
)

_JOBHAI_EXA_CATEGORIES = (
    "delivery",
    "driver",
    "warehouse-logistics",
    "manufacturing",
    "peon",
    "housekeeping",
    "security-guard",
    "painter",
    "labour-helper",
    "technician",
    "refrigerator-ac-technician",
    "beautician",
    "cook-chef",
    "waiter-steward",
    "ward-boy",
    "nurse-compounder",
    "lab-technician-pharmacist",
    "trainer",
    "event-management",
    "back-office-data-entry",
    "telesales-telemarketing",
    "customer-support-telecaller",
    "sales-business-development",
    "digital-marketing",
    "marketing",
    "content-writer",
    "field-sales",
    "retail-counter-sales",
    "cashier",
    "recruiter-hr-admin",
    "receptionist",
    "teacher-tutor",
    "video-editor",
    "graphic-web-designer",
    "it-software-data-analyst",
    "it-hardware-network-engineer",
    "electrician",
    "carpenter",
    "plumber",
    "mechanic",
    "architect-interior-designer",
    "fashion-designer",
    "legal",
    "accountant",
)

_JOBHAI_NON_JOB_HEADINGS = (
    "popular questions",
    "about ",
    "benefits",
    "tips to ",
    "looking for ",
    "areas for ",
    "related ",
    "jobs in ",
    "trending ",
    "explore ",
    "job highlights",
    "job description",
    "frequently asked",
    "how to ",
    "find ",
    "hire ",
)

_JOBHAI_BADGE_LINE_RE = re.compile(
    r"^(?:incentives included|fixed salary|day shift|night shift|flexible shift|rotation shift|"
    r"morning shift|general shift|graduate|12th pass|10th pass|below 10th|diploma|iti|"
    r"post graduate|any degree|all genders|male only|female only|b2b sales|b2c sales|"
    r"field sales|bpo|voice|non[- ]voice|part time|full time)\b",
    re.IGNORECASE,
)


def build_jobhai_exa_urls(
    cities: Optional[List[str]] = None,
    max_metro_pages: int = 40,
    max_tier2_pages: int = 8,
    max_category_pages: int = 6,
    include_categories: bool = True,
) -> List[str]:
    """Build prioritized deduplicated English JobHai listing URLs across cities, pages, and categories."""
    ordered: List[str] = []
    seen: set[str] = set()

    def _add(url: str) -> None:
        clean = url.strip().rstrip("/")
        if clean and clean not in seen and not _LOCALIZED_JOBHAI_PATH_RE.search(clean + "/"):
            seen.add(clean)
            ordered.append(clean)

    raw_cities = list(cities or _JOBHAI_EXA_CITY_SLUGS)
    city_slugs: List[str] = []
    for c in raw_cities:
        s = re.sub(r"^https?://[^/]+/", "", str(c)).strip("/")
        s = re.sub(r"^jobs-in-", "", s)
        s = re.sub(r"(?:-page-\d+)?-cty$", "", s)
        s = s.strip("/")
        if s and s not in city_slugs:
            city_slugs.append(s)

    # 1. Page 1 of every India city for immediate breadth across all states
    for c_slug in city_slugs:
        _add(f"https://www.jobhai.com/jobs-in-{c_slug}-cty")

    # 2. Type feeds (Work from home, Freshers, Part time)
    for typ_slug in ("work-from-home-jobs", "jobs-for-freshers", "part-time-jobs"):
        _add(f"https://www.jobhai.com/{typ_slug}-typj")
        for pg in range(2, 16):
            _add(f"https://www.jobhai.com/{typ_slug}-page-{pg}-typj")

    # 3. Interleaved city pagination so each chunk stays geographically balanced across India
    top_metros = city_slugs[:15]
    tier2_cities = city_slugs[15:65]
    max_pg = max(1, max_metro_pages)
    for pg in range(2, max_pg + 1):
        for c_slug in top_metros:
            _add(f"https://www.jobhai.com/jobs-in-{c_slug}-page-{pg}-cty")
        if pg <= max_tier2_pages:
            for c_slug in tier2_cities:
                _add(f"https://www.jobhai.com/jobs-in-{c_slug}-page-{pg}-cty")

    # 4. Category feeds + Category x Top Metro feeds
    if include_categories:
        for cat in _JOBHAI_EXA_CATEGORIES:
            _add(f"https://www.jobhai.com/{cat}-jobs-cgy")
            for pg in range(2, max(2, max_category_pages + 1)):
                _add(f"https://www.jobhai.com/{cat}-jobs-page-{pg}-cgy")
        for cat in _JOBHAI_EXA_CATEGORIES:
            for c_slug in top_metros[:12]:
                _add(f"https://www.jobhai.com/{cat}-jobs-in-{c_slug}-ccty")
                _add(f"https://www.jobhai.com/{cat}-jobs-in-{c_slug}-page-2-ccty")

    return ordered


def _extract_exa_snapshot_datetime(
    page_title: str = "",
    markdown_text: str = "",
    published_date: Any = None,
    crawled_live: bool = False,
) -> datetime:
    """Resolve the snapshot date of a JobHai Exa document so relative timestamps are accurate."""
    now = datetime.utcnow()
    if crawled_live:
        return now
    header_probe = f"{page_title}\n{(markdown_text or '')[:350]}"
    m_hdr = re.search(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2}),\s+(202\d)\b",
        header_probe,
        re.IGNORECASE,
    )
    if m_hdr:
        try:
            dt = datetime.strptime(
                f"{m_hdr.group(1).title()} {int(m_hdr.group(2))} {m_hdr.group(3)}",
                "%b %d %Y",
            )
            return min(dt, now)
        except ValueError:
            pass
    if published_date:
        parsed_pub = parse_posted_at(published_date, reference_now=now)
        return min(parsed_pub, now)
    return now


def _infer_jobhai_city_from_url(page_url: str) -> str:
    """Extract canonical 'City, India' hint from a JobHai listing URL."""
    m = re.search(r"jobs-in-([a-z-]+?)(?:-page-\d+)?-(?:cty|ccty|lcty|lcgcmp)", page_url.lower())
    if not m:
        return "India"
    slug = m.group(1).replace("-", " ").strip()
    parts = slug.split()
    if len(parts) >= 2 and parts[-1] in _CITY_ALIASES:
        canon = _CITY_ALIASES[parts[-1]].title()
        return f"{canon}, India"
    canon = _CITY_ALIASES.get(slug, slug).title()
    return f"{canon}, India" if canon else "India"


def _parse_jobhai_exa_listing_markdown(
    page_url: str,
    markdown_text: str,
    page_title: str = "",
    published_date: Any = None,
    crawled_live: bool = False,
) -> List[Dict[str, Any]]:
    """Parse JobHai Markdown cards extracted via Exa /contents into normalized live job dicts."""
    if not markdown_text:
        return []
    now = datetime.utcnow()
    snapshot_dt = _extract_exa_snapshot_datetime(
        page_title=page_title,
        markdown_text=markdown_text,
        published_date=published_date,
        crawled_live=crawled_live,
    )
    if is_job_expired_or_stale(snapshot_dt, max_age_days=90):
        return []

    default_city = _infer_jobhai_city_from_url(page_url)
    base_listing_url = (page_url or "https://www.jobhai.com").split("#", 1)[0].split("?", 1)[0].rstrip("/")
    blocks = re.split(r"(?=^###\s+)", markdown_text, flags=re.MULTILINE)

    parsed: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    for block in blocks:
        if not block.startswith("### "):
            continue
        lines = [ln.strip() for ln in block.splitlines()]
        raw_title = strip_html(lines[0][4:] if lines else "").strip()
        if not raw_title:
            continue
        t_low = raw_title.lower()
        if (
            "expired" in t_low
            or "faq" in t_low
            or "job opportunities" in t_low
            or any(t_low.startswith(pref) for pref in _JOBHAI_NON_JOB_HEADINGS)
        ):
            continue
        if len(raw_title) > 160 or "?" in raw_title:
            continue

        body_lines = [ln for ln in lines[1:] if ln]
        body_text = "\n".join(body_lines)
        body_low = body_text.lower()
        if "ans:" in body_low or any(cue in body_low for cue in _GOOGLE_JOBS_EXPIRED_CUES):
            continue
        if body_lines and "?" in body_lines[0]:
            continue

        has_posted_line = any(ln.lower().startswith("posted ") for ln in body_lines)
        has_job_signals = has_posted_line or (
            ("₹" in body_low or "per month" in body_low or "/month" in body_low)
            and (
                "is actively hiring" in body_low
                or "the vacancy is in" in body_low
                or "this job role is located in" in body_low
                or "skills:" in body_low
            )
        )
        if not has_job_signals:
            continue

        # Parse card timestamp anchored to page crawl/header date
        posted_at = snapshot_dt
        posted_idx = len(body_lines)
        for i in range(len(body_lines) - 1, -1, -1):
            if body_lines[i].lower().startswith("posted "):
                posted_at = parse_posted_at(body_lines[i], reference_now=snapshot_dt)
                posted_idx = i
                break
        if is_job_expired_or_stale(posted_at, max_age_days=90):
            continue

        card_lines = body_lines[:posted_idx]
        # Extract salary line (typically right below heading)
        sal_min: Optional[float] = None
        sal_max: Optional[float] = None
        salary_raw = ""
        meta_start = 0
        if card_lines and (
            "₹" in card_lines[0]
            or "month" in card_lines[0].lower()
            or "annum" in card_lines[0].lower()
            or "lpa" in card_lines[0].lower()
        ):
            salary_raw = card_lines[0]
            sal_min, sal_max = _parse_jobhai_salary_range(salary_raw)
            meta_start = 1

        meta_and_desc = card_lines[meta_start:]
        full_body = "\n".join(meta_and_desc)

        # Prose cues reliably expose exact company name and locality on JobHai
        prose_company = ""
        m_join = re.search(r"\bJoin\s+(.+?)\s+as\s+(?:a|an\s+)?", full_body)
        if m_join:
            prose_company = m_join.group(1).strip()
        if not prose_company:
            m_hire = re.search(r"(?:^|[.\n]\s*)([^\n.]{2,90}?)\s+is actively hiring\b", full_body)
            if m_hire:
                prose_company = m_hire.group(1).strip()

        prose_loc = ""
        m_vac = re.search(r"\bThe vacancy is in\s+([^.\n]+)", full_body)
        if m_vac:
            prose_loc = m_vac.group(1).strip()
        if not prose_loc:
            m_loc = re.search(r"\bThis job role is located in\s+([^.\n]+)", full_body)
            if m_loc:
                prose_loc = m_loc.group(1).strip()

        # Header metadata fallback lines prior to prose sentences
        hdr_candidates: List[str] = []
        desc_lines: List[str] = []
        in_prose = False
        for ln in meta_and_desc:
            if not in_prose and (
                len(ln) > 150
                or "." in ln
                or ln.lower().startswith(
                    ("the role", "this position", "this job", "applicants", "candidates", "join ", "to qualify", "you can earn", "additional ")
                )
            ):
                in_prose = True
            if in_prose:
                desc_lines.append(ln)
                continue
            if _JOBHAI_BADGE_LINE_RE.match(ln):
                continue
            if re.match(r"^(?:Skills|Languages|Qualification|Experience)\s*:", ln, re.I):
                desc_lines.append(ln)
                continue
            hdr_candidates.append(ln)

        hdr_company = ""
        hdr_loc = ""
        if len(hdr_candidates) >= 2 and "skills:" not in hdr_candidates[0].lower() and "experience in" not in hdr_candidates[0].lower():
            hdr_company = hdr_candidates[0]
            hdr_loc = re.sub(
                r"\s+(?:Skills:|Freshers\s+in\s+|\d+\s*-\s*\d+\+?\s*years?\s+Experience).*$",
                "",
                hdr_candidates[1],
                flags=re.IGNORECASE,
            ).strip()
        elif hdr_candidates:
            combined_hdr = re.sub(
                r"\s+(?:Skills:.*|Freshers\s+in\s+.*|\d+\s*-\s*\d+\+?\s*years?\s+Experience.*|\(Field job\).*)$",
                "",
                hdr_candidates[0],
                flags=re.IGNORECASE,
            ).strip()
            combined_no_wfh = re.sub(r"\s+Work from home\b.*$", "", combined_hdr, flags=re.IGNORECASE).strip()
            if prose_company and combined_no_wfh.lower().startswith(prose_company.lower()):
                hdr_company = prose_company
                hdr_loc = combined_no_wfh[len(prose_company) :].strip(" ,-")
            elif prose_loc and prose_loc.lower() in combined_no_wfh.lower():
                idx_pl = combined_no_wfh.lower().find(prose_loc.lower())
                hdr_company = combined_no_wfh[:idx_pl].strip(" ,-")
                hdr_loc = prose_loc
            else:
                hdr_company = combined_no_wfh

        company = clean_company_name(prose_company or hdr_company or "Company")
        if len(company) > 120 or company.lower().startswith(("work from home", "freshers", "skills")):
            company = clean_company_name(hdr_company or "Company")

        loc_raw = (prose_loc or hdr_loc or default_city or "India").strip()
        if "work from home" in loc_raw.lower() and default_city != "India":
            loc_raw = default_city
        if _contains_word_or_phrase(loc_raw.lower(), NON_INDIA_MARKERS):
            continue
        if not is_india_job(loc_raw, raw_title, full_body):
            if default_city != "India" and default_city.split(",")[0].strip().lower() not in loc_raw.lower():
                loc_raw = f"{loc_raw}, {default_city}" if loc_raw and loc_raw != "India" else default_city
            elif "india" not in loc_raw.lower():
                loc_raw = f"{loc_raw}, India" if loc_raw else "India"
        if not is_india_job(loc_raw, raw_title, full_body):
            continue

        loc_norm = _normalize_location(loc_raw)[:255]
        title_clean = raw_title[:255]
        canon_key = make_canonical_job_key(company, title_clean, loc_norm)
        if canon_key in seen_keys:
            continue
        seen_keys.add(canon_key)

        jh_hash = hashlib.md5(canon_key.encode("utf-8")).hexdigest()[:12]
        unique_url = f"{base_listing_url}?jh={jh_hash}"[:1000]

        desc_body = " ".join(desc_lines or meta_and_desc).strip()
        if salary_raw and salary_raw.lower() not in desc_body.lower():
            desc_body = f"Salary: {salary_raw}. {desc_body}".strip()
        if not desc_body:
            desc_body = f"{title_clean} at {company} ({loc_norm})."

        is_rem = any(
            m in f"{title_clean} {full_body[:300]} {loc_norm}".lower()
            for m in ("work from home", "wfh", "remote")
        )
        parsed.append(
            {
                "company": company,
                "domain": "jobhai.com",
                "source_name": "JobHai",
                "source_type": "API",
                "title": title_clean,
                "location": loc_norm,
                "is_remote": is_rem,
                "salary_min": sal_min,
                "salary_max": sal_max,
                "source_url": unique_url,
                "description": desc_body[:3500],
                "posted_at": posted_at,
                "expiry": None,
            }
        )
    return parsed


def _parse_jobhai_exa_jid_markdown(
    page_url: str,
    markdown_text: str,
    page_title: str = "",
    published_date: Any = None,
) -> Optional[Dict[str, Any]]:
    """Parse an individual JobHai `-jid` detail page retrieved from Exa."""
    if not markdown_text or "-jid" not in page_url.lower():
        return None
    low_txt = markdown_text.lower()
    if any(cue in low_txt for cue in _GOOGLE_JOBS_EXPIRED_CUES):
        return None

    m_ts = re.search(r"-(\d{9,11})-\d+-jid", page_url)
    posted_at = (
        parse_posted_at(int(m_ts.group(1)))
        if m_ts
        else parse_posted_at(published_date)
    )
    if is_job_expired_or_stale(posted_at, max_age_days=90):
        return None

    m_h1 = re.search(r"^#\s+(.+)$", markdown_text, flags=re.MULTILINE)
    title = strip_html(m_h1.group(1) if m_h1 else (page_title.split(" Job in ")[0] if " Job in " in page_title else page_title)).strip()[:255]
    if not title or "expired" in title.lower():
        return None

    lines = [ln.strip() for ln in markdown_text.splitlines() if ln.strip()]
    h1_idx = next((idx for idx, ln in enumerate(lines) if ln.startswith("# ")), 0)
    sal_min: Optional[float] = None
    sal_max: Optional[float] = None
    company = ""
    location = ""
    for ln in lines[h1_idx + 1 : h1_idx + 7]:
        if ln.startswith("#"):
            break
        if "₹" in ln or "/month" in ln.lower() or "per month" in ln.lower():
            if sal_min is None:
                sal_min, sal_max = _parse_jobhai_salary_range(ln)
            continue
        if any(x in ln.lower() for x in ("experience", "full time", "part time", "contract")):
            continue
        if not company:
            company = ln
        elif not location:
            location = ln

    if not location and " in " in page_title:
        m_loc = re.search(r"\bin\s+([^-\n]+?)\s*-\s*\d", page_title.split(" Job in ", 1)[-1])
        if m_loc:
            location = m_loc.group(1).strip()

    company_clean = clean_company_name(company or "Company")
    loc_raw = (location or "India").strip()
    if _contains_word_or_phrase(loc_raw.lower(), NON_INDIA_MARKERS):
        return None
    if not is_india_job(loc_raw, title, markdown_text):
        loc_raw = f"{loc_raw}, India" if loc_raw and "india" not in loc_raw.lower() else "India"
    if not is_india_job(loc_raw, title, markdown_text):
        return None

    return {
        "company": company_clean,
        "domain": "jobhai.com",
        "source_name": "JobHai",
        "source_type": "API",
        "title": title,
        "location": _normalize_location(loc_raw)[:255],
        "is_remote": any(m in f"{title} {loc_raw} {low_txt[:400]}".lower() for m in ("work from home", "wfh", "remote")),
        "salary_min": sal_min,
        "salary_max": sal_max,
        "source_url": page_url.split("#", 1)[0][:1000],
        "description": re.sub(r"\n{3,}", "\n\n", markdown_text).strip()[:3500],
        "posted_at": posted_at,
        "expiry": None,
    }


async def fetch_jobhai_cities_from_exa(
    client: httpx.AsyncClient,
    api_key: str,
) -> List[str]:
    """Fetch canonical JobHai Indian city slugs from https://www.jobhai.com/jobs-by-cities via Exa."""
    if not api_key:
        return list(_JOBHAI_EXA_CITY_SLUGS)
    try:
        resp = await client.post(
            "https://api.exa.ai/contents",
            headers={"x-api-key": api_key, "Content-Type": "application/json"},
            json={
                "urls": ["https://www.jobhai.com/jobs-by-cities"],
                "text": {"maxCharacters": 5000},
                "extras": {"links": 600},
            },
            timeout=25.0,
        )
        if resp.status_code != 200:
            return list(_JOBHAI_EXA_CITY_SLUGS)
        results = resp.json().get("results") or []
        links = ((results[0].get("extras") or {}).get("links") or []) if results else []
        slugs: List[str] = list(_JOBHAI_EXA_CITY_SLUGS)
        seen = set(slugs)
        for lnk in links:
            m = re.search(r"jobhai\.com/jobs-in-([a-z0-9-]+)-cty/?$", str(lnk).strip().lower())
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                slugs.append(m.group(1))
        return slugs
    except Exception as exc:
        logger.debug(f"Exa JobHai city discovery fallback used: {exc}")
        return list(_JOBHAI_EXA_CITY_SLUGS)


async def fetch_exa_jobhai_jobs(
    client: httpx.AsyncClient,
    query: str = "",
    api_key: str = "",
    urls: Optional[List[str]] = None,
    max_pages: int = 8,
    offset: int = 0,
    livecrawl: str = "fallback",
    max_age_hours: int = 720,
    status_out: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Fetch live India JobHai jobs via Exa /contents across JobHai city, category, and paginated feeds."""
    meta: Dict[str, Any] = {
        "pages_requested": 0,
        "pages_succeeded": 0,
        "cost_usd": 0.0,
        "stopped_reason": "",
    }
    if not api_key or max_pages <= 0:
        if status_out is not None:
            status_out.update(meta)
        return []

    if urls:
        target_urls = list(urls)
    else:
        clean_q = (query or "").strip()
        all_urls = build_jobhai_exa_urls()
        if clean_q and clean_q.lower() not in ("software engineer", "software", "jobs"):
            q_slug = re.sub(r"[^a-z0-9]+", "-", clean_q.lower()).strip("-")
            city_match = next((c for c in _JOBHAI_EXA_CITY_SLUGS if c.replace("-", " ") in clean_q.lower()), None)
            prioritized = []
            if city_match:
                prioritized.append(f"https://www.jobhai.com/jobs-in-{city_match}-cty")
                prioritized.append(f"https://www.jobhai.com/jobs-in-{city_match}-page-2-cty")
            if q_slug:
                prioritized.append(f"https://www.jobhai.com/{q_slug}-jobs-cgy")
                prioritized.append(f"https://www.jobhai.com/{q_slug}-jobs-in-delhi-ccty")
                prioritized.append(f"https://www.jobhai.com/{q_slug}-jobs-in-bangalore-ccty")
            target_urls = prioritized + all_urls
        else:
            start_idx = max(0, offset) % max(1, len(all_urls))
            target_urls = all_urls[start_idx:] + all_urls[:start_idx]

    slice_urls = target_urls[:max_pages]
    items: List[Dict[str, Any]] = []
    seen_canon: set[str] = set()
    headers = {"x-api-key": api_key, "Content-Type": "application/json"}
    batch_size = 20

    for i in range(0, len(slice_urls), batch_size):
        chunk = slice_urls[i : i + batch_size]
        payload_body: Dict[str, Any] = {
            "urls": chunk,
            "text": {"maxCharacters": 28000},
        }
        if livecrawl == "preferred":
            payload_body["maxAgeHours"] = 0
            payload_body["livecrawlTimeout"] = 10000
        elif max_age_hours > 0:
            payload_body["maxAgeHours"] = max_age_hours
            payload_body["livecrawlTimeout"] = 8000

        try:
            resp = await client.post(
                "https://api.exa.ai/contents",
                headers=headers,
                json=payload_body,
                timeout=50.0,
            )
            meta["pages_requested"] += len(chunk)
            if resp.status_code in (401, 402, 403, 429):
                meta["stopped_reason"] = f"http_{resp.status_code}"
                logger.warning(f"Exa JobHai stopped HTTP {resp.status_code}: {resp.text[:200]}")
                break
            if resp.status_code != 200:
                logger.warning(f"Exa JobHai HTTP {resp.status_code}: {resp.text[:200]}")
                continue
            body = resp.json()
            meta["cost_usd"] += float((body.get("costDollars") or {}).get("total") or 0.0)
            statuses = {
                str(s.get("id") or ""): str(s.get("source") or "")
                for s in (body.get("statuses") or [])
                if isinstance(s, dict)
            }
            for res in body.get("results") or []:
                if not isinstance(res, dict):
                    continue
                res_url = str(res.get("url") or res.get("id") or "").strip()
                res_txt = str(res.get("text") or "")
                if not res_url or not res_txt:
                    continue
                meta["pages_succeeded"] += 1
                is_live = statuses.get(res_url) == "crawled"
                if "-jid" in res_url.lower():
                    single = _parse_jobhai_exa_jid_markdown(
                        res_url,
                        res_txt,
                        page_title=str(res.get("title") or ""),
                        published_date=res.get("publishedDate"),
                    )
                    batch_parsed = [single] if single else []
                else:
                    batch_parsed = _parse_jobhai_exa_listing_markdown(
                        res_url,
                        res_txt,
                        page_title=str(res.get("title") or ""),
                        published_date=res.get("publishedDate"),
                        crawled_live=is_live,
                    )
                for item in batch_parsed:
                    ck = make_canonical_job_key(item["company"], item["title"], item["location"])
                    if ck in seen_canon:
                        continue
                    seen_canon.add(ck)
                    items.append(item)
        except Exception as exc:
            logger.warning(f"Exa JobHai batch error (chunk {i}): {exc}")

    if status_out is not None:
        status_out.update(meta)
    return await translate_job_items_to_english(items)


async def check_portal_jobs_live_batch_via_exa(
    client: httpx.AsyncClient,
    urls: List[str],
    exa_api_key: str,
) -> Dict[str, str]:
    """Batch-check direct JobHai (-jid) and WorkIndia (/jobs/<id>/) URLs live via Exa /contents."""
    results_map: Dict[str, str] = {}
    if not exa_api_key or not urls:
        return results_map

    clean_by_orig: Dict[str, str] = {}
    ordered_clean: List[str] = []
    seen_clean: set[str] = set()
    for orig in urls:
        raw = (orig or "").strip()
        clean = raw.split("?", 1)[0].split("#", 1)[0].strip()
        if not clean:
            continue
        is_supported = bool(
            re.search(r"jobhai\.com/.*-\d+-jid/?$", clean, re.I)
            or re.search(r"workindia\.in/jobs/(?:[^/]*-)?\d+/?$", clean, re.I)
        )
        if not is_supported:
            continue
        clean_by_orig[raw] = clean
        if clean not in seen_clean:
            seen_clean.add(clean)
            ordered_clean.append(clean)

    state_by_clean: Dict[str, str] = {}
    for start in range(0, len(ordered_clean), 20):
        chunk = ordered_clean[start : start + 20]
        try:
            resp = await client.post(
                "https://api.exa.ai/contents",
                headers={"x-api-key": exa_api_key, "Content-Type": "application/json"},
                json={
                    "urls": chunk,
                    "text": {"maxCharacters": 2000},
                    "maxAgeHours": 0,
                    "livecrawlTimeout": 8000,
                },
                timeout=25.0,
            )
            if resp.status_code != 200:
                continue
            body = resp.json()
            for st in body.get("statuses") or []:
                if not isinstance(st, dict):
                    continue
                sid = str(st.get("id") or "").strip()
                if str(st.get("status") or "").lower() == "error":
                    tag = str((st.get("error") or {}).get("tag") or "")
                    if tag == "CRAWL_NOT_FOUND":
                        state_by_clean[sid] = "REMOVED"
            for res in body.get("results") or []:
                if not isinstance(res, dict):
                    continue
                rid = str(res.get("url") or res.get("id") or "").strip()
                txt_low = str(res.get("text") or "").lower()
                if any(cue in txt_low for cue in _GOOGLE_JOBS_EXPIRED_CUES):
                    state_by_clean[rid] = "REMOVED"
                elif rid not in state_by_clean and len(txt_low) > 80:
                    state_by_clean[rid] = "ACTIVE"
        except Exception:
            continue

    for orig, clean in clean_by_orig.items():
        results_map[orig] = state_by_clean.get(clean, "UNKNOWN")
    return results_map


async def check_jobhai_job_live_via_exa(
    client: httpx.AsyncClient,
    source_url: str,
    exa_api_key: str,
) -> str:
    """Verify whether a direct JobHai `-jid` URL is still open on Exa live crawl."""
    batch = await check_portal_jobs_live_batch_via_exa(client, [source_url], exa_api_key)
    return batch.get((source_url or "").strip(), "UNKNOWN")


async def collect_all_india_jobs(
    query: str,
    jsearch_key: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    jooble_key: str = "",
    careerjet_key: str = "",
    careerjet_locale: str = "en_IN",
    careerjet_user_ip: str = "127.0.0.1",
    themuse_key: str = "",
    apify_token: str = "",
    apify_naukri_actor_id: str = "",
    apify_linkedin_actor_id: str = "",
    apify_jobhai_actor_id: str = "",
    searchapi_key: str = "",
    reefapi_key: str = "",
    serpapi_key: str = "",
    exa_key: str = "",
    include_global_remote: bool = True,
    include_static_sources: bool = True,
) -> List[Dict[str, Any]]:
    """Concurrently collect and normalize India + global-remote jobs across all providers."""
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        tasks = [
            fetch_jsearch_india(client, query, jsearch_key),
            fetch_adzuna_india(client, query, adzuna_app_id, adzuna_app_key),
            fetch_jooble_india(client, query, jooble_key),
            fetch_searchapi_indeed_india(client, query, searchapi_key),
            fetch_searchapi_jobhai_jobs(client, query, searchapi_key),
            fetch_reefapi_jobhai_jobs(client, query=query, api_key=reefapi_key, max_requests=2),
            fetch_serpapi_jobhai_jobs(client, query=query, api_key=serpapi_key, max_requests=2),
            fetch_exa_jobhai_jobs(client, query=query, api_key=exa_key, max_pages=6, livecrawl="fallback"),
            fetch_workindia_india(
                client,
                query=query,
                max_urls=14 if include_static_sources else 8,
            ),
            fetch_careerjet_india(
                client,
                query,
                careerjet_key,
                locale_code=careerjet_locale,
                user_ip=careerjet_user_ip,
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
                    fetch_apify_linkedin_jobs(
                        client,
                        query=query,
                        api_token=apify_token,
                        actor_id=apify_linkedin_actor_id,
                    ),
                    fetch_apify_jobhai_jobs(
                        client,
                        query=query,
                        api_token=apify_token,
                        actor_id=apify_jobhai_actor_id or "getdataforme~job-hai-job-urls-listing",
                        max_results=10,
                    ),
                ]
            )
        results = await asyncio.gather(*tasks, return_exceptions=True)

    collected: List[Dict[str, Any]] = []
    for batch in results:
        if isinstance(batch, list):
            collected.extend(batch)
    return collected
