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
    is_india_job,
    is_strictly_remote_job,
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
        "timesjobs",
        "timesjobs fresher",
        "unstop",
        "internshala",
        "fresher",
        "freshers",
    )
    if any(tok == q for tok in portal_noise):
        return True
    blob = f"{title} {company} {desc}".lower()
    return all(part in blob for part in q.split() if len(part) >= 2)


async def fetch_apprenticeship_india(
    client: httpx.AsyncClient,
    query: str = "",
    max_pages: Optional[int] = 60,
    concurrency: int = 16,
) -> List[Dict[str, Any]]:
    """Fetch live 0-year apprenticeship opportunities via Apprenticeship India public JSON API (74k+ total)."""
    items: List[Dict[str, Any]] = []
    q_clean = (query or "").strip()
    pass_search = (
        q_clean
        if q_clean and q_clean.lower() not in ("jobs", "software engineer", "apprenticeship", "apprenticeship india", "naps", "fresher")
        else ""
    )

    async def _get_page_json(p: int) -> Optional[Dict[str, Any]]:
        params: Dict[str, Any] = {"page": p, "page_size": 50}
        if pass_search:
            params["search"] = pass_search
        for attempt in range(3):
            resp = await _safe_get(
                client,
                "https://api.apprenticeshipindia.gov.in/opportunities/search",
                params=params,
                headers={"Accept": "application/json"},
            )
            if resp and resp.status_code == 200:
                try:
                    data = resp.json()
                    if isinstance(data, dict):
                        return data
                except Exception:
                    pass
            if attempt < 2:
                await asyncio.sleep(0.3 * (attempt + 1))
        return None

    first_payload = await _get_page_json(1)
    if not first_payload:
        return []

    pages_data: List[List[Dict[str, Any]]] = [first_payload.get("data") or []]
    meta = first_payload.get("meta") or {}
    total_pages = int(meta.get("last_page") or 1)
    last_page = min(max_pages, total_pages) if max_pages is not None else total_pages
    sem = asyncio.Semaphore(max(1, concurrency))

    async def _get_page(p: int) -> List[Dict[str, Any]]:
        async with sem:
            payload = await _get_page_json(p)
            return list(payload.get("data") or []) if payload else []

    if last_page > 1:
        rest = await asyncio.gather(*(_get_page(p) for p in range(2, last_page + 1)))
        pages_data.extend(rest)

    seen_ids: set[str] = set()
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
            desc = " | ".join(p for p in (short_desc, f"Course: {course_name}" if course_name else "", naps, "Experience: 0 Yrs (Apprenticeship)") if p)
            if not _matches_optional_query(query, title, company, desc):
                continue
            try:
                s_min = float(row["stipend_from"]) if row.get("stipend_from") is not None else None
                s_max = float(row["stipend_upto"]) if row.get("stipend_upto") is not None else s_min
            except (TypeError, ValueError):
                s_min, s_max = None, None

            raw_posted = row.get("updated_at") or row.get("created_at")
            if isinstance(raw_posted, dict):
                raw_posted = raw_posted.get("date")

            ext_id = str(row.get("code") or row.get("id") or "").strip()
            req_key = ext_id or f"{company.lower()}::{title.lower()}::{loc_norm.lower()}"
            if req_key in seen_ids:
                continue
            seen_ids.add(req_key)

            entry = _build_entry(
                company=company,
                domain="apprenticeshipindia.gov.in",
                source_name="Apprenticeship India",
                source_type="API",
                title=title,
                location=loc_norm,
                description=desc,
                source_url="https://www.apprenticeshipindia.gov.in/apprenticeship/opportunity",
                fallback_url="https://www.apprenticeshipindia.gov.in/apprenticeship/opportunity",
                posted_at=raw_posted,
                min_yoe=0,
                salary_min=s_min,
                salary_max=s_max,
                is_remote=False,
            )
            if ext_id:
                entry["external_id"] = ext_id
            items.append(entry)
    return items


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


