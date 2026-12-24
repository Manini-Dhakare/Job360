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
    "okta",
    "purestorage",
    "anaplan",
    "payoneer",
    "inmobi",
    "highradius",
    "pubmatic",
    "onetrust",
    "celonis",
    "five9",
    "fivetran",
    "hackerrank",
    "roblox",
    "netskope",
    "deliveroo",
    "appian",
    "glance",
    "anthropic",
    "commvault",
    "6sense",
    "conga",
    "flexport",
    "samsara",
    "knowbe4",
    "newrelic",
    "agoda",
    "bitgo",
    "fourkites",
    "jamf",
    "launchdarkly",
    "mixpanel",
    "project44",
    "recordedfuture",
    "roku",
    "chainguard",
    "dragos",
    "neo4j",
    "observeai",
    "adyen",
    "airbnb",
    "figma",
    "nix",
    "pingidentity",
    "bloomreach",
    "duolingo",
    "fastly",
    "hyperproof",
    "labelbox",
    "salesloft",
    "coupang",
    "nice",
    "smartsheet",
    "cloudsek",
    "cognite",
    "scopely",
    "jfrog",
    "chargepoint",
    "saucelabs",
    "contentstack",
    "blackduck",
    "appsflyer",
    "godaddy",
    "appdirect",
    "celigo",
    "scaleai",
)

LEVER_INDIA_BOARDS = (
    "meesho",
    "cred",
    "hevodata",
    "paytm",
    "coupa",
    "jumpcloud",
    "mindtickle",
    "fampay",
)

ASHBY_INDIA_BOARDS = (
    "sarvam",
    "aiprise",
    "commure",
    "secfix",
    "buildai",
    "build-ai",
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
    "tekion",
    "bureau",
    "airwallex",
    "clickhouse",
    "cognition",
    "elevenlabs",
    "harvey",
    "atlan",
    "temporal",
    "exa",
    "notion",
    "sardine",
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
    "PHONEPELIMITED",
    "Experian",
    "Eurofins",
    "AbbVie",
    "WesternDigital",
    "Ubisoft2",
    "Expeditors",
    "Veolia",
    "Wabtec",
    "SGS",
    "Swiggy",
    "Endava",
    "Grab",
    "MindTickle",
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
    "euronet",
)

