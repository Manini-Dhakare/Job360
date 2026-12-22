"""Email and SMS OTP Delivery Helpers"""
import asyncio
import re
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, formatdate
from urllib.parse import quote_plus
import httpx
from fastapi import HTTPException, status

from app.core.config import settings
from app.core.logging import logger

_FREE_WEBMAIL_DOMAINS = ("@gmail.com", "@yahoo.com", "@outlook.com", "@hotmail.com")

_NON_IT_KEYWORDS = (
    "accounting",
    "marketing",
    "recruiter",
    "hr",
    "human resource",
    "sales",
    "account executive",
    "finance",
    "financial",
    "credit",
    "collections",
    "business analyst",
    "business category",
    "growth lead",
    "risk analytics",
    "risk & decision",
    "product manager",
    "operations",
    "support",
    "process associate",
    "bpo",
    "content",
    "copywriter",
    "legal",
    "admin",
)


def classify_job_track(text: str | None) -> str:
    """Return 'NON_IT' if role text matches non-IT domains, otherwise 'IT'."""
    lower = (text or "").lower()
    return "NON_IT" if any(kw in lower for kw in _NON_IT_KEYWORDS) else "IT"


_WALKIN_MARKERS = (
    "walk-in",
    "walk in",
    "walkin",
    "hiring drive",
    "interview drive",
    "open interview",
    "direct interview",
    "job fair",
    "campus drive",
)


def is_walkin_listing(title: str | None, description: str | None = None) -> bool:
    """True when the posting is a walk-in / hiring drive, the way Naukri labels them."""
    blob = f"{title or ''} {description or ''}".lower()
    return any(marker in blob for marker in _WALKIN_MARKERS)


_EXCLUDED_COMPANIES = {"meesho", "flipkart", "flipcard"}


def _is_excluded_company(company_name: str | None) -> bool:
    """Return True if the company is in the excluded list (e.g. Meesho, Flipkart)."""
    if not company_name:
        return False
    lower = company_name.strip().lower()
    return any(ex in lower for ex in _EXCLUDED_COMPANIES)


def _build_job360_apply_url(job: dict) -> str:
    """Build the Job360 explore URL for a job so the user opens Job360 first and clicks Apply Now there."""
    base = (settings.FRONTEND_URL or "http://localhost:3000").rstrip("/")
    job_id = str(job.get("job_id") or "").strip()
    if job_id:
        return f"{base}/explore?job_id={quote_plus(job_id)}"
    return f"{base}/explore"


def _send_smtp_sync(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
    ics_content: str | None = None,
) -> None:
    sender = settings.SMTP_USER or settings.SENDER_EMAIL

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("Job360", sender))
    msg["Reply-To"] = formataddr(("Job360", sender))
    msg["To"] = to_email
    msg["Date"] = formatdate(localtime=True)
    # Let the SMTP provider (e.g. Gmail) generate its own authentic Message-ID
    # and avoid automated/bulk headers that trigger spam filters on consumer SMTP.
    msg.set_content(body_text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")
    if ics_content:
        msg.add_alternative(ics_content, subtype="calendar", params={"method": "REQUEST"})

    if settings.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)


async def _deliver_email(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str,
    *,
    categories: list[str] | None = None,
    raise_on_failure: bool = True,
) -> bool:
    """Deliver a transactional email via configured SMTP or SendGrid."""
    smtp_host, _, smtp_user, smtp_password, _ = _normalized_smtp_config()
    sendgrid_key = (settings.SENDGRID_API_KEY or "").strip()
    sender_email = (settings.SENDER_EMAIL or "").strip()

    if smtp_host and smtp_user and smtp_password:
        try:
            await asyncio.to_thread(_send_smtp_sync, to_email, subject, body_text, body_html)
            logger.info(f"Email '{subject}' delivered via SMTP ({smtp_host}) to {to_email}")
            return True
        except Exception as exc:
            logger.error(f"SMTP email delivery failed for '{subject}': {exc}")
            if raise_on_failure:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to send email via SMTP. Please verify SMTP settings.",
                )
            return False

    if sendgrid_key:
        if sender_email.lower().endswith(_FREE_WEBMAIL_DOMAINS):
            logger.warning(
                f"SENDER_EMAIL ({sender_email}) is a free webmail address sent via SendGrid; "
                "DMARC alignment may route emails to Spam. Configure Gmail SMTP (SMTP_HOST=smtp.gmail.com) "
                "or use a verified custom domain."
            )
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    headers={
                        "Authorization": f"Bearer {sendgrid_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "personalizations": [{"to": [{"email": to_email}]}],
                        "from": {"email": sender_email, "name": "Job360"},
                        "reply_to": {"email": sender_email, "name": "Job360"},
                        "subject": subject,
                        "categories": categories or ["transactional"],
                        "headers": {
                            "Auto-Submitted": "auto-generated",
                            "X-Auto-Response-Suppress": "OOF, AutoReply",
                        },
                        "tracking_settings": {
                            "click_tracking": {"enable": False, "enable_text": False},
                            "open_tracking": {"enable": False},
                        },
                        "content": [
                            {"type": "text/plain", "value": body_text},
                            {"type": "text/html", "value": body_html},
                        ],
                    },
                )
                if resp.status_code not in (200, 202):
                    raise RuntimeError(f"SendGrid returned {resp.status_code}: {resp.text}")
            logger.info(f"Email '{subject}' delivered via SendGrid to {to_email}")
            return True
        except Exception as exc:
            logger.error(f"SendGrid email delivery failed for '{subject}': {exc}")
            if raise_on_failure:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to send email via SendGrid. Please verify SENDGRID_API_KEY.",
                )
            return False

    log_fn = logger.error if raise_on_failure else logger.warning
    log_fn(f"Email '{subject}' skipped: neither SMTP nor SENDGRID_API_KEY is configured.")
    if raise_on_failure:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Email service is not configured on the server. "
                "Set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD (or SENDGRID_API_KEY) in backend/.env or Render."
            ),
        )
    return False


