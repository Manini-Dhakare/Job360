"""Email and SMS OTP Delivery Helpers"""
import asyncio
import html
import smtplib
from email.message import EmailMessage
from email.utils import formataddr, formatdate
import httpx
from fastapi import HTTPException, status

from app.core.config import settings
from app.core.logging import logger

_FREE_WEBMAIL_DOMAINS = ("@gmail.com", "@yahoo.com", "@outlook.com", "@hotmail.com")


def _normalized_smtp_config() -> tuple[str, int, str, str, bool]:
    host = (settings.SMTP_HOST or "").strip()
    user = (settings.SMTP_USER or "").strip()
    password = (settings.SMTP_PASSWORD or "").strip()
    if "gmail" in host.lower():
        password = password.replace(" ", "")
    return host, settings.SMTP_PORT, user, password, settings.SMTP_USE_TLS


def _send_smtp_sync(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
) -> None:
    host, port, user, password, use_tls = _normalized_smtp_config()
    configured_sender = (settings.SENDER_EMAIL or "").strip()
    sender = user if ("gmail" in host.lower() and user) else (configured_sender or user)

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("Job360", sender))
    msg["To"] = to_email
    msg["Date"] = formatdate(localtime=True)
    # Let the SMTP provider (e.g. Gmail) generate its own authentic Message-ID
    # and avoid automated/bulk headers that trigger spam filters on consumer SMTP.
    msg.set_content(body_text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15) as server:
            if user and password:
                server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            if use_tls:
                server.starttls()
            if user and password:
                server.login(user, password)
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


async def send_otp_sms(to_phone: str, otp: str) -> None:
    """Send 6-digit sign-in OTP to the user's mobile number via Twilio or Fast2SMS."""
    message_text = f"Your Job360 sign-in OTP is {otp}. Valid for 10 minutes."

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
            return
        except Exception as exc:
            logger.error(f"Twilio SMS OTP delivery failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to send SMS OTP via Twilio. Please verify Twilio credentials.",
            )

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
            return
        except Exception as exc:
            logger.error(f"Fast2SMS OTP delivery failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to send SMS OTP via Fast2SMS. Please verify FAST2SMS_API_KEY.",
            )

    logger.error("SMS OTP delivery skipped: neither Twilio nor FAST2SMS_API_KEY is configured.")
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=(
            "SMS OTP service is not configured on the server. "
            "Configure TWILIO_* or FAST2SMS_API_KEY, or use email OTP instead."
        ),
    )
