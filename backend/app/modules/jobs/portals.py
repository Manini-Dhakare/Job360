"""Canonical job portal normalization taxonomy and SQL filter builders.

Maps fragmented raw `source_platform` / `source_name` values (e.g. `JobHai` vs `Job Hai`,
`Hirist` vs `hirist.com`, `WeWorkRemotely` vs `We Work Remotely`, `Remote OK` vs `RemoteOK`,
`Workday Careers` vs `myworkdayjobs.com`, and 350+ direct company sites) into clean canonical
portals shared across `/api/v1/jobs/sources`, `/api/v1/jobs/search`, and the Explore dropdown.
"""
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Tuple

from sqlalchemy import and_, false as sql_false, func, literal, or_

from app.modules.jobs.aggregators import INDIA_LOCATIONS
from app.modules.jobs.models import Job, JobSource


@dataclass(frozen=True)
class PortalDef:
    value: str
    label: str
    raw_sources: Tuple[str, ...]
    aliases: Tuple[str, ...] = ()
    is_catchall: bool = False


ALL_JOBS_VALUE = "All Jobs"
ALL_INDIA_PORTALS_VALUE = ""
ALL_GLOBAL_REMOTE_VALUE = "Global Remote"
ALL_INTERNATIONAL_VALUE = "All International"
COMPANY_PORTALS_VALUE = "Company Career"
OTHER_REMOTE_PORTALS_VALUE = "Other Remote Portals"
OTHER_INTERNATIONAL_PORTALS_VALUE = "Other International Portals"

ALL_JOBS_ALIASES: FrozenSet[str] = frozenset(
    {
        "all jobs",
        "all portals",
        "all jobs (remote + non-remote)",
        "all jobs (remote + non remote)",
        "all jobs - remote + non-remote",
    }
)

ALL_INTERNATIONAL_ALIASES: FrozenSet[str] = frozenset(
    {
        "all international",
        "all international portals",
        "international portals",
        "international (non-remote)",
        "all international (non-remote)",
    }
)

GLOBAL_REMOTE_ALIASES: FrozenSet[str] = frozenset(
    {
        "global remote",
        "all remote",
        "all global remote",
        "remote only",
        "remote_global",
    }
)

ALL_INDIA_ALIASES: FrozenSet[str] = frozenset(
    {
        "all india portals",
        "all india",
        "india portals",
        "all india portals (non remote)",
    }
)