async def send_otp_email(to_email: str, otp: str) -> None:
    """Send 6-digit sign-in OTP to the user's email address via SMTP or SendGrid."""
    subject = "Your Job360 verification code"
    body_text = (
        f"Hi,\n\n"
        f"Your Job360 verification code is {otp}.\n\n"
        f"This code is valid for 10 minutes. If you did not request this, you can ignore this email.\n\n"
        f"Thanks,\nJob360"
    )
    body_html = (
        f"<!DOCTYPE html>"
        f"<html lang=\"en\"><head><meta charset=\"UTF-8\"></head>"
        f"<body style=\"font-family: Arial, sans-serif; color: #1e293b; font-size: 14px; line-height: 1.6;\">"
        f"<p>Hi,</p>"
        f"<p>Your Job360 verification code is:</p>"
        f"<p style=\"font-size: 24px; font-weight: bold; letter-spacing: 4px; color: #1e293b;\">{otp}</p>"
        f"<p>This code is valid for 10 minutes. If you did not request this, you can safely ignore this email.</p>"
        f"<p>Thanks,<br>Job360</p>"
        f"</body></html>"
    )
    await _deliver_email(
        to_email,
        subject,
        body_text,
        body_html,
        categories=["transactional", "otp"],
        raise_on_failure=True,
    )


async def send_welcome_email(
    to_email: str,
    full_name: str | None = None,
    student_reg_id: str | None = None,
) -> bool:
    """Send account creation confirmation email to a newly registered candidate."""
    display_name = (full_name or "").strip() or "there"
    safe_name = html.escape(display_name)
    safe_reg_id = html.escape(student_reg_id) if student_reg_id else ""
    reg_line_text = f"\nCandidate ID: {student_reg_id}" if student_reg_id else ""
    reg_line_html = (
        f"<p style=\"margin: 8px 0;\"><strong>Candidate ID:</strong> {safe_reg_id}</p>"
        if safe_reg_id
        else ""
    )

    subject = "Welcome to Job360 — Account Created Successfully"
    body_text = (
        f"Hi {display_name},\n\n"
        f"Your Job360 candidate account has been created successfully!{reg_line_text}\n\n"
        f"Welcome Bonus: 5 free credits have been added to your account for resume tailoring and AI features.\n"
        f"You can now sign in and complete your profile to get started.\n\n"
        f"Thanks,\nJob360 Team"
    )
    body_html = (
        f"<!DOCTYPE html>"
        f"<html lang=\"en\"><head><meta charset=\"UTF-8\"></head>"
        f"<body style=\"font-family: Arial, sans-serif; color: #1e293b; font-size: 14px; line-height: 1.6;\">"
        f"<p>Hi {safe_name},</p>"
        f"<p><strong>Your Job360 candidate account has been created successfully!</strong></p>"
        f"{reg_line_html}"
        f"<p><strong>Welcome Bonus:</strong> 5 free credits have been added to your account for resume tailoring and AI features.</p>"
        f"<p>You can now sign in and complete your profile to get started.</p>"
        f"<p>Thanks,<br>Job360 Team</p>"
        f"</body></html>"
    )
    return await _deliver_email(
        to_email,
        subject,
        body_text,
        body_html,
        categories=["transactional", "welcome"],
        raise_on_failure=False,
    )


async def _deliver_sms(to_phone: str, message_text: str, *, raise_on_error: bool = True) -> str:
    """Deliver an SMS message via Twilio or Fast2SMS; returns provider name or 'fallback'."""
    if settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER:
        formatted_phone = to_phone if to_phone.startswith("+") else f"+{to_phone}"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json",
                    auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                    data={
                        "To": formatted_phone,
                        "From": settings.TWILIO_FROM_NUMBER,
                        "Body": message_text,
                    },
                )
                if resp.status_code not in (200, 201):
                    raise RuntimeError(f"Twilio returned {resp.status_code}: {resp.text}")
            return "twilio"
        except Exception as exc:
            logger.error(f"Twilio SMS delivery failed: {exc}")
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to send SMS via Twilio. Please verify Twilio credentials.",
                )
            return "failed"

    if settings.FAST2SMS_API_KEY:
        digits = "".join(ch for ch in to_phone if ch.isdigit())
        indian_number = digits[-10:] if len(digits) >= 10 else digits
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://www.fast2sms.com/dev/bulkV2",
                    headers={"authorization": settings.FAST2SMS_API_KEY},
                    json={
                        "route": "q",
                        "message": message_text,
                        "numbers": indian_number,
                    },
                )
                if resp.status_code != 200 or not resp.json().get("return"):
                    raise RuntimeError(f"Fast2SMS error: {resp.text}")
            return "fast2sms"
        except Exception as exc:
            logger.error(f"Fast2SMS delivery failed: {exc}")
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to send SMS via Fast2SMS. Please verify FAST2SMS_API_KEY.",
                )
            return "failed"

    logger.warning(f"[SMS FALLBACK - NO SMS PROVIDER CONFIGURED] To {to_phone}: {message_text}")
    return "fallback"


