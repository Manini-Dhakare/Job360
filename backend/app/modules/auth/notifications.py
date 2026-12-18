"""Email and SMS OTP Delivery Helpers"""
import asyncio
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate
import httpx
from fastapi import HTTPException, status

from app.core.config import settings
from app.core.logging import logger

_FREE_WEBMAIL_DOMAINS = ("@gmail.com", "@yahoo.com", "@outlook.com", "@hotmail.com")


def _send_smtp_sync(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
) -> None:
    sender = settings.SMTP_USER or settings.SENDER_EMAIL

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

    tls_context = ssl.create_default_context()
    if settings.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15, context=tls_context) as server:
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_USE_TLS:
                server.starttls(context=tls_context)
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)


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

    if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
        try:
            await asyncio.to_thread(_send_smtp_sync, to_email, subject, body_text, body_html)
            logger.info(f"OTP email delivered via SMTP ({settings.SMTP_HOST}) to {to_email}")
            return
        except Exception as exc:
            logger.error(f"SMTP email OTP delivery failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to send OTP email via SMTP. Please verify SMTP settings.",
            )

    if settings.SENDGRID_API_KEY:
        if settings.SENDER_EMAIL.lower().endswith(_FREE_WEBMAIL_DOMAINS):
            logger.warning(
                f"SENDER_EMAIL ({settings.SENDER_EMAIL}) is a free webmail address sent via SendGrid; "
                "DMARC alignment may route OTP emails to Spam. Configure Gmail SMTP (SMTP_HOST=smtp.gmail.com) "
                "or use a verified custom domain."
            )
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
                        "categories": ["transactional", "otp"],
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
            return
        except Exception as exc:
            logger.error(f"SendGrid email OTP delivery failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to send OTP email via SendGrid. Please verify SENDGRID_API_KEY.",
            )

    logger.error("Email OTP delivery skipped: neither SMTP nor SENDGRID_API_KEY is configured.")
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=(
            "Email OTP service is not configured on the server. "
            "Configure SMTP_* or SENDGRID_API_KEY."
        ),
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