INDIA_PORTAL_DEFS: Tuple[PortalDef, ...] = (
    PortalDef("Naukri", "Naukri", ("naukri", "naukri.com", "naukrifastforward")),
    PortalDef("WorkIndia", "WorkIndia", ("workindia", "workindia.in")),
    PortalDef("Job Hai", "Job Hai", ("jobhai", "job hai", "jobhai.com"), ("jobhai", "job hai")),
    PortalDef("Apna", "Apna", ("apna", "apna jobs", "apna.co"), ("apna", "apna jobs")),
    PortalDef("Careerjet India", "Careerjet India", ("careerjet india", "careerjet"), ("careerjet",)),
    PortalDef("IIMJobs", "IIMJobs", ("iimjobs", "iim jobs", "iimjobs.com"), ("iimjobs", "iim jobs")),
    PortalDef(
        "LinkedIn India",
        "LinkedIn India",
        ("linkedin india", "linkedin", "in.linkedin.com"),
        ("linkedin", "linkedin india"),
    ),
    PortalDef("Foundit", "Foundit", ("foundit", "foundit.in", "monster india")),
    PortalDef("Adzuna India", "Adzuna India", ("adzuna india", "adzuna"), ("adzuna", "adzuna india")),
    PortalDef(
        "Indeed India",
        "Indeed India",
        ("indeed india", "indeed", "easyhiring_indeed", "in.indeed.com"),
        ("indeed", "indeed india"),
    ),
    PortalDef("Internshala", "Internshala", ("internshala", "internshala.com")),
    PortalDef("Unstop", "Unstop", ("unstop", "unstop.com"), ("unstop", "unstop jobs", "unstop internships")),
    PortalDef("Hirist", "Hirist", ("hirist", "hirist.com"), ("hirist", "hirist.com")),
    PortalDef("Glassdoor", "Glassdoor", ("glassdoor", "glassdoor india", "glassdoor.co.in")),
    PortalDef(
        "Wellfound",
        "Wellfound",
        ("wellfound (api.sh)", "wellfound", "angel.co", "angellist"),
        ("wellfound", "wellfound (api.sh)"),
    ),
    PortalDef(
        "SmartRecruiters ATS",
        "SmartRecruiters ATS",
        ("smartrecruiters ats", "smartrecruiters india", "smart recruiters jobs", "smartrecruiters.com", "smartrecruiters"),
        ("smartrecruiters", "smartrecruiters ats", "smartrecruiters india"),
    ),
    PortalDef(
        "Greenhouse ATS",
        "Greenhouse ATS",
        ("greenhouse ats", "boards.greenhouse.io", "greenhouse"),
        ("greenhouse", "greenhouse ats"),
    ),
    PortalDef(
        "Workday ATS",
        "Workday ATS",
        ("workday careers", "workday ats", "myworkdayjobs.com", "workday"),
        ("workday", "workday ats", "workday careers"),
    ),
    PortalDef(
        "Apprenticeship India",
        "Apprenticeship India",
        ("apprenticeship india", "apprenticeship", "naps"),
        ("apprenticeship", "apprenticeship india", "naps"),
    ),
    PortalDef("Freshersworld", "Freshersworld", ("freshersworld", "freshersworld.com")),
    PortalDef(
        "Michael Page",
        "Michael Page India",
        ("michael page india", "michael page"),
        ("michael page", "michael page india"),
    ),
    PortalDef(
        "Placement India",
        "Placement India",
        ("placement india", "placementindia", "placement"),
        ("placement", "placementindia", "placement india"),
    ),
    PortalDef("Lever ATS", "Lever ATS", ("lever ats", "jobs.lever.co", "lever"), ("lever", "lever ats")),
    PortalDef("CATS", "CATS", ("cats",)),
    PortalDef(
        "Randstad",
        "Randstad India",
        ("randstad india", "randstad", "randstand"),
        ("randstad", "randstad india", "randstand"),
    ),
    PortalDef(
        "Workable ATS",
        "Workable ATS",
        ("workable ats", "workable.com", "workable"),
        ("workable", "workable ats"),
    ),
    PortalDef(
        "Ashby ATS",
        "Ashby ATS",
        ("ashby ats", "ashbyhq.com", "ashby"),
        ("ashby", "ashby ats"),
    ),
    PortalDef("Cutshort", "Cutshort", ("cutshort", "cutshort.io")),
    PortalDef("Shine", "Shine", ("shine", "shine.com")),
    PortalDef("Vahan", "Vahan", ("vahan", "vahan.ai")),
    PortalDef(
        "TeamLease",
        "TeamLease",
        ("teamlease", "teamlease digital"),
        ("teamlease", "teamlease digital"),
    ),
    PortalDef(
        "YC Work at a Startup",
        "YC Work at a Startup",
        ("yc work at a startup", "hn who is hiring (yc)", "workatastartup.com"),
        ("yc", "yc work at a startup"),
    ),
    PortalDef("Recruitee ATS", "Recruitee ATS", ("recruitee ats", "recruitee"), ("recruitee", "recruitee ats")),
    PortalDef("SimplyHired", "SimplyHired", ("simplyhired",)),
    PortalDef("Recruiterbox", "Recruiterbox", ("recruiterbox",)),
    PortalDef("CIEL HR", "CIEL HR", ("ciel hr", "cielhr", "ciel"), ("ciel", "cielhr", "ciel hr")),
    PortalDef(
        "ManpowerGroup",
        "ManpowerGroup Services India",
        ("manpowergroup india", "manpowergroup services india", "manpowergroup"),
        ("manpowergroup", "manpowergroup india", "manpowergroup services india"),
    ),
    PortalDef("Instahyre", "Instahyre", ("instahyre", "instahyre.com")),
    PortalDef("Manatal", "Manatal", ("manatal", "manatal.com")),
    PortalDef("Quikr", "QuikrJobs", ("quikrjobs", "quikr"), ("quikr", "quikrjobs")),
    PortalDef("Jooble", "Jooble India", ("jooble", "jooble india"), ("jooble", "jooble india")),
    PortalDef("Sulekha", "Sulekha", ("sulekha",)),
    PortalDef("TimesJobs", "TimesJobs", ("timesjobs", "timesjobs.com", "timesjobs fresher"), ("timesjobs", "timesjobs fresher", "timesjobs.com")),
    PortalDef("NCS", "NCS (National Career Service)", ("ncs", "national career service"), ("ncs", "national career service")),
    PortalDef("Jora", "Jora India", ("jora", "jora india"), ("jora", "jora india")),
    PortalDef(
        COMPANY_PORTALS_VALUE,
        "Company Portals & Direct Sites",
        (),
        ("company career", "company career portal", "company portals", "company portals & direct sites"),
        is_catchall=True,
    ),
)