async def send_otp_sms(to_phone: str, otp: str) -> None:
    """Send 6-digit sign-in OTP to the user's mobile number via Twilio or Fast2SMS."""
    message_text = f"Your Job360 sign-in OTP is {otp}. Valid for 10 minutes."
    await _deliver_sms(to_phone, message_text, raise_on_error=True)


_COMPANY_CAREER_URLS: dict[str, str] = {
    "google": "https://www.google.com/about/careers/applications/jobs/results/?q={q}&location=India",
    "microsoft": "https://jobs.careers.microsoft.com/global/en/search?q={q}&lc=India",
    "amazon": "https://www.amazon.jobs/en/search?base_query={q}&loc_query=India",
    "stripe": "https://stripe.com/jobs/search?query={q}&location=India",
    "razorpay": "https://razorpay.com/jobs/?query={q}",
    "flipkart": "https://www.flipkartcareers.com/#!/joblist",
    "databricks": "https://www.databricks.com/company/careers/open-positions?location=India",
    "atlassian": "https://www.atlassian.com/company/careers/jobs?search={q}",
    "swiggy": "https://careers.swiggy.com/#/careers",
    "cred": "https://jobs.lever.co/cred",
    "zomato": "https://www.zomato.com/careers",
    "phonepe": "https://www.phonepe.com/careers/",
    "freshworks": "https://www.freshworks.com/company/careers/",
    "deloitte": "https://jobsindia.deloitte.com/search/?q={q}",
    "zerodha": "https://zerodha.com/careers/",
    "nykaa": "https://www.nykaa.com/careers",
    "accenture": "https://www.accenture.com/in-en/careers/jobsearch?jk={q}",
    "meesho": "https://jobs.lever.co/meesho",
    "paytm": "https://paytm.com/careers/",
    "sarvam": "https://www.sarvam.ai/careers",
    "tcs": "https://ibegin.tcs.com/iBegin/jobs/search?searchTxt={q}",
    "tata consultancy": "https://ibegin.tcs.com/iBegin/jobs/search?searchTxt={q}",
    "infosys": "https://career.infosys.com/joblist?countrycode=IN&keyword={q}",
    "wipro": "https://careers.wipro.com/search/?q={q}&locationsearch=India",
    "hcl": "https://www.hcltech.com/careers",
    "tech mahindra": "https://careers.techmahindra.com/",
    "cognizant": "https://careers.cognizant.com/",
    "capgemini": "https://www.capgemini.com/careers/",
    "zoho": "https://www.zoho.com/careers/",
    "ola": "https://www.olacabs.com/careers",
    "uber": "https://www.uber.com/careers/",
    "myntra": "https://careers.myntra.com/",
    "groww": "https://groww.in/careers",
    "upstox": "https://upstox.com/careers/",
    "urban company": "https://careers.urbancompany.com/",
    "lenskart": "https://www.lenskart.com/careers",
    "dream11": "https://www.dreamsports.group/careers/",
    "postman": "https://www.postman.com/company/careers/",
    "browserstack": "https://www.browserstack.com/careers",
    "chargebee": "https://www.chargebee.com/company/careers/",
    "oracle": "https://www.oracle.com/careers/",
    "ibm": "https://www.ibm.com/careers",
    "sap": "https://jobs.sap.com/",
    "salesforce": "https://careers.salesforce.com/",
    "adobe": "https://www.adobe.com/careers.html",
    "nvidia": "https://www.nvidia.com/en-us/about-nvidia/careers/",
    "qualcomm": "https://www.qualcomm.com/company/careers",
    "intel": "https://jobs.intel.com/",
    "cisco": "https://jobs.cisco.com/",
    "jpmorgan": "https://careers.jpmorgan.com/",
    "goldman sachs": "https://www.goldmansachs.com/careers/",
    "morgan stanley": "https://www.morganstanley.com/people-opportunities",
    "barclays": "https://search.jobs.barclays/",
}

_AGGREGATOR_HOSTS = (
    "naukri.com",
    "indeed.com",
    "linkedin.com",
    "foundit.in",
    "jooble.org",
    "adzuna.",
    "remotive.com",
    "arbeitnow.com",
    "glassdoor.",
    "localhost",
    "127.0.0.1",
)


