"""Dedicated Live India Job Portal Fetchers (Direct Public APIs, Sitemaps, JSON-LD & HTML)."""
import asyncio
import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

try:
    from defusedxml import ElementTree as ET  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    import xml.etree.ElementTree as ET

import httpx
import lxml.html as lxml_html  # type: ignore[import-untyped]

from app.core.logging import logger
from app.modules.jobs.aggregators import (
    NON_INDIA_MARKERS,
    _contains_word_or_phrase,
    _normalize_location,
    _safe_job_url,
    extract_required_yoe,
    parse_posted_at,
    strip_html,
)

BROWSER_HEADERS: Dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
}

_LD_JSON_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_SITEMAP_LOC_RE = re.compile(r"<loc>\s*(.*?)\s*</loc>", re.IGNORECASE)


async def _safe_get(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
) -> Optional[httpx.Response]:
    """Perform a resilient GET request respecting mock transports and redirects."""
    req_headers = {**BROWSER_HEADERS, **(headers or {})}
    try:
        return await client.get(url, params=params, headers=req_headers, follow_redirects=True)
    except TypeError:
        try:
            return await client.get(url, params=params, headers=req_headers)
        except Exception:
            return None
    except Exception:
        return None


def _format_india_location(raw_location: Any, default: str = "India") -> Optional[str]:
    """Normalize an India portal location and drop explicit non-India countries."""
    clean = re.sub(r"\s+", " ", str(raw_location or "")).strip(" ,-\t\r\n")
    if not clean:
        return default
    low = clean.lower()
    if "india" not in low and _contains_word_or_phrase(low, NON_INDIA_MARKERS):
        return None
    if any(
        non_in in low
        for non_in in (
            "dubai",
            "uae",
            "united arab emirates",
            "abu dhabi",
            "sharjah",
            "saudi arabia",
            "riyadh",
            "qatar",
            "doha",
            "oman",
            "kuwait",
            "bahrain",
            "singapore",
            "malaysia",
            "australia",
        )
    ) and "india" not in low:
        return None
    normalized = _normalize_location(clean)
    if "india" not in normalized.lower():
        normalized = f"{normalized}, India"
    return normalized[:255]