REMOTE_PORTAL_DEFS: Tuple[PortalDef, ...] = (
    PortalDef(
        "Internshala Remote",
        "Internshala (Remote)",
        ("internshala", "internshala.com", "internshala remote"),
        ("internshala remote", "internshala (remote)"),
    ),
    PortalDef(
        "Himalayas Remote",
        "Himalayas (Remote)",
        ("himalayas remote", "himalayas india", "himalayas"),
        ("himalayas", "himalayas remote", "himalayas (remote)"),
    ),
    PortalDef(
        "Wellfound Remote",
        "Wellfound (Remote)",
        ("wellfound (api.sh)", "wellfound", "angel.co", "angellist", "wellfound remote"),
        ("wellfound remote", "wellfound (remote)"),
    ),
    PortalDef("Jobspresso", "Jobspresso", ("jobspresso",)),
    PortalDef(
        "Indeed India Remote",
        "Indeed India (Remote)",
        ("indeed india", "indeed", "easyhiring_indeed", "in.indeed.com", "indeed india remote"),
        ("indeed india remote", "indeed india (remote)"),
    ),
    PortalDef(
        "IIMJobs Remote",
        "IIMJobs (Remote)",
        ("iimjobs", "iim jobs", "iimjobs.com", "iimjobs remote"),
        ("iimjobs remote", "iimjobs (remote)"),
    ),
    PortalDef(
        "Job Hai Remote",
        "Job Hai (Remote)",
        ("jobhai", "job hai", "jobhai.com", "job hai remote"),
        ("job hai remote", "job hai (remote)"),
    ),
    PortalDef(
        "We Work Remotely",
        "We Work Remotely",
        ("we work remotely", "weworkremotely"),
        ("we work remotely", "weworkremotely"),
    ),
    PortalDef("DailyRemote", "DailyRemote", ("dailyremote",)),
    PortalDef(
        "Adzuna Remote",
        "Adzuna (Remote)",
        ("adzuna remote", "adzuna india", "adzuna"),
        ("adzuna remote", "adzuna global remote", "adzuna (remote)"),
    ),
    PortalDef(
        "Hirist Remote",
        "Hirist (Remote)",
        ("hirist", "hirist.com", "hirist remote"),
        ("hirist remote", "hirist (remote)"),
    ),
    PortalDef(
        "Jobicy Remote",
        "Jobicy (Remote)",
        ("jobicy remote", "jobicy", "jobicy india"),
        ("jobicy", "jobicy remote", "jobicy (remote)"),
    ),
    PortalDef(
        "Greenhouse Remote ATS",
        "Greenhouse ATS (Remote)",
        ("greenhouse remote ats", "greenhouse ats", "boards.greenhouse.io", "greenhouse"),
        ("greenhouse remote ats", "greenhouse ats (remote)", "greenhouse remote"),
    ),
    PortalDef(
        "WorkIndia Remote",
        "WorkIndia (Remote)",
        ("workindia", "workindia.in", "workindia remote"),
        ("workindia remote", "workindia (remote)"),
    ),
    PortalDef(
        "Arbeitnow Remote",
        "Arbeitnow (Remote)",
        ("arbeitnow remote", "arbeitnow"),
        ("arbeitnow remote", "arbeitnow (remote)"),
    ),
    PortalDef(
        "Careerjet India Remote",
        "Careerjet India (Remote)",
        ("careerjet india", "careerjet", "careerjet india remote"),
        ("careerjet india remote", "careerjet india (remote)"),
    ),
    PortalDef(
        "SmartRecruiters Remote",
        "SmartRecruiters ATS (Remote)",
        ("smartrecruiters ats", "smartrecruiters india", "smart recruiters jobs", "smartrecruiters.com", "smartrecruiters", "smartrecruiters remote"),
        ("smartrecruiters remote", "smartrecruiters ats (remote)"),
    ),
    PortalDef(
        "LinkedIn Remote",
        "LinkedIn India (Remote)",
        ("linkedin india", "linkedin", "in.linkedin.com", "linkedin remote"),
        ("linkedin remote", "linkedin india (remote)"),
    ),
    PortalDef(
        "Ashby Remote",
        "Ashby ATS (Remote)",
        ("ashby ats", "ashbyhq.com", "ashby", "ashby remote"),
        ("ashby remote", "ashby ats (remote)"),
    ),
    PortalDef(
        "Unstop Remote",
        "Unstop (Remote)",
        ("unstop", "unstop.com", "unstop remote"),
        ("unstop remote", "unstop (remote)"),
    ),
    PortalDef("RemoteOK", "RemoteOK", ("remoteok", "remote ok"), ("remoteok", "remote ok")),
    PortalDef("Jobgether", "Jobgether", ("jobgether",)),
    PortalDef("TimesJobs Remote", "TimesJobs (Remote)", ("timesjobs", "timesjobs remote"), ("timesjobs remote", "timesjobs (remote)")),
    PortalDef(
        "Naukri Remote",
        "Naukri (Remote)",
        ("naukri", "naukri.com", "naukrifastforward", "naukri remote"),
        ("naukri remote", "naukri (remote)"),
    ),
    PortalDef(
        "Foundit Remote",
        "Foundit (Remote)",
        ("foundit", "foundit.in", "monster india", "foundit remote"),
        ("foundit remote", "foundit (remote)"),
    ),
    PortalDef(
        "Lever Remote",
        "Lever ATS (Remote)",
        ("lever ats", "jobs.lever.co", "lever", "lever remote"),
        ("lever remote", "lever ats (remote)"),
    ),
    PortalDef(
        "Glassdoor Remote",
        "Glassdoor (Remote)",
        ("glassdoor", "glassdoor india", "glassdoor.co.in", "glassdoor remote"),
        ("glassdoor remote", "glassdoor (remote)"),
    ),
    PortalDef(
        "CATS Remote",
        "CATS (Remote)",
        ("cats",),
        ("cats remote", "cats (remote)"),
    ),
    PortalDef(
        "Workable Remote",
        "Workable ATS (Remote)",
        ("workable ats", "workable.com", "workable"),
        ("workable remote", "workable ats (remote)"),
    ),
    PortalDef(
        "Cutshort Remote",
        "Cutshort (Remote)",
        ("cutshort", "cutshort.io"),
        ("cutshort remote", "cutshort (remote)"),
    ),
    PortalDef(
        "Working Nomads Remote",
        "Working Nomads",
        ("working nomads remote", "working nomads"),
        ("working nomads", "working nomads remote"),
    ),
    PortalDef("Remotive Remote", "Remotive", ("remotive remote", "remotive"), ("remotive", "remotive remote")),
    PortalDef(
        "Workday Remote",
        "Workday ATS (Remote)",
        ("workday careers", "workday ats", "myworkdayjobs.com", "workday"),
        ("workday remote", "workday ats (remote)"),
    ),
    PortalDef(
        "Michael Page Remote",
        "Michael Page India (Remote)",
        ("michael page india", "michael page"),
        ("michael page remote", "michael page india (remote)"),
    ),
    PortalDef("NoDesk", "NoDesk", ("nodesk",)),
    PortalDef(
        OTHER_REMOTE_PORTALS_VALUE,
        "Other Remote Portals",
        (),
        ("other remote portals", "india & ats remote boards"),
        is_catchall=True,
    ),
)