def _url_host(url: str) -> str:
    from urllib.parse import urlparse

    host = (urlparse(url).netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def _url_host_and_path(url: str) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return f"{host}{parsed.path or ''}".lower()


def _matching_company_key(company: str) -> str | None:
    """Longest company name wins, so 'tata consultancy' is not replaced by a shorter name."""
    best: str | None = None
    for key in _COMPANY_CAREER_URLS:
        if re.search(rf"\b{re.escape(key)}\b", company):
            if best is None or len(key) > len(best):
                best = key
    return best


def _is_specific_job_posting(url: str) -> bool:
    """True when the link is a job page or a role search, not a careers homepage."""
    from urllib.parse import urlparse

    parsed = urlparse(url)
    path = (parsed.path or "").lower()
    query = (parsed.query or "").lower()
    host = _url_host(url)
    if any(tok in query for tok in ("gh_jid=", "jobid=", "job_id=", "jid=", "token=")):
        return True
    if re.search(r"/jobs?/\d{3,}", path):
        return True
    if "greenhouse.io" in host and "/jobs/" in path:
        return True
    if "lever.co" in host and len([part for part in path.split("/") if part]) >= 2:
        return True
    if any(tok in query for tok in ("q=", "query=", "keyword=", "keywords=", "search=", "searchtxt=", "base_query=", "jk=")):
        return True
    return False


def _host_belongs_to_company(url: str, company: str, domain: str = "") -> bool:
    """True only when this link is that employer's own site, not Naukri/Indeed/Google/another company."""
    host = _url_host(url)
    if not host or any(marker in host or marker in url.lower() for marker in _AGGREGATOR_HOSTS):
        return False
    if host in {"google.com", "jobs.google.com"} and "/about/careers" not in url.lower():
        return False

    domain = domain.lower().removeprefix("www.")
    if domain and (host == domain or host.endswith("." + domain)):
        return True

    key = _matching_company_key(company)
    if not key:
        # Unknown employer: keep a direct link that is not some other mapped company.
        token_hits = [
            other.replace(" ", "")
            for other in _COMPANY_CAREER_URLS
            if other.replace(" ", "") in host
        ]
        return not token_hits

    token = key.replace(" ", "")
    career_host = _url_host(_COMPANY_CAREER_URLS[key])
    site = _url_host_and_path(url)
    return token in site or host == career_host or host.endswith("." + career_host)


def resolve_company_apply_url(job: dict) -> str:
    """Apply Now must open the same company shown on the card."""
    raw_url = (job.get("source_url") or "").strip()
    company = (job.get("company_name") or "").strip()
    company_l = company.lower()
    domain = (job.get("company_domain") or "").strip().lower()
    role_query = quote_plus((job.get("title") or company).strip())

    # Keep the real job posting (Greenhouse, Lever, or a role search). A bare /careers page has no Apply button.
    if (
        raw_url.startswith("http")
        and _is_specific_job_posting(raw_url)
        and _host_belongs_to_company(raw_url, company_l, domain)
    ):
        return raw_url

    key = _matching_company_key(company_l)
    if key:
        career_url = _COMPANY_CAREER_URLS[key]
        return career_url.format(q=role_query) if "{q}" in career_url else career_url

    if domain and "." in domain and not any(host in domain for host in _AGGREGATOR_HOSTS):
        return f"https://{domain}/careers"

    if company:
        return "https://www.google.com/search?q=" + quote_plus(f"{company} careers {job.get('title', '')}")
    if raw_url.startswith("http"):
        return raw_url
    return "https://www.google.com/search?q=jobs"


_resolve_company_apply_url = resolve_company_apply_url


def _format_salary_pill(job: dict) -> str | None:
    s_min = job.get("salary_min")
    s_max = job.get("salary_max")
    if not s_min and not s_max:
        return None
    val_min = float(s_min) if s_min else None
    val_max = float(s_max) if s_max else None
    # Treat >= 100,000 as INR annual CTC (e.g. 4,500,000 -> ₹45L)
    if (val_min and val_min >= 100000) or (val_max and val_max >= 100000):
        if val_min and val_max:
            return f"&#8377;{round(val_min / 100000)}L - &#8377;{round(val_max / 100000)}L/yr"
        val = val_min or val_max or 0
        return f"From &#8377;{round(val / 100000)}L/yr"
    if val_min and val_max:
        return f"${int(val_min // 1000)}K/yr - ${int(val_max // 1000)}K/yr" if val_min >= 1000 else f"{s_min} - {s_max}"
    val = val_min or val_max or 0
    return f"From ${int(val // 1000)}K/yr" if val >= 1000 else f"From {val}"


def _build_walkin_ics(
    organizer_email: str,
    attendee_email: str,
    company_name: str,
    job_title: str,
    location: str,
    apply_url: str,
) -> str:
    """Build an RFC-5545 calendar invite so Gmail renders a Walk-in Event card."""
    now = datetime.utcnow()
    tomorrow = (now + timedelta(days=1)).replace(hour=4, minute=0, second=0, microsecond=0)
    end_dt = tomorrow + timedelta(hours=8)
    dtstamp = now.strftime("%Y%m%dT%H%M%SZ")
    dtstart = tomorrow.strftime("%Y%m%dT%H%M%SZ")
    dtend = end_dt.strftime("%Y%m%dT%H%M%SZ")
    uid = f"job360-walkin-{int(now.timestamp())}@job360.ai"
    summary = f"Walk-in interview | {job_title} in {location}"
    desc = f"{company_name} Walk-in / Direct Interview for {job_title}. Apply: {apply_url}"

    return (
        "BEGIN:VCALENDAR\r\n"
        "PRODID:-//Job360//Walk-in Job Alert//EN\r\n"
        "VERSION:2.0\r\n"
        "CALSCALE:GREGORIAN\r\n"
        "METHOD:REQUEST\r\n"
        "BEGIN:VEVENT\r\n"
        f"DTSTART:{dtstart}\r\n"
        f"DTEND:{dtend}\r\n"
        f"DTSTAMP:{dtstamp}\r\n"
        f"ORGANIZER;CN={company_name}:mailto:{organizer_email}\r\n"
        f"UID:{uid}\r\n"
        f"ATTENDEE;CUTYPE=INDIVIDUAL;ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{attendee_email}\r\n"
        f"SUMMARY:{summary}\r\n"
        f"LOCATION:{company_name}, {location}\r\n"
        f"DESCRIPTION:{desc}\r\n"
        "STATUS:CONFIRMED\r\n"
        "SEQUENCE:0\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )


async def send_welcome_email(to_email: str, candidate_name: str) -> bool:
    """Send a clean, transactional welcome email on signup so it lands in Inbox, not Spam."""
    name = (candidate_name or "there").strip()
    subject = f"Welcome to Job360, {name}"
    body_text = (
        f"Hi {name},\n\n"
        f"Welcome to Job360. Your account is ready and 5 free AI credits have been added to your balance.\n\n"
        f"Sign in to complete your profile, upload your resume, and view your personalized job matches.\n\n"
        f"Thanks,\nJob360"
    )
    body_html = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"></head>'
        f'<body style="font-family: Arial, sans-serif; color: #1e293b; font-size: 14px; line-height: 1.6;">'
        f'<p>Hi {name},</p>'
        f'<p>Welcome to Job360. Your account is ready and <strong>5 free AI credits</strong> have been added to your balance.</p>'
        f'<p>Sign in to complete your profile, upload your resume, and view your personalized job matches.</p>'
        f'<p>Thanks,<br>Job360</p>'
        f'</body></html>'
    )

    if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
        try:
            await asyncio.to_thread(_send_smtp_sync, to_email, subject, body_text, body_html)
            logger.info(f"Welcome email sent via SMTP to {to_email}")
            return True
        except Exception as exc:
            logger.error(f"Welcome SMTP email failed: {exc}")
            return False

    if settings.SENDGRID_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    headers={
                        "Authorization": f"Bearer {settings.SENDGRID_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "personalizations": [{"to": [{"email": to_email}]}],
                        "from": {"email": settings.SENDER_EMAIL, "name": "Job360"},
                        "reply_to": {"email": settings.SENDER_EMAIL, "name": "Job360"},
                        "subject": subject,
                        "categories": ["transactional", "welcome"],
                        "tracking_settings": {
                            "click_tracking": {"enable": False, "enable_text": False},
                            "open_tracking": {"enable": False},
                        },
                        "content": [
                            {"type": "text/plain", "value": body_text},
                            {"type": "text/html", "value": body_html},
                        ],
                    },
                )
                return resp.status_code in (200, 202)
        except Exception as exc:
            logger.error(f"Welcome SendGrid email failed: {exc}")
            return False

    logger.info(f"[WELCOME EMAIL FALLBACK] To {to_email}: {subject}")
    return False