def _parse_inr_salary_bounds(text: str) -> Tuple[Optional[float], Optional[float]]:
    """Extract annualized or monthly numeric INR bounds from Indian job text."""
    raw = (text or "").replace(",", "").strip()
    if not raw:
        return None, None
    # e.g. "5.0 Lac/Yr", "3 - 6 LPA", "3.5 - 7 Lakhs"
    lac_m = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(\d+(?:\.\d+)?))?\s*(?:lac|lakh|lakhs|lpa)\b",
        raw,
        re.IGNORECASE,
    )
    if lac_m:
        low = float(lac_m.group(1)) * 100000
        high = float(lac_m.group(2)) * 100000 if lac_m.group(2) else low
        return round(low, 2), round(high, 2)

    # e.g. "₹23k - ₹30k"
    k_m = re.search(
        r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*k\s*(?:[-–to]+\s*(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*k)?",
        raw,
        re.IGNORECASE,
    )
    if k_m and "k" in raw.lower():
        low = float(k_m.group(1)) * 1000
        high = float(k_m.group(2)) * 1000 if k_m.group(2) else low
        return round(low, 2), round(high, 2)

    # e.g. "INR2,250,000 - INR2,750,000 per year" or "₹15000 - ₹25000"
    num_m = re.search(
        r"(?:inr|rs\.?|₹)\s*(\d{4,9}(?:\.\d+)?)(?:\s*[-–to]+\s*(?:inr|rs\.?|₹)?\s*(\d{4,9}(?:\.\d+)?))?",
        raw,
        re.IGNORECASE,
    )
    if num_m:
        low = float(num_m.group(1))
        high = float(num_m.group(2)) if num_m.group(2) else low
        return round(low, 2), round(high, 2)
    return None, None


def extract_jsonld_jobpostings(html_text: str) -> List[Dict[str, Any]]:
    """Extract schema.org JobPosting JSON-LD dicts from an HTML document."""
    found: List[Dict[str, Any]] = []
    for match in _LD_JSON_RE.finditer(html_text or ""):
        raw = match.group(1).strip()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except Exception:
            continue
        queue = payload if isinstance(payload, list) else [payload]
        for obj in queue:
            if not isinstance(obj, dict):
                continue
            if "@graph" in obj and isinstance(obj["@graph"], list):
                queue.extend(x for x in obj["@graph"] if isinstance(x, dict))
                continue
            raw_type = obj.get("@type")
            types = raw_type if isinstance(raw_type, list) else [raw_type]
            if any(str(t).lower() == "jobposting" for t in types if t):
                found.append(obj)
    return found


def _jsonld_location(jp: Dict[str, Any]) -> str:
    loc_obj = jp.get("jobLocation")
    if isinstance(loc_obj, list) and loc_obj:
        loc_obj = loc_obj[0]
    if isinstance(loc_obj, dict):
        addr = loc_obj.get("address")
        if isinstance(addr, dict):
            parts = [
                str(addr.get(k) or "").strip()
                for k in ("streetAddress", "addressLocality", "addressRegion")
            ]
            joined = ", ".join(p for p in parts if p and p.lower() != "none")
            if joined:
                return joined
        elif isinstance(addr, str) and addr.strip():
            return addr.strip()
        name = str(loc_obj.get("name") or "").strip()
        if name:
            return name
    return ""


def _jsonld_salary(jp: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    base = jp.get("baseSalary")
    if not isinstance(base, dict):
        return None, None
    val = base.get("value")
    if isinstance(val, dict):
        smin = val.get("minValue") or val.get("value")
        smax = val.get("maxValue") or smin
        try:
            return (float(smin) if smin is not None else None, float(smax) if smax is not None else None)
        except (TypeError, ValueError):
            return None, None
    try:
        num = float(val) if val is not None else None
        return num, num
    except (TypeError, ValueError):
        return None, None


def _build_entry(
    *,
    company: str,
    domain: str,
    source_name: str,
    source_type: str,
    title: str,
    location: str,
    description: str,
    source_url: str,
    fallback_url: str,
    posted_at: Any = None,
    min_yoe: Optional[int] = None,
    salary_min: Optional[float] = None,
    salary_max: Optional[float] = None,
    is_remote: Optional[bool] = None,
) -> Dict[str, Any]:
    clean_title = re.sub(r"\s+", " ", strip_html(title) or "").strip()[:255]
    clean_comp = re.sub(r"\s+", " ", strip_html(company) or "Company").strip()[:255] or "Company"
    clean_desc = strip_html(description or clean_title) or clean_title
    remote_flag = (
        bool(is_remote)
        if is_remote is not None
        else ("remote" in f"{clean_title} {location}".lower() or "work from home" in clean_title.lower())
    )
    yoe_val = (
        int(min_yoe)
        if min_yoe is not None
        else extract_required_yoe(clean_title, clean_desc)
    )
    return {
        "company": clean_comp,
        "domain": domain,
        "source_name": source_name,
        "source_type": source_type,
        "title": clean_title,
        "location": location[:255],
        "is_remote": remote_flag,
        "min_yoe": max(0, yoe_val),
        "salary_min": salary_min,
        "salary_max": salary_max,
        "source_url": _safe_job_url(source_url, fallback_url),
        "description": clean_desc,
        "posted_at": posted_at if isinstance(posted_at, datetime) else parse_posted_at(posted_at),
    }


def _dedup_entries(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    deduped: List[Dict[str, Any]] = []
    seen_sigs: set[Tuple[str, str, str]] = set()
    for it in items:
        title = (it.get("title") or "").strip().lower()
        comp = (it.get("company") or "").strip().lower()
        loc = (it.get("location") or "").strip().lower()
        if not title:
            continue
        sig = (comp, title, loc)
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        deduped.append(it)
    return deduped


def _matches_optional_query(query: str, title: str, company: str, desc: str) -> bool:
    q = (query or "").strip().lower()
    if not q or q in (
        "jobs",
        "software engineer",
        "all",
        "india",
        "non it",
        "non-it",
        "non it jobs",
    ):
        return True
    portal_noise = (
        "placement",
        "placementindia",
        "placement india",
        "apprenticeship",
        "randstad",
        "teamlease",
        "michael page",
        "ciel",
        "vahan",
        "ncs",
        "jora",
    )
    if any(tok == q for tok in portal_noise):
        return True
    blob = f"{title} {company} {desc}".lower()
    return all(part in blob for part in q.split() if len(part) >= 2)


async def fetch_apprenticeship_india(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 60,
) -> List[Dict[str, Any]]:
    """Fetch live apprenticeship opportunities via Apprenticeship India public JSON API (74k+ total)."""
    items: List[Dict[str, Any]] = []
    q_clean = (query or "").strip()
    pass_search = (
        q_clean
        if q_clean and q_clean.lower() not in ("jobs", "software engineer", "apprenticeship", "apprenticeship india")
        else ""
    )

    first_params: Dict[str, Any] = {"page": 1, "page_size": 50}
    if pass_search:
        first_params["search"] = pass_search
    first_resp = await _safe_get(
        client,
        "https://api.apprenticeshipindia.gov.in/opportunities/search",
        params=first_params,
        headers={"Accept": "application/json"},
    )
    if not first_resp or first_resp.status_code != 200:
        return []
    try:
        first_payload = first_resp.json()
    except Exception:
        return []

    pages_data: List[List[Dict[str, Any]]] = [first_payload.get("data") or []]
    meta = first_payload.get("meta") or {}
    last_page = min(max_pages, int(meta.get("last_page") or 1))
    sem = asyncio.Semaphore(20)

    async def _get_page(p: int) -> List[Dict[str, Any]]:
        async with sem:
            params: Dict[str, Any] = {"page": p, "page_size": 50}
            if pass_search:
                params["search"] = pass_search
            resp = await _safe_get(
                client,
                "https://api.apprenticeshipindia.gov.in/opportunities/search",
                params=params,
                headers={"Accept": "application/json"},
            )
            if not resp or resp.status_code != 200:
                return []
            try:
                return resp.json().get("data") or []
            except Exception:
                return []

    if last_page > 1:
        rest = await asyncio.gather(*(_get_page(p) for p in range(2, last_page + 1)))
        pages_data.extend(rest)

    for rows in pages_data:
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = (row.get("name") or "").strip()
            if not title:
                continue
            est = row.get("establishment") or {}
            company = (est.get("establishment_name") or "NAPS Establishment").strip()
            locs = row.get("locations") or []
            loc_str = "India"
            if isinstance(locs, list) and locs and isinstance(locs[0], dict):
                loc_obj = locs[0]
                addr = loc_obj.get("address") or {}
                city = (addr.get("city") or "").strip()
                district = ((addr.get("district") or {}).get("name") or "").strip() if isinstance(addr.get("district"), dict) else ""
                state = ((addr.get("state") or {}).get("name") or "").strip() if isinstance(addr.get("state"), dict) else ""
                loc_name = (loc_obj.get("location_name") or "").strip()
                parts = [p for p in dict.fromkeys([city or district or loc_name, state, "India"]) if p]
                if parts:
                    loc_str = ", ".join(parts)
            loc_norm = _format_india_location(loc_str, "India")
            if not loc_norm:
                continue

            course_name = ((row.get("course") or {}).get("name") or "").strip() if isinstance(row.get("course"), dict) else ""
            short_desc = (row.get("short_description") or "").strip()
            naps = "NAPS Benefit: Yes" if row.get("naps_benefit") else "NAPS Benefit: No"
            desc = " | ".join(p for p in (short_desc, f"Course: {course_name}" if course_name else "", naps) if p)
            if not _matches_optional_query(query, title, company, desc):
                continue
            try:
                s_min = float(row["stipend_from"]) if row.get("stipend_from") is not None else None
                s_max = float(row["stipend_upto"]) if row.get("stipend_upto") is not None else s_min
            except (TypeError, ValueError):
                s_min, s_max = None, None

            items.append(
                _build_entry(
                    company=company,
                    domain="apprenticeshipindia.gov.in",
                    source_name="Apprenticeship India",
                    source_type="API",
                    title=title,
                    location=loc_norm,
                    description=desc,
                    source_url="https://www.apprenticeshipindia.gov.in/apprenticeship/opportunity",
                    fallback_url="https://www.apprenticeshipindia.gov.in/apprenticeship/opportunity",
                    posted_at=row.get("updated_at") or row.get("created_at"),
                    min_yoe=0,
                    salary_min=s_min,
                    salary_max=s_max,
                    is_remote=False,
                )
            )
    return _dedup_entries(items)


def _parse_placementindia_cards(html_text: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not html_text:
        return items
    try:
        doc = lxml_html.fromstring(html_text)
    except Exception:
        return items

    for card in doc.xpath('//div[contains(@class, "sjc-iteam")]'):
        title_els = card.xpath('.//a[contains(@class, "job-name")]//h3 | .//h3')
        title = title_els[0].text_content().strip() if title_els else ""
        if not title:
            continue
        link_els = card.xpath('.//a[contains(@class, "job-name")]/@href')
        job_url = (link_els[0] if link_els else card.get("data-url") or "").strip()
        if job_url.startswith("/"):
            job_url = urljoin("https://www.placementindia.com", job_url)
        comp_els = card.xpath('.//p[contains(@class, "job-cname")]')
        company = comp_els[0].text_content().strip() if comp_els else "Employer via Placement India"

        yoe_text = ""
        sal_text = ""
        loc_text = ""
        for li in card.xpath('.//ul[contains(@class, "sjci-need")]/li'):
            txt = re.sub(r"\s+", " ", li.text_content()).strip()
            srcs = " ".join(li.xpath(".//img/@src")).lower()
            if "icon_location" in srcs:
                loc_text = txt
            elif "rupee" in srcs or re.search(r"\blacs?\b|\blakh|\blpa\b|₹|\brs\.?", txt, re.I):
                sal_text = txt
            elif "icon_exp" in srcs or re.search(r"\b(?:yrs|years|fresher)\b", txt, re.I):
                yoe_text = txt

        loc_norm = _format_india_location(loc_text, "India")
        if not loc_norm:
            continue
        sk_els = card.xpath('.//div[contains(@class, "sk_list")]')
        skills = re.sub(r"\s+", " ", sk_els[0].text_content()).strip() if sk_els else ""
        sum_els = card.xpath('.//div[contains(@class, "jobInner")]')
        summary = re.sub(r"\s+", " ", sum_els[0].text_content()).strip() if sum_els else ""
        desc = " | ".join(p for p in (summary, f"Skills: {skills}" if skills else "", f"Experience: {yoe_text}" if yoe_text else "") if p)
        smin, smax = _parse_inr_salary_bounds(sal_text)
        items.append(
            _build_entry(
                company=company,
                domain="placementindia.com",
                source_name="Placement India",
                source_type="FEED",
                title=title,
                location=loc_norm,
                description=desc or title,
                source_url=job_url,
                fallback_url="https://www.placementindia.com/job-search/",
                min_yoe=extract_required_yoe(title, f"{yoe_text} {summary}"),
                salary_min=smin,
                salary_max=smax,
            )
        )
    return items


async def fetch_placementindia_india(
    client: httpx.AsyncClient,
    query: str = "",
    max_category_pages: int = 64,
    max_detail_urls: int = 400,
) -> List[Dict[str, Any]]:
    """Fetch live Placement India listings via category HTML cards + latest XML sitemaps."""
    home = await _safe_get(client, "https://www.placementindia.com/job-search/")
    items: List[Dict[str, Any]] = []
    cat_urls: List[str] = []
    if home and home.status_code == 200:
        items.extend(_parse_placementindia_cards(home.text))
        cat_urls = list(
            dict.fromkeys(
                re.findall(
                    r'href="(https://www\.placementindia\.com/job-search/[^"]+\.htm)"',
                    home.text,
                )
            )
        )[:max_category_pages]

    sem_cat = asyncio.Semaphore(16)

    async def _fetch_cat(u: str) -> List[Dict[str, Any]]:
        async with sem_cat:
            r = await _safe_get(client, u)
            if not r or r.status_code != 200:
                return []
            return _parse_placementindia_cards(r.text)

    if cat_urls:
        cat_batches = await asyncio.gather(*(_fetch_cat(u) for u in cat_urls))
        for b in cat_batches:
            items.extend(b)

    # Also pull newest detail pages from modified/latest XML sitemaps
    if max_detail_urls > 0:
        sm_res = await asyncio.gather(
            _safe_get(client, "https://www.placementindia.com/sitemap/modified_job_details.xml"),
            _safe_get(client, "https://www.placementindia.com/sitemap/latest_job_details.xml"),
        )
        detail_urls: List[str] = []
        seen_urls = {it["source_url"] for it in items}
        for sr in sm_res:
            if sr and sr.status_code == 200:
                for u in _SITEMAP_LOC_RE.findall(sr.text):
                    if u not in seen_urls:
                        seen_urls.add(u)
                        detail_urls.append(u)
        detail_urls = detail_urls[:max_detail_urls]

        sem_det = asyncio.Semaphore(25)

        async def _fetch_detail(u: str) -> List[Dict[str, Any]]:
            async with sem_det:
                r = await _safe_get(client, u)
                if not r or r.status_code != 200:
                    return []
                out: List[Dict[str, Any]] = []
                for jp in extract_jsonld_jobpostings(r.text):
                    title = jp.get("title") or ""
                    comp = ((jp.get("hiringOrganization") or {}).get("name") if isinstance(jp.get("hiringOrganization"), dict) else "") or "Employer via Placement India"
                    loc_norm = _format_india_location(_jsonld_location(jp), "India")
                    if not title or not loc_norm:
                        continue
                    smin, smax = _jsonld_salary(jp)
                    out.append(
                        _build_entry(
                            company=comp,
                            domain="placementindia.com",
                            source_name="Placement India",
                            source_type="FEED",
                            title=title,
                            location=loc_norm,
                            description=jp.get("description") or title,
                            source_url=u,
                            fallback_url="https://www.placementindia.com/job-search/",
                            posted_at=jp.get("datePosted"),
                            salary_min=smin,
                            salary_max=smax,
                        )
                    )
                return out

        if detail_urls:
            det_batches = await asyncio.gather(*(_fetch_detail(u) for u in detail_urls))
            for b in det_batches:
                items.extend(b)

    filtered = [
        it
        for it in items
        if _matches_optional_query(query, it["title"], it["company"], it["description"])
    ]
    return _dedup_entries(filtered)


def _parse_michaelpage_tiles(html_text: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not html_text:
        return items
    try:
        doc = lxml_html.fromstring(html_text)
    except Exception:
        return items

    for tile in doc.xpath('//div[contains(@class, "job-tile") and contains(@class, "search-job-tile")]'):
        link_els = tile.xpath('.//div[contains(@class, "job-title")]//a[@href]')
        if not link_els:
            continue
        title = re.sub(r"\s+", " ", link_els[0].text_content()).strip()
        if not title:
            continue
        href = (link_els[0].get("href") or "").strip()
        job_url = urljoin("https://www.michaelpage.co.in", href)

        loc_els = tile.xpath('.//div[contains(@class, "job-location")]')
        loc_raw = re.sub(r"\s+", " ", loc_els[0].text_content()).strip() if loc_els else "India"
        loc_norm = _format_india_location(loc_raw, "India")
        if not loc_norm:
            continue

        sal_els = tile.xpath('.//div[contains(@class, "job-salary")]')
        sal_raw = re.sub(r"\s+", " ", sal_els[0].text_content()).strip() if sal_els else ""
        smin, smax = _parse_inr_salary_bounds(sal_raw)

        sum_els = tile.xpath('.//div[contains(@class, "job_advert__job-summary-text")]')
        bul_els = tile.xpath('.//div[contains(@class, "job_advert__job-desc-bullet-points")]')
        summary = re.sub(r"\s+", " ", sum_els[0].text_content()).strip() if sum_els else ""
        bullets = re.sub(r"\s+", " ", bul_els[0].text_content()).strip() if bul_els else ""
        desc = " | ".join(p for p in (summary, bullets, f"Compensation: {sal_raw}" if sal_raw else "") if p)

        items.append(
            _build_entry(
                company="Michael Page India",
                domain="michaelpage.co.in",
                source_name="Michael Page India",
                source_type="FEED",
                title=title,
                location=loc_norm,
                description=desc or title,
                source_url=job_url,
                fallback_url="https://www.michaelpage.co.in/jobs",
                salary_min=smin,
                salary_max=smax,
            )
        )
    return items


async def fetch_michaelpage_india(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 75,
) -> List[Dict[str, Any]]:
    """Fetch live listings across paginated Michael Page India (/jobs?page=0..N)."""
    items: List[Dict[str, Any]] = []
    sem = asyncio.Semaphore(14)

    async def _fetch_page(p: int) -> List[Dict[str, Any]]:
        async with sem:
            url = "https://www.michaelpage.co.in/jobs" if p == 0 else f"https://www.michaelpage.co.in/jobs?page={p}"
            r = await _safe_get(client, url)
            if not r or r.status_code != 200:
                return []
            return _parse_michaelpage_tiles(r.text)

    first = await _fetch_page(0)
    if not first:
        return []
    items.extend(first)
    if max_pages > 1:
        batches = await asyncio.gather(*(_fetch_page(p) for p in range(1, max_pages)))
        for b in batches:
            items.extend(b)

    filtered = [
        it
        for it in items
        if _matches_optional_query(query, it["title"], it["company"], it["description"])
    ]
    return _dedup_entries(filtered)


def _parse_randstad_cards(html_text: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not html_text:
        return items
    try:
        doc = lxml_html.fromstring(html_text)
    except Exception:
        return items

    for h3 in doc.xpath('//h3[@data-locator-id="joblisting_jobcard_title"]'):
        title = re.sub(r"\s+", " ", h3.text_content()).strip()
        if not title:
            continue
        anchor = h3.xpath("./ancestor::a[1]")
        href = (anchor[0].get("href") or "").strip() if anchor else ""
        job_url = urljoin("https://www.randstad.in", href)

        card = h3
        for _ in range(8):
            parent = card.getparent()
            if parent is None:
                break
            card = parent
            if card.xpath('.//*[@data-locator-id="joblisting_jobcard_location"]'):
                break

        loc_els = card.xpath('.//*[@data-locator-id="joblisting_jobcard_location"]')
        loc_raw = re.sub(r"\s+", " ", loc_els[0].text_content()).strip().title() if loc_els else "India"
        loc_norm = _format_india_location(loc_raw, "India")
        if not loc_norm:
            continue

        jt_els = card.xpath('.//*[@data-locator-id="joblisting_jobcard_jobtype"]')
        job_type = re.sub(r"\s+", " ", jt_els[0].text_content()).strip() if jt_els else ""
        desc_els = card.xpath('.//div[contains(@id, "job-card-desc")]')
        desc_raw = re.sub(r"\s+", " ", desc_els[0].text_content()).strip() if desc_els else ""
        desc = " | ".join(p for p in (desc_raw, f"Employment Type: {job_type}" if job_type else "") if p)

        items.append(
            _build_entry(
                company="Randstad India",
                domain="randstad.in",
                source_name="Randstad India",
                source_type="FEED",
                title=title.title() if title.islower() else title,
                location=loc_norm,
                description=desc or title,
                source_url=job_url,
                fallback_url="https://www.randstad.in/jobs/",
            )
        )
    return items


async def fetch_randstad_india(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: int = 38,
) -> List[Dict[str, Any]]:
    """Fetch live listings across all paginated Randstad India (/jobs/page-N/) pages."""
    items: List[Dict[str, Any]] = []
    sem = asyncio.Semaphore(12)

    async def _fetch_page(p: int) -> List[Dict[str, Any]]:
        async with sem:
            url = "https://www.randstad.in/jobs/" if p == 1 else f"https://www.randstad.in/jobs/page-{p}/"
            r = await _safe_get(client, url)
            if not r or r.status_code != 200:
                return []
            return _parse_randstad_cards(r.text)

    first = await _fetch_page(1)
    if not first:
        return []
    items.extend(first)
    if max_pages > 1:
        batches = await asyncio.gather(*(_fetch_page(p) for p in range(2, max_pages + 1)))
        for b in batches:
            items.extend(b)

    filtered = [
        it
        for it in items
        if _matches_optional_query(query, it["title"], it["company"], it["description"])
    ]
    return _dedup_entries(filtered)


def _parse_teamlease_cards(html_text: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not html_text:
        return items
    try:
        doc = lxml_html.fromstring(html_text)
    except Exception:
        return items

    for card in doc.xpath('//div[contains(@class, "job-card") and @job_display_url]'):
        t_els = card.xpath('.//*[contains(@class, "job_title")]')
        title = re.sub(r"\s+", " ", t_els[0].text_content()).strip() if t_els else ""
        if not title:
            continue
        c_els = card.xpath('.//*[contains(@class, "company-name")]')
        company = re.sub(r"\s+", " ", c_els[0].text_content()).strip() if c_els else "TeamLease"
        rel_url = (card.get("job_display_url") or "").strip()
        job_url = urljoin("https://www.teamlease.com", rel_url)

        exp_txt = ""
        loc_txt = ""
        sal_txt = ""
        for node in card.xpath('.//div[contains(@class, "exp-loc-section")]//*[self::span or self::div]'):
            img_alt = " ".join(node.xpath(".//img/@alt")).lower()
            txt = re.sub(r"\s+", " ", node.text_content()).strip()
            if not txt or len(txt) > 120:
                continue
            if "experience" in img_alt and not exp_txt:
                exp_txt = txt
            elif "location" in img_alt and not loc_txt:
                loc_txt = txt
            elif ("salary" in img_alt or "rupee" in img_alt) and not sal_txt:
                sal_txt = txt

        loc_norm = _format_india_location(loc_txt, "India")
        if not loc_norm:
            continue
        smin, smax = _parse_inr_salary_bounds(sal_txt)
        desc = " | ".join(p for p in (title, f"Client: {company}", f"Experience: {exp_txt}" if exp_txt else "", f"Location: {loc_norm}") if p)
        items.append(
            _build_entry(
                company=company,
                domain="teamlease.com",
                source_name="TeamLease",
                source_type="FEED",
                title=title,
                location=loc_norm,
                description=desc,
                source_url=job_url,
                fallback_url="https://www.teamlease.com/jobs",
                min_yoe=extract_required_yoe(title, exp_txt),
                salary_min=smin,
                salary_max=smax,
            )
        )
    return items


async def fetch_teamlease_india(
    client: httpx.AsyncClient,
    query: str = "",
    max_sitemap_jobs: int = 120,
    max_category_pages: int = 88,
) -> List[Dict[str, Any]]:
    """Fetch live TeamLease & TeamLease Digital jobs via active XML sitemap (JobPosting JSON-LD) + category HTML."""
    items: List[Dict[str, Any]] = []

    sm_resp, tl_home = await asyncio.gather(
        _safe_get(client, "https://www.teamleasedigital.com/sitemapactivejobs.xml"),
        _safe_get(client, "https://www.teamlease.com/jobs"),
    )

    detail_urls: List[str] = []
    if sm_resp and sm_resp.status_code == 200:
        detail_urls = _SITEMAP_LOC_RE.findall(sm_resp.text)[:max_sitemap_jobs]

    cat_urls: List[str] = []
    if tl_home and tl_home.status_code == 200:
        cat_urls = sorted(set(re.findall(r'https://www\.teamlease\.com/[a-z0-9-]+-jobs(?:/|\b)', tl_home.text)))[:max_category_pages]

    sem_det = asyncio.Semaphore(8)

    async def _fetch_tld_detail(u: str) -> List[Dict[str, Any]]:
        async with sem_det:
            try:
                r = await asyncio.wait_for(_safe_get(client, u), timeout=8.0)
            except Exception:
                return []
            if not r or r.status_code != 200:
                return []
            out: List[Dict[str, Any]] = []
            for jp in extract_jsonld_jobpostings(r.text):
                title = jp.get("title") or ""
                org = jp.get("hiringOrganization")
                comp = (org.get("name") if isinstance(org, dict) else "") or "TeamLease Digital"
                loc_norm = _format_india_location(_jsonld_location(jp), "India")
                if not title or not loc_norm:
                    continue
                smin, smax = _jsonld_salary(jp)
                out.append(
                    _build_entry(
                        company=comp,
                        domain="teamleasedigital.com",
                        source_name="TeamLease",
                        source_type="FEED",
                        title=title,
                        location=loc_norm,
                        description=jp.get("description") or title,
                        source_url=u,
                        fallback_url="https://www.teamleasedigital.com/",
                        posted_at=jp.get("datePosted"),
                        salary_min=smin,
                        salary_max=smax,
                    )
                )
            return out

    sem_cat = asyncio.Semaphore(12)

    async def _fetch_tl_cat(u: str) -> List[Dict[str, Any]]:
        async with sem_cat:
            try:
                r = await asyncio.wait_for(_safe_get(client, u), timeout=8.0)
            except Exception:
                return []
            if not r or r.status_code != 200:
                return []
            return _parse_teamlease_cards(r.text)

    tasks: List[asyncio.Task[List[Dict[str, Any]]]] = [
        asyncio.create_task(_fetch_tld_detail(u)) for u in detail_urls
    ] + [asyncio.create_task(_fetch_tl_cat(u)) for u in cat_urls]

    if tasks:
        done, pending = await asyncio.wait(tasks, timeout=40.0)
        for p in pending:
            p.cancel()
        for t in done:
            try:
                items.extend(t.result())
            except Exception:
                pass

    filtered = [
        it
        for it in items
        if _matches_optional_query(query, it["title"], it["company"], it["description"])
    ]
    return _dedup_entries(filtered)


async def fetch_vahan_india(
    client: httpx.AsyncClient,
    query: str = "",
    max_detail_jobs: int = 350,
) -> List[Dict[str, Any]]:
    """Fetch live Vahan blue-collar India jobs via vahan.ai sitemaps (JobPosting JSON-LD) and hub cards."""
    items: List[Dict[str, Any]] = []
    sm_resp = await _safe_get(client, "https://www.vahan.ai/jobs/sitemap-1.xml")
    detail_urls: List[str] = []
    if sm_resp and sm_resp.status_code == 200:
        all_locs = _SITEMAP_LOC_RE.findall(sm_resp.text)
        employer_tokens = (
            "zomato-",
            "swiggy-",
            "zepto-",
            "blinkit-",
            "amazon-",
            "flipkart-",
            "bigbasket-",
            "uber-",
            "ola-",
        )
        emp_urls = [u for u in all_locs if any(tok in u for tok in employer_tokens)]
        if emp_urls:
            # Spread selection evenly across sorted employer/city URLs instead of taking only one city block
            step = max(1, len(emp_urls) // max(1, max_detail_jobs))
            detail_urls = emp_urls[::step][:max_detail_jobs]

    sem = asyncio.Semaphore(30)

    async def _fetch_vahan_detail(u: str) -> List[Dict[str, Any]]:
        async with sem:
            r = await _safe_get(client, u)
            if not r or r.status_code != 200:
                return []
            out: List[Dict[str, Any]] = []
            for jp in extract_jsonld_jobpostings(r.text):
                title = jp.get("title") or ""
                org = jp.get("hiringOrganization")
                comp = (org.get("name") if isinstance(org, dict) else "") or "Vahan"
                loc_norm = _format_india_location(_jsonld_location(jp), "India")
                if not title or not loc_norm:
                    continue
                smin, smax = _jsonld_salary(jp)
                if smin is None:
                    smin, smax = _parse_inr_salary_bounds(jp.get("description") or "")
                out.append(
                    _build_entry(
                        company=comp,
                        domain="vahan.ai",
                        source_name="Vahan",
                        source_type="FEED",
                        title=title,
                        location=loc_norm,
                        description=jp.get("description") or title,
                        source_url=u,
                        fallback_url="https://www.vahan.ai/jobs/",
                        posted_at=jp.get("datePosted"),
                        salary_min=smin,
                        salary_max=smax,
                        is_remote=False,
                    )
                )
            return out

    if detail_urls:
        for b in await asyncio.gather(*(_fetch_vahan_detail(u) for u in detail_urls)):
            items.extend(b)

    filtered = [
        it
        for it in items
        if _matches_optional_query(query, it["title"], it["company"], it["description"])
    ]
    return _dedup_entries(filtered)


async def fetch_cielhr_india(
    client: httpx.AsyncClient,
    app_id: str = "",
    app_key: str = "",
    query: str = "",
) -> List[Dict[str, Any]]:
    """Fetch live CIEL HR Services jobs from Zoho Recruit CareerSite and Adzuna India API."""
    items: List[Dict[str, Any]] = []

    # 1. Check CIEL HR official Zoho Recruit CareerSite endpoint
    zr = await _safe_get(
        client,
        "https://cielhr.zohorecruit.in/recruit/v2/public/Job_Openings",
        params={"pagename": "Careers"},
        headers={"Accept": "application/json"},
    )
    if zr and zr.status_code == 200:
        try:
            for row in zr.json().get("data") or []:
                if not isinstance(row, dict):
                    continue
                title = (row.get("Job_Opening_Name") or row.get("Posting_Title") or "").strip()
                if not title:
                    continue
                loc_parts = [str(row.get(k) or "").strip() for k in ("City", "State", "Country")]
                loc_norm = _format_india_location(", ".join(p for p in loc_parts if p), "India")
                if not loc_norm:
                    continue
                items.append(
                    _build_entry(
                        company="CIEL HR Services",
                        domain="cielhr.com",
                        source_name="CIEL HR",
                        source_type="API",
                        title=title,
                        location=loc_norm,
                        description=row.get("Job_Description") or title,
                        source_url=row.get("$url") or "https://cielhr.zohorecruit.in/jobs/Careers",
                        fallback_url="https://cielhr.zohorecruit.in/jobs/Careers",
                        posted_at=row.get("Date_Opened"),
                        min_yoe=extract_required_yoe(title, str(row.get("Work_Experience") or "")),
                        is_remote=bool(row.get("Remote_Job")),
                    )
                )
        except Exception:
            pass

    # 2. Fetch live CIEL HR Services mandates indexed by Adzuna India
    if app_id and app_key:
        page_res = await asyncio.gather(
            *(
                _safe_get(
                    client,
                    f"https://api.adzuna.com/v1/api/jobs/in/search/{p}",
                    params={
                        "app_id": app_id,
                        "app_key": app_key,
                        "results_per_page": 50,
                        "what": "CIEL HR Services",
                        "content-type": "application/json",
                    },
                    headers={"Accept": "application/json"},
                )
                for p in (1, 2, 3)
            )
        )
        for resp in page_res:
            if not resp or resp.status_code != 200:
                continue
            try:
                results = resp.json().get("results") or []
            except Exception:
                continue
            for j in results:
                if not isinstance(j, dict):
                    continue
                comp = ((j.get("company") or {}).get("display_name") or "").strip()
                if "ciel" not in comp.lower():
                    continue
                title = strip_html(j.get("title") or "").strip()
                loc_raw = (j.get("location") or {}).get("display_name") or "India"
                loc_norm = _format_india_location(loc_raw, "India")
                if not title or not loc_norm:
                    continue
                desc = strip_html(j.get("description") or title) or title
                if not _matches_optional_query(query, title, comp, desc):
                    continue
                items.append(
                    _build_entry(
                        company=comp,
                        domain="cielhr.com",
                        source_name="CIEL HR",
                        source_type="API",
                        title=title,
                        location=loc_norm,
                        description=desc,
                        source_url=j.get("redirect_url") or "https://www.cielhr.com/jobs",
                        fallback_url="https://www.cielhr.com/jobs",
                        posted_at=j.get("created"),
                        salary_min=j.get("salary_min"),
                        salary_max=j.get("salary_max"),
                    )
                )

    return _dedup_entries(items)


async def fetch_ncs_india(client: httpx.AsyncClient, query: str = "") -> List[Dict[str, Any]]:
    """National Career Service (ncs.gov.in) probe; enforces auth/AES transport publicly so returns []."""
    logger.debug("NCS (api.ncs.gov.in) requires authenticated/encrypted sessions; skipping cleanly.")
    return []


async def fetch_jora_india(client: httpx.AsyncClient, query: str = "") -> List[Dict[str, Any]]:
    """Jora India (in.jora.com) shut down permanently in India (HTTP 410 Gone); returns []."""
    logger.debug("Jora India (in.jora.com) returned HTTP 410 Gone ('Jora has closed in India.'); skipping cleanly.")
    return []