INTERNATIONAL_PORTAL_DEFS: Tuple[PortalDef, ...] = (
    PortalDef(
        "International TimesJobs",
        "International TimesJobs",
        ("timesjobs", "timesjobs.com", "international timesjobs"),
        (
            "international timesjobs",
            "timesjobs global",
            "timesjobs (global)",
            "timesjobs international",
        ),
    ),
    PortalDef(
        "Arbeitnow International",
        "Arbeitnow (International)",
        ("arbeitnow", "arbeitnow international"),
        ("arbeitnow", "arbeitnow international", "arbeitnow (international)"),
    ),
    PortalDef(
        OTHER_INTERNATIONAL_PORTALS_VALUE,
        "Other International Portals",
        (),
        ("other international portals",),
        is_catchall=True,
    ),
)


_RAW_TO_INDIA_PORTAL: Dict[str, str] = {}
_KEY_TO_INDIA_DEF: Dict[str, PortalDef] = {}
for _p in INDIA_PORTAL_DEFS:
    _KEY_TO_INDIA_DEF[_p.value.lower()] = _p
    for _alias in _p.aliases:
        _KEY_TO_INDIA_DEF[_alias.lower()] = _p
    for _raw in _p.raw_sources:
        _RAW_TO_INDIA_PORTAL[_raw.lower()] = _p.value
        _KEY_TO_INDIA_DEF.setdefault(_raw.lower(), _p)