async def send_best_match_email(
    to_email: str,
    candidate_name: str,
    job_title: str | None = None,
    company_name: str | None = None,
    match_score: float | None = None,
    source_url: str | None = None,
    top_jobs: list[dict] | None = None,
    welcome: bool = False,
    track_label: str | None = None,
    include_walkin_ics: bool = False,
    alert_kind: str = "match",
) -> bool:
    """Send a Naukri-style job alert. Walk-in mails are sent only for real walk-in drives."""
    name = (candidate_name or "Candidate").strip()
    jobs_list = (top_jobs or [])[:3]
    if not jobs_list and job_title and company_name:
        jobs_list = [
            {
                "title": job_title,
                "company_name": company_name,
                "location": "Remote",
                "best_match_score": match_score or 85,
                "source_url": source_url,
            }
        ]

    track_text = track_label or "IT & Non-IT"
    ics_content: str | None = None

    if jobs_list:
        first = jobs_list[0]
        first_company = (first.get("company_name") or "Top Company").strip()
        first_title = (first.get("title") or "Matching Role").strip()
        first_score = round(float(first.get("best_match_score") or 85))
        first_loc = first.get("location") or ("Remote" if first.get("is_remote") else "India")

        walkin_jobs = [
            j for j in jobs_list
            if j.get("is_walkin") or is_walkin_listing(j.get("title"), j.get("description"))
        ]
        is_walkin_mail = alert_kind == "walkin" or bool(walkin_jobs and include_walkin_ics)
        if alert_kind == "walkin" or (is_walkin_mail and walkin_jobs and not welcome):
            drive = walkin_jobs[0] if walkin_jobs else first
            subject = (
                f"Walk-in: {(drive.get('title') or first_title).strip()} at "
                f"{(drive.get('company_name') or first_company).strip()} "
                f"({drive.get('location') or first_loc})"
            )
        elif welcome:
            subject = f"{name}, new {track_text} jobs: {first_title} at {first_company}"
        else:
            subject = f"{first_title} at {first_company} | Job360 Alert"

        # Calendar card only for a real walk-in drive, never for a normal job alert.
        if alert_kind == "walkin" or (include_walkin_ics and walkin_jobs):
            drive = walkin_jobs[0] if walkin_jobs else first
            organizer = settings.SMTP_USER or settings.SENDER_EMAIL
            ics_content = _build_walkin_ics(
                organizer_email=organizer,
                attendee_email=to_email,
                company_name=(drive.get("company_name") or first_company).strip(),
                job_title=(drive.get("title") or first_title).strip(),
                location=drive.get("location") or first_loc,
                apply_url=_resolve_company_apply_url(drive),
            )

        cards_text = "\n\n".join(
            f"{idx + 1}. {j.get('title', 'Role')} - {j.get('company_name', 'Company')} "
            f"({round(float(j.get('best_match_score') or 85))}% Match)\n"
            f"   Location: {j.get('location') or ('Remote' if j.get('is_remote') else 'India')}\n"
            f"   View & Apply on Job360: {_build_job360_apply_url(j)}"
            for idx, j in enumerate(jobs_list)
        )

        cards_html_parts = []
        for idx, j in enumerate(jobs_list):
            comp = (j.get("company_name") or "Top Company").strip()
            initial = comp[:1].upper() or "J"
            raw_title = (j.get("title") or "Matching Role").strip()
            title = raw_title[:1].upper() + raw_title[1:] if raw_title and raw_title[0].islower() else raw_title
            loc = j.get("location") or ("Remote" if j.get("is_remote") else "India")
            score_val = round(float(j.get("best_match_score") or 85))
            job_track = "Non-IT" if classify_job_track(title) == "NON_IT" else "IT"
            salary_pill = _format_salary_pill(j)
            apply_url = _build_job360_apply_url(j)

            pills_html = (
                f'<span style="display:inline-block;padding:3px 9px;margin:4px 6px 0 0;border-radius:4px;background:#f3f4f6;color:#374151;font-size:12px;">{loc}</span>'
                f'<span style="display:inline-block;padding:3px 9px;margin:4px 6px 0 0;border-radius:4px;background:#eff6ff;color:#1d4ed8;font-size:12px;">{job_track}</span>'
            )
            if salary_pill:
                pills_html = (
                    f'<span style="display:inline-block;padding:3px 9px;margin:4px 6px 0 0;border-radius:4px;background:#ecfdf5;color:#047857;font-size:12px;font-weight:600;">{salary_pill}</span>'
                    + pills_html
                )

            job_is_walkin = bool(j.get("is_walkin")) or is_walkin_listing(title, j.get("description"))
            if alert_kind == "walkin" or job_is_walkin:
                badge_text = "Walk-in Drive"
            else:
                badge_text = "Recommended for you"
            cards_html_parts.append(
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:14px;border:1px solid #e5e7eb;border-radius:8px;background:#ffffff;">'
                f'<tr><td style="padding:18px;">'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td width="44" valign="top">'
                f'<div style="width:40px;height:40px;line-height:40px;text-align:center;border-radius:8px;background:#0a66c2;color:#ffffff;font-weight:700;font-size:16px;">{initial}</div>'
                f'</td>'
                f'<td valign="top" style="padding-left:12px;">'
                f'<div style="font-size:16px;font-weight:700;color:#111827;line-height:1.3;">{title}</div>'
                f'<div style="font-size:13px;font-weight:600;color:#4b5563;margin-top:2px;">{comp} &bull; <span style="font-weight:400;color:#6b7280;">{badge_text}</span></div>'
                f'</td>'
                f'<td align="right" valign="top">'
                f'<span style="display:inline-block;padding:4px 10px;border-radius:999px;background:#dcfce7;color:#166534;font-size:12px;font-weight:700;">{score_val}% Match</span>'
                f'</td>'
                f'</tr></table>'
                f'<div style="margin-top:10px;">{pills_html}</div>'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:14px;padding-top:12px;border-top:1px solid #f3f4f6;"><tr>'
                f'<td style="font-size:12px;color:#6b7280;">Opens in Job360 to review &amp; apply</td>'
                f'<td align="right">'
                f'<a href="{apply_url}" target="_blank" rel="noopener noreferrer" style="display:inline-block;padding:9px 20px;border-radius:999px;background:#0a66c2;color:#ffffff;font-size:13px;font-weight:700;text-decoration:none;">View jobs</a>'
                f'</td>'
                f'</tr></table>'
                f'</td></tr></table>'
            )
        cards_html = "".join(cards_html_parts)
    else:
        subject = f"Job360 Update: Finding your best {track_text} matches"
        cards_text = f"Your Job360 account is active. We are finding matching {track_text} roles for your profile."
        cards_html = f'<p style="font-size:14px;color:#334155;">{cards_text}</p>'

    if alert_kind == "walkin":
        banner_title = "Walk-in Drive Alert"
        banner_sub = "Hiring drive is open. Click Apply Now to view details and apply on Job360."
        intro_line = f"Hi {name}, a walk-in / direct interview just matched your profile:"
        text_label = "Job360 Walk-in Alert"
    else:
        banner_title = "Job360 Job Alert"
        banner_sub = "Top matching jobs picked for your profile. Click Apply Now to open in Job360."
        intro_line = f"Hi {name}, here are new {track_text} jobs matching your profile:"
        text_label = "Job360 Job Alert"

    body_text = (
        f"Hi {name},\n\n"
        f"{text_label} ({track_text}):\n\n"
        f"{cards_text}\n\n"
        f"Thanks,\nJob360"
    )
    body_html = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"></head>'
        f'<body style="margin:0;padding:24px 12px;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Arial,sans-serif;color:#111827;background:#f3f2ef;">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:10px;overflow:hidden;border:1px solid #e5e7eb;">'
        f'<tr><td style="padding:18px 22px;background:#0a66c2;color:#ffffff;">'
        f'<div style="font-size:17px;font-weight:700;">{banner_title}</div>'
        f'<div style="font-size:12px;color:#dbeafe;margin-top:3px;">{banner_sub}</div>'
        f'</td></tr>'
        f'<tr><td style="padding:18px 22px 10px;font-size:14px;color:#374151;">'
        f'{intro_line}'
        f'</td></tr>'
        f'<tr><td style="padding:6px 22px 14px;">{cards_html}</td></tr>'
        f'<tr><td style="padding:14px 22px;background:#f9fafb;border-top:1px solid #e5e7eb;font-size:12px;color:#6b7280;">'
        f'You are receiving this job alert because you registered on Job360. Manage alert preferences in your Job360 profile.'
        f'</td></tr>'
        f'</table></body></html>'
    )

    if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
        try:
            await asyncio.to_thread(
                _send_smtp_sync, to_email, subject, body_text, body_html, ics_content
            )
            logger.info(f"Best-match email sent via SMTP to {to_email}")
            return True
        except Exception as exc:
            logger.error(f"Best-match SMTP email failed: {exc}")
            return False

    if settings.SENDGRID_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    headers={
                        "Authorization": f"Bearer {settings.SENDGRID_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "personalizations": [{"to": [{"email": to_email}]}],
                        "from": {"email": settings.SENDER_EMAIL, "name": "Job360"},
                        "reply_to": {"email": settings.SENDER_EMAIL, "name": "Job360"},
                        "subject": subject,
                        "categories": ["transactional", "job-alert"],
                        "tracking_settings": {
                            "click_tracking": {"enable": False, "enable_text": False},
                            "open_tracking": {"enable": False},
                        },
                        "content": [
                            {"type": "text/plain", "value": body_text},
                            {"type": "text/html", "value": body_html},
                        ],
                    },
                )
                return resp.status_code in (200, 202)
        except Exception as exc:
            logger.error(f"Best-match SendGrid email failed: {exc}")
            return False

    return False