_TIMESJOBS_API_BASE = "https://tjapi.timesjobs.com"
_TIMESJOBS_HEADERS: Dict[str, str] = {
    "User-Agent": BROWSER_HEADERS["User-Agent"],
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "Origin": "https://www.timesjobs.com",
    "Referer": "https://www.timesjobs.com/job-search",
}
_TIMESJOBS_FRESHER_TITLE_RE = re.compile(
    r"\b(?:fresher|freshers|intern|interns|internship|internships|trainee|trainees|"
    r"apprentice|apprenticeship|campus|entry[- ]?level|graduate\s+engineer|"
    r"graduate\s+trainee|management\s+trainee|junior|jr\.?|"
    r"0\s*(?:to|[-–])\s*[0-3]\s*(?:yrs?|years?|yr)?)\b",
    re.IGNORECASE,
)
_TIMESJOBS_CASE_GET_DET_RE = re.compile(r"\b(?:GET|DET)\b")
_TIMESJOBS_EXP_RANGE_RE = re.compile(
    r"\b0\s*(?:to|[-–])\s*[0-3]\s*(?:yrs?|years?|yr)\b",
    re.IGNORECASE,
)
_TIMESJOBS_SENIOR_TITLE_RE = re.compile(
    r"\b(?:senior|sr\.?|manager|mgr|team\s+lead|tech\s+lead|"
    r"lead\s+(?:engineer|developer|architect|scientist|analyst|consultant|designer|devops|sre|qa)|"
    r"principal|architect|director|head\s+of|vp|vice\s+president|chief|"
    r"avp|dgm|gm|agm|superintendent|supervisor|staff\s+engineer|"
    r"specialist\s*(?:iii|iv|3|4))\b",
    re.IGNORECASE,
)
_TIMESJOBS_HIGHER_EXP_DESC_RE = re.compile(
    r"(?<!\d[-–\s])(?<!to\s)\b[1-9]\d?\+?\s*(?:to|[-–])\s*[2-9]\d?\s*(?:years?|yrs?)\b|"
    r"\b(?:minimum|at\s*least|min\.?)\s*[1-9]\d?\+?\s*(?:years?|yrs?)\b|"
    r"\b[1-9]\d?\+\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)
_TIMESJOBS_EXPERIENCE_BANDS: Tuple[str, ...] = ("0",)
_TIMESJOBS_VARIATION_KEYWORDS: Tuple[str, ...] = (
    "fresher",
    "freshers",
    "intern",
    "internship",
    "trainee",
    "apprentice",
    "campus",
    "graduate trainee",
    "0-1",
    "0-2",
    "0-3",
)


def _is_timesjobs_fresher_or_0_to_3(row: Dict[str, Any]) -> bool:
    """Return True strictly for TimesJobs 0-year fresher, intern, trainee, or 0-to-3 listings."""
    title = str(row.get("title") or "").strip()
    desc = str(row.get("description") or "")
    if not title:
        return False
    if _TIMESJOBS_SENIOR_TITLE_RE.search(title):
        return False
    if _TIMESJOBS_HIGHER_EXP_DESC_RE.search(f"{title} {desc}"):
        return False

    exp_from = row.get("experienceFrom")
    exp_to = row.get("experienceTo")
    if exp_from is not None:
        try:
            ef_i = int(exp_from)
            et_i = int(exp_to) if exp_to is not None else ef_i
        except (TypeError, ValueError):
            return False
        return ef_i == 0 and 0 <= et_i <= 3

    return bool(
        _TIMESJOBS_FRESHER_TITLE_RE.search(title)
        or _TIMESJOBS_CASE_GET_DET_RE.search(title)
        or _TIMESJOBS_EXP_RANGE_RE.search(desc)
    )


def _parse_timesjobs_salary(row: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    """Normalize TimesJobs salary bounds; treat -1/undisclosed values as None."""
    currency = str(row.get("currency") or "INR").strip().upper()
    vals: List[float] = []
    for key in ("lowSalary", "highSalary", "minCtc", "maxCtc"):
        raw = row.get(key)
        if raw is None:
            continue
        try:
            num = float(raw)
        except (TypeError, ValueError):
            continue
        if num <= 0:
            continue
        if currency == "INR" and num < 100:
            num = num * 100000.0
        vals.append(round(num, 2))
    if not vals:
        return None, None
    smin = min(vals)
    smax = max(vals)
    return smin, max(smin, smax)


async def _timesjobs_post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: Dict[str, Any],
    retries: int = 4,
) -> Optional[Dict[str, Any]]:
    """Execute resilient POST JSON request against tjapi.timesjobs.com."""
    for attempt in range(retries):
        try:
            resp = await client.post(url, json=payload, headers=_TIMESJOBS_HEADERS)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        if attempt < retries - 1:
            await asyncio.sleep(0.35 * (attempt + 1))
    return None


async def _collect_timesjobs_sweep(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    extra_body: Dict[str, Any],
    page_size: int = 1000,
    max_pages: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Fetch one TimesJobs search sweep across pages concurrently with retry."""
    body0: Dict[str, Any] = {
        "keyword": "",
        "location": "",
        "experience": "",
        "jobFunction": "",
        "company": "",
        "industry": "",
        "size": str(page_size),
        "page": "1",
        **extra_body,
    }
    first = await _timesjobs_post_json(client, f"{_TIMESJOBS_API_BASE}/search/api/v1/search/jobs/list", body0)
    if not first:
        return []
    total = int(first.get("total") or 0)
    items: List[Dict[str, Any]] = list(first.get("jobs") or [])
    total_pages = (total + page_size - 1) // page_size
    if max_pages is not None:
        total_pages = min(total_pages, max(1, max_pages))
    if total_pages <= 1:
        return items

    async def _get_page(pg: int) -> List[Dict[str, Any]]:
        async with sem:
            data = await _timesjobs_post_json(
                client,
                f"{_TIMESJOBS_API_BASE}/search/api/v1/search/jobs/list",
                {**body0, "page": str(pg)},
            )
            return list(data.get("jobs") or []) if data else []

    batches = await asyncio.gather(*(_get_page(pg) for pg in range(2, total_pages + 1)))
    for batch in batches:
        items.extend(batch)
    return items


async def fetch_timesjobs_fresher(
    client: httpx.AsyncClient,
    query: str = "",
    *,
    india_only: bool = False,
    page_size: int = 1000,
    max_pages_per_sweep: Optional[int] = None,
    concurrency: int = 6,
    discover_facets: bool = True,
    enrich_details: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch live TimesJobs Fresher, Intern, Trainee, and 0-3 year openings across open APIs.

    Combines experience-band sweeps (0, 1, 2, 3), keyword variation sweeps (fresher, intern,
    internship, trainee, apprentice, campus, graduate trainee, entry level, 0-1, 0-2, 0-3),
    live functional-area facet discovery, and optional public detail enrichment.
    """
    sem = asyncio.Semaphore(max(1, concurrency))
    by_id: Dict[str, Dict[str, Any]] = {}

    if discover_facets:
        # Query live functional-area stats & facet metadata to discover active fresher buckets
        await asyncio.gather(
            _safe_get(
                client,
                f"{_TIMESJOBS_API_BASE}/search/api/v1/search/jobs/stats/functional-area",
                headers=_TIMESJOBS_HEADERS,
            ),
            _timesjobs_post_json(
                client,
                f"{_TIMESJOBS_API_BASE}/search/api/v1/search/jobs/facet",
                {
                    "keyword": "",
                    "location": "",
                    "jobFunction": "",
                    "industry": "",
                    "experience": "0",
                    "facet": {"fields": ["ExperienceCode", "Jobfunction", "Location"], "limit": 50, "minCount": 1, "sort": True},
                },
            ),
            return_exceptions=True,
        )

    def _ingest_rows(rows: List[Dict[str, Any]]) -> None:
        for row in rows:
            if not isinstance(row, dict):
                continue
            jid = str(row.get("jobId") or row.get("id") or "").strip()
            key = jid or f"{(row.get('company') or '').strip().lower()}::{(row.get('title') or '').strip().lower()}::{(row.get('location') or '').strip().lower()}"
            if not key or key in by_id:
                continue
            by_id[key] = row

    # 1. Experience-band sweeps (0, 1, 2, 3) covering 0-1, 0-2, 0-3, 1-2, 1-3, 2-3, and <=3 start bands
    for exp_band in _TIMESJOBS_EXPERIENCE_BANDS:
        rows = await _collect_timesjobs_sweep(
            client,
            sem,
            {"experience": exp_band},
            page_size=page_size,
            max_pages=max_pages_per_sweep,
        )
        _ingest_rows(rows)

    # 2. Fresher / Intern / Trainee / Apprentice / Graduate / 0-3 variation sweeps + explicit query
    kw_list = list(_TIMESJOBS_VARIATION_KEYWORDS)
    clean_q = (query or "").strip()
    if clean_q and clean_q.lower() not in {k.lower() for k in kw_list} and clean_q.lower() not in (
        "jobs",
        "software engineer",
        "timesjobs",
        "timesjobs fresher",
    ):
        kw_list.insert(0, clean_q)

    kw_cap = max_pages_per_sweep if max_pages_per_sweep is not None else 90
    for kw in kw_list:
        rows = await _collect_timesjobs_sweep(
            client,
            sem,
            {"keyword": kw},
            page_size=page_size,
            max_pages=kw_cap,
        )
        _ingest_rows(rows)

    eligible_rows = [row for row in by_id.values() if _is_timesjobs_fresher_or_0_to_3(row)]

    if enrich_details and eligible_rows:
        async def _enrich_one(r: Dict[str, Any]) -> None:
            jid = str(r.get("jobId") or "").strip()
            if not jid:
                return
            async with sem:
                dresp = await _safe_get(
                    client,
                    f"{_TIMESJOBS_API_BASE}/job-api/api/jobs/public/{jid}",
                    headers=_TIMESJOBS_HEADERS,
                )
            if dresp and dresp.status_code == 200:
                try:
                    detail = dresp.json()
                    if isinstance(detail, dict):
                        if detail.get("description"):
                            r["description"] = detail["description"]
                        if detail.get("skills"):
                            r["skills"] = detail["skills"]
                        if detail.get("postedAt"):
                            r["postDate"] = detail["postedAt"]
                except Exception:
                    pass

        await asyncio.gather(*(_enrich_one(r) for r in eligible_rows[:120]))

    items: List[Dict[str, Any]] = []
    for row in eligible_rows:
        title = re.sub(r"\s+", " ", strip_html(row.get("title") or "")).strip()
        if not title:
            continue
        raw_desc = strip_html(row.get("description") or "").strip()
        raw_loc = re.sub(r"\s+", " ", str(row.get("location") or "")).strip()
        jtype = str(row.get("jobType") or "").strip().lower()
        comp = (row.get("company") or row.get("hfCompany") or "Company").strip()
        skills_txt = str(row.get("skills") or "").strip()
        job_fn = str(row.get("jobFunction") or "").strip()

        loc_low = raw_loc.lower()
        is_ind = is_india_job(raw_loc, title, raw_desc)
        is_hybrid = "hybrid" in loc_low or "hybrid" in title.lower()
        is_rem = (not is_hybrid) and (
            loc_low == "remote"
            or "remote" in jtype
            or is_strictly_remote_job(title, raw_loc, raw_desc)
        )

        if india_only and not is_ind:
            continue

        if is_ind:
            loc_norm = _format_india_location(raw_loc, "India") or "India"
        elif is_rem:
            loc_norm = _normalize_location(raw_loc) if raw_loc else "Remote"
        else:
            loc_norm = _normalize_location(raw_loc) or "Global"

        exp_from = row.get("experienceFrom")
        exp_to = row.get("experienceTo")
        try:
            min_yoe = max(0, min(20, int(exp_from))) if exp_from is not None else 0
        except (TypeError, ValueError):
            min_yoe = 0

        desc_parts = [raw_desc or title]
        if exp_from is not None or exp_to is not None:
            desc_parts.append(f"Experience: {exp_from if exp_from is not None else 0} - {exp_to if exp_to is not None else min_yoe} Yrs")
        if skills_txt:
            desc_parts.append(f"Skills: {skills_txt}")
        if job_fn:
            desc_parts.append(f"Function: {job_fn}")
        full_desc = " | ".join(p for p in desc_parts if p)

        if not _matches_optional_query(query, title, comp, full_desc):
            continue

        smin, smax = _parse_timesjobs_salary(row)
        raw_url = str(row.get("jobDetailUrl") or "").replace(" ", "%20")
        entry = _build_entry(
            company=comp,
            domain="timesjobs.com",
            source_name="TimesJobs",
            source_type="API",
            title=title,
            location=loc_norm,
            description=full_desc,
            source_url=raw_url,
            fallback_url="https://www.timesjobs.com/job-search?experience=0",
            posted_at=row.get("postDate"),
            min_yoe=min_yoe,
            salary_min=smin,
            salary_max=smax,
            is_remote=is_rem,
        )
        ext_id = str(row.get("jobId") or row.get("id") or "").strip()
        if ext_id:
            entry["external_id"] = ext_id
        items.append(entry)

    # Preserve distinct requisitions by TimesJobs jobId/URL while deduplicating sweep overlaps
    deduped_items: List[Dict[str, Any]] = []
    seen_req_keys: set[str] = set()
    for it in items:
        req_key = str(it.get("external_id") or "").strip() or (
            f"{it['company'].lower()}::{it['title'].lower()}::{it['location'].lower()}::{it['source_url'].split('&source=')[0]}"
        )
        if req_key in seen_req_keys:
            continue
        seen_req_keys.add(req_key)
        deduped_items.append(it)
    return deduped_items


async def fetch_unstop_fresher(
    client: httpx.AsyncClient,
    query: str = "",
    *,
    max_pages_per_type: Optional[int] = None,
    concurrency: int = 6,
) -> List[Dict[str, Any]]:
    """Fetch open fresher jobs and internships from Unstop's public REST opportunity API."""
    sem = asyncio.Semaphore(max(1, concurrency))
    headers = {
        "User-Agent": BROWSER_HEADERS["User-Agent"],
        "Accept": "application/json, text/plain, */*",
    }
    raw_items: List[Tuple[str, Dict[str, Any]]] = []

    async def _fetch_opp_page(opp_type: str, pg: int) -> Optional[Dict[str, Any]]:
        url = "https://unstop.com/api/public/opportunity/search-result"
        params = {"opportunity": opp_type, "oppstatus": "open", "per_page": 100, "page": pg}
        for attempt in range(3):
            async with sem:
                resp = await _safe_get(client, url, params=params, headers=headers)
            if resp and resp.status_code == 200:
                try:
                    data = (resp.json() or {}).get("data") or {}
                    if isinstance(data, dict):
                        return data
                except Exception:
                    pass
            if attempt < 2:
                await asyncio.sleep(0.35 * (attempt + 1))
        return None

    for opp_type in ("jobs", "internships"):
        first = await _fetch_opp_page(opp_type, 1)
        if not first:
            continue
        for row in first.get("data") or []:
            if isinstance(row, dict):
                raw_items.append((opp_type, row))
        last_page = int(first.get("last_page") or 1)
        if max_pages_per_type is not None:
            last_page = min(last_page, max(1, max_pages_per_type))
        if last_page > 1:
            pages = await asyncio.gather(*(_fetch_opp_page(opp_type, p) for p in range(2, last_page + 1)))
            for pg_data in pages:
                if pg_data:
                    for row in pg_data.get("data") or []:
                        if isinstance(row, dict):
                            raw_items.append((opp_type, row))

    items: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for opp_type, row in raw_items:
        title = re.sub(r"\s+", " ", strip_html(row.get("title") or "")).strip()
        if not title:
            continue
        if opp_type == "internships" and "intern" not in title.lower():
            title = f"{title} Internship"
        jd = row.get("jobDetail") or {}
        if not isinstance(jd, dict):
            jd = {}
        min_exp = jd.get("min_experience")
        max_exp = jd.get("max_experience")
        try:
            if min_exp is not None and int(min_exp) > 0:
                continue
            if max_exp is not None and int(max_exp) > 3:
                continue
        except (TypeError, ValueError):
            pass

        if opp_type != "internships" and _TIMESJOBS_SENIOR_TITLE_RE.search(title):
            continue

        raw_details = strip_html(row.get("details") or "").strip()
        if _TIMESJOBS_HIGHER_EXP_DESC_RE.search(f"{title} {raw_details}"):
            continue

        org = row.get("organisation") or {}
        comp = re.sub(r"\s+", " ", str((org.get("name") if isinstance(org, dict) else "") or "Company")).strip()
        locs_list = jd.get("locations") or row.get("locations") or []
        if isinstance(locs_list, list):
            raw_loc = ", ".join(str(x).strip() for x in locs_list if x and str(x).strip())
        else:
            raw_loc = str(locs_list or "").strip()

        work_type = str(jd.get("type") or "").strip().lower()
        is_rem = work_type in ("wfh", "remote", "virtual") or "remote" in raw_loc.lower() or "work from home" in raw_loc.lower()
        if is_rem:
            loc_norm = _format_india_location(raw_loc, "Remote (India)") or "Remote (India)"
        else:
            loc_norm = _format_india_location(raw_loc, "India")
            if not loc_norm:
                continue

        skills_raw = row.get("required_skills") or []
        skill_names = [
            str(s.get("skill_name") or s.get("name") or s).strip()
            for s in skills_raw
            if (isinstance(s, dict) and (s.get("skill_name") or s.get("name"))) or isinstance(s, str)
        ]
        elig_filters = [
            str(f.get("name") or "").strip()
            for f in (row.get("filters") or [])
            if isinstance(f, dict) and f.get("name")
        ]
        desc_parts = [raw_details or title]
        desc_parts.append("Experience: 0 Yrs" if max_exp is None else f"Experience: 0 - {int(max_exp)} Yrs")
        if skill_names:
            desc_parts.append("Skills: " + ", ".join(dict.fromkeys(skill_names)))
        if elig_filters:
            desc_parts.append("Eligibility: " + ", ".join(dict.fromkeys(elig_filters)))
        full_desc = " | ".join(p for p in desc_parts if p)

        if not _matches_optional_query(query, title, comp, full_desc):
            continue

        s_min: Optional[float] = None
        s_max: Optional[float] = None
        if not jd.get("not_disclosed"):
            try:
                raw_smin = float(jd["min_salary"]) if jd.get("min_salary") else None
                raw_smax = float(jd["max_salary"]) if jd.get("max_salary") else raw_smin
                if raw_smin and raw_smin > 0:
                    mult = 12.0 if str(jd.get("pay_in") or "").lower() == "monthly" and raw_smin < 100000 else 1.0
                    s_min = round(raw_smin * mult, 2)
                    s_max = round((raw_smax or raw_smin) * mult, 2)
            except (TypeError, ValueError):
                pass

        pub_url = str(row.get("public_url") or row.get("seo_url") or "").strip().lstrip("/")
        job_url = f"https://unstop.com/{pub_url}" if pub_url else "https://unstop.com/jobs"
        opp_id = str(row.get("id") or "").strip()
        ext_id = f"unstop-{opp_id}" if opp_id else ""
        key = ext_id or f"{comp.lower()}::{title.lower()}::{loc_norm.lower()}"
        if key in seen_ids:
            continue
        seen_ids.add(key)

        entry = _build_entry(
            company=comp,
            domain="unstop.com",
            source_name="Unstop",
            source_type="API",
            title=title,
            location=loc_norm,
            description=full_desc,
            source_url=job_url,
            fallback_url="https://unstop.com/jobs",
            posted_at=row.get("approved_date") or row.get("updated_at"),
            min_yoe=0,
            salary_min=s_min,
            salary_max=s_max,
            is_remote=is_rem,
        )
        if ext_id:
            entry["external_id"] = ext_id
        items.append(entry)
    return items


async def fetch_internshala_fresher(
    client: httpx.AsyncClient,
    query: str = "",
    *,
    max_pages_per_section: int = 35,
    concurrency: int = 6,
) -> List[Dict[str, Any]]:
    """Fetch live fresher jobs (0-3 yrs) and internships from Internshala public HTML pages."""
    sem = asyncio.Semaphore(max(1, concurrency))
    items: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    async def _fetch_section_page(section: str, pg: int) -> str:
        url = f"https://internshala.com/{section}/" if pg == 1 else f"https://internshala.com/{section}/page-{pg}/"
        for attempt in range(3):
            async with sem:
                resp = await _safe_get(client, url)
            if resp and resp.status_code == 200 and resp.text:
                return resp.text
            if attempt < 2:
                await asyncio.sleep(0.35 * (attempt + 1))
        return ""

    for section in ("fresher-jobs", "internships"):
        first_html = await _fetch_section_page(section, 1)
        if not first_html:
            continue
        total_match = re.search(
            r"(\d[\d,]*)\s*(?:Total\s*)?(?:Fresher\s*Jobs|Internships)",
            first_html,
            re.IGNORECASE,
        )
        est_pages = 10
        if total_match:
            total_val = int(total_match.group(1).replace(",", ""))
            est_pages = max(1, (total_val + 39) // 40)
        last_page = min(max_pages_per_section, est_pages)

        html_pages: List[str] = [first_html]
        if last_page > 1:
            rest = await asyncio.gather(*(_fetch_section_page(section, p) for p in range(2, last_page + 1)))
            html_pages.extend(h for h in rest if h)

        for html_text in html_pages:
            try:
                doc = lxml_html.fromstring(html_text)
            except Exception:
                continue
            for card in doc.xpath('//div[contains(@class,"individual_internship") and @internshipid]'):
                iid = str(card.get("internshipid") or "").strip()
                title_nodes = card.xpath('.//a[@id="job_title"]/text() | .//h2[contains(@class,"job-internship-name")]//text()')
                title = re.sub(r"\s+", " ", "".join(title_nodes)).strip()
                if not title:
                    continue
                if section == "internships" and "intern" not in title.lower():
                    title = f"{title} Internship"

                comp_nodes = card.xpath('.//p[contains(@class,"company-name")]//text()')
                comp = re.sub(r"\s+", " ", "".join(comp_nodes)).strip() or "Company"
                loc_nodes = card.xpath('.//*[contains(@class,"locations")]//text()')
                raw_loc = re.sub(r"\s+", " ", " ".join(t.strip() for t in loc_nodes if t.strip())).strip(" ,")
                skill_nodes = card.xpath('.//*[contains(@class,"job_skill")]//text()')
                skills = [re.sub(r"\s+", " ", s).strip() for s in skill_nodes if s.strip()]
                detail_lines = [
                    re.sub(r"\s+", " ", t).strip()
                    for t in card.xpath('.//*[contains(@class,"row-1-item")]//text() | .//*[contains(@class,"about_job")]//text() | .//*[contains(@class,"status-")]//text()')
                    if t.strip()
                ]
                detail_blob = " | ".join(detail_lines)
                if _TIMESJOBS_HIGHER_EXP_DESC_RE.search(f"{title} {detail_blob}"):
                    continue
                if section == "fresher-jobs" and extract_required_yoe(title, detail_blob) > 0:
                    continue

                is_rem = "work from home" in raw_loc.lower() or "remote" in raw_loc.lower()
                if is_rem:
                    loc_norm = _format_india_location(raw_loc, "Remote (India)") or "Remote (India)"
                else:
                    loc_norm = _format_india_location(raw_loc, "India")
                    if not loc_norm:
                        continue

                s_min, s_max = _parse_inr_salary_bounds(detail_blob)
                if s_min is not None and "/month" in detail_blob.lower() and s_min < 100000:
                    s_min = round(s_min * 12.0, 2)
                    s_max = round((s_max or s_min) * 12.0, 2)

                href = str(card.get("data-href") or "").strip()
                if not href:
                    a_hrefs = card.xpath('.//a[@id="job_title"]/@href')
                    href = str(a_hrefs[0]).strip() if a_hrefs else ""
                job_url = urljoin("https://internshala.com", href) if href else f"https://internshala.com/{section}/"

                desc_parts = [detail_blob or title]
                if skills:
                    desc_parts.append("Skills: " + ", ".join(dict.fromkeys(skills)))
                full_desc = " | ".join(p for p in desc_parts if p)

                if not _matches_optional_query(query, title, comp, full_desc):
                    continue

                posted_raw = next(
                    (ln for ln in detail_lines if any(u in ln.lower() for u in ("today", "just now", "day", "week", "hour", "month"))),
                    None,
                )
                ext_id = f"internshala-{iid}" if iid else ""
                key = ext_id or f"{comp.lower()}::{title.lower()}::{loc_norm.lower()}"
                if key in seen_ids:
                    continue
                seen_ids.add(key)

                entry = _build_entry(
                    company=comp,
                    domain="internshala.com",
                    source_name="Internshala",
                    source_type="SCRAPER",
                    title=title,
                    location=loc_norm,
                    description=full_desc,
                    source_url=job_url,
                    fallback_url=f"https://internshala.com/{section}/",
                    posted_at=posted_raw,
                    min_yoe=0,
                    salary_min=s_min,
                    salary_max=s_max,
                    is_remote=is_rem,
                )
                if ext_id:
                    entry["external_id"] = ext_id
                items.append(entry)
    return items
