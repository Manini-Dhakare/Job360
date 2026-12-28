"""India-Only Multi-Portal Job Aggregators & Timestamp Parsers."""
import asyncio
import html
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

try:
    from defusedxml import ElementTree as ET  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    import xml.etree.ElementTree as ET

import httpx
import pybreaker

from app.common.validators import validate_http_url
from app.core.logging import logger


def _safe_job_url(candidate_url: Any, fallback_url: str) -> str:
    """Ensure external job apply URLs use http(s) only."""
    if isinstance(candidate_url, str) and candidate_url.strip():
        try:
            clean = validate_http_url(candidate_url.strip())
            if clean:
                return clean
        except ValueError:
            pass
    return fallback_url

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
    "punjab",
    "andhra pradesh",
    "madhya pradesh",
    "odisha",
    "orissa",
    "bihar",
    "jharkhand",
    "chhattisgarh",
    "uttarakhand",
    "himachal pradesh",
    "assam",
    "goa",
    "puducherry",
    "pondicherry",
    "jammu",
    "kashmir",
    "calcutta",
    "faridabad",
    "ghaziabad",
    "dehradun",
    "bhubaneshwar",
    "gandhinagar",
    "vijayawada",
    "ahmednagar",
    "aurangabad",
    "jalgaon",
    "agra",
    "nashik",
    "rajkot",
    "ranchi",
    "raipur",
    "jodhpur",
    "udaipur",
    "jamshedpur",
    "kanpur",
    "varanasi",
    "prayagraj",
    "allahabad",
    "meerut",
    "madurai",
    "tiruchirappalli",
    "trichy",
    "salem",
    "vellore",
    "warangal",
    "guntur",
    "nellore",
    "ernakulam",
    "siliguri",
    "patiala",
    "amritsar",
    "jalandhar",
    "ludhiana",
    "kota",
    "mangalore",
    "mangaluru",
    "hubli",
    "belgaum",
    "kozhikode",
    "thrissur",
    "pitampura",
    "sahibzada ajit singh nagar",
    "gurgaon/gurugram",
    "erode",
    "kolhapur",
    "tirunelveli",
    "cuttack",
    "bellary",
    "thanjavur",
    "akola",
    "karnal",
    "ajmer",
    "puri",
    "jabalpur",
    "alwar",
    "paradeep",
    "saharanpur",
    "rourkela",
    "bhilai",
    "korba",
    "durgapur",
    "asansol",
    "tirupati",
    "kakinada",
    "rajahmundry",
    "bilaspur",
    "bikaner",
    "gwalior",
    "ujjain",
    "mathura",
    "jhansi",
    "panipat",
    "rohtak",
    "hisar",
    "haridwar",
    "roorkee",
    "haldwani",
    "dhanbad",
    "bokaro",
    "vapi",
    "ankleshwar",
    "bharuch",
    "bhavnagar",
    "jamnagar",
    "solapur",
    "amravati",
    "nanded",
    "sangli",
    "satara",
    "hosur",
    "arunachal pradesh",
    "manipur",
    "mizoram",
    "nagaland",
    "meghalaya",
    "sikkim",
    "tripura",
    "ladakh",
    "lakshadweep",
    "andaman & nicobar",
    "andaman and nicobar",
    "daman and diu",
    "daman & diu",
    "dadra & nagar haveli",
    "dadra and nagar haveli",
    "panchkula",
    "howrah",
    "okhla",
    "dwarka",
    "kondapur",
    "madhapur",
    "sonipat",
    "kanchipuram",
    "tiruchirapalli",
    "kachchh",
    "anand",
    "kharagpur",
    "nalanda",
    "chengalpattu",
    "krishnagiri",
    "hooghly",
    "malappuram",
    "bhiwandi",
    "dombivli",
    "vasai",
    "mira bhayandar",
    "rohini",
    "zirakpur",
    "bahadurgarh",
    "barasat",
    "baidyabati",
    "azadpur",
    "janakpuri",
    "chhatrapati sambhajinagar",
    "kumbakonam",
    "dharwad",
    "palakkad",
    "mangalagiri",
    "dahej",
    "goregaon",
    "bawal",
    "ramanathapuram",
    "sriperumbudur",
    "bankura",
    "birbhum",
    "jhargram",
    "medinipur",
    "ramanagara",
    "keralam",
    "gorakhpur",
    "secunderabad",
    "panvel",
    "virar",
    "kalyan",
    "pimpri-chinchwad",
    "tiruppur",
    "bareilly",
    "sikar",
    "nagercoil",
    "jagatpura",
    "karol bagh",
    "saket",
    "defence colony",
    "rajouri garden",
    "sivaganga",
    "palnadu",
    "sagar",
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

GLOBAL_REMOTE_GREENHOUSE_BOARDS = (
    "gitlab",
    "elastic",
    "canonical",
    "grafanalabs",
    "coinbase",
    "cloudflare",
    "airbnb",
    "databricks",
    "stripe",
    "postman",
    "browserstack",
    "razorpay",
    "reddit",
    "pinterest",
    "doordash",
    "dropbox",
    "okta",
    "hashicorp",
)

_NON_REMOTE_RE = re.compile(
    r"\b(?:"
    r"hybrid|on[\s-]?site|onsite|on\s+site|in[\s-]?office|in\s+office|in[\s-]?person|in\s+person|"
    r"not\s+(?:a\s+)?remote|no\s+remote|non[\s-]?remote|"
    r"(?:[1-5](?:\s*(?:-|to)\s*[1-5])?)\s*(?:days?|d)\s*(?:/|a\s+|per\s+)?(?:week|wk)?\s*(?:in[\s-]*(?:the\s+)?office|on[\s-]?site|onsite)|"
    r"(?:must|required\s+to|willing\s+to|expected\s+to)\s+(?:be\s+)?(?:relocate|work\s+(?:in[\s-]?office|on[\s-]?site|from\s+office)|commute)|"
    r"relocation\s+required|office[\s-]?based|work\s+from\s+office|working\s+from\s+office|wfo|"
    r"no\s+telecommut\w*|no\s+work\s+from\s+home|campus[\s-]?based|"
    r"in[\s-]?shop|in[\s-]?store|at\s+our\s+(?:shop|store|warehouse|plant|clinic|hospital|branch|dealership)|on\s+location|"
    r"company\s+car|own\s+(?:car|vehicle)|driver(?:'s|s)?\s+license|cdl|tractor\s+operator|delivery\s+driver|truck\s+driver|door[\s-]+to[\s-]+door|"
    r"home\s+health|nursing\s+home|hospital\s+floor|patient\s+visits?|in[\s-]?home\s+visits?|clinic\s+(?:and|&|community)|mobile\s+(?:&|and)\s+wfh|"
    r"warehouse\s+(?:worker|associate|picker|packer|operator)|field\s+(?:technician|service|mechanic|inspector)"
    r")\b",
    re.IGNORECASE,
)

_NEGATED_NON_REMOTE_RE = re.compile(
    r"\b(?:no|not|non|never|zero|without)\s+(?:a\s+|an\s+|any\s+)?(?:hybrid|on[\s-]?site|onsite|in[\s-]?office|in[\s-]?person|relocation)\b",
    re.IGNORECASE,
)

_FALSE_REMOTE_PHRASE_RE = re.compile(
    r"\b(?:"
    r"(?:keyless|universal|garage|gate|ir|rf)\s+remote|"
    r"remote\s+(?:"
    r"control(?:s|ler)?|sensing|monitoring|troubleshooting|surgery|patient|start(?:er)?|"
    r"key|fob|deposit|imaging|inspection|pilot|site(?:s)?|area(?:s)?|village(?:s)?|camp(?:s)?|location(?:s)?"
    r")"
    r")\b",
    re.IGNORECASE,
)

_POS_REMOTE_RE = re.compile(
    r"\b(?:remote|work\s+from\s+home|wfh|telecommute|distributed|anywhere|work\s+from\s+anywhere)\b",
    re.IGNORECASE,
)

_STRONG_REMOTE_DESC_RE = re.compile(
    r"\b(?:100%\s*remote|fully\s+remote|remote[\s-]+only|remote\s+position|remote\s+role|remote\s+job|work\s+remotely|working\s+remotely|100%\s+work\s+from\s+home)\b",
    re.IGNORECASE,
)


def is_strictly_remote_job(
    title: str = "",
    location: str = "",
    description: str = "",
    *,
    trusted_remote_board: bool = False,
) -> bool:
    """Strictly verify a listing is 100% remote with zero hybrid/on-site/relocation requirements."""
    t = (title or "").strip()
    loc = (location or "").strip()
    desc = (description or "").strip()

    if _NON_REMOTE_RE.search(t) or _NON_REMOTE_RE.search(loc):
        return False

    cleaned_desc = desc
    if desc and _NON_REMOTE_RE.search(desc):
        cleaned_desc = _NEGATED_NON_REMOTE_RE.sub(" ", desc)
        if _NON_REMOTE_RE.search(cleaned_desc):
            return False

    if trusted_remote_board:
        return True

    clean_t = _FALSE_REMOTE_PHRASE_RE.sub(" ", t)
    clean_loc = _FALSE_REMOTE_PHRASE_RE.sub(" ", loc)

    if _POS_REMOTE_RE.search(clean_t) or _POS_REMOTE_RE.search(clean_loc):
        return True
    clean_d = _FALSE_REMOTE_PHRASE_RE.sub(" ", cleaned_desc)
    if _STRONG_REMOTE_DESC_RE.search(clean_d):
        return True
    return False