# Verified enterprise Workday ATS boards ((host, tenant, site, company_name))
WORKDAY_INDIA_BOARDS: Tuple[Tuple[str, str, str, str], ...] = (
    ("salesforce.wd12.myworkdayjobs.com", "salesforce", "External_Career_Site", "Salesforce"),
    ("adobe.wd5.myworkdayjobs.com", "adobe", "external_experienced", "Adobe"),
    ("crowdstrike.wd5.myworkdayjobs.com", "crowdstrike", "crowdstrikecareers", "CrowdStrike"),
    ("nvidia.wd5.myworkdayjobs.com", "nvidia", "NVIDIAExternalCareerSite", "NVIDIA"),
    ("sec.wd3.myworkdayjobs.com", "sec", "Samsung_Careers", "Samsung"),
    ("wd1.myworkdaysite.com", "wf", "WellsFargoJobs", "Wells Fargo"),
    ("hitachi.wd1.myworkdayjobs.com", "hitachi", "hitachi", "Hitachi"),
    ("roche.wd3.myworkdayjobs.com", "roche", "roche-ext", "Roche"),
    ("broadridge.wd5.myworkdayjobs.com", "broadridge", "Careers", "Broadridge"),
    ("statestreet.wd1.myworkdayjobs.com", "statestreet", "Global", "State Street"),
    ("kyndryl.wd5.myworkdayjobs.com", "kyndryl", "KyndrylProfessionalCareers", "Kyndryl"),
    ("ringcentral.wd1.myworkdayjobs.com", "ringcentral", "RingCentral_Careers", "RingCentral"),
    ("amat.wd1.myworkdayjobs.com", "amat", "External", "Applied Materials"),
    ("bdx.wd1.myworkdayjobs.com", "bdx", "EXTERNAL_CAREER_SITE_INDIA", "BD"),
    ("abbott.wd5.myworkdayjobs.com", "abbott", "abbottcareers", "Abbott"),
    ("ag.wd3.myworkdayjobs.com", "ag", "Airbus", "Airbus"),
    ("alliancewd.wd3.myworkdayjobs.com", "alliancewd", "renault-group-careers", "Renault Group"),
    ("cerence.wd5.myworkdayjobs.com", "cerence", "Cerence", "Cerence"),
    ("cnx.wd1.myworkdayjobs.com", "cnx", "external_global", "Concentrix"),
    ("diageo.wd3.myworkdayjobs.com", "diageo", "Diageo_Careers", "Diageo"),
    ("duckcreek.wd1.myworkdayjobs.com", "duckcreek", "duckcreekcareers", "Duck Creek"),
    ("elanco.wd5.myworkdayjobs.com", "elanco", "External_Career", "Elanco"),
    ("equiniti.wd3.myworkdayjobs.com", "equiniti", "Opportunities", "Equiniti"),
    ("fil.wd3.myworkdayjobs.com", "fil", "001", "Fidelity International"),
    ("flextronics.wd1.myworkdayjobs.com", "flextronics", "Careers", "Flex"),
    ("icon.wd3.myworkdayjobs.com", "icon", "broadbean_external", "ICON"),
    ("jda.wd5.myworkdayjobs.com", "jda", "JDA_Careers", "Blue Yonder"),
    ("kbr.wd5.myworkdayjobs.com", "kbr", "KBR_Careers", "KBR"),
    ("kone.wd3.myworkdayjobs.com", "kone", "Careers", "KONE"),
    ("michelinhr.wd3.myworkdayjobs.com", "michelinhr", "Michelin", "Michelin"),
    ("motorolasolutions.wd5.myworkdayjobs.com", "motorolasolutions", "Careers", "Motorola Solutions"),
    ("rockwellautomation.wd1.myworkdayjobs.com", "rockwellautomation", "External_Rockwell_Automation", "Rockwell Automation"),
    ("slihrms.wd3.myworkdayjobs.com", "slihrms", "Careers", "SLI"),
    ("sunlife.wd3.myworkdayjobs.com", "sunlife", "Experienced-Jobs", "Sun Life"),
    ("taskus.wd1.myworkdayjobs.com", "taskus", "Careers", "TaskUs"),
    ("thales.wd3.myworkdayjobs.com", "thales", "Careers", "Thales"),
    ("trimble.wd1.myworkdayjobs.com", "trimble", "TrimbleCareers", "Trimble"),
    ("tsys.wd1.myworkdayjobs.com", "tsys", "TSYS", "TSYS"),
    ("vwr.wd1.myworkdayjobs.com", "vwr", "avantorJobs", "Avantor"),
    ("wk.wd3.myworkdayjobs.com", "wk", "External", "Wolters Kluwer"),
    ("wd1.myworkdaysite.com", "avnet", "External", "Avnet"),
    ("wd3.myworkdaysite.com", "bsigroup", "BSI_Careers", "BSI Group"),
    ("wd3.myworkdaysite.com", "mdlz", "External", "Mondelez"),
    ("wd5.myworkdaysite.com", "microchiphr", "External", "Microchip"),
    ("pfizer.wd1.myworkdayjobs.com", "pfizer", "PfizerCareers", "Pfizer"),
    ("novartis.wd3.myworkdayjobs.com", "novartis", "Novartis_Careers", "Novartis"),
    ("astrazeneca.wd3.myworkdayjobs.com", "astrazeneca", "Careers", "AstraZeneca"),
    ("iqvia.wd1.myworkdayjobs.com", "iqvia", "IQVIA", "IQVIA"),
    ("moodys.wd1.myworkdayjobs.com", "moodys", "MoodysJobs", "Moody's"),
    ("thomsonreuters.wd5.myworkdayjobs.com", "thomsonreuters", "External_Career_Site", "Thomson Reuters"),
    ("accenture.wd103.myworkdayjobs.com", "accenture", "AccentureCareers", "Accenture"),
    ("citi.wd5.myworkdayjobs.com", "citi", "2", "Citi"),
    ("jll.wd1.myworkdayjobs.com", "jll", "jllcareers", "JLL"),
    ("cisco.wd5.myworkdayjobs.com", "cisco", "Cisco_Careers", "Cisco"),
    ("db.wd3.myworkdayjobs.com", "db", "DBWebsite", "Deutsche Bank"),
    ("target.wd5.myworkdayjobs.com", "target", "targetcareers", "Target"),
    ("lowes.wd5.myworkdayjobs.com", "lowes", "LWS_External_CS", "Lowe's"),
    ("3m.wd1.myworkdayjobs.com", "3m", "Search", "3M"),
    ("pwc.wd3.myworkdayjobs.com", "pwc", "Global_Experienced_Careers", "PwC"),
    ("nike.wd1.myworkdayjobs.com", "nike", "nke", "Nike"),
    ("ms.wd5.myworkdayjobs.com", "ms", "External", "Morgan Stanley"),
    ("pg.wd5.myworkdayjobs.com", "pg", "1000", "P&G"),
    ("gilead.wd1.myworkdayjobs.com", "gilead", "gileadcareers", "Gilead"),
    ("shell.wd3.myworkdayjobs.com", "shell", "ShellCareers", "Shell"),
    ("expedia.wd108.myworkdayjobs.com", "expedia", "search", "Expedia"),
)