_NAMED_INDIA_RAW_VALUES: Tuple[str, ...] = tuple(sorted(_RAW_TO_INDIA_PORTAL.keys()))

_RAW_TO_REMOTE_PORTAL: Dict[str, str] = {}
_KEY_TO_REMOTE_DEF: Dict[str, PortalDef] = {}
for _p in REMOTE_PORTAL_DEFS:
    _KEY_TO_REMOTE_DEF[_p.value.lower()] = _p
    for _alias in _p.aliases:
        _KEY_TO_REMOTE_DEF[_alias.lower()] = _p
    for _raw in _p.raw_sources:
        _RAW_TO_REMOTE_PORTAL[_raw.lower()] = _p.value
        if _raw.lower() not in _KEY_TO_INDIA_DEF and _raw.lower() != "arbeitnow":
            _KEY_TO_REMOTE_DEF.setdefault(_raw.lower(), _p)

_NAMED_REMOTE_RAW_VALUES: Tuple[str, ...] = tuple(sorted(_RAW_TO_REMOTE_PORTAL.keys()))

_RAW_TO_INTERNATIONAL_PORTAL: Dict[str, str] = {}
_KEY_TO_INTERNATIONAL_DEF: Dict[str, PortalDef] = {}
for _p in INTERNATIONAL_PORTAL_DEFS:
    _KEY_TO_INTERNATIONAL_DEF[_p.value.lower()] = _p
    for _alias in _p.aliases:
        _KEY_TO_INTERNATIONAL_DEF[_alias.lower()] = _p
    for _raw in _p.raw_sources:
        _RAW_TO_INTERNATIONAL_PORTAL[_raw.lower()] = _p.value
        if _raw.lower() not in _KEY_TO_INDIA_DEF:
            _KEY_TO_INTERNATIONAL_DEF.setdefault(_raw.lower(), _p)

_NAMED_INTERNATIONAL_RAW_VALUES: Tuple[str, ...] = tuple(sorted(_RAW_TO_INTERNATIONAL_PORTAL.keys()))

ALL_CANONICAL_INDIA_DROPDOWN_LOWERS: FrozenSet[str] = frozenset(_KEY_TO_INDIA_DEF.keys())
ALL_CANONICAL_REMOTE_DROPDOWN_LOWERS: FrozenSet[str] = frozenset(_KEY_TO_REMOTE_DEF.keys()) | GLOBAL_REMOTE_ALIASES
ALL_CANONICAL_INTERNATIONAL_DROPDOWN_LOWERS: FrozenSet[str] = (
    frozenset(_KEY_TO_INTERNATIONAL_DEF.keys()) | ALL_INTERNATIONAL_ALIASES
)