def _format_remote_location(raw_location: Any, default: str = "Remote (Worldwide)") -> str:
    clean = str(raw_location or "").strip()
    if not clean:
        return default
    if "remote" not in clean.lower() and "anywhere" not in clean.lower() and "work from home" not in clean.lower():
        return f"Remote - {clean}"[:255]
    return clean[:255]

_STYLE_SCRIPT_RE = re.compile(
    r"<(script|style|noscript)[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_BLOCK_TAG_RE = re.compile(
    r"<(?:br|p|div|li|tr|h[1-6]|ul|ol|section|article)\b[^>]*>|</(?:p|div|tr|h[1-6]|ul|ol|section|article)>",
    re.IGNORECASE,
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"[ \t\u00a0]+")
_NEWLINE_RE = re.compile(r"\n{3,}")
_RELATIVE_TIME_RE = re.compile(
    r"(\d+)\+?\s*(minute|min|hour|hr|day|week|month)s?\s*ago",
    re.IGNORECASE,
)


def strip_html(raw: Optional[str]) -> str:
    """Convert HTML (including double-escaped ATS entities) to clean plain text."""
    if not raw:
        return ""
    text = html.unescape(html.unescape(str(raw))).replace("\r\n", "\n").replace("\r", "\n")
    text = _STYLE_SCRIPT_RE.sub(" ", text)
    text = _BLOCK_TAG_RE.sub("\n", text)
    text = _HTML_TAG_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    text = _NEWLINE_RE.sub("\n\n", text)
    return text.strip()


_WORD_NUMBERS: Dict[str, int] = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "twelve": 12,
}
_NUM_TOK = r"(?:\d{1,2}(?:\.\d+)?|zero|one|two|three|four|five|six|seven|eight|nine|ten|twelve)"