# Verified enterprise Oracle Cloud HCM ATS boards ((host, site_number, india_location_id, company_name))
ORACLE_HCM_INDIA_BOARDS: Tuple[Tuple[str, str, str, str], ...] = (
    ("eeho.fa.us2.oraclecloud.com", "CX_1", "300000000106947", "Oracle"),
    ("hdjq.fa.us2.oraclecloud.com", "CX_1", "300000000228786", "Emerson"),
    ("fa-ertb-saasfaprod1.fa.ocs.oraclecloud.com", "CX_1", "300000000433119", "Photon"),
    ("edox.fa.ap1.oraclecloud.com", "CX_33", "300000000361484", "SBI Card"),
    ("fa-evmm-saasfaprod1.fa.ocs.oraclecloud.com", "CX_2", "300000000471745", "Tata Teleservices"),
    ("egup.fa.us2.oraclecloud.com", "CX", "300000000269771", "Vertiv"),
    ("fa-ewji-saasfaprod1.fa.ocs.oraclecloud.com", "CX_1", "300000000467203", "eClerx"),
    ("ehpv.fa.em2.oraclecloud.com", "CX_1", "300000000273955", "DP World"),
    ("hcbt.fa.em2.oraclecloud.com", "CX", "300000000258248", "Kotak Mahindra Bank"),
    ("efds.fa.em5.oraclecloud.com", "CX_1", "300000000425349", "Ford"),
    ("jpmc.fa.oraclecloud.com", "CX_1001", "300000000289360", "JPMorgan Chase"),
)

# Verified enterprise Eightfold AI ATS boards ((host, domain, company_name))
EIGHTFOLD_INDIA_BOARDS: Tuple[Tuple[str, str, str], ...] = (
    ("hsbc.eightfold.ai", "hsbc.com", "HSBC"),
    ("explore.jobs.netflix.net", "netflix.com", "Netflix"),
)

# Verified enterprise Phenom People ATS boards ((widgets_url, lang, company_name))
PHENOM_INDIA_BOARDS: Tuple[Tuple[str, str, str], ...] = (
    ("https://careers.dhl.com/widgets", "en_global", "DHL"),
    ("https://jobs.thermofisher.com/widgets", "en_global", "Thermo Fisher"),
    ("https://careers.gehealthcare.com/widgets", "en_global", "GE HealthCare"),
    ("https://careers.abb/widgets", "en_global", "ABB"),
    ("https://jobs.danaher.com/widgets", "en_global", "Danaher"),
    ("https://jobs.gsk.com/widgets", "en_global", "GSK"),
    ("https://www.careers.philips.com/widgets", "en_global", "Philips"),
    ("https://careers.mars.com/widgets", "en_global", "Mars"),
    ("https://careers.lilly.com/widgets", "en_global", "Eli Lilly"),
    ("https://careers.geaerospace.com/widgets", "en_global", "GE Aerospace"),
    ("https://careers.hpe.com/widgets", "en_us", "HPE"),
    ("https://www.jobs.abbott/widgets", "en_us", "Abbott"),
    ("https://jobs.bechtel.com/widgets", "en_us", "Bechtel"),
    ("https://careers.tranetechnologies.com/widgets", "en_us", "Trane Technologies"),
    ("https://jobs.thecignagroup.com/widgets", "en_us", "Cigna"),
    ("https://careers.thalesgroup.com/widgets", "en_global", "Thales"),
    ("https://jobs.kuehne-nagel.com/widgets", "en_global", "Kuehne+Nagel"),
    ("https://careers.roche.com/widgets", "en_global", "Roche"),
    ("https://careers.allianz.com/widgets", "en_global", "Allianz"),
    ("https://careers.bakerhughes.com/widgets", "en_global", "Baker Hughes"),
    ("https://careers.rtx.com/widgets", "en_us", "RTX"),
)

