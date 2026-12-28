"""Auth Domain Service Layer (Module 1)"""
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    verify_password,
)
from app.modules.auth.models import OtpCode, User
from app.modules.auth.notifications import (
    _is_excluded_company,
    job_to_alert_payload,
    record_job_alert_deliveries,
    send_best_match_email,
    send_otp_email,
    send_otp_sms,
    send_welcome_email,
)
from app.modules.auth.schemas import (
    OnboardingCompleteRequest,
    OtpSendRequest,
    OtpVerifyLoginRequest,
    ResetPasswordRequest,
    UserLoginRequest,
    UserRegisterRequest,
)
from app.modules.billing.models import Credit, CreditTransaction
from app.modules.billing.service import BillingService
from app.modules.profiles.models import Profile


class AuthService:
    """Handles registration, login, token refresh, and onboarding initialization."""

    @staticmethod
    async def generate_student_reg_id(db: AsyncSession) -> str:
        """Generate a short unique Student Registered ID (e.g. J360-001)."""
        prefix = "J360-"
        res = await db.execute(
            select(User.student_reg_id).where(User.student_reg_id.like(f"{prefix}%"))
        )
        existing_ids = res.scalars().all()
        max_seq = 0
        for reg_id in existing_ids:
            if not reg_id:
                continue
            tail = reg_id.rsplit("-", 1)[-1]
            if tail.isdigit():
                val = int(tail)
                if val > max_seq:
                    max_seq = val
        return f"{prefix}{max_seq + 1:03d}"

    @staticmethod
    async def register_user(db: AsyncSession, payload: UserRegisterRequest) -> dict:
        existing = await db.execute(select(User).where(User.email == payload.email.lower()))
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        student_reg_id = await AuthService.generate_student_reg_id(db)
        user = User(
            student_reg_id=student_reg_id,
            email=payload.email.lower(),
            password_hash=get_password_hash(payload.password),
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(user)
        await db.flush()

        full_name = (payload.full_name or "").strip() or None
        phone = (payload.phone or "").strip() or None
        profile = Profile(
            user_id=user.user_id,
            full_name=full_name,
            phone=phone,
            headline=full_name or payload.email.split("@")[0],
            privacy_policy_accepted=bool(payload.privacy_policy_accepted),
            privacy_policy_accepted_at=datetime.utcnow() if payload.privacy_policy_accepted else None,
            employer_discoverable=bool(payload.employer_discoverable),
        )
        credit = Credit(
            user_id=user.user_id,
            balance=5,
            lifetime_granted=5,
            lifetime_consumed=0,
        )
        tx = CreditTransaction(
            user_id=user.user_id,
            amount=5,
            tx_type="BONUS",
            reason="Welcome signup bonus (5 free credits)",
            idempotency_key=f"signup_bonus_{user.user_id}",
        )
        db.add_all([profile, credit, tx])
        if profile.employer_discoverable:
            from app.modules.lwd.service import sync_candidate_privacy_consent

            await sync_candidate_privacy_consent(db, user.user_id, True)
        await db.commit()
        await db.refresh(user)

        welcome_email_sent = False
        try:
            welcome_email_sent = bool(
                await send_welcome_email(
                    user.email,
                    full_name=profile.full_name,
                    student_reg_id=user.student_reg_id,
                )
            )
        except Exception:
            welcome_email_sent = False

        try:
            from app.modules.jobs.models import Company, Job

            job_res = await db.execute(
                select(Job, Company)
                .outerjoin(Company, Company.company_id == Job.company_id)
                .where(Job.status == "ACTIVE")
                .order_by(Job.posted_at.desc())
                .limit(20)
            )
            top_jobs = []
            for job, company in job_res.all():
                comp_name = (company.name if company else None) or job.company_name or "Hiring Company"
                if _is_excluded_company(comp_name):
                    continue
                payload_item = job_to_alert_payload(job, comp_name, company.domain if company else None)
                top_jobs.append(payload_item)
            # Prefer jobs with direct apply URLs (e.g. Greenhouse/Lever ATS) over generic /careers/ pages
            from app.modules.auth.notifications import _is_specific_job_posting

            direct_jobs = [j for j in top_jobs if _is_specific_job_posting(j.get("source_url") or "")]
            top_jobs = (direct_jobs or top_jobs)[:3]
            ok = await send_best_match_email(
                to_email=user.email,
                candidate_name=payload.full_name or user.email.split("@")[0],
                top_jobs=top_jobs,
                welcome=True,
                include_walkin_ics=False,
                alert_kind="match",
            )
            if ok and top_jobs:
                await record_job_alert_deliveries(db, user.user_id, top_jobs, "match")
            if ok:
                welcome_email_sent = True
        except Exception:
            pass

        ver = int(getattr(user, "token_version", 1) or 1)
        access_token = create_access_token(str(user.user_id), token_version=ver)
        refresh_token = create_refresh_token(str(user.user_id), token_version=ver)

        return {
            "user": {
                "user_id": str(user.user_id),
                "student_reg_id": user.student_reg_id,
                "email": user.email,
                "full_name": profile.full_name,
                "phone": profile.phone,
                "role": user.role,
                "headline": profile.headline,
                "privacy_policy_accepted": bool(profile.privacy_policy_accepted),
                "employer_discoverable": bool(profile.employer_discoverable),
                "onboarding_completed": False,
                "credits": 5,
                "credits_balance": 5,
            },
            "welcome_email_sent": welcome_email_sent,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    @staticmethod
    async def _build_auth_response(db: AsyncSession, user: User) -> dict:
        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        cred_res = await db.execute(select(Credit).where(Credit.user_id == user.user_id))
        credit = cred_res.scalar_one_or_none()

        credit = await BillingService.ensure_daily_free_credits(db, user.user_id)

        ver = int(getattr(user, "token_version", 1) or 1)
        access_token = create_access_token(str(user.user_id), token_version=ver)
        refresh_token = create_refresh_token(str(user.user_id), token_version=ver)

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": {
                "user_id": str(user.user_id),
                "student_reg_id": user.student_reg_id,
                "email": user.email,
                "full_name": profile.full_name if profile else None,
                "phone": profile.phone if profile else None,
                "role": user.role,
                "headline": profile.headline if profile else None,
                "target_role": profile.target_role if profile else None,
                "onboarding_completed": bool(profile and profile.target_role),
                "location": profile.location if profile else None,
                "credits": credit.balance if credit else 0,
            },
        }

    @staticmethod
    def _normalize_phone_digits(phone: str) -> str:
        return re.sub(r"\D", "", phone or "")

    @staticmethod
    def _hash_otp(user_id: str, otp: str) -> str:
        return hashlib.sha256(f"{user_id}:{otp}:{settings.JWT_SECRET_KEY}".encode("utf-8")).hexdigest()

    @staticmethod
    def _mask_destination(channel: str, destination: str) -> str:
        if channel == "email" and "@" in destination:
            local, domain = destination.split("@", 1)
            prefix = local[:2] if len(local) >= 2 else local[:1]
            return f"{prefix}***@{domain}"
        digits = re.sub(r"\D", "", destination)
        if len(digits) > 4:
            return f"{'*' * (len(digits) - 4)}{digits[-4:]}"
        return "****"

    @staticmethod
    async def _resolve_user_by_channel(db: AsyncSession, channel: str, identifier: str) -> tuple[User, str]:
        if channel == "email":
            normalized_email = identifier.strip().lower()
            res = await db.execute(select(User).where(User.email == normalized_email))
            user = res.scalar_one_or_none()
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No account found with this email address.",
                )
            return user, normalized_email

        target_digits = AuthService._normalize_phone_digits(identifier)
        if len(target_digits) < 7:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter a valid contact number.",
            )
        prof_res = await db.execute(select(Profile).where(Profile.phone.isnot(None)))
        profiles = prof_res.scalars().all()
        matched_profile = None
        for prof in profiles:
            prof_digits = AuthService._normalize_phone_digits(prof.phone or "")
            if not prof_digits:
                continue
            if prof_digits == target_digits or (
                len(prof_digits) >= 10 and len(target_digits) >= 10 and prof_digits[-10:] == target_digits[-10:]
            ):
                matched_profile = prof
                break
        if not matched_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No account found with this contact number. Please try Email or add your contact number in Profile.",
            )
        user_res = await db.execute(select(User).where(User.user_id == matched_profile.user_id))
        user = user_res.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No account found with this contact number.",
            )
        return user, (matched_profile.phone or target_digits)

    @staticmethod
    async def send_login_otp(db: AsyncSession, payload: OtpSendRequest) -> dict:
        user, destination = await AuthService._resolve_user_by_channel(db, payload.channel, payload.identifier)
        if user.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive or suspended.",
            )

        await db.execute(
            update(OtpCode)
            .where(
                OtpCode.user_id == user.user_id,
                OtpCode.channel == payload.channel,
                OtpCode.is_used == False,  # noqa: E712
            )
            .values(is_used=True)
        )

        otp = f"{secrets.randbelow(900000) + 100000}"
        otp_record = OtpCode(
            user_id=user.user_id,
            channel=payload.channel,
            destination=destination,
            code_hash=AuthService._hash_otp(str(user.user_id), otp),
            expires_at=datetime.utcnow() + timedelta(minutes=10),
        )
        db.add(otp_record)

        if payload.channel == "email":
            await send_otp_email(destination, otp)
        else:
            await send_otp_sms(destination, otp)

        await db.commit()

        masked = AuthService._mask_destination(payload.channel, destination)
        logger.info(f"OTP sent to user={user.user_id} via {payload.channel} ({masked})")

        return {
            "sent": True,
            "channel": payload.channel,
            "masked_destination": masked,
            "expires_in_seconds": 600,
        }

    @staticmethod
    async def authenticate_user(db: AsyncSession, payload: UserLoginRequest) -> dict:
        result = await db.execute(select(User).where(User.email == payload.email.lower()))
        user = result.scalar_one_or_none()
        if not user or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if user.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive or suspended.",
            )

        return await AuthService._build_auth_response(db, user)

    @staticmethod
    def _normalize_phone_digits(phone: str) -> str:
        return re.sub(r"\D", "", phone or "")

    @staticmethod
    def _hash_otp(user_id: str, otp: str) -> str:
        return hashlib.sha256(f"{user_id}:{otp}:{settings.JWT_SECRET_KEY}".encode("utf-8")).hexdigest()

    @staticmethod
    def _mask_destination(channel: str, destination: str) -> str:
        if channel == "email" and "@" in destination:
            local, domain = destination.split("@", 1)
            prefix = local[:2] if len(local) >= 2 else local[:1]
            return f"{prefix}***@{domain}"
        digits = re.sub(r"\D", "", destination)
        if len(digits) > 4:
            return f"{'*' * (len(digits) - 4)}{digits[-4:]}"
        return "****"

    @staticmethod
    async def _resolve_user_by_channel(db: AsyncSession, channel: str, identifier: str) -> tuple[User, str]:
        if channel == "email":
            normalized_email = identifier.strip().lower()
            res = await db.execute(select(User).where(User.email == normalized_email))
            user = res.scalar_one_or_none()
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No account found with this email address.",
                )
            return user, normalized_email

        target_digits = AuthService._normalize_phone_digits(identifier)
        if len(target_digits) < 7:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter a valid contact number.",
            )
        prof_res = await db.execute(select(Profile).where(Profile.phone.isnot(None)))
        profiles = prof_res.scalars().all()
        matched_profile = None
        for prof in profiles:
            prof_digits = AuthService._normalize_phone_digits(prof.phone or "")
            if not prof_digits:
                continue
            if prof_digits == target_digits or (
                len(prof_digits) >= 10 and len(target_digits) >= 10 and prof_digits[-10:] == target_digits[-10:]
            ):
                matched_profile = prof
                break
        if not matched_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No account found with this contact number. Please try Email or add your contact number in Profile.",
            )
        user_res = await db.execute(select(User).where(User.user_id == matched_profile.user_id))
        user = user_res.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No account found with this contact number.",
            )
        return user, (matched_profile.phone or target_digits)

    @staticmethod
    async def send_login_otp(db: AsyncSession, payload: OtpSendRequest) -> dict:
        user, destination = await AuthService._resolve_user_by_channel(db, payload.channel, payload.identifier)
        if user.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive or suspended.",
            )

        await db.execute(
            update(OtpCode)
            .where(
                OtpCode.user_id == user.user_id,
                OtpCode.channel == payload.channel,
                OtpCode.is_used == False,  # noqa: E712
            )
            .values(is_used=True)
        )

        otp = f"{secrets.randbelow(900000) + 100000}"
        otp_record = OtpCode(
            user_id=user.user_id,
            channel=payload.channel,
            destination=destination,
            code_hash=AuthService._hash_otp(str(user.user_id), otp),
            expires_at=datetime.utcnow() + timedelta(minutes=10),
        )
        db.add(otp_record)

        if payload.channel == "email":
            await send_otp_email(destination, otp)
        else:
            await send_otp_sms(destination, otp)

        await db.commit()

        masked = AuthService._mask_destination(payload.channel, destination)
        logger.info(f"OTP sent to user={user.user_id} via {payload.channel} ({masked})")

        return {
            "sent": True,
            "channel": payload.channel,
            "masked_destination": masked,
            "expires_in_seconds": 600,
        }

    @staticmethod
    async def verify_otp_and_login(db: AsyncSession, payload: OtpVerifyLoginRequest) -> dict:
        user, _ = await AuthService._resolve_user_by_channel(db, payload.channel, payload.identifier)
        if user.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive or suspended.",
            )

        otp_res = await db.execute(
            select(OtpCode)
            .where(
                OtpCode.user_id == user.user_id,
                OtpCode.channel == payload.channel,
                OtpCode.is_used == False,  # noqa: E712
            )
            .order_by(OtpCode.created_at.desc())
            .limit(1)
        )
        otp_record = otp_res.scalar_one_or_none()
        if not otp_record or otp_record.expires_at < datetime.utcnow():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP has expired or is invalid. Please request a new OTP.",
            )
        if otp_record.attempts >= 5:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many invalid OTP attempts. Please request a new OTP.",
            )

        expected_hash = AuthService._hash_otp(str(user.user_id), payload.otp.strip())
        if not hmac.compare_digest(otp_record.code_hash, expected_hash):
            otp_record.attempts += 1
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid OTP. Please check and try again.",
            )

        otp_record.is_used = True
        await db.commit()
        return await AuthService._build_auth_response(db, user)

    @staticmethod
    async def reset_password(db: AsyncSession, user: User, payload: ResetPasswordRequest) -> dict:
        if payload.new_password != payload.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Passwords do not match.",
            )
        user.password_hash = get_password_hash(payload.new_password)
        user.token_version = int(getattr(user, "token_version", 1) or 1) + 1
        await db.commit()
        logger.info(f"Password updated via reset-password for user={user.user_id}")
        return {"password_updated": True}

    @staticmethod
    async def refresh_access_token(db: AsyncSession, refresh_token: str) -> dict:
        payload = decode_token(refresh_token, expected_type="refresh")
        user_id = payload["sub"]
        result = await db.execute(select(User).where(User.user_id == user_id))
        user = result.scalar_one_or_none()
        if not user or user.status != "ACTIVE":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user session.")
        ver = int(getattr(user, "token_version", 1) or 1)
        if int(payload.get("ver", 1)) != ver:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked. Please sign in again.",
            )
        return {
            "access_token": create_access_token(str(user.user_id), token_version=ver),
            "refresh_token": create_refresh_token(str(user.user_id), token_version=ver),
            "token_type": "bearer",
        }

    @staticmethod
    async def revoke_user_tokens(db: AsyncSession, user_id: str) -> None:
        result = await db.execute(select(User).where(User.user_id == user_id))
        user = result.scalar_one_or_none()
        if user:
            user.token_version = int(getattr(user, "token_version", 1) or 1) + 1
            await db.commit()

    @staticmethod
    async def complete_onboarding(db: AsyncSession, user: User, payload: OnboardingCompleteRequest) -> dict:
        prof_res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = prof_res.scalar_one_or_none()
        if not profile:
            profile = Profile(user_id=user.user_id)
            db.add(profile)

        remote_pref = payload.remote_pref.upper()
        if remote_pref not in ("REMOTE", "HYBRID", "ONSITE"):
            remote_pref = "REMOTE"

        if payload.headline:
            profile.headline = payload.headline
        profile.target_role = payload.target_role
        profile.yoe = payload.yoe
        profile.location = payload.location
        profile.remote_pref = remote_pref

        await db.commit()
        await db.refresh(profile)

        return {
            "profile_id": str(profile.profile_id),
            "target_role": profile.target_role,
            "yoe": float(profile.yoe) if profile.yoe is not None else 0.0,
            "location": profile.location,
            "remote_pref": profile.remote_pref,
            "onboarding_completed": True,
        }