_YOE_RANGE_RE = re.compile(
    rf"\b(?:at\s+least|atleast|min(?:imum)?\.?|with|have|having|around|approx(?:imately)?\.?|requires?)?\s*"
    rf"({_NUM_TOK})\s*(?:-|–|—|to)\s*({_NUM_TOK})\s*\+?\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)
_YOE_SINGLE_RE = re.compile(
    rf"\b(?:at\s+least|atleast|min(?:imum)?\.?\s*(?:of)?|over|more\s+than|>\s*)?\s*"
    rf"({_NUM_TOK})\s*(?:\+|plus)?[-\s]+(?:years?|yrs?)(?:'s|s')?\b",
    re.IGNORECASE,
)
_YOE_COLON_RE = re.compile(
    r"\b(?:experience|exp)\s*(?:required|level|needed)?\s*[:\-]\s*"
    r"(\d{1,2})(?:\s*(?:-|–|to)\s*\d{1,2})?\s*\+?\s*(?:yrs?|years?)?\b",
    re.IGNORECASE,
)
_YOE_MONTHS_RE = re.compile(
    r"\b(\d{1,3})\s*(?:\+|(?:-|–|to)\s*\d{1,3})?\s*(?:months?|mos?)\s+"
    r"(?:of\s+)?(?:[a-z0-9.+#/-]+\s+){0,4}(?:experience|exp)\b",
    re.IGNORECASE,
)
_NON_EXP_AFTER_RE = re.compile(
    r"^\s*(?:-\s*)?(?:of\s+)?(?:in\s+)?"
    r"(?:contract(?:s)?|fixed[\s-]term\s+contract|bond(?:s)?|service\s+(?:bond|agreement)|agreement(?:s)?|"
    r"lock[\s-]?in|warranty|guarantee|degree(?:s)?|bachelor(?:'s|s)?|master(?:'s|s)?|"
    r"diploma|certification|course|program|bootcamp|mba|b\.?\s?tech|b\.?\s?e\.?|m\.?\s?tech|ph\.?\s?d|"
    r"notice(?:\s+period)?|vesting|cliff|anniversary|milestone)\b",
    re.IGNORECASE,
)
_NON_EXP_BEFORE_RE = re.compile(
    r"(?:contract\s+(?:for|of|duration|term|period|length)\s*(?:of|:)?|"
    r"bond\s+(?:for|of|duration|period|agreement)\s*(?:of|:)?|"
    r"service\s+agreement\s+(?:for|of)|"
    r"for\s+(?:over|more\s+than|nearly|almost)|"
    r"over\s+the\s+(?:past|last)|"
    r"founded|established|in\s+business(?:\s+for)?|"
    r"serving\s+(?:customers|clients|users)\s+for)\s*$",
    re.IGNORECASE,
)
_EXP_CUE_RE = re.compile(
    r"\b(?:experience|exp|background|track\s+record|hands[\s-]on|career|working|professional|relevant|software|industry)\b",
    re.IGNORECASE,
)
_PREFERRED_CUE_RE = re.compile(
    r"\b(?:preferred|nice\s+to\s+have|good\s+to\s+have|bonus|desired|ideally|plus)\b",
    re.IGNORECASE,
)
_MANDATORY_CUE_RE = re.compile(r"\b(?:required|must\s+have|minimum|min\.?|at\s+least)\b", re.IGNORECASE)
_GENERAL_EXP_RE = re.compile(
    r"\b(?:overall|total|relevant|professional|software|engineering|development|backend|frontend|"
    r"full[\s-]?stack|data|industry|work|prior)\b",
    re.IGNORECASE,
)
_SUBTOOL_AFTER_RE = re.compile(
    r"^\s*(?:of\s+)?(?:experience\s+)?(?:in|with|using|on)\s+[a-z0-9.+#_-]+",
    re.IGNORECASE,
)
_EXPLICIT_FRESHER_RE = re.compile(
    r"\b(?:freshers?|no\s+(?:prior\s+)?experience\s+(?:required|needed)|entry[\s-]level|"
    r"new\s+grad(?:uate)?|graduate\s+(?:trainee|engineer|program)|campus\s+hire)\b",
    re.IGNORECASE,
)
_TITLE_ZERO_RE = re.compile(
    r"\b(?:intern|internship|trainee|apprentice|fresher|new\s+grad|graduate|entry[\s-]level|associate|junior|jr\.?)\b",
    re.IGNORECASE,
)
_TITLE_EXEC_RE = re.compile(
    r"\b(?:staff|principal|architect|distinguished|director|vp|vice\s+president|head\s+of)\b",
    re.IGNORECASE,
)
_TITLE_SENIOR_RE = re.compile(
    r"\b(?:senior|sr\.?|tech\s+lead|team\s+lead|engineering\s+manager|sde[\s-]?(?:iii|3))\b",
    re.IGNORECASE,
)
_TITLE_MID_RE = re.compile(
    r"\b(?:sde[\s-]?(?:ii|2)|engineer[\s-]?(?:ii|2)|mid[\s-]?level|manager)\b",
    re.IGNORECASE,
)


def _parse_num_token(tok: str) -> Optional[int]:
    low = (tok or "").strip().lower()
    if low in _WORD_NUMBERS:
        return _WORD_NUMBERS[low]
    try:
        val = int(float(low))
        return val if 0 <= val <= 20 else None
    except ValueError:
        return None


def extract_required_yoe(
    title: str = "",
    description: str = "",
    explicit_months: Optional[int] = None,
) -> int:
    """Extract minimum required years of experience from structured fields, JD text, or title."""
    if explicit_months is not None and explicit_months > 0:
        return max(0, min(20, int(explicit_months) // 12))

    combined = f"{title or ''}\n{description or ''}"
    # Ranked candidates: (is_mandatory, is_general, years)
    candidates: List[Tuple[bool, bool, int]] = []
    consumed_spans: List[Tuple[int, int]] = []

    def _is_excluded(start: int, end: int) -> bool:
        before = combined[max(0, start - 45):start]
        after = combined[end:min(len(combined), end + 35)]
        return bool(_NON_EXP_BEFORE_RE.search(before) or _NON_EXP_AFTER_RE.search(after))

    def _classify_match(start: int, end: int, val: int, has_strong_cue: bool) -> None:
        if _is_excluded(start, end):
            return
        window = combined[max(0, start - 55):min(len(combined), end + 55)]
        if not has_strong_cue and not _EXP_CUE_RE.search(window):
            return
        pref_ctx = combined[max(0, start - 35):min(len(combined), end + 45)]
        is_mandatory = not (
            bool(_PREFERRED_CUE_RE.search(pref_ctx)) and not bool(_MANDATORY_CUE_RE.search(pref_ctx))
        )
        after = combined[end:min(len(combined), end + 45)]
        is_general = bool(_GENERAL_EXP_RE.search(window)) or not bool(_SUBTOOL_AFTER_RE.search(after))
        candidates.append((is_mandatory, is_general, val))

    for m in _YOE_RANGE_RE.finditer(combined):
        low_val = _parse_num_token(m.group(1))
        high_val = _parse_num_token(m.group(2))
        if low_val is None or high_val is None or low_val > high_val:
            continue
        consumed_spans.append(m.span())
        _classify_match(m.start(), m.end(), low_val, has_strong_cue=True)

    for m in _YOE_SINGLE_RE.finditer(combined):
        if any(not (m.end() <= s or m.start() >= e) for s, e in consumed_spans):
            continue
        val = _parse_num_token(m.group(1))
        if val is None:
            continue
        raw_match = m.group(0).lower()
        strong = "+" in raw_match or "plus" in raw_match or "least" in raw_match or "min" in raw_match or ">" in raw_match
        consumed_spans.append(m.span())
        _classify_match(m.start(), m.end(), val, has_strong_cue=strong)

    for m in _YOE_COLON_RE.finditer(combined):
        if any(not (m.end() <= s or m.start() >= e) for s, e in consumed_spans):
            continue
        val = _parse_num_token(m.group(1))
        if val is not None:
            consumed_spans.append(m.span())
            _classify_match(m.start(), m.end(), val, has_strong_cue=True)

    for m in _YOE_MONTHS_RE.finditer(combined):
        if any(not (m.end() <= s or m.start() >= e) for s, e in consumed_spans):
            continue
        try:
            months = int(m.group(1))
        except ValueError:
            continue
        if 0 <= months <= 240:
            _classify_match(m.start(), m.end(), min(20, months // 12), has_strong_cue=True)

    if candidates:
        mandatory = [c for c in candidates if c[0]]
        pool = mandatory if mandatory else candidates
        general = [c for c in pool if c[1]]
        best_pool = general if general else pool
        return best_pool[0][2] if any(c[2] == 0 for c in best_pool) and all(c[2] <= 1 for c in best_pool) else max(
            c[2] for c in best_pool
        )

    if _EXPLICIT_FRESHER_RE.search(combined):
        return 0

    t_low = (title or "").strip()
    if _TITLE_ZERO_RE.search(t_low):
        return 0
    if _TITLE_EXEC_RE.search(t_low):
        return 7
    if _TITLE_SENIOR_RE.search(t_low):
        return 4
    if _TITLE_MID_RE.search(t_low):
        return 2
    return 0


def _contains_word_or_phrase(haystack: str, phrases: Tuple[str, ...]) -> bool:
    for phrase in phrases:
        if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", haystack):
            return True
    return False


def _fold_india_ascii(value: str) -> str:
    """Strip Unicode diacritics (e.g. Hyderābād -> hyderabad) for India city matching."""
    return (
        unicodedata.normalize("NFKD", value or "")
        .encode("ascii", "ignore")
        .decode("ascii")
        .strip()
        .lower()
    )


def is_india_job(location: str, title: str = "", description: str = "") -> bool:
    """Return True only when the job is located in India or explicitly hiring in India."""
    loc_low = _fold_india_ascii(location)
    if not loc_low:
        return False

    if loc_low == "in" or _contains_word_or_phrase(loc_low, INDIA_LOCATIONS):
        return True

    # Reject explicit non-India locations that do not mention India
    if _contains_word_or_phrase(loc_low, NON_INDIA_MARKERS):
        return False

    # For generic remote strings ("Remote", "Work from home"), check title (not footer boilerplate)
    if "remote" in loc_low or "work from home" in loc_low or "anywhere" in loc_low:
        title_low = _fold_india_ascii(title)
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

    if raw_str.isascii() and raw_str.isdigit():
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


def _extract_jsearch_jobs_list(payload: Any) -> List[Dict[str, Any]]:
    raw_data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(raw_data, dict):
        jobs = raw_data.get("jobs", [])
        return jobs if isinstance(jobs, list) else []
    if isinstance(raw_data, list):
        return raw_data
    return []


def _resolve_jsearch_source(j: Dict[str, Any]) -> Tuple[str, str]:
    """Identify canonical JSearch source name & safe apply URL across Indian portals."""
    raw_pub = (j.get("job_publisher") or "").strip()
    employer_low = (j.get("employer_name") or "").strip().lower()
    title_low = (j.get("job_title") or "").strip().lower()
    primary_link = j.get("job_apply_link") or j.get("job_google_link") or ""
    apply_options = j.get("apply_options") if isinstance(j.get("apply_options"), list) else []

    for portal_name, tokens, exact_employers, fallback_url, check_title in (
        (
            "Sulekha",
            ("sulekha",),
            ("sulekha", "sulekha.com", "sulekha india", "sulekha jobs", "sulekha yellow pages"),
            "https://www.sulekha.com/jobs",
            False,
        ),
        (
            "QuikrJobs",
            ("quikrjobs", "quikr"),
            ("quikr", "quikr.com", "quikrjobs", "quikr india", "quikr india pvt ltd"),
            "https://www.quikr.com/jobs",
            False,
        ),
        (
            "ManpowerGroup India",
            ("manpowergroup",),
            ("manpowergroup", "manpowergroup india", "manpowergroup services india", "manpowergroup services india private limited", "manpowergroup services india private", "manpower india"),
            "https://www.manpowergroup.co.in",
            True,
        ),
        (
            "Job Hai",
            ("jobhai", "job hai"),
            ("jobhai", "job hai", "jobhai.com"),
            "https://www.jobhai.com",
            False,
        ),
    ):
        matched_opt_link = ""
        has_opt = False
        for opt in apply_options:
            if not isinstance(opt, dict):
                continue
            opt_pub = str(opt.get("publisher") or "").strip().lower()
            opt_link = str(opt.get("apply_link") or "").strip()
            opt_link_low = opt_link.lower()
            if any(tok in opt_pub or f"{tok}." in opt_link_low for tok in tokens):
                has_opt = True
                if opt_link:
                    matched_opt_link = opt_link
                break

        raw_low = raw_pub.lower()
        primary_low = str(primary_link).lower()
        employer_match = employer_low in exact_employers or any(tok in employer_low for tok in tokens if len(tok) >= 10)
        if (
            has_opt
            or employer_match
            or any(tok in raw_low or f"{tok}." in primary_low for tok in tokens)
            or (check_title and any(tok in title_low for tok in tokens))
        ):
            chosen_url = matched_opt_link or primary_link
            return portal_name, _safe_job_url(chosen_url, fallback_url)

    return (
        raw_pub or "Google Jobs India",
        _safe_job_url(primary_link, "https://www.linkedin.com/jobs"),
    )


def _normalize_jsearch_item(j: Dict[str, Any]) -> Optional[Tuple[Tuple[str, ...], Dict[str, Any]]]:
    city = j.get("job_city") or ""
    state = j.get("job_state") or ""
    raw_country = (j.get("job_country") or "India").strip()
    country = "India" if raw_country.upper() == "IN" else raw_country
    loc = ", ".join(part for part in (city, state, country) if part) or "India"
    title = j.get("job_title") or "Software Engineer"
    desc = strip_html(j.get("job_description") or title)
    if not is_india_job(loc, title, desc):
        return None

    posted_raw = j.get("job_posted_at_datetime_utc") or j.get("job_posted_at_timestamp")
    source_name, source_url = _resolve_jsearch_source(j)
    exp_obj = j.get("job_required_experience")
    exp_months = (
        exp_obj.get("required_experience_in_months")
        if isinstance(exp_obj, dict)
        else None
    )
    full_desc = desc or title
    company = j.get("employer_name") or "Company"
    norm_loc = _normalize_location(loc)
    raw_job_id = str(j.get("job_id") or "").strip()
    dedup_key = (
        ("id", raw_job_id)
        if raw_job_id
        else ("sig", company.strip().lower(), title.strip().lower(), norm_loc.strip().lower())
    )
    return dedup_key, {
        "company": company,
        "domain": "",
        "source_name": source_name,
        "source_type": "API",
        "title": title,
        "location": norm_loc,
        "is_remote": bool(j.get("job_is_remote")),
        "min_yoe": extract_required_yoe(title, full_desc, explicit_months=exp_months),
        "salary_min": j.get("job_min_salary"),
        "salary_max": j.get("job_max_salary"),
        "source_url": source_url,
        "description": full_desc,
        "posted_at": parse_posted_at(posted_raw),
    }


async def fetch_jsearch_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch India jobs via RapidAPI JSearch (aggregates Naukri, LinkedIn, Indeed, Glassdoor, Foundit)."""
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
        for raw_item in _extract_jsearch_jobs_list(resp.json())[:50]:
            if not isinstance(raw_item, dict):
                continue
            parsed = _normalize_jsearch_item(raw_item)
            if parsed:
                items.append(parsed[1])
    except Exception as exc:
        logger.warning(f"JSearch India fetch error: {type(exc).__name__}")
    return items


async def _fetch_openweb_portal_india(
    client: httpx.AsyncClient,
    *,
    query: str,
    api_key: str,
    portal_name: str,
    via_token: str,
    search_specs: Optional[List[Tuple[str, str, int]]] = None,
) -> List[Dict[str, Any]]:
    """Fetch India listings for a dedicated Indian portal/employer via OpenWebNinja JSearch x-api-key."""
    if not api_key:
        return []
    items: List[Dict[str, Any]] = []
    seen_idx: Dict[Tuple[str, ...], int] = {}
    headers = {"x-api-key": api_key}
    if search_specs is None:
        clean_query = (query or "").strip()
        search_specs = []
        if clean_query and clean_query.lower() not in (
            "jobs",
            "software engineer",
            "non it",
            "non-it",
            "non it jobs",
        ):
            search_specs.append((f"{clean_query} in India via {via_token}", "1", 25))
        search_specs.append((f"jobs in India via {via_token}", "2", 30))

    try:
        responses = await asyncio.gather(
            *(
                client.get(
                    "https://api.openwebninja.com/jsearch/search-v2",
                    params={
                        "query": search_q,
                        "num_pages": pages,
                        "country": "in",
                        "language": "en",
                    },
                    headers=headers,
                )
                for search_q, pages, _ in search_specs
            ),
            return_exceptions=True,
        )
        for idx, resp in enumerate(responses):
            if not isinstance(resp, httpx.Response):
                continue
            if resp.status_code != 200:
                logger.warning(
                    f"OpenWebNinja {portal_name} ({search_specs[idx][0]}) returned {resp.status_code}: {resp.text[:200]}"
                )
                continue
            limit = search_specs[idx][2]
            for raw_item in _extract_jsearch_jobs_list(resp.json())[:limit]:
                if not isinstance(raw_item, dict):
                    continue
                parsed = _normalize_jsearch_item(raw_item)
                if not parsed:
                    continue
                dedup_key, entry = parsed
                if entry["source_name"] != portal_name:
                    continue
                sig_key = (
                    "sig",
                    entry["company"].strip().lower(),
                    entry["title"].strip().lower(),
                    entry["location"].strip().lower(),
                )
                if dedup_key in seen_idx or sig_key in seen_idx:
                    continue
                pos = len(items)
                items.append(entry)
                seen_idx[dedup_key] = pos
                seen_idx[sig_key] = pos
    except Exception as exc:
        logger.warning(f"OpenWebNinja {portal_name} fetch error: {type(exc).__name__}")
    return items


async def fetch_sulekha_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch India jobs from Sulekha using the dedicated OpenWebNinja x-api-key."""
    return await _fetch_openweb_portal_india(
        client,
        query=query,
        api_key=api_key,
        portal_name="Sulekha",
        via_token="sulekha",
    )


async def fetch_quikr_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch India jobs from QuikrJobs using the dedicated OpenWebNinja x-api-key."""
    return await _fetch_openweb_portal_india(
        client,
        query=query,
        api_key=api_key,
        portal_name="QuikrJobs",
        via_token="quikr",
    )


async def fetch_manpowergroup_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch live ManpowerGroup Services India listings using the dedicated OpenWebNinja x-api-key."""
    clean_query = (query or "").strip()
    specs: List[Tuple[str, str, int]] = []
    if clean_query and clean_query.lower() not in (
        "jobs",
        "software engineer",
        "manpowergroup",
        "manpowergroup india",
        "manpowergroup services india",
        "non it",
        "non-it",
        "non it jobs",
    ):
        specs.append((f"{clean_query} ManpowerGroup India", "1", 25))
    specs.extend(
        [
            ("ManpowerGroup Services India", "3", 40),
            ("jobs in India via ManpowerGroup", "2", 30),
        ]
    )
    return await _fetch_openweb_portal_india(
        client,
        query=query,
        api_key=api_key,
        portal_name="ManpowerGroup India",
        via_token="ManpowerGroup",
        search_specs=specs,
    )


async def fetch_jobhai_india(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch live Job Hai India listings using the dedicated OpenWebNinja x-api-key."""
    clean_query = (query or "").strip()
    specs: List[Tuple[str, str, int]] = []
    if clean_query and clean_query.lower() not in (
        "jobs",
        "software engineer",
        "jobhai",
        "job hai",
        "non it",
        "non-it",
        "non it jobs",
    ):
        specs.append((f"{clean_query} in India via Job Hai", "2", 30))
    specs.extend(
        [
            ("jobs in India via jobhai", "3", 40),
            ("telecaller jobs in India via Job Hai", "2", 30),
            ("delivery jobs in India via Job Hai", "2", 30),
            ("sales jobs in India via Job Hai", "2", 30),
        ]
    )
    return await _fetch_openweb_portal_india(
        client,
        query=query,
        api_key=api_key,
        portal_name="Job Hai",
        via_token="Job Hai",
        search_specs=specs,
    )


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

            full_desc = desc or title
            items.append(
                {
                    "company": company_obj.get("display_name") or "Company",
                    "domain": "",
                    "source_name": "Adzuna India",
                    "source_type": "API",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": "remote" in f"{title} {loc} {desc}".lower(),
                    "min_yoe": extract_required_yoe(title, full_desc),
                    "salary_min": j.get("salary_min"),
                    "salary_max": j.get("salary_max"),
                    "source_url": _safe_job_url(j.get("redirect_url"), "https://www.adzuna.in"),
                    "description": full_desc,
                    "posted_at": parse_posted_at(j.get("created")),
                }
            )
    except Exception as exc:
        logger.warning(f"Adzuna India fetch error: {type(exc).__name__}")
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

                full_desc = desc or title
                items.append(
                    {
                        "company": j.get("company") or "Company",
                        "domain": "",
                        "source_name": "Jooble India",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc),
                        "is_remote": "remote" in f"{title} {loc}".lower(),
                        "min_yoe": extract_required_yoe(title, full_desc),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": _safe_job_url(j.get("link"), "https://in.jooble.org"),
                        "description": full_desc,
                        "posted_at": parse_posted_at(j.get("updated")),
                    }
                )
    except Exception as exc:
        logger.warning(f"Jooble India fetch error: {type(exc).__name__}")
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
            full_desc = desc or f"{title} at {board.capitalize()} ({loc})."
            items.append(
                {
                    "company": board.capitalize(),
                    "domain": f"{board}.com",
                    "source_name": "Greenhouse ATS",
                    "source_type": "FEED",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": "remote" in loc.lower(),
                    "min_yoe": extract_required_yoe(title, full_desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": _safe_job_url(j.get("absolute_url"), f"https://boards.greenhouse.io/{board}"),
                    "description": full_desc,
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

            full_desc = desc or title
            items.append(
                {
                    "company": board.capitalize(),
                    "domain": f"{board}.com",
                    "source_name": "Lever ATS",
                    "source_type": "FEED",
                    "title": title,
                    "location": _normalize_location(loc),
                    "is_remote": "remote" in loc.lower() or "remote" in (j.get("workplaceType") or "").lower(),
                    "min_yoe": extract_required_yoe(title, full_desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": _safe_job_url(j.get("hostedUrl") or j.get("applyUrl"), f"https://jobs.lever.co/{board}"),
                    "description": full_desc,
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
                full_desc = desc or title
                items.append(
                    {
                        "company": j.get("company_name") or "Remote Company",
                        "domain": "",
                        "source_name": "Remotive India",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc),
                        "is_remote": True,
                        "min_yoe": extract_required_yoe(title, full_desc),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": _safe_job_url(j.get("url"), "https://remotive.com"),
                        "description": full_desc,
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
                full_desc = desc or title
                items.append(
                    {
                        "company": j.get("company_name") or "Company",
                        "domain": "",
                        "source_name": "Arbeitnow India",
                        "source_type": "API",
                        "title": title,
                        "location": _normalize_location(loc),
                        "is_remote": bool(j.get("remote")),
                        "min_yoe": extract_required_yoe(title, full_desc),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": _safe_job_url(j.get("url"), "https://www.arbeitnow.com"),
                        "description": full_desc,
                        "posted_at": parse_posted_at(j.get("created_at")),
                    }
                )
    except Exception as exc:
        logger.debug(f"Arbeitnow fetch skipped: {exc}")

    return items


def parse_rss_jobs(xml_text: str, source_name: str, default_url: str) -> List[Dict[str, Any]]:
    """Parse standard RSS 2.0 or Atom job feeds into normalized India job dicts."""
    items: List[Dict[str, Any]] = []
    if not xml_text or "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    for elem in root.findall(".//item")[:15]:
        title = (elem.findtext("title") or "").strip()
        link = _safe_job_url((elem.findtext("link") or "").strip(), default_url)
        desc = strip_html(elem.findtext("description") or title)
        pub_date = elem.findtext("pubDate") or elem.findtext("dc:date")
        if not title:
            continue
        full_desc = desc or title
        items.append(
            {
                "company": source_name,
                "domain": "",
                "source_name": source_name,
                "source_type": "FEED",
                "title": title[:255],
                "location": "India",
                "is_remote": "remote" in f"{title} {desc}".lower(),
                "min_yoe": extract_required_yoe(title, full_desc),
                "salary_min": None,
                "salary_max": None,
                "source_url": link,
                "description": full_desc,
                "posted_at": parse_posted_at(pub_date),
            }
        )
    return items


async def fetch_himalayas_remote(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 165,
) -> List[Dict[str, Any]]:
    """Fetch strictly remote global jobs from Himalayas public API using concurrent pagination."""
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    sem = asyncio.Semaphore(16)
    q_low = (query or "").strip().lower()

    async def _fetch_page(offset: int) -> List[Dict[str, Any]]:
        async with sem:
            try:
                resp = await client.get(
                    "https://himalayas.app/jobs/api",
                    params={"offset": offset, "limit": 20},
                )
                if resp.status_code != 200:
                    return []
                payload = resp.json()
                jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
                return jobs if isinstance(jobs, list) else []
            except Exception:
                return []

    batches = await asyncio.gather(
        *[_fetch_page(i * 20) for i in range(max_pages)],
        return_exceptions=True,
    )
    for batch in batches:
        if not isinstance(batch, list):
            continue
        for j in batch:
            if not isinstance(j, dict):
                continue
            title = strip_html(j.get("title") or "").strip()
            company = (j.get("companyName") or "Company").strip()
            locs = j.get("locationRestrictions") or []
            raw_loc = ", ".join(str(x).strip() for x in locs if str(x).strip()) if isinstance(locs, list) else ""
            loc = _format_remote_location(raw_loc, "Remote (Worldwide)")
            desc = strip_html(j.get("description") or j.get("excerpt") or title) or title
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                continue
            sig = (company.lower(), title.lower(), loc.lower())
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            full_desc = desc or title
            items.append(
                {
                    "company": company[:255] or "Company",
                    "domain": "",
                    "source_name": "Himalayas Remote",
                    "source_type": "API",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, full_desc),
                    "salary_min": j.get("minSalary"),
                    "salary_max": j.get("maxSalary"),
                    "source_url": _safe_job_url(j.get("applicationLink") or j.get("guid"), "https://himalayas.app/jobs"),
                    "description": full_desc,
                    "posted_at": parse_posted_at(j.get("pubDate")),
                }
            )
    return items


async def fetch_jobicy_remote(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 15,
    time_budget_s: float = 11.0,
) -> List[Dict[str, Any]]:
    """Fetch strictly remote jobs from Jobicy v2 cursor-paginated public API."""
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    q_low = (query or "").strip().lower()
    cursor: Optional[str] = None
    started = time.monotonic()

    try:
        for _ in range(max_pages):
            if (time.monotonic() - started) >= time_budget_s:
                break
            params: Dict[str, Any] = {"count": 100}
            if cursor:
                params["cursor"] = cursor
            resp = await client.get("https://jobicy.com/api/v2/remote-jobs", params=params)
            if resp.status_code != 200:
                break
            payload = resp.json()
            jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
            if not isinstance(jobs, list) or not jobs:
                break
            for j in jobs:
                if not isinstance(j, dict):
                    continue
                title = strip_html(j.get("jobTitle") or "").strip()
                company = (j.get("companyName") or "Company").strip()
                loc = _format_remote_location(j.get("jobGeo"), "Remote (Worldwide)")
                desc = strip_html(j.get("jobDescription") or j.get("jobExcerpt") or title) or title
                if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                    continue
                if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                    continue
                sig = (company.lower(), title.lower(), loc.lower())
                if sig in seen_keys:
                    continue
                seen_keys.add(sig)
                items.append(
                    {
                        "company": company[:255] or "Company",
                        "domain": "",
                        "source_name": "Jobicy Remote",
                        "source_type": "API",
                        "title": title[:255],
                        "location": loc,
                        "is_remote": True,
                        "min_yoe": extract_required_yoe(title, desc),
                        "salary_min": j.get("salaryMin"),
                        "salary_max": j.get("salaryMax"),
                        "source_url": _safe_job_url(j.get("url"), "https://jobicy.com"),
                        "description": desc,
                        "posted_at": parse_posted_at(j.get("pubDate")),
                    }
                )
            cursor = payload.get("nextCursor") if isinstance(payload, dict) else None
            if not cursor:
                break
    except Exception as exc:
        logger.debug(f"Jobicy remote fetch error: {type(exc).__name__}")
    return items


async def fetch_weworkremotely_remote(
    client: httpx.AsyncClient,
    query: str = "",
) -> List[Dict[str, Any]]:
    """Fetch strictly remote listings across We Work Remotely category RSS feeds."""
    feeds = (
        "remote-jobs",
        "categories/remote-programming-jobs",
        "categories/remote-design-jobs",
        "categories/remote-devops-sysadmin-jobs",
        "categories/remote-management-and-finance-jobs",
        "categories/remote-product-jobs",
        "categories/remote-customer-support-jobs",
        "categories/remote-sales-and-marketing-jobs",
        "categories/all-other-remote-jobs",
    )
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    q_low = (query or "").strip().lower()

    resps = await asyncio.gather(
        *[client.get(f"https://weworkremotely.com/{path}.rss") for path in feeds],
        return_exceptions=True,
    )
    for resp in resps:
        if not isinstance(resp, httpx.Response) or resp.status_code != 200:
            continue
        xml_text = resp.text or ""
        if not xml_text or "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
            continue
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            continue
        for elem in root.findall(".//item"):
            raw_title = strip_html(elem.findtext("title") or "").strip()
            if not raw_title:
                continue
            if ":" in raw_title:
                company_part, title_part = raw_title.split(":", 1)
                company = company_part.strip() or "Company"
                title = title_part.strip() or raw_title
            else:
                company = "Company"
                title = raw_title
            loc = _format_remote_location(elem.findtext("region"), "Remote (Worldwide)")
            desc = strip_html(elem.findtext("description") or title) or title
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                continue
            sig = (company.lower(), title.lower(), loc.lower())
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            link = _safe_job_url((elem.findtext("link") or "").strip(), "https://weworkremotely.com")
            items.append(
                {
                    "company": company[:255],
                    "domain": "",
                    "source_name": "We Work Remotely",
                    "source_type": "FEED",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": link,
                    "description": desc,
                    "posted_at": parse_posted_at(elem.findtext("pubDate")),
                }
            )
    return items


async def fetch_remoteok_remote(
    client: httpx.AsyncClient,
    query: str = "",
) -> List[Dict[str, Any]]:
    """Fetch strictly remote listings from RemoteOK public JSON feed."""
    items: List[Dict[str, Any]] = []
    q_low = (query or "").strip().lower()
    try:
        resp = await client.get("https://remoteok.com/api")
        if resp.status_code != 200:
            return []
        payload = resp.json()
        if not isinstance(payload, list):
            return []
        for j in payload:
            if not isinstance(j, dict) or not j.get("position"):
                continue
            title = strip_html(j.get("position") or "").strip()
            company = (j.get("company") or "Company").strip()
            loc = _format_remote_location(j.get("location"), "Remote (Worldwide)")
            desc = strip_html(j.get("description") or title) or title
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                continue
            items.append(
                {
                    "company": company[:255] or "Company",
                    "domain": "",
                    "source_name": "RemoteOK",
                    "source_type": "API",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": j.get("salary_min"),
                    "salary_max": j.get("salary_max"),
                    "source_url": _safe_job_url(j.get("url") or j.get("apply_url"), "https://remoteok.com"),
                    "description": desc,
                    "posted_at": parse_posted_at(j.get("date") or j.get("epoch")),
                }
            )
    except Exception as exc:
        logger.debug(f"RemoteOK remote fetch error: {type(exc).__name__}")
    return items


async def fetch_workingnomads_remote(
    client: httpx.AsyncClient,
    query: str = "",
) -> List[Dict[str, Any]]:
    """Fetch strictly remote jobs from Working Nomads public API."""
    items: List[Dict[str, Any]] = []
    q_low = (query or "").strip().lower()
    try:
        resp = await client.get("https://www.workingnomads.com/api/exposed_jobs/")
        if resp.status_code != 200:
            return []
        payload = resp.json()
        if not isinstance(payload, list):
            return []
        for j in payload:
            if not isinstance(j, dict):
                continue
            title = strip_html(j.get("title") or "").strip()
            company = (j.get("company_name") or "Company").strip()
            loc = _format_remote_location(j.get("location"), "Remote (Worldwide)")
            desc = strip_html(j.get("description") or title) or title
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                continue
            items.append(
                {
                    "company": company[:255] or "Company",
                    "domain": "",
                    "source_name": "Working Nomads Remote",
                    "source_type": "API",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": _safe_job_url(j.get("url"), "https://www.workingnomads.com/jobs"),
                    "description": desc,
                    "posted_at": parse_posted_at(j.get("pub_date")),
                }
            )
    except Exception as exc:
        logger.debug(f"Working Nomads remote fetch error: {type(exc).__name__}")
    return items


async def fetch_remotive_remote(
    client: httpx.AsyncClient,
    query: str = "",
) -> List[Dict[str, Any]]:
    """Fetch strictly remote listings from Remotive public API."""
    items: List[Dict[str, Any]] = []
    q_low = (query or "").strip().lower()
    try:
        resp = await client.get("https://remotive.com/api/remote-jobs")
        if resp.status_code != 200:
            return []
        jobs = resp.json().get("jobs", []) if isinstance(resp.json(), dict) else []
        for j in jobs:
            if not isinstance(j, dict):
                continue
            title = strip_html(j.get("title") or "").strip()
            company = (j.get("company_name") or "Company").strip()
            loc = _format_remote_location(j.get("candidate_required_location"), "Remote (Worldwide)")
            desc = strip_html(j.get("description") or title) or title
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                continue
            items.append(
                {
                    "company": company[:255] or "Company",
                    "domain": "",
                    "source_name": "Remotive Remote",
                    "source_type": "API",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": _safe_job_url(j.get("url"), "https://remotive.com"),
                    "description": desc,
                    "posted_at": parse_posted_at(j.get("publication_date")),
                }
            )
    except Exception as exc:
        logger.debug(f"Remotive remote fetch error: {type(exc).__name__}")
    return items


async def fetch_arbeitnow_remote(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 12,
) -> List[Dict[str, Any]]:
    """Fetch strictly remote listings across paginated Arbeitnow public job board API."""
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    sem = asyncio.Semaphore(5)
    q_low = (query or "").strip().lower()

    async def _fetch_page(page_num: int) -> List[Dict[str, Any]]:
        async with sem:
            try:
                resp = await client.get(
                    "https://www.arbeitnow.com/api/job-board-api",
                    params={"page": page_num},
                )
                if resp.status_code != 200:
                    return []
                data = resp.json().get("data", [])
                return data if isinstance(data, list) else []
            except Exception:
                return []

    batches = await asyncio.gather(
        *[_fetch_page(p) for p in range(1, max_pages + 1)],
        return_exceptions=True,
    )
    for batch in batches:
        if not isinstance(batch, list):
            continue
        for j in batch:
            if not isinstance(j, dict) or j.get("remote") is not True:
                continue
            title = strip_html(j.get("title") or "").strip()
            company = (j.get("company_name") or "Company").strip()
            loc = _format_remote_location(j.get("location"), "Remote")
            desc = strip_html(j.get("description") or title) or title
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=False):
                continue
            sig = (company.lower(), title.lower(), loc.lower())
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            items.append(
                {
                    "company": company[:255] or "Company",
                    "domain": "",
                    "source_name": "Arbeitnow Remote",
                    "source_type": "API",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": _safe_job_url(j.get("url"), "https://www.arbeitnow.com"),
                    "description": desc,
                    "posted_at": parse_posted_at(j.get("created_at")),
                }
            )
    return items


async def fetch_greenhouse_remote(
    client: httpx.AsyncClient,
    query: str = "",
) -> List[Dict[str, Any]]:
    """Mine strictly remote postings directly from public Greenhouse ATS boards."""
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    sem = asyncio.Semaphore(8)
    q_low = (query or "").strip().lower()

    async def _fetch_board(board: str) -> List[Dict[str, Any]]:
        async with sem:
            try:
                resp = await client.get(
                    f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                    params={"content": "true"},
                )
                if resp.status_code != 200:
                    return []
                jobs = resp.json().get("jobs", [])
                return [(board, j) for j in jobs if isinstance(j, dict)] if isinstance(jobs, list) else []
            except Exception:
                return []

    batches = await asyncio.gather(
        *[_fetch_board(b) for b in GLOBAL_REMOTE_GREENHOUSE_BOARDS],
        return_exceptions=True,
    )
    for batch in batches:
        if not isinstance(batch, list):
            continue
        for board, j in batch:
            raw_loc = ((j.get("location") or {}).get("name") or "").strip()
            title = (j.get("title") or "").strip()
            desc = strip_html(j.get("content") or title) or title
            company = board.capitalize()
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not title or not is_strictly_remote_job(title, raw_loc, desc, trusted_remote_board=False):
                continue
            loc = _format_remote_location(raw_loc, "Remote")
            sig = (company.lower(), title.lower(), loc.lower())
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            posted_raw = j.get("updated_at") or j.get("first_published")
            items.append(
                {
                    "company": company[:255],
                    "domain": f"{board}.com",
                    "source_name": "Greenhouse Remote ATS",
                    "source_type": "FEED",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": _safe_job_url(j.get("absolute_url"), f"https://boards.greenhouse.io/{board}"),
                    "description": desc,
                    "posted_at": parse_posted_at(posted_raw),
                }
            )
    return items


async def fetch_adzuna_remote(
    client: httpx.AsyncClient,
    app_id: str,
    app_key: str,
    query: str = "",
    pages_per_country: int = 2,
) -> List[Dict[str, Any]]:
    """Fetch strictly remote listings across Adzuna countries (zero hybrid/onsite leakage)."""
    if not app_id or not app_key:
        return []
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    sem = asyncio.Semaphore(5)
    clean_q = (query or "").strip()
    what_term = (
        f"remote {clean_q}"
        if clean_q and clean_q.lower() not in ("remote", "jobs", "software engineer")
        else "remote"
    )
    countries = ("in", "us", "gb", "ca", "au")

    async def _fetch_country_page(cc: str, page_num: int) -> List[Tuple[str, Dict[str, Any]]]:
        async with sem:
            try:
                resp = await client.get(
                    f"https://api.adzuna.com/v1/api/jobs/{cc}/search/{page_num}",
                    params={
                        "app_id": app_id,
                        "app_key": app_key,
                        "what": what_term,
                        "results_per_page": 50,
                        "content-type": "application/json",
                    },
                    timeout=7.0,
                )
                if resp.status_code != 200:
                    return []
                results = resp.json().get("results", [])
                return [(cc, j) for j in results if isinstance(j, dict)] if isinstance(results, list) else []
            except Exception:
                return []

    batches = await asyncio.gather(
        *[_fetch_country_page(cc, p) for cc in countries for p in range(1, pages_per_country + 1)],
        return_exceptions=True,
    )
    for batch in batches:
        if not isinstance(batch, list):
            continue
        for cc, j in batch:
            raw_loc = ((j.get("location") or {}).get("display_name") or cc.upper()).strip()
            title = strip_html(j.get("title") or "").strip()
            desc = strip_html(j.get("description") or title) or title
            company = ((j.get("company") or {}).get("display_name") or "Company").strip()
            if not title or not is_strictly_remote_job(title, raw_loc, desc, trusted_remote_board=False):
                continue
            loc = _format_remote_location(raw_loc, f"Remote ({cc.upper()})")
            sig = (company.lower(), title.lower(), loc.lower())
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            items.append(
                {
                    "company": company[:255] or "Company",
                    "domain": "",
                    "source_name": "Adzuna Remote",
                    "source_type": "API",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": j.get("salary_min"),
                    "salary_max": j.get("salary_max"),
                    "source_url": _safe_job_url(j.get("redirect_url"), "https://www.adzuna.com"),
                    "description": desc,
                    "posted_at": parse_posted_at(j.get("created")),
                }
            )
    return items


_DR_CARD_RE = re.compile(r'<article\s+class="lst-card[^"]*"[^>]*>.*?</article>', re.S)
_DR_COMPANY_ATTR_RE = re.compile(r'data-company-name="([^"]*)"')
_DR_COMPANY_SPAN_RE = re.compile(r'<span[^>]*class="lst-card__company"[^>]*>(.*?)</span>', re.S)
_DR_TITLE_RE = re.compile(r'<h2[^>]*class="lst-card__title"[^>]*>.*?<a[^>]*href="(/remote-job/[^"]+)"[^>]*>(.*?)</a>', re.S)
_DR_POSTED_RE = re.compile(r'data-posted="([^"]+)"')
_DR_SPAN_PILL_RE = re.compile(r'<span\s+class="lst-pill"[^>]*>.*?<span>(.*?)</span>', re.S)
_DR_LINK_PILL_RE = re.compile(r'<a[^>]*class="lst-pill"[^>]*>.*?<span>(.*?)</span>', re.S)
_DR_TAG_RE = re.compile(r'<a[^>]*class="lst-tag[^"]*"[^>]*>(.*?)</a>', re.S)


async def fetch_jobspresso_remote(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 30,
) -> List[Dict[str, Any]]:
    """Fetch active strictly-remote jobs from Jobspresso's public WordPress REST API."""
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    q_low = (query or "").strip().lower()
    sem = asyncio.Semaphore(10)

    def _parse_wp_batch(rows: Any) -> None:
        if not isinstance(rows, list):
            return
        for j in rows:
            if not isinstance(j, dict):
                continue
            meta = j.get("meta") if isinstance(j.get("meta"), dict) else {}
            if meta.get("_filled") in (1, "1", True):
                continue
            title = strip_html(((j.get("title") or {}).get("rendered") if isinstance(j.get("title"), dict) else j.get("title")) or "").strip()
            company = strip_html(meta.get("_company_name") or "Jobspresso Employer").strip() or "Jobspresso Employer"
            loc = _format_remote_location(meta.get("_job_location"), "Remote")
            content_html = (j.get("content") or {}).get("rendered") if isinstance(j.get("content"), dict) else ""
            desc = strip_html(content_html or meta.get("_jp_brew_role") or meta.get("_company_tagline") or title) or title
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            trusted_flag = meta.get("_remote_position") in (1, "1", True, None)
            if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=trusted_flag):
                continue
            sig = (company.lower(), title.lower(), loc.lower())
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            wp_link = _safe_job_url(j.get("link"), "https://jobspresso.co")
            source_url = _safe_job_url(meta.get("_application"), wp_link)
            items.append(
                {
                    "company": company[:255],
                    "domain": "",
                    "source_name": "Jobspresso",
                    "source_type": "API",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": source_url,
                    "description": desc,
                    "posted_at": parse_posted_at(j.get("date_gmt") or j.get("date")),
                }
            )

    try:
        r1 = await client.get("https://jobspresso.co/wp-json/wp/v2/job-listings", params={"per_page": 100, "page": 1})
        if r1.status_code != 200:
            return []
        _parse_wp_batch(r1.json())
        try:
            total_pages = min(max_pages, max(1, int(r1.headers.get("X-WP-TotalPages", "1"))))
        except ValueError:
            total_pages = 1
        if total_pages > 1:
            async def _fetch_wp_page(page_num: int) -> Any:
                async with sem:
                    try:
                        rp = await client.get(
                            "https://jobspresso.co/wp-json/wp/v2/job-listings",
                            params={"per_page": 100, "page": page_num},
                        )
                        return rp.json() if rp.status_code == 200 else []
                    except Exception:
                        return []

            rest_batches = await asyncio.gather(*[_fetch_wp_page(p) for p in range(2, total_pages + 1)], return_exceptions=True)
            for b in rest_batches:
                _parse_wp_batch(b)
    except Exception as exc:
        logger.debug(f"Jobspresso remote fetch error: {type(exc).__name__}")
    return items


async def fetch_jobgether_remote(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 12,
) -> List[Dict[str, Any]]:
    """Fetch Full Remote listings from Jobgether's robots.txt-permitted /astroapi/ai/jobs.json API."""
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    q_low = (query or "").strip().lower()
    started = time.monotonic()

    try:
        for page_num in range(1, max_pages + 1):
            if (time.monotonic() - started) >= 12.0:
                break
            resp = await client.get(
                "https://jobgether.com/astroapi/ai/jobs.json",
                params={"page": page_num, "limit": 25},
            )
            if resp.status_code != 200:
                break
            payload = resp.json()
            jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
            if not isinstance(jobs, list) or not jobs:
                break
            for j in jobs:
                if not isinstance(j, dict):
                    continue
                rem_flag = str(j.get("remote") or "").strip().lower()
                if rem_flag and "remote" not in rem_flag:
                    continue
                title = strip_html(j.get("title") or "").strip()
                company = (j.get("company") or "Company").strip()
                loc = _format_remote_location(j.get("location"), "Remote (Worldwide)")
                funcs = ", ".join(str(x) for x in (j.get("jobFunctions") or []) if x) if isinstance(j.get("jobFunctions"), list) else ""
                meta_parts = [
                    str(j.get("remote") or "Full Remote"),
                    str(j.get("contractType") or ""),
                    str(j.get("experience") or ""),
                    f"Functions: {funcs}" if funcs else "",
                    f"Salary: {j.get('salaryRange')}" if j.get("salaryRange") else "",
                ]
                desc = strip_html(j.get("description") or "") or ". ".join(p for p in meta_parts if p) or title
                if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                    continue
                if not title or not is_strictly_remote_job(title, loc, desc, trusted_remote_board=("full remote" in rem_flag)):
                    continue
                sig = (company.lower(), title.lower(), loc.lower())
                if sig in seen_keys:
                    continue
                seen_keys.add(sig)
                items.append(
                    {
                        "company": company[:255] or "Company",
                        "domain": "",
                        "source_name": "Jobgether",
                        "source_type": "API",
                        "title": title[:255],
                        "location": loc,
                        "is_remote": True,
                        "min_yoe": extract_required_yoe(title, desc),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": _safe_job_url(j.get("url"), "https://jobgether.com"),
                        "description": desc,
                        "posted_at": parse_posted_at(j.get("postedAt")),
                    }
                )
            pag = payload.get("pagination") if isinstance(payload, dict) else {}
            if not (isinstance(pag, dict) and pag.get("hasMore")):
                break
    except Exception as exc:
        logger.debug(f"Jobgether remote fetch error: {type(exc).__name__}")
    return items


async def fetch_nodesk_remote(
    client: httpx.AsyncClient,
    query: str = "",
) -> List[Dict[str, Any]]:
    """Fetch strictly remote listings from NoDesk's public RSS feed."""
    items: List[Dict[str, Any]] = []
    q_low = (query or "").strip().lower()
    try:
        resp = await client.get("https://nodesk.co/remote-jobs/index.xml")
        if resp.status_code != 200:
            return []
        xml_text = resp.text or ""
        if not xml_text or "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
            return []
        root = ET.fromstring(xml_text)
        for elem in root.findall(".//item"):
            raw_title = strip_html(elem.findtext("title") or "").strip()
            if not raw_title:
                continue
            if " at " in raw_title:
                t_part, c_part = raw_title.rsplit(" at ", 1)
                title = t_part.strip() or raw_title
                company = c_part.strip() or "NoDesk Employer"
            else:
                title = raw_title
                company = "NoDesk Employer"
            desc = strip_html(elem.findtext("description") or title) or title
            loc = "Remote (Worldwide)"
            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                continue
            link = _safe_job_url((elem.findtext("link") or "").strip(), "https://nodesk.co/remote-jobs/")
            items.append(
                {
                    "company": company[:255],
                    "domain": "",
                    "source_name": "NoDesk",
                    "source_type": "FEED",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": link,
                    "description": desc,
                    "posted_at": parse_posted_at(elem.findtext("pubDate")),
                }
            )
    except Exception as exc:
        logger.debug(f"NoDesk remote fetch error: {type(exc).__name__}")
    return items


async def fetch_dailyremote_remote(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 50,
) -> List[Dict[str, Any]]:
    """Fetch fresh remote job listings from DailyRemote's public listing pages."""
    items: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, ...]] = set()
    sem = asyncio.Semaphore(10)
    q_low = (query or "").strip().lower()

    async def _fetch_page(page_num: int) -> str:
        async with sem:
            try:
                params = {"page": page_num} if page_num > 1 else None
                resp = await client.get("https://dailyremote.com/remote-jobs", params=params)
                return resp.text if resp.status_code == 200 else ""
            except Exception:
                return ""

    pages_html = await asyncio.gather(*[_fetch_page(p) for p in range(1, max_pages + 1)], return_exceptions=True)
    for page_html in pages_html:
        if not isinstance(page_html, str) or not page_html:
            continue
        for card in _DR_CARD_RE.findall(page_html):
            t_match = _DR_TITLE_RE.search(card)
            if not t_match:
                continue
            href = t_match.group(1).strip()
            title = strip_html(t_match.group(2)).strip()
            if not title:
                continue
            comp_m = _DR_COMPANY_ATTR_RE.search(card) or _DR_COMPANY_SPAN_RE.search(card)
            company = strip_html(comp_m.group(1)).strip() if comp_m else ""
            if not company:
                company = "DailyRemote Employer"

            posted_m = _DR_POSTED_RE.search(card)
            posted_raw = posted_m.group(1).strip() if posted_m else None

            raw_loc = ""
            extra_pills: List[str] = []
            for p_txt in _DR_SPAN_PILL_RE.findall(card):
                clean_p = strip_html(p_txt).strip()
                if not clean_p:
                    continue
                if not raw_loc and not any(ch in clean_p for ch in ("$", "€", "£")) and "/hr" not in clean_p.lower():
                    raw_loc = clean_p
                else:
                    extra_pills.append(clean_p)
            link_pills = [strip_html(x).strip() for x in _DR_LINK_PILL_RE.findall(card) if strip_html(x).strip()]
            tags = [strip_html(x).strip() for x in _DR_TAG_RE.findall(card) if strip_html(x).strip()]

            loc = _format_remote_location(raw_loc, "Remote (Worldwide)")
            desc_parts = [title]
            if link_pills:
                desc_parts.append("Categories: " + ", ".join(link_pills))
            if tags:
                desc_parts.append("Skills: " + ", ".join(tags))
            if extra_pills:
                desc_parts.append("Compensation: " + ", ".join(extra_pills))
            desc = " | ".join(desc_parts)

            if q_low and q_low not in ("remote", "jobs") and q_low not in f"{title} {company} {desc}".lower():
                continue
            if not is_strictly_remote_job(title, loc, desc, trusted_remote_board=True):
                continue

            sig = (company.lower(), title.lower(), loc.lower())
            if sig in seen_keys:
                continue
            seen_keys.add(sig)
            items.append(
                {
                    "company": company[:255],
                    "domain": "",
                    "source_name": "DailyRemote",
                    "source_type": "FEED",
                    "title": title[:255],
                    "location": loc,
                    "is_remote": True,
                    "min_yoe": extract_required_yoe(title, desc),
                    "salary_min": None,
                    "salary_max": None,
                    "source_url": _safe_job_url(f"https://dailyremote.com{href}", "https://dailyremote.com/remote-jobs"),
                    "description": desc,
                    "posted_at": parse_posted_at(posted_raw),
                }
            )
    return items


async def collect_all_remote_jobs(
    query: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    source_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Concurrently collect strictly 100%-remote global jobs without touching paid OpenWeb credits."""
    src_low = (source_filter or "").strip().lower()
    async with httpx.AsyncClient(
        timeout=15.0,
        follow_redirects=True,
        headers={"User-Agent": "Job360-Aggregator/1.0"},
    ) as client:
        if "himalayas" in src_low:
            tasks = [fetch_himalayas_remote(client, query)]
        elif "jobicy" in src_low:
            tasks = [fetch_jobicy_remote(client, query)]
        elif "we work remotely" in src_low:
            tasks = [fetch_weworkremotely_remote(client, query)]
        elif "remoteok" in src_low:
            tasks = [fetch_remoteok_remote(client, query)]
        elif "working nomads" in src_low:
            tasks = [fetch_workingnomads_remote(client, query)]
        elif "remotive" in src_low:
            tasks = [fetch_remotive_remote(client, query)]
        elif "arbeitnow" in src_low:
            tasks = [fetch_arbeitnow_remote(client, query)]
        elif "greenhouse" in src_low:
            tasks = [fetch_greenhouse_remote(client, query)]
        elif "adzuna" in src_low:
            tasks = [fetch_adzuna_remote(client, adzuna_app_id, adzuna_app_key, query=query)]
        elif "jobspresso" in src_low:
            tasks = [fetch_jobspresso_remote(client, query)]
        elif "jobgether" in src_low:
            tasks = [fetch_jobgether_remote(client, query)]
        elif "nodesk" in src_low:
            tasks = [fetch_nodesk_remote(client, query)]
        elif "dailyremote" in src_low:
            tasks = [fetch_dailyremote_remote(client, query)]
        elif "timesjobs" in src_low:
            from app.modules.jobs.india_portals import fetch_timesjobs_fresher

            tasks = [fetch_timesjobs_fresher(client, query=query, india_only=False, max_pages_per_sweep=10)]
        elif "internshala" in src_low:
            from app.modules.jobs.india_portals import fetch_internshala_fresher

            tasks = [fetch_internshala_fresher(client, query=query, max_pages_per_section=10)]
        elif "unstop" in src_low:
            from app.modules.jobs.india_portals import fetch_unstop_fresher

            tasks = [fetch_unstop_fresher(client, query=query, max_pages_per_type=10)]
        else:
            tasks = [
                fetch_himalayas_remote(client, query),
                fetch_jobicy_remote(client, query),
                fetch_weworkremotely_remote(client, query),
                fetch_greenhouse_remote(client, query),
                fetch_arbeitnow_remote(client, query),
                fetch_remoteok_remote(client, query),
                fetch_workingnomads_remote(client, query),
                fetch_remotive_remote(client, query),
                fetch_adzuna_remote(client, adzuna_app_id, adzuna_app_key, query=query),
                fetch_jobspresso_remote(client, query),
                fetch_jobgether_remote(client, query),
                fetch_nodesk_remote(client, query),
                fetch_dailyremote_remote(client, query),
            ]
        results = await asyncio.gather(
            *[asyncio.wait_for(t, timeout=16.0) for t in tasks],
            return_exceptions=True,
        )

    trusted_names = {
        "Himalayas Remote",
        "Jobicy Remote",
        "We Work Remotely",
        "RemoteOK",
        "Working Nomads Remote",
        "Remotive Remote",
        "Jobspresso",
        "NoDesk",
        "DailyRemote",
    }
    collected: List[Dict[str, Any]] = []
    seen_global: set[Tuple[str, ...]] = set()
    for batch in results:
        if not isinstance(batch, list):
            continue
        for item in batch:
            if not isinstance(item, dict):
                continue
            src_name = item.get("source_name") or ""
            title = item.get("title") or ""
            loc = item.get("location") or ""
            desc = item.get("description") or ""
            if not is_strictly_remote_job(
                title,
                loc,
                desc,
                trusted_remote_board=src_name in trusted_names,
            ):
                continue
            sig = (
                (item.get("company") or "").strip().lower(),
                title.strip().lower(),
                loc.strip().lower(),
            )
            if sig in seen_global:
                continue
            seen_global.add(sig)
            item["is_remote"] = True
            collected.append(item)
    return collected


async def collect_all_india_jobs(
    query: str,
    jsearch_key: str = "",
    openweb_jsearch_key: str = "",
    adzuna_app_id: str = "",
    adzuna_app_key: str = "",
    jooble_key: str = "",
    include_static_feeds: bool = True,
    include_openweb_portals: bool = True,
    source_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Concurrently collect and normalize India-only jobs across configured providers."""
    from app.modules.jobs.india_portals import (
        fetch_apprenticeship_india,
        fetch_cielhr_india,
        fetch_internshala_fresher,
        fetch_jora_india,
        fetch_michaelpage_india,
        fetch_ncs_india,
        fetch_placementindia_india,
        fetch_randstad_india,
        fetch_teamlease_india,
        fetch_timesjobs_fresher,
        fetch_unstop_fresher,
        fetch_vahan_india,
    )

    src_low = (source_filter or "").strip().lower()
    task_timeout = 24.0
    async with httpx.AsyncClient(timeout=22.0, follow_redirects=False) as client:
        if src_low == "sulekha":
            tasks = [fetch_sulekha_india(client, query, openweb_jsearch_key)]
        elif src_low in ("quikr", "quikrjobs"):
            tasks = [fetch_quikr_india(client, query, openweb_jsearch_key)]
        elif src_low in ("manpowergroup", "manpowergroup india", "manpowergroup services india"):
            tasks = [fetch_manpowergroup_india(client, query, openweb_jsearch_key)]
        elif src_low in ("jobhai", "job hai"):
            tasks = [fetch_jobhai_india(client, query, openweb_jsearch_key)]
        elif src_low in ("timesjobs", "timesjobs fresher", "timesjobs.com", "international timesjobs", "timesjobs global"):
            task_timeout = 55.0
            tasks = [fetch_timesjobs_fresher(client, query=query, india_only=False, max_pages_per_sweep=10)]
        elif src_low in ("unstop", "unstop jobs", "unstop internships"):
            task_timeout = 50.0
            tasks = [fetch_unstop_fresher(client, query=query, max_pages_per_type=12)]
        elif src_low in ("internshala", "internshala.com"):
            task_timeout = 55.0
            tasks = [fetch_internshala_fresher(client, query=query, max_pages_per_section=10)]
        elif src_low in ("apprenticeship", "apprenticeship india", "naps"):
            task_timeout = 50.0
            tasks = [fetch_apprenticeship_india(client, query)]
        elif src_low in ("placement", "placementindia", "placement india"):
            task_timeout = 55.0
            tasks = [fetch_placementindia_india(client, query)]
        elif src_low in ("michael page", "michael page india"):
            task_timeout = 55.0
            tasks = [fetch_michaelpage_india(client, query)]
        elif src_low in ("randstad", "randstad india", "randstand"):
            task_timeout = 50.0
            tasks = [fetch_randstad_india(client, query)]
        elif src_low in ("teamlease", "teamlease digital"):
            task_timeout = 55.0
            tasks = [fetch_teamlease_india(client, query)]
        elif src_low == "vahan":
            task_timeout = 50.0
            tasks = [fetch_vahan_india(client, query)]
        elif src_low in ("ciel", "ciel hr", "cielhr"):
            tasks = [fetch_cielhr_india(client, adzuna_app_id, adzuna_app_key, query=query)]
        elif src_low in ("ncs", "national career service"):
            tasks = [fetch_ncs_india(client, query)]
        elif src_low in ("jora", "jora india"):
            tasks = [fetch_jora_india(client, query)]
        elif src_low in ("adzuna", "adzuna india"):
            tasks = [fetch_adzuna_india(client, query, adzuna_app_id, adzuna_app_key)]
        elif src_low in ("jooble", "jooble india"):
            tasks = [fetch_jooble_india(client, query, jooble_key)]
        elif src_low in ("greenhouse", "greenhouse ats"):
            tasks = [fetch_greenhouse_india(client)]
        elif src_low in ("lever", "lever ats"):
            tasks = [fetch_lever_india(client)]
        elif src_low and src_low not in ("all", "all jobs", "all india", "all india portals", "india portals"):
            tasks = [fetch_jsearch_india(client, f"{query} {source_filter}".strip(), jsearch_key)]
        else:
            tasks = [
                fetch_india_remote_boards(client, query),
                fetch_jsearch_india(client, query, jsearch_key),
                fetch_adzuna_india(client, query, adzuna_app_id, adzuna_app_key),
                fetch_jooble_india(client, query, jooble_key),
            ]
            if include_static_feeds:
                task_timeout = 35.0
                tasks.extend(
                    [
                        fetch_greenhouse_india(client),
                        fetch_lever_india(client),
                        fetch_apprenticeship_india(client, query, max_pages=10),
                        fetch_placementindia_india(client, query, max_category_pages=20, max_detail_urls=80),
                        fetch_michaelpage_india(client, query, max_pages=15),
                        fetch_randstad_india(client, query, max_pages=10),
                        fetch_teamlease_india(client, query, max_sitemap_jobs=80, max_category_pages=25),
                        fetch_vahan_india(client, query, max_detail_jobs=60),
                        fetch_cielhr_india(client, adzuna_app_id, adzuna_app_key, query=query),
                        fetch_timesjobs_fresher(client, query=query, india_only=True, max_pages_per_sweep=2),
                        fetch_unstop_fresher(client, query=query, max_pages_per_type=3),
                        fetch_internshala_fresher(client, query=query, max_pages_per_section=2),
                    ]
                )
            if include_openweb_portals:
                tasks.extend(
                    [
                        fetch_sulekha_india(client, query, openweb_jsearch_key),
                        fetch_quikr_india(client, query, openweb_jsearch_key),
                        fetch_manpowergroup_india(client, query, openweb_jsearch_key),
                        fetch_jobhai_india(client, query, openweb_jsearch_key),
                    ]
                )
        results = await asyncio.gather(
            *[asyncio.wait_for(t, timeout=task_timeout) for t in tasks],
            return_exceptions=True,
        )

    collected: List[Dict[str, Any]] = []
    for batch in results:
        if isinstance(batch, list):
            collected.extend(batch)
    return collected


_INDIA_PORTAL_EXPORTS = frozenset(
    {
        "fetch_apprenticeship_india",
        "fetch_cielhr_india",
        "fetch_internshala_fresher",
        "fetch_jora_india",
        "fetch_michaelpage_india",
        "fetch_ncs_india",
        "fetch_placementindia_india",
        "fetch_randstad_india",
        "fetch_teamlease_india",
        "fetch_timesjobs_fresher",
        "fetch_unstop_fresher",
        "fetch_vahan_india",
    }
)


def __getattr__(name: str) -> Any:
    """Lazily re-export India portal fetchers to avoid circular import order issues."""
    if name in _INDIA_PORTAL_EXPORTS:
        from app.modules.jobs import india_portals

        return getattr(india_portals, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