# Verified enterprise SAP SuccessFactors CSB boards ((base_url, company_name))
SAP_SF_INDIA_BOARDS: Tuple[Tuple[str, str], ...] = (
    ("https://careers.ey.com", "EY"),
    ("https://careers.sunpharma.com", "Sun Pharma"),
    ("https://jobsearch.alstom.com", "Alstom"),
    ("https://careers.tatamotors.com", "Tata Motors"),
    ("https://jobs.zf.com", "ZF"),
    ("https://careers.capgemini.com", "Capgemini"),
    ("https://jobdetails.nestle.com", "Nestle"),
    ("https://jobs.volvogroup.com", "Volvo Group"),
    ("https://careers.lupin.com", "Lupin"),
    ("https://careers.cipla.com", "Cipla"),
    ("https://jobs.schaeffler.com", "Schaeffler"),
    ("https://jobs.mahindracareers.com", "Mahindra"),
    ("https://careers.asianpaints.com", "Asian Paints"),
    ("https://careers.bajajauto.com", "Bajaj Auto"),
    ("https://careers.nomura.com", "Nomura"),
    ("https://jobs.exxonmobil.com", "ExxonMobil"),
    ("https://jobs.bunge.com", "Bunge"),
    ("https://careers.reckitt.com", "Reckitt"),
    ("https://jobs.dana.com", "Dana"),
    ("https://jobs.halliburton.com", "Halliburton"),
    ("https://careers.swissre.com", "Swiss Re"),
    ("https://careers.mastek.com", "Mastek"),
    ("https://careers.anz.com", "ANZ"),
    ("https://jobs.atos.net", "Atos"),
    ("https://jobs.vitesco-technologies.com", "Vitesco"),
    ("https://jobs.lear.com", "Lear"),
    ("https://careers.clariant.com", "Clariant"),
    ("https://careers.tatapower.com", "Tata Power"),
    ("https://jobs.dsv.com", "DSV"),
    ("https://jobs.bostonscientific.com", "Boston Scientific"),
    ("https://careers.wartsila.com", "Wartsila"),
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
    page: int = 1,
    num_pages: int = 5,
    foundit_only: bool = False,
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
                "page": str(max(1, page)),
                "num_pages": str(max(1, min(20, num_pages))),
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
        for j in jobs_list:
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
            apply_url = j.get("job_apply_link") or j.get("job_google_link") or ""

            if foundit_only:
                is_foundit = "foundit" in publisher.lower() or "foundit.in" in apply_url.lower()
                if not is_foundit:
                    for opt in j.get("apply_options") or []:
                        if not isinstance(opt, dict):
                            continue
                        opt_pub = (opt.get("publisher") or "").lower()
                        opt_link = opt.get("apply_link") or ""
                        if "foundit" in opt_pub or "foundit.in" in opt_link.lower():
                            is_foundit = True
                            apply_url = opt_link or apply_url
                            break
                if not is_foundit:
                    continue
                publisher = "Foundit"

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
                    "source_url": apply_url or "https://www.foundit.in",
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
        use_country_filter = True
        for page in range(max_pages):
            offset = page * 100
            params: Dict[str, Any] = {"limit": 100, "offset": offset}
            if use_country_filter:
                params["country"] = "in"
            resp = await client.get(
                f"https://api.smartrecruiters.com/v1/companies/{company_slug}/postings",
                params=params,
            )
            if resp.status_code != 200:
                break
            data = resp.json()
            postings = data.get("content", [])
            if page == 0 and use_country_filter and (not isinstance(postings, list) or not postings):
                # Some tenants (e.g. WNSGlobalServices, ServiceNow) omit country index metadata — fall back to unfiltered
                use_country_filter = False
                resp = await client.get(
                    f"https://api.smartrecruiters.com/v1/companies/{company_slug}/postings",
                    params={"limit": 100, "offset": 0},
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


async def _fetch_single_workday_board(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    host: str,
    tenant: str,
    site: str,
    company_name: str,
    max_pages: int = 100,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    api_url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    try:
        async with sem:
            for page in range(max_pages):
                offset = page * 20
                resp = await client.post(
                    api_url,
                    json={"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": "India"},
                    headers=headers,
                    timeout=20.0,
                )
                if resp.status_code != 200:
                    break
                data = resp.json() or {}
                postings = data.get("jobPostings") or []
                if not isinstance(postings, list) or not postings:
                    break
                total = int(data.get("total") or 0)
                for j in postings:
                    title = strip_html(j.get("title") or "")
                    if not title:
                        continue
                    loc_text = (j.get("locationsText") or "").strip()
                    ext_path = (j.get("externalPath") or "").strip()
                    # Many Workday boards display "2 Locations" in locationsText while putting the city in externalPath
                    path_loc = ""
                    if ext_path.startswith("/job/"):
                        seg = ext_path[5:].split("/")[0].replace("---", ", ").replace("--", ", ").replace("-", " ")
                        path_loc = seg
                    loc_candidate = path_loc if (not loc_text or "location" in loc_text.lower()) and path_loc else (loc_text or path_loc)
                    if not is_india_job(loc_candidate, title, path_loc):
                        continue

                    if "myworkdaysite.com" in host:
                        job_url = f"https://{host}/en-US/recruiting/{tenant}/{site}{ext_path}"
                    else:
                        job_url = f"https://{host}/en-US/{site}{ext_path}"
                    posted_raw = j.get("postedOn") or ""
                    norm_loc = _normalize_location(loc_candidate)
                    items.append(
                        {
                            "company": company_name,
                            "domain": "",
                            "source_name": "Workday ATS",
                            "source_type": "FEED",
                            "title": title[:180],
                            "location": norm_loc,
                            "is_remote": "remote" in f"{title} {norm_loc} {path_loc}".lower(),
                            "salary_min": None,
                            "salary_max": None,
                            "source_url": job_url,
                            "description": f"{title} at {company_name} ({norm_loc}) — sourced from Workday ATS.",
                            "posted_at": parse_posted_at(posted_raw),
                        }
                    )
                if offset + len(postings) >= total or len(postings) < 20 or len(items) >= 2000:
                    break
    except Exception as exc:
        logger.debug(f"Workday board {tenant}/{site} skipped: {exc}")
    return items[:2000]


async def fetch_workday_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public enterprise Workday career portals."""
    sem = asyncio.Semaphore(2)
    batches = await asyncio.gather(
        *[_fetch_single_workday_board(client, sem, h, t, s, c) for h, t, s, c in WORKDAY_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_oracle_hcm_board(
    client: httpx.AsyncClient,
    host: str,
    site: str,
    india_location_id: str,
    company_name: str,
    max_pages: int = 35,
    page_size: int = 200,
    max_items: int = 6000,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    api_url = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
    headers = {"Accept": "application/json"}
    try:
        offset = 0
        for _ in range(max_pages):
            if india_location_id:
                finder = f"findReqs;siteNumber={site},facetsList=LOCATIONS,limit={page_size},offset={offset},locationId={india_location_id}"
            else:
                finder = f"findReqs;siteNumber={site},facetsList=LOCATIONS,limit={page_size},offset={offset},keyword=India"
            resp = await client.get(
                api_url,
                params={
                    "onlyData": "true",
                    "expand": "requisitionList.secondaryLocations",
                    "finder": finder,
                },
                headers=headers,
                timeout=30.0,
            )
            if resp.status_code != 200:
                break
            top_items = (resp.json() or {}).get("items") or []
            if not top_items:
                break
            first = top_items[0]
            total = int(first.get("TotalJobsCount") or 0)
            reqs = first.get("requisitionList") or []
            if not isinstance(reqs, list) or not reqs:
                break
            for j in reqs:
                req_id = str(j.get("Id") or "").strip()
                title = strip_html(j.get("Title") or "")
                if not title:
                    continue
                primary_country = (j.get("PrimaryLocationCountry") or "").strip().upper()
                primary_loc = (j.get("PrimaryLocation") or "").strip()
                sec_locs = [
                    sl
                    for sl in (j.get("secondaryLocations") or [])
                    if isinstance(sl, dict)
                ]
                sec_in = [
                    (sl.get("Name") or "").strip()
                    for sl in sec_locs
                    if (sl.get("CountryCode") or "").strip().upper() == "IN" and (sl.get("Name") or "").strip()
                ]
                if primary_country == "IN" or is_india_job(primary_loc, title, ""):
                    loc_str = primary_loc or (sec_in[0] if sec_in else "India")
                elif sec_in:
                    loc_str = sec_in[0]
                else:
                    continue
                workplace = f"{j.get('WorkplaceType') or ''} {j.get('WorkplaceTypeCode') or ''}".lower()
                raw_desc = strip_html(j.get("ShortDescriptionStr") or "")
                norm_loc = _normalize_location(loc_str)
                desc = raw_desc or f"{title} at {company_name} ({norm_loc}) — sourced from Oracle Cloud HCM ATS."
                job_url = (
                    f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{req_id}"
                    if req_id
                    else f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}"
                )
                items.append(
                    {
                        "company": company_name,
                        "domain": "",
                        "source_name": "Oracle Cloud HCM ATS",
                        "source_type": "FEED",
                        "title": title[:180],
                        "location": norm_loc,
                        "is_remote": "remote" in f"{title} {norm_loc} {workplace}".lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": job_url,
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("PostedDate")),
                    }
                )
            # Oracle HCM occasionally returns page_size - 1 items (e.g. 199 at limit=200), so advance by len(reqs)
            offset += len(reqs)
            if (total and offset >= total) or len(items) >= max_items:
                break
    except Exception as exc:
        logger.debug(f"Oracle HCM board {company_name} ({host}) skipped: {exc}")
    return items[:max_items]


async def fetch_oracle_hcm_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public enterprise Oracle Cloud HCM career portals."""
    batches = await asyncio.gather(
        *[_fetch_single_oracle_hcm_board(client, h, s, lid, c) for h, s, lid, c in ORACLE_HCM_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_eightfold_board(
    client: httpx.AsyncClient,
    host: str,
    domain: str,
    company_name: str,
    max_pages: int = 30,
    page_size: int = 10,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    api_url = f"https://{host}/api/apply/v2/jobs"
    headers = {"Accept": "application/json"}
    try:
        start = 0
        for _ in range(max_pages):
            resp = await client.get(
                api_url,
                params={"domain": domain, "location": "India", "num": page_size, "start": start},
                headers=headers,
                timeout=20.0,
            )
            if resp.status_code != 200:
                break
            data = resp.json() or {}
            total = int(data.get("count") or 0)
            positions = data.get("positions") or []
            if not isinstance(positions, list) or not positions:
                break
            for j in positions:
                if not isinstance(j, dict):
                    continue
                title = strip_html(j.get("name") or j.get("posting_name") or "")
                if not title:
                    continue
                loc_str = (j.get("location") or "").strip()
                if not loc_str and isinstance(j.get("locations"), list) and j["locations"]:
                    loc_str = str(j["locations"][0]).strip()
                if not is_india_job(loc_str, title, ""):
                    continue
                work_opt = (j.get("work_location_option") or "").lower()
                norm_loc = _normalize_location(loc_str)
                desc = strip_html(j.get("job_description") or "") or f"{title} at {company_name} ({norm_loc}) — sourced from Eightfold ATS."
                posted_raw = j.get("t_create") or j.get("t_update")
                job_url = (j.get("canonicalPositionUrl") or f"https://{host}/careers").strip()
                items.append(
                    {
                        "company": company_name,
                        "domain": domain,
                        "source_name": "Eightfold ATS",
                        "source_type": "FEED",
                        "title": title[:180],
                        "location": norm_loc,
                        "is_remote": "remote" in f"{title} {norm_loc} {work_opt}".lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": job_url,
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(posted_raw),
                    }
                )
            start += len(positions)
            if (total and start >= total) or len(items) >= 1000:
                break
    except Exception as exc:
        logger.debug(f"Eightfold board {company_name} ({host}) skipped: {exc}")
    return items[:1000]


async def fetch_eightfold_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public enterprise Eightfold AI career portals."""
    batches = await asyncio.gather(
        *[_fetch_single_eightfold_board(client, h, d, c) for h, d, c in EIGHTFOLD_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def fetch_amazon_india(client: httpx.AsyncClient, max_items: int = 3000) -> List[Dict[str, Any]]:
    """Fetch India-based roles from Amazon's public iCIMS-backed jobs JSON API."""
    items: List[Dict[str, Any]] = []
    page_size = 100
    try:
        offset = 0
        while offset < max_items:
            resp = await client.get(
                "https://www.amazon.jobs/en/search.json",
                params={"country": "IND", "result_limit": page_size, "offset": offset},
                headers={"Accept": "application/json"},
                timeout=20.0,
            )
            if resp.status_code != 200:
                break
            data = resp.json() or {}
            total = int(data.get("hits") or 0)
            jobs = data.get("jobs") or []
            if not isinstance(jobs, list) or not jobs:
                break
            for j in jobs:
                title = strip_html(j.get("title") or "")
                if not title:
                    continue
                loc_raw = (j.get("normalized_location") or j.get("city") or "India").strip()
                if loc_raw.endswith(", IND"):
                    loc_raw = f"{loc_raw[:-5]}, India"
                norm_loc = _normalize_location(loc_raw)
                desc_parts = [
                    strip_html(j.get("description") or ""),
                    strip_html(j.get("basic_qualifications") or ""),
                    strip_html(j.get("preferred_qualifications") or ""),
                ]
                desc = "\n\n".join(p for p in desc_parts if p) or f"{title} at Amazon ({norm_loc})."
                posted_str = (j.get("posted_date") or "").strip()
                posted_at = datetime.utcnow()
                if posted_str:
                    try:
                        posted_at = datetime.strptime(posted_str, "%B %d, %Y")
                    except ValueError:
                        posted_at = parse_posted_at(posted_str)
                job_path = (j.get("job_path") or "").strip()
                job_url = f"https://www.amazon.jobs{job_path}" if job_path.startswith("/") else "https://www.amazon.jobs/en/locations/india"
                items.append(
                    {
                        "company": (j.get("company_name") or "Amazon").strip() or "Amazon",
                        "domain": "amazon.jobs",
                        "source_name": "Amazon iCIMS ATS",
                        "source_type": "FEED",
                        "title": title[:180],
                        "location": norm_loc,
                        "is_remote": "virtual" in f"{title} {norm_loc}".lower() or "remote" in f"{title} {norm_loc}".lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": job_url,
                        "description": desc[:3500],
                        "posted_at": posted_at,
                    }
                )
            offset += len(jobs)
            if (total and offset >= total) or len(jobs) < page_size:
                break
    except Exception as exc:
        logger.debug(f"Amazon India ATS fetch skipped: {exc}")
    return items[:max_items]


async def _fetch_single_phenom_board(
    client: httpx.AsyncClient,
    widgets_url: str,
    lang: str,
    company_name: str,
    max_items: int = 2000,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    page_size = 100
    try:
        offset = 0
        while offset < max_items:
            payload = {
                "lang": lang,
                "deviceType": "desktop",
                "country": "global",
                "pageName": "search-results",
                "ddoKey": "refineSearch",
                "sortBy": "",
                "subsearch": "",
                "from": offset,
                "jobs": True,
                "counts": False,
                "all_fields": ["country"],
                "size": page_size,
                "selected_fields": {"country": ["India"]},
            }
            resp = await client.post(
                widgets_url,
                json=payload,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                timeout=20.0,
            )
            if resp.status_code != 200:
                break
            rs = (resp.json() or {}).get("refineSearch") or {}
            total = int(rs.get("totalHits") or 0)
            jobs = (rs.get("data") or {}).get("jobs") or []
            if not isinstance(jobs, list) or not jobs:
                break
            for j in jobs:
                if not isinstance(j, dict):
                    continue
                title = strip_html(j.get("title") or "")
                if not title:
                    continue
                loc_str = (j.get("location") or j.get("cityStateCountry") or "").strip()
                if not loc_str:
                    loc_str = ", ".join(p for p in (j.get("city") or "", j.get("state") or "", "India") if p)
                if not is_india_job(loc_str, title, ""):
                    continue
                norm_loc = _normalize_location(loc_str)
                skills = j.get("ml_skills") or []
                teaser = strip_html(j.get("descriptionTeaser") or "")
                desc = teaser or f"{title} at {company_name} ({norm_loc}) — sourced from Phenom ATS."
                if isinstance(skills, list) and skills:
                    desc = f"{desc}\n\nSkills: {', '.join(str(s) for s in skills[:25])}"
                job_url = (j.get("applyUrl") or widgets_url.replace("/widgets", "")).strip()
                items.append(
                    {
                        "company": company_name,
                        "domain": "",
                        "source_name": "Phenom ATS",
                        "source_type": "FEED",
                        "title": title[:180],
                        "location": norm_loc,
                        "is_remote": "remote" in f"{title} {norm_loc}".lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": job_url,
                        "description": desc[:3500],
                        "posted_at": parse_posted_at(j.get("postedDate") or j.get("dateCreated")),
                    }
                )
            offset += len(jobs)
            if (total and offset >= total) or len(jobs) < page_size:
                break
    except Exception as exc:
        logger.debug(f"Phenom board {company_name} skipped: {exc}")
    return items[:max_items]


async def fetch_phenom_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public enterprise Phenom People career portals."""
    batches = await asyncio.gather(
        *[_fetch_single_phenom_board(client, u, l, c) for u, l, c in PHENOM_INDIA_BOARDS],
        return_exceptions=True,
    )
    items: List[Dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            items.extend(batch)
    return items


async def _fetch_single_sap_sf_board(
    client: httpx.AsyncClient,
    base_url: str,
    company_name: str,
    max_pages: int = 180,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    sem_url = f"{base_url.rstrip('/')}/tile-search-results/"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        for page in range(max_pages):
            startrow = page * 25
            resp = await client.get(
                sem_url,
                params={"q": "", "locationsearch": "India", "startrow": startrow},
                headers=headers,
                timeout=20.0,
            )
            if resp.status_code != 200:
                break
            body = resp.text or ""
            tiles = body.split('<li class="job-tile')[1:]
            if not tiles:
                break
            new_on_page = 0
            for tile in tiles:
                url_m = re.search(r'data-url="([^"]+)"', tile)
                title_m = re.search(r'class="jobTitle-link[^"]*"[^>]*>(.*?)</a>', tile, re.I | re.S)
                if not url_m or not title_m:
                    continue
                rel_url = html.unescape(url_m.group(1)).strip()
                full_url = rel_url if rel_url.startswith("http") else f"{base_url.rstrip('/')}{rel_url}"
                if full_url in seen_urls:
                    continue
                seen_urls.add(full_url)
                title = strip_html(title_m.group(1))
                if not title:
                    continue
                # Extract city hint from tile location or URL slug when available
                loc_str = "India"
                loc_m = re.search(r'class="[^"]*jobLocation[^"]*"[^>]*>(.*?)</span>', tile, re.I | re.S)
                if loc_m:
                    cand = strip_html(loc_m.group(1))
                    if cand and is_india_job(cand, title, ""):
                        loc_str = cand
                if loc_str == "India":
                    seg_m = re.search(r"/job/([^/]+)/", rel_url)
                    if seg_m:
                        first_tok = seg_m.group(1).split("-")[0].replace("_", " ").strip()
                        if first_tok and is_india_job(first_tok, title, ""):
                            loc_str = first_tok
                norm_loc = _normalize_location(loc_str)
                items.append(
                    {
                        "company": company_name,
                        "domain": "",
                        "source_name": "SAP SuccessFactors ATS",
                        "source_type": "FEED",
                        "title": title[:180],
                        "location": norm_loc,
                        "is_remote": "remote" in f"{title} {norm_loc}".lower(),
                        "salary_min": None,
                        "salary_max": None,
                        "source_url": full_url,
                        "description": f"{title} at {company_name} ({norm_loc}) — sourced from SAP SuccessFactors ATS.",
                        "posted_at": datetime.utcnow(),
                    }
                )
                new_on_page += 1
            if new_on_page == 0 or len(tiles) < 25:
                break
    except Exception as exc:
        logger.debug(f"SAP SF board {company_name} ({base_url}) skipped: {exc}")
    return items


async def fetch_sap_sf_india(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    """Fetch India-based roles from public enterprise SAP SuccessFactors CSB portals."""
    batches = await asyncio.gather(
        *[_fetch_single_sap_sf_board(client, u, c) for u, c in SAP_SF_INDIA_BOARDS],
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
    """Concurrently collect India-only jobs exclusively from all direct ATS boards (339 boards, free)."""
    if not include_static_boards:
        return []
    labeled_tasks: List[Tuple[str, Any]] = []
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        labeled_tasks = [
            ("AmazonICIMS", fetch_amazon_india(client)),
            ("SAP_SF", fetch_sap_sf_india(client)),
            ("Phenom", fetch_phenom_india(client)),
            ("OracleHCM", fetch_oracle_hcm_india(client)),
            ("Eightfold", fetch_eightfold_india(client)),
            ("Workday", fetch_workday_india(client)),
            ("Greenhouse", fetch_greenhouse_india(client)),
            ("Lever", fetch_lever_india(client)),
            ("Ashby", fetch_ashby_india(client)),
            ("SmartRecruiters", fetch_smartrecruiters_india(client)),
            ("Workable", fetch_workable_india(client)),
            ("ATS_URLs", fetch_ats_boards_india(client)),
        ]
        results = await asyncio.gather(*(t for _, t in labeled_tasks), return_exceptions=True)

    collected: List[Dict[str, Any]] = []
    breakdown: Dict[str, int] = {}
    for (label, _), batch in zip(labeled_tasks, results):
        if isinstance(batch, list):
            breakdown[label] = len(batch)
            collected.extend(batch)
        else:
            breakdown[label] = -1
            logger.warning(f"ATS board task {label} failed: {batch}")
    logger.info(f"ATS-only sync fetched: {breakdown} (total={len(collected)})")
    return collected