def job_to_alert_payload(job, company_name: str, company_domain: str | None = None, score: float = 88) -> dict:
    """Normalize a Job row into the dict used by Naukri-style alert emails."""
    description = getattr(job, "description", None) or ""
    title = getattr(job, "title", None) or "Matching Role"
    is_remote = bool(getattr(job, "is_remote", False))
    location = getattr(job, "location", None) or ("Remote" if is_remote else "India")
    salary_min = getattr(job, "salary_min", None)
    salary_max = getattr(job, "salary_max", None)
    return {
        "job_id": str(job.job_id),
        "title": title,
        "company_name": company_name or getattr(job, "company_name", None) or "Hiring Company",
        "company_domain": company_domain or None,
        "location": location,
        "is_remote": is_remote,
        "salary_min": float(salary_min) if salary_min is not None else None,
        "salary_max": float(salary_max) if salary_max is not None else None,
        "source_url": getattr(job, "source_url", None),
        "description": description[:800],
        "is_walkin": is_walkin_listing(title, description),
        "best_match_score": score,
    }


async def record_job_alert_deliveries(db, user_id, jobs: list[dict], alert_type: str) -> None:
    """Remember which listings were emailed so the same job is not sent again."""
    from uuid import UUID
    from sqlalchemy import select
    from app.modules.jobs.models import JobAlertDelivery

    for job in jobs:
        raw_id = job.get("job_id")
        if not raw_id:
            continue
        try:
            job_uuid = UUID(str(raw_id))
        except ValueError:
            continue
        existing = await db.execute(
            select(JobAlertDelivery.delivery_id).where(
                JobAlertDelivery.user_id == user_id,
                JobAlertDelivery.job_id == job_uuid,
                JobAlertDelivery.alert_type == alert_type,
            )
        )
        if existing.scalar_one_or_none():
            continue
        db.add(
            JobAlertDelivery(
                user_id=user_id,
                job_id=job_uuid,
                alert_type=alert_type,
                sent_at=datetime.utcnow(),
            )
        )
    await db.commit()