def is_remote_portal_filter(source_filter: Optional[str]) -> bool:
    low = (source_filter or "").strip().lower()
    return bool(low) and (low in GLOBAL_REMOTE_ALIASES or low in _KEY_TO_REMOTE_DEF)


def is_international_portal_filter(source_filter: Optional[str]) -> bool:
    low = (source_filter or "").strip().lower()
    return bool(low) and (low in ALL_INTERNATIONAL_ALIASES or low in _KEY_TO_INTERNATIONAL_DEF)


def resolve_portal_def(
    source_filter: Optional[str],
    effective_remote: Optional[bool] = None,
    effective_international: bool = False,
) -> Optional[PortalDef]:
    low = (source_filter or "").strip().lower()
    if (
        not low
        or low in ALL_JOBS_ALIASES
        or low in ALL_INDIA_ALIASES
        or low in GLOBAL_REMOTE_ALIASES
        or low in ALL_INTERNATIONAL_ALIASES
    ):
        return None
    if effective_international or low in _KEY_TO_INTERNATIONAL_DEF:
        return _KEY_TO_INTERNATIONAL_DEF.get(low) or _KEY_TO_INDIA_DEF.get(low)
    if effective_remote is True:
        return _KEY_TO_REMOTE_DEF.get(low) or _KEY_TO_INDIA_DEF.get(low)
    return _KEY_TO_INDIA_DEF.get(low) or _KEY_TO_REMOTE_DEF.get(low) or _KEY_TO_INTERNATIONAL_DEF.get(low)


def canonicalize_raw_source(raw_source: Optional[str], is_remote: bool, is_india: bool = True) -> str:
    low = (raw_source or "").strip().lower()
    if is_remote:
        return _RAW_TO_REMOTE_PORTAL.get(low, OTHER_REMOTE_PORTALS_VALUE)
    if not is_india:
        return _RAW_TO_INTERNATIONAL_PORTAL.get(low, OTHER_INTERNATIONAL_PORTALS_VALUE)
    return _RAW_TO_INDIA_PORTAL.get(low, COMPANY_PORTALS_VALUE)