async def dispatch_periodic_walkin_alerts() -> int:
    """Email new company-site job alerts, and a separate walk-in mail when a drive is posted."""
    if not ((settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD) or settings.SENDGRID_API_KEY):
        return 0

    from sqlalchemy import select
    from app.core.database import AsyncSessionLocal
    from app.modules.agent.models import AgentConfiguration
    from app.modules.auth.models import User
    from app.modules.jobs.models import Company, Job, JobAlertDelivery
    from app.modules.jobs.service import matches_target_roles
    from app.modules.profiles.models import Profile

    sent_count = 0
    now = datetime.utcnow()

    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(User, Profile, AgentConfiguration)
            .join(Profile, Profile.user_id == User.user_id)
            .outerjoin(AgentConfiguration, AgentConfiguration.user_id == User.user_id)
            .where(User.status == "ACTIVE")
        )
        rows = res.all()
        if not rows:
            return 0

        job_res = await db.execute(
            select(Job, Company)
            .outerjoin(Company, Company.company_id == Job.company_id)
            .where(Job.status == "ACTIVE")
            .order_by(Job.posted_at.desc())
            .limit(120)
        )
        active_jobs = [
            job_to_alert_payload(
                job,
                (company.name if company else None) or job.company_name or "Hiring Company",
                company.domain if company else None,
            )
            for job, company in job_res.all()
        ]
        if not active_jobs:
            return 0

        for user, profile, cfg in rows:
            if cfg is not None and not cfg.is_active:
                continue

            if cfg is not None and cfg.last_run_at is not None:
                freq = (cfg.run_frequency or "DAILY").upper()
                cooldown = timedelta(days=7) if freq == "WEEKLY" else timedelta(hours=24)
                if now - cfg.last_run_at < cooldown:
                    continue

            delivered_res = await db.execute(
                select(JobAlertDelivery.job_id, JobAlertDelivery.alert_type).where(
                    JobAlertDelivery.user_id == user.user_id
                )
            )
            delivered = {(str(job_id), alert_type) for job_id, alert_type in delivered_res.all()}
            fresh = [
                job for job in active_jobs
                if not _is_excluded_company(job.get("company_name"))
                and (job["job_id"], "walkin" if job.get("is_walkin") else "match") not in delivered
            ]
            if not fresh:
                continue

            target_role = profile.target_role if profile else None
            if target_role:
                role_hits = [
                    job for job in fresh
                    if matches_target_roles(job["title"], job.get("description") or "", target_role)
                ]
                pool = role_hits or fresh
            else:
                pool = fresh

            desired_track = classify_job_track(target_role)
            track_label = "Non-IT" if desired_track == "NON_IT" else "IT"
            tracked = [job for job in pool if classify_job_track(job["title"]) == desired_track]
            pool = tracked or pool

            direct_apply_pool = [
                job for job in pool if _is_specific_job_posting(job.get("source_url") or "")
            ]
            if direct_apply_pool:
                pool = direct_apply_pool

            walkins = [job for job in pool if job.get("is_walkin")][:3]
            matches = [job for job in pool if not job.get("is_walkin")][:3]
            candidate_name = (
                (profile.full_name if profile else None)
                or (profile.headline if profile else None)
                or user.email.split("@")[0]
            )
            mailed = False

            try:
                if matches:
                    ok = await send_best_match_email(
                        to_email=user.email,
                        candidate_name=candidate_name,
                        top_jobs=matches,
                        welcome=False,
                        track_label=track_label,
                        include_walkin_ics=False,
                        alert_kind="match",
                    )
                    if ok:
                        await record_job_alert_deliveries(db, user.user_id, matches, "match")
                        mailed = True
                elif walkins:
                    ok = await send_best_match_email(
                        to_email=user.email,
                        candidate_name=candidate_name,
                        top_jobs=walkins,
                        welcome=False,
                        track_label=track_label,
                        include_walkin_ics=True,
                        alert_kind="walkin",
                    )
                    if ok:
                        await record_job_alert_deliveries(db, user.user_id, walkins, "walkin")
                        mailed = True
                if mailed:
                    sent_count += 1
                    if cfg is None:
                        cfg = AgentConfiguration(
                            user_id=user.user_id,
                            target_titles=[target_role] if target_role else ["Software Engineer"],
                            locations=[profile.location] if profile and profile.location else ["India"],
                            min_match_score=70.0,
                            run_frequency="DAILY",
                            is_active=True,
                            last_run_at=now,
                        )
                        db.add(cfg)
                        await db.commit()
                    else:
                        cfg.last_run_at = now
                        await db.commit()
            except Exception as exc:
                logger.error(f"Auto job alert failed for {user.email}: {exc}")

    return sent_count