def build_sql_source_predicate(
    source_filter: Optional[str],
    effective_remote: Optional[bool] = None,
    effective_international: bool = False,
):
    """Return SQLAlchemy boolean expression matching the canonical portal group (or fallback substring)."""
    raw = (source_filter or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if (
        low in ALL_JOBS_ALIASES
        or low in GLOBAL_REMOTE_ALIASES
        or low in ALL_INDIA_ALIASES
        or low in ALL_INTERNATIONAL_ALIASES
    ):
        return None

    pdef = resolve_portal_def(raw, effective_remote, effective_international)
    if pdef is not None:
        if pdef.is_catchall:
            if pdef.value == OTHER_REMOTE_PORTALS_VALUE:
                excluded = _NAMED_REMOTE_RAW_VALUES
            elif pdef.value == OTHER_INTERNATIONAL_PORTALS_VALUE:
                excluded = _NAMED_INTERNATIONAL_RAW_VALUES
            else:
                excluded = _NAMED_INDIA_RAW_VALUES
            return or_(
                and_(Job.source_platform.isnot(None), func.lower(Job.source_platform).notin_(excluded)),
                and_(
                    Job.source_platform.is_(None),
                    func.lower(func.coalesce(JobSource.source_name, "")).notin_(excluded),
                ),
            )
        if pdef.raw_sources:
            return or_(
                func.lower(Job.source_platform).in_(pdef.raw_sources),
                and_(Job.source_platform.is_(None), func.lower(JobSource.source_name).in_(pdef.raw_sources)),
            )
        return sql_false()

    escaped = raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return or_(
        Job.source_platform.ilike(f"%{escaped}%", escape="\\"),
        JobSource.source_name.ilike(f"%{escaped}%", escape="\\"),
    )


def matches_source_bucket(
    source_name: str,
    source_filter: Optional[str],
    effective_remote: Optional[bool] = None,
    effective_international: bool = False,
) -> bool:
    """In-memory check symmetric with `build_sql_source_predicate`."""
    raw = (source_filter or "").strip()
    if not raw:
        return True
    low = raw.lower()
    if (
        low in ALL_JOBS_ALIASES
        or low in GLOBAL_REMOTE_ALIASES
        or low in ALL_INDIA_ALIASES
        or low in ALL_INTERNATIONAL_ALIASES
    ):
        return True
    src_low = (source_name or "").strip().lower()
    pdef = resolve_portal_def(raw, effective_remote, effective_international)
    if pdef is not None:
        if pdef.is_catchall:
            if pdef.value == OTHER_REMOTE_PORTALS_VALUE:
                excluded = _NAMED_REMOTE_RAW_VALUES
            elif pdef.value == OTHER_INTERNATIONAL_PORTALS_VALUE:
                excluded = _NAMED_INTERNATIONAL_RAW_VALUES
            else:
                excluded = _NAMED_INDIA_RAW_VALUES
            return src_low not in excluded
        return src_low in pdef.raw_sources
    return low in src_low


# Prioritize high-frequency India markers first for fast short-circuit SQL evaluation across 4.5L+ rows
_FAST_INDIA_LEADING_TOKENS: Tuple[str, ...] = (
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "hyderābād",
    "mumbai",
    "pune",
    "chennai",
    "delhi",
    "noida",
    "gurgaon",
    "gurugram",
    "kolkata",
    "calcutta",
    "ahmedabad",
    "gandhinagar",
    "gāndhīnagar",
    "faridabad",
    "farīdābād",
    "ghaziabad",
    "karnataka",
    "maharashtra",
    "telangana",
    "tamil nadu",
    "uttar pradesh",
    "haryana",
    "punjab",
    "andhra pradesh",
    "gujarat",
    "west bengal",
    "kerala",
    "rajasthan",
)

_ALL_SQL_INDIA_TOKENS: Tuple[str, ...] = tuple(
    dict.fromkeys(
        list(_FAST_INDIA_LEADING_TOKENS) + [tok.lower() for tok in INDIA_LOCATIONS if tok.lower() not in _FAST_INDIA_LEADING_TOKENS]
    )
)


def build_sql_india_predicate():
    """SQL approximation of `is_india_job` supporting Indian cities, diacritics, and India remote titles."""
    loc_low = func.lower(func.coalesce(Job.location, ""))
    title_low = func.lower(func.coalesce(Job.title, ""))

    loc_india_match = or_(loc_low == "in", *[loc_low.like(f"%{tok}%") for tok in _ALL_SQL_INDIA_TOKENS])
    explicit_foreign_without_india = and_(
        or_(
            loc_low.like("%indiana%"),
            loc_low.like("%niagara%"),
            loc_low.like("%united states%"),
            loc_low.like("%usa%"),
            loc_low.like("%united kingdom%"),
            loc_low.like("%canada%"),
            loc_low.like("%germany%"),
            loc_low.like("%france%"),
            loc_low.like("%australia%"),
        ),
        ~or_(loc_low.like("%india,%"), loc_low.like("% india%"), loc_low == "india"),
    )
    clean_india_loc = and_(loc_india_match, ~explicit_foreign_without_india)
    remote_title_india = and_(
        or_(loc_low.like("%remote%"), loc_low.like("%work from home%"), loc_low.like("%anywhere%")),
        title_low.like("%india%"),
    )
    return or_(clean_india_loc, remote_title_india)


def build_sql_international_predicate():
    """SQL predicate matching non-remote jobs located outside India."""
    return and_(Job.is_remote.is_(False), ~build_sql_india_predicate())


def build_sql_strict_remote_predicate():
    """Exclude obvious hybrid / onsite titles or locations when strict remote mode is active."""
    loc_low = func.lower(func.coalesce(Job.location, ""))
    title_low = func.lower(func.coalesce(Job.title, ""))
    return and_(
        Job.is_remote.is_(True),
        ~loc_low.like("%hybrid%"),
        ~title_low.like("%hybrid%"),
        ~loc_low.like("%on-site%"),
        ~loc_low.like("%onsite%"),
    )
