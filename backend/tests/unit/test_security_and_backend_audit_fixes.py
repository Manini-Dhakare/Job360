"""End-to-end edge-case tests verifying all security, billing, LWD, auth, job, interview, and YOE=0 audit fixes."""
from datetime import datetime, timedelta
import hashlib
import hmac
import uuid

from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import Base, get_db_session
from app.core.redis import _LOCAL_RATE_BUCKETS
from app.core.security import create_access_token, get_password_hash
from app.main import app as fastapi_app
from app.modules.admin.models import CandidatePrivacy, LwdCompany
from app.modules.admin.router import _parse_iso_naive
from app.modules.admin.schemas import (
    AdminCreditGrantRequest,
    AdminJobCreateRequest,
    CouponCreateRequest,
)
from app.modules.assessments.attempt_models import AssessmentSession
from app.modules.assessments.service import AssessmentService
from app.modules.auth.models import User
from app.modules.billing.models import Coupon, PaymentTransaction, SubscriptionPlan
from app.modules.billing.service import (
    BillingService,
    apply_coupon_discount,
    create_razorpay_order,
    verify_razorpay_payment,
)
from app.modules.interview.service import InterviewService
from app.modules.jobs.aggregators import parse_posted_at, parse_rss_jobs, strip_html
from app.modules.jobs.models import Job
from app.modules.lwd.schemas import LwdPublishedJobPayload
from app.modules.lwd.service import get_authorized_resume, notify_lwd_candidate_updated, upsert_lwd_jobs
from app.modules.mock_interview.schemas import (
    CodingSubmitRequest,
    CreateMockSessionRequest,
    SubmitAnswerRequest,
)
from app.modules.mock_interview.service import MockInterviewService
from app.modules.profiles.health_score import _extract_resume_links
from app.modules.profiles.models import Profile
from app.modules.profiles.service import ProfileService
from app.modules.resumes.models import Resume


async def _setup_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, session_maker


def _clear_rate_buckets():
    _LOCAL_RATE_BUCKETS.clear()


@pytest.mark.asyncio
async def test_experience_starts_at_zero_years_everywhere():
    engine, session_maker = await _setup_db()
    _clear_rate_buckets()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "fresher_yoe@example.com",
                    "password": "Password123!",
                    "confirm_password": "Password123!",
                    "full_name": "Fresher User",
                    "privacy_policy_accepted": True,
                },
            )
            assert reg.status_code == 201, reg.text
            token = reg.json()["data"]["access_token"]

            me_prof = await client.get(
                "/api/v1/profiles/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_prof.status_code == 200
            assert me_prof.json()["data"]["yoe"] == 0.0

        async with session_maker() as db:
            bare_user = User(
                user_id=uuid.uuid4(),
                email="bare_fresher@example.com",
                password_hash=get_password_hash("Password123!"),
                role="CANDIDATE",
                status="ACTIVE",
            )
            db.add(bare_user)
            await db.commit()
            await db.refresh(bare_user)

            created_profile = await ProfileService.get_or_create_profile(db, bare_user)
            assert created_profile.yoe == 0.0
    finally:
        _clear_rate_buckets()
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_auth_reset_password_otp_replay_and_rate_limits(monkeypatch):
    engine, session_maker = await _setup_db()
    _clear_rate_buckets()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "otp_guard@example.com",
                    "password": "OldPassword1!",
                    "confirm_password": "OldPassword1!",
                    "full_name": "OTP Guard",
                    "privacy_policy_accepted": True,
                },
            )
            assert reg.status_code == 201
            pwd_token = reg.json()["data"]["access_token"]

            # 1. Authenticated pwd session cannot reset password without current_password
            no_cur = await client.post(
                "/api/v1/auth/reset-password",
                headers={"Authorization": f"Bearer {pwd_token}"},
                json={"new_password": "NewPassword1!", "confirm_password": "NewPassword1!"},
            )
            assert no_cur.status_code in (400, 401)

            # 2. Wrong current_password rejected
            wrong_cur = await client.post(
                "/api/v1/auth/reset-password",
                headers={"Authorization": f"Bearer {pwd_token}"},
                json={
                    "current_password": "WrongPassword!",
                    "new_password": "NewPassword1!",
                    "confirm_password": "NewPassword1!",
                },
            )
            assert wrong_cur.status_code in (400, 401)

            # 3. Valid current_password resets password and revokes prior token
            ok_reset = await client.post(
                "/api/v1/auth/reset-password",
                headers={"Authorization": f"Bearer {pwd_token}"},
                json={
                    "current_password": "OldPassword1!",
                    "new_password": "NewPassword1!",
                    "confirm_password": "NewPassword1!",
                },
            )
            assert ok_reset.status_code == 200
            revoked_me = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {pwd_token}"},
            )
            assert revoked_me.status_code == 401

            # 4. Forgot-password fails closed (503) when SMTP not configured in production
            monkeypatch.setattr(settings, "ENVIRONMENT", "production")
            monkeypatch.setattr(settings, "SMTP_USER", "")
            monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
            fail_send = await client.post(
                "/api/v1/auth/forgot-password/send-otp",
                json={"channel": "email", "identifier": "otp_guard@example.com"},
            )
            assert fail_send.status_code == 503

            # 5. With delivery mocked, verify OTP once -> atomic consume prevents replay
            monkeypatch.setattr(settings, "ENVIRONMENT", "development")
            captured = {"otp": ""}

            async def _fake_email(to_email: str, otp: str, student_name: str = ""):
                captured["otp"] = otp
                return True, "smtp"

            monkeypatch.setattr("app.modules.auth.service.send_otp_email", _fake_email)
            _clear_rate_buckets()
            sent = await client.post(
                "/api/v1/auth/forgot-password/send-otp",
                json={"channel": "email", "identifier": "otp_guard@example.com"},
            )
            assert sent.status_code == 200
            assert len(captured["otp"]) == 6

            first_verify = await client.post(
                "/api/v1/auth/forgot-password/verify-otp",
                json={"channel": "email", "identifier": "otp_guard@example.com", "otp": captured["otp"]},
            )
            assert first_verify.status_code == 200
            otp_token = first_verify.json()["data"]["access_token"]

            # Replaying the exact same OTP must fail
            replay_verify = await client.post(
                "/api/v1/auth/forgot-password/verify-otp",
                json={"channel": "email", "identifier": "otp_guard@example.com", "otp": captured["otp"]},
            )
            assert replay_verify.status_code == 400

            # OTP-verified token CAN reset password without current_password
            otp_reset = await client.post(
                "/api/v1/auth/reset-password",
                headers={"Authorization": f"Bearer {otp_token}"},
                json={"new_password": "BrandNewPassword9!", "confirm_password": "BrandNewPassword9!"},
            )
            assert otp_reset.status_code == 200

            # 6. Login rate limiting triggers 429 on excessive failures
            _clear_rate_buckets()
            statuses = []
            for _ in range(27):
                r = await client.post(
                    "/api/v1/auth/login",
                    json={"email": "otp_guard@example.com", "password": "BadPassword!"},
                )
                statuses.append(r.status_code)
            assert 429 in statuses
    finally:
        _clear_rate_buckets()
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_lwd_fail_closed_consent_payment_and_delete_scope(monkeypatch):
    engine, session_maker = await _setup_db()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            # 1. Fail closed when LWD keys/secrets are unset
            monkeypatch.setattr(settings, "LWD_API_KEY", "")
            monkeypatch.setattr(settings, "LWD_WEBHOOK_SECRET", "")
            no_key = await client.get("/api/v1/lwd/candidates/eligible")
            assert no_key.status_code == 503

            no_secret = await client.post(
                "/api/v1/lwd/webhooks/candidate-status",
                json={"job360CandidateId": str(uuid.uuid4()), "noticePeriodDays": 15},
            )
            assert no_secret.status_code in (401, 503)

            monkeypatch.setattr(settings, "LWD_API_KEY", "lwd-secret-key")
            monkeypatch.setattr(settings, "LWD_WEBHOOK_SECRET", "lwd-hmac-secret")

            bad_key = await client.get(
                "/api/v1/lwd/candidates/eligible",
                headers={"X-LWD-API-Key": "wrong-key"},
            )
            assert bad_key.status_code == 401

            bad_sig = await client.post(
                "/api/v1/lwd/webhooks/candidate-status",
                content=b'{"job360CandidateId":"abc"}',
                headers={"Content-Type": "application/json", "X-LWD-Signature": "bad"},
            )
            assert bad_sig.status_code == 401

            # 2. Candidate privacy + approved company enforcement on resume signed-access
            async with session_maker() as db:
                cand = User(
                    user_id=uuid.uuid4(),
                    email="lwd_cand@example.com",
                    password_hash=get_password_hash("Pass123!"),
                    role="CANDIDATE",
                    status="ACTIVE",
                )
                db.add(cand)
                await db.flush()

                profile = Profile(
                    user_id=cand.user_id,
                    yoe=0.0,
                    employer_discoverable=False,
                )
                db.add(profile)
                await db.flush()

                resume = Resume(
                    resume_id=uuid.uuid4(),
                    profile_id=profile.profile_id,
                    title="resume.pdf",
                    file_url="uploads/resumes/resume.pdf",
                    is_primary=True,
                )
                pending_co = LwdCompany(name="PendingCo", verification_status="PENDING")
                approved_co = LwdCompany(name="ApprovedCo", verification_status="APPROVED")
                privacy = CandidatePrivacy(
                    user_id=cand.user_id,
                    discoverable_by_employers=False,
                    visibility_consent_given=False,
                    allow_resume_view=False,
                    allow_contact_unlock=False,
                )
                non_lwd_job = Job(
                    job_id=uuid.uuid4(),
                    title="Seeded Job",
                    company_name="Razorpay",
                    description="Seeded role",
                    source_url="https://razorpay.com/jobs",
                    source_platform="Razorpay",
                    deduplication_hash=hashlib.md5(b"seed-non-lwd").hexdigest(),
                    status="ACTIVE",
                )
                db.add_all([resume, pending_co, approved_co, privacy, non_lwd_job])
                await db.commit()

                # Pending company -> denied
                r1, err1 = await get_authorized_resume(db, str(resume.resume_id), str(pending_co.company_id))
                assert r1 is None and err1 is not None

                # Approved company, but candidate not discoverable / no consent -> denied
                r2, err2 = await get_authorized_resume(db, str(resume.resume_id), str(approved_co.company_id))
                assert r2 is None and err2 is not None

                # Enable consent + discoverability + resume view -> allowed for approved company
                profile.employer_discoverable = True
                privacy.discoverable_by_employers = True
                privacy.visibility_consent_given = True
                privacy.allow_resume_view = True
                await db.commit()

                r3, err3 = await get_authorized_resume(db, str(resume.resume_id), str(approved_co.company_id))
                assert r3 is not None and err3 is None

                # Reject unsafe javascript: applyUrl by falling back to safe canonical LWD URL
                sync_res = await upsert_lwd_jobs(
                    db,
                    [
                        LwdPublishedJobPayload(
                            lwdJobId="lwd-bad-1",
                            title="Unsafe Apply",
                            description="Role",
                            applyUrl="javascript:alert(1)",
                        ),
                        LwdPublishedJobPayload(
                            lwdJobId="lwd-good-1",
                            title="Safe LWD Role",
                            description="Backend",
                            applyUrl="https://lwd.example.in/jobs/1",
                        ),
                    ],
                )
                assert sync_res["created_count"] == 2
                unsafe_fallback_job = (
                    await db.execute(select(Job).where(Job.title == "Unsafe Apply"))
                ).scalar_one()
                assert not unsafe_fallback_job.source_url.startswith("javascript:")
                assert unsafe_fallback_job.source_url.endswith("/jobs/lwd-bad-1")

                # Direct user_id lookup in notify_lwd_candidate_updated executes without scanning limit(100)
                await notify_lwd_candidate_updated(db, str(cand.user_id))

                lwd_job = (
                    await db.execute(select(Job).where(Job.source_platform == "LWD", Job.title == "Safe LWD Role"))
                ).scalar_one()
                non_lwd_id = str(non_lwd_job.job_id)
                lwd_id = str(lwd_job.job_id)

            # 3. delete_lwd_job scoped strictly to source_platform == "LWD"
            del_non_lwd = await client.delete(
                f"/api/v1/lwd/jobs/{non_lwd_id}",
                headers={"X-LWD-API-Key": "lwd-secret-key"},
            )
            assert del_non_lwd.status_code == 404

            del_lwd = await client.delete(
                f"/api/v1/lwd/jobs/{lwd_id}",
                headers={"X-LWD-API-Key": "lwd-secret-key"},
            )
            assert del_lwd.status_code == 200

            # 4. LWD employer payment ledger + bounded validation
            bad_pay = await client.post(
                "/api/v1/lwd/payments/record",
                headers={"X-LWD-API-Key": "lwd-secret-key"},
                json={"amount_inr": -50, "company_name": "ApprovedCo"},
            )
            assert bad_pay.status_code == 422

            ok_pay = await client.post(
                "/api/v1/lwd/payments/record",
                headers={"X-LWD-API-Key": "lwd-secret-key"},
                json={
                    "payment_id": "pay_lwd_001",
                    "amount_inr": 4999,
                    "company_name": "ApprovedCo",
                    "plan_slug": "lwd-growth",
                },
            )
            assert ok_pay.status_code == 200
            async with session_maker() as db:
                tx = (
                    await db.execute(
                        select(PaymentTransaction).where(
                            PaymentTransaction.gateway_payment_id == "pay_lwd_001"
                        )
                    )
                ).scalar_one()
                assert tx.source == "LWD"
                assert tx.gross_amount == 4999
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_billing_razorpay_order_binding_webhook_and_coupon_validation(monkeypatch):
    engine, session_maker = await _setup_db()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        async with session_maker() as db:
            user_a = User(
                user_id=uuid.uuid4(),
                email="bill_a@example.com",
                password_hash=get_password_hash("Pass123!"),
                role="CANDIDATE",
                status="ACTIVE",
            )
            user_b = User(
                user_id=uuid.uuid4(),
                email="bill_b@example.com",
                password_hash=get_password_hash("Pass123!"),
                role="CANDIDATE",
                status="ACTIVE",
            )
            basic = SubscriptionPlan(
                name="Basic",
                slug="basic",
                price_inr=199,
                credits_quota=50,
                ats_limit=20,
                resume_limit=5,
                is_active=True,
            )
            pro = SubscriptionPlan(
                name="Pro",
                slug="pro",
                price_inr=499,
                credits_quota=200,
                ats_limit=-1,
                resume_limit=-1,
                is_active=True,
            )
            expired_coupon = Coupon(
                code="EXPIRED50",
                discount_type="PERCENT",
                discount_value=50,
                eligible_plans="All Paid",
                min_purchase=0,
                expires_at=datetime.utcnow() - timedelta(days=1),
                is_active=True,
            )
            min_coupon = Coupon(
                code="MIN1000",
                discount_type="FIXED",
                discount_value=100,
                eligible_plans="Pro",
                min_purchase=1000,
                is_active=True,
            )
            pro_only_coupon = Coupon(
                code="PROONLY",
                discount_type="PERCENT",
                discount_value=20,
                eligible_plans="pro",
                min_purchase=0,
                is_active=True,
            )
            db.add_all([user_a, user_b, basic, pro, expired_coupon, min_coupon, pro_only_coupon])
            await db.commit()

            # Coupon validation guards
            with pytest.raises(ValueError):
                await apply_coupon_discount(db, 199, "EXPIRED50", plan_slug="basic")

            with pytest.raises(ValueError):
                await apply_coupon_discount(db, 499, "MIN1000", plan_slug="pro")

            with pytest.raises(ValueError):
                await apply_coupon_discount(db, 199, "PROONLY", plan_slug="basic")

            # Duplicate ensure_daily_free_credits should be safe
            c1 = await BillingService.ensure_daily_free_credits(db, user_a.user_id)
            c2 = await BillingService.ensure_daily_free_credits(db, user_a.user_id)
            assert c1.credit_id == c2.credit_id

            # Razorpay order creation (mocked HTTP call to Razorpay API)
            monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_id")
            monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_secret")

            class _FakeResp:
                status_code = 200

                def raise_for_status(self):
                    pass

                def json(self):
                    return {"id": "order_bound_basic_01", "amount": 19900, "currency": "INR"}

            class _FakeHttpxClient:
                def __init__(self, *args, **kwargs):
                    pass

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    return False

                async def post(self, *args, **kwargs):
                    return _FakeResp()

            import httpx
            monkeypatch.setattr(httpx, "AsyncClient", _FakeHttpxClient)

            order_data = await create_razorpay_order(db, user_a.user_id, "basic")
            assert order_data["order_id"] == "order_bound_basic_01"

            pay_id = "pay_rzp_01"
            sig = hmac.new(
                b"rzp_test_secret",
                f"order_bound_basic_01|{pay_id}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()

            # Plan tampering (paid basic order, claim pro) -> MUST REJECT
            with pytest.raises(ValueError):
                await verify_razorpay_payment(
                    db, user_a.user_id, "order_bound_basic_01", pay_id, sig, "pro"
                )

            # Cross-user order hijacking -> MUST REJECT
            with pytest.raises(ValueError):
                await verify_razorpay_payment(
                    db, user_b.user_id, "order_bound_basic_01", pay_id, sig, "basic"
                )

            # Legitimate verification grants 50 basic credits once
            v1 = await verify_razorpay_payment(
                db, user_a.user_id, "order_bound_basic_01", pay_id, sig, "basic"
            )
            assert v1["credits_added"] == 50

            # Replaying verification is idempotent (does NOT double-grant)
            v2 = await verify_razorpay_payment(
                db, user_a.user_id, "order_bound_basic_01", pay_id, sig, "basic"
            )
            assert v2.get("already_processed") is True
            bal = await BillingService.get_balance(db, user_a.user_id)
            assert bal["balance"] == 55

        # Fail-closed webhook + dev topup gate
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "")
            wh_unconf = await client.post("/api/v1/billing/webhook", json={"event": "payment.captured"})
            assert wh_unconf.status_code == 503

            monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "wh_secret_123")
            wh_badsig = await client.post(
                "/api/v1/billing/webhook",
                content=b'{"event":"payment.captured"}',
                headers={"Content-Type": "application/json", "X-Razorpay-Signature": "wrong"},
            )
            assert wh_badsig.status_code == 401

            monkeypatch.setattr(settings, "ALLOW_DEV_CREDIT_TOPUP", False)
            tok_a = create_access_token(str(user_a.user_id), token_version=user_a.token_version or 1)
            refill_res = await client.post(
                "/api/v1/billing/refill-free",
                headers={"Authorization": f"Bearer {tok_a}"},
            )
            # Without dev topup flag, quota does not top up past 5
            assert refill_res.status_code == 200
            assert refill_res.json()["data"]["balance"] == 55
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_private_job_idor_and_malformed_uuid_across_modules():
    engine, session_maker = await _setup_db()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        async with session_maker() as db:
            owner = User(
                user_id=uuid.uuid4(),
                email="job_owner@example.com",
                password_hash="h",
                role="CANDIDATE",
                status="ACTIVE",
            )
            intruder = User(
                user_id=uuid.uuid4(),
                email="job_intruder@example.com",
                password_hash="h",
                role="CANDIDATE",
                status="ACTIVE",
            )
            db.add_all([owner, intruder])
            await db.flush()

            private_job = Job(
                job_id=uuid.uuid4(),
                title="Confidential Custom Role",
                company_name="StealthCo",
                description="Private JD pasted by owner",
                source_url="https://stealth.example.in/role",
                source_platform="CUSTOM",
                deduplication_hash=hashlib.md5(b"stealth-private").hexdigest(),
                status="ACTIVE",
                created_by_user_id=owner.user_id,
            )
            db.add(private_job)
            await db.commit()
            priv_id = str(private_job.job_id)
            intruder_tok = create_access_token(str(intruder.user_id), token_version=intruder.token_version or 1)
            headers = {"Authorization": f"Bearer {intruder_tok}"}

        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            save_res = await client.post(f"/api/v1/jobs/{priv_id}/save", headers=headers)
            assert save_res.status_code == 404

            match_res = await client.get(f"/api/v1/matching/job/{priv_id}", headers=headers)
            assert match_res.status_code == 404

            track_res = await client.post(
                "/api/v1/applications",
                headers=headers,
                json={"job_id": priv_id, "status": "WISHLIST"},
            )
            assert track_res.status_code == 404

            outreach_res = await client.post(
                "/api/v1/agent/outreach/generate",
                headers=headers,
                json={"job_id": priv_id, "company": "StealthCo", "role": "Confidential Custom Role"},
            )
            assert outreach_res.status_code == 404

            bad_uuid = await client.get("/api/v1/matching/job/not-a-valid-uuid", headers=headers)
            assert bad_uuid.status_code == 400
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_admin_security_validations_logout_and_path_traversal():
    engine, session_maker = await _setup_db()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        with pytest.raises(ValidationError):
            CouponCreateRequest(code="TOO_HIGH", discount_type="PERCENT", discount_value=150)

        with pytest.raises(ValidationError):
            AdminCreditGrantRequest(user_id=uuid.uuid4(), amount=0, reason="No-op adjustment")

        with pytest.raises(ValidationError):
            AdminJobCreateRequest(
                title="Bad URL Job",
                company_name="EvilCo",
                source_url="javascript:alert(1)",
            )

        with pytest.raises(HTTPException) as bad_dt:
            _parse_iso_naive("not-a-date")
        assert bad_dt.value.status_code == 422

        async with session_maker() as db:
            admin_user = User(
                user_id=uuid.uuid4(),
                email="sec_admin@example.com",
                password_hash=get_password_hash("AdminPass123!"),
                role="ADMIN",
                status="ACTIVE",
            )
            cand_user = User(
                user_id=uuid.uuid4(),
                email="sec_cand@example.com",
                password_hash="h",
                role="CANDIDATE",
                status="ACTIVE",
            )
            db.add_all([admin_user, cand_user])
            await db.flush()
            cand_prof = Profile(user_id=cand_user.user_id, yoe=0.0)
            db.add(cand_prof)
            await db.flush()
            traversal_resume = Resume(
                resume_id=uuid.uuid4(),
                profile_id=cand_prof.profile_id,
                title="evil.pdf",
                file_url="../../etc/passwd",
            )
            db.add(traversal_resume)
            await db.commit()
            res_id = str(traversal_resume.resume_id)
            admin_tok = create_access_token(str(admin_user.user_id), token_version=admin_user.token_version or 1)

        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            # Unauthenticated admin logout blocked
            unauth_out = await client.post("/api/v1/admin/logout")
            assert unauth_out.status_code == 401

            # Path traversal outside UPLOAD_ROOT blocked
            dl_res = await client.get(
                f"/api/v1/admin/resumes/{res_id}/download",
                headers={"Authorization": f"Bearer {admin_tok}"},
            )
            assert dl_res.status_code in (403, 404)

            # Admin logout revokes token_version
            out_res = await client.post(
                "/api/v1/admin/logout",
                headers={"Authorization": f"Bearer {admin_tok}"},
            )
            assert out_res.status_code == 200
            me_after = await client.get(
                "/api/v1/admin/me",
                headers={"Authorization": f"Bearer {admin_tok}"},
            )
            assert me_after.status_code == 401
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_mock_interview_assessments_star_and_health_score_edge_cases(monkeypatch):
    engine, session_maker = await _setup_db()
    try:
        async def _offline_llm(*args, **kwargs):
            return None

        monkeypatch.setattr("app.modules.mock_interview.service.generate_groq_completion", _offline_llm)
        monkeypatch.setattr("app.ai.rag.generate_groq_completion", _offline_llm)
        monkeypatch.setattr("app.ai.rag.embedding_engine._load_model", lambda: False)

        async with session_maker() as db:
            student = User(
                user_id=uuid.uuid4(),
                email="edge_eval@example.com",
                password_hash="h",
                role="CANDIDATE",
                status="ACTIVE",
            )
            db.add(student)
            await db.commit()
            await db.refresh(student)

            # 1. MockInterview coding non-Python must not report fake pass, and completed session rejects submits
            created = await MockInterviewService.create_session(
                db,
                student,
                CreateMockSessionRequest(
                    resume_text="SKILLS\nPython, JavaScript, FastAPI",
                    job_description="Backend Engineer solving algorithms in Python and JavaScript.",
                    interview_format="standard",
                    interview_type="technical_coding",
                    language="English",
                    duration_minutes=15,
                    industry="Software Engineering",
                    project_difficulty="medium",
                ),
            )
            coding_qs = [q for q in created["questions"] if q.get("round") == "coding"]
            assert len(coding_qs) >= 1
            js_res = await MockInterviewService.submit_coding(
                db,
                student,
                created["session_id"],
                CodingSubmitRequest(
                    question_id=coding_qs[0]["id"],
                    code="function solve(x) { return x; }",
                    language="javascript",
                    explanation="Identity transform.",
                    run_only=True,
                ),
            )
            assert js_res["code_evaluation"]["executed"] is False
            assert js_res["code_evaluation"]["passed"] == 0

            await MockInterviewService.complete_session(db, student, created["session_id"])
            with pytest.raises(HTTPException) as e_done:
                await MockInterviewService.submit_answer(
                    db,
                    student,
                    created["session_id"],
                    SubmitAnswerRequest(
                        question_id=created["questions"][0]["id"],
                        answer_text="Answer after session already ended.",
                    ),
                )
            assert e_done.value.status_code == 400

            # 2. Assessments server timer enforcement rejects expired submission
            expired_sess = AssessmentSession(
                session_id=uuid.uuid4(),
                user_id=student.user_id,
                quiz_id="python-backend",
                quiz_title="Python Backend",
                skill="Python",
                difficulty="hard",
                timer_minutes=1,
                source="bank",
                questions_json=[{"id": "q1", "question": "Q?", "options": ["A", "B"], "correct_index": 0}],
                created_at=datetime.utcnow() - timedelta(minutes=5),
            )
            db.add(expired_sess)
            await db.commit()
            with pytest.raises(HTTPException) as e_expired:
                await AssessmentService.submit_quiz(
                    db,
                    student,
                    "python-backend",
                    {"q1": 0},
                    session_id=str(expired_sess.session_id),
                    difficulty="easy",
                    timer_minutes=120,
                )
            assert e_expired.value.status_code == 400

            # 3. Empty STAR answer returns score == 0 (never inflated 40)
            star_res = await InterviewService.evaluate_answer_with_rag(
                db, student, "Tell me about a time you handled an outage.", "   "
            )
            assert star_res["score"] == 0

            # 4. wix.com domain is NOT mangled by .lstrip("www.")
            links = _extract_resume_links("Portfolio: https://myname.wix.com/site and www.devsite.in")
            assert any("myname.wix.com" in u for u in links["website"])
    finally:
        await engine.dispose()


def test_aggregators_xxe_url_and_html_xss_edges():
    xxe_payload = """<?xml version="1.0"?>
    <!DOCTYPE rss [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
    <rss><channel><item><title>&xxe;</title><link>https://example.in/1</link></item></channel></rss>"""
    assert parse_rss_jobs(xxe_payload, "BadFeed", "https://example.in") == []

    cleaned = strip_html("<script>alert(1)</script><p>&lt;img src=x onerror=alert(1)&gt;Hello World</p>")
    assert "<img" not in cleaned
    assert "<script" not in cleaned

    parsed_non_ascii = parse_posted_at("١٢٣")
    assert parsed_non_ascii.year >= 2026


@pytest.mark.asyncio
async def test_target_role_not_auto_populated_and_explore_defaults():
    from app.modules.jobs.service import JobService, SEED_JOBS, _SEARCH_RESULTS_CACHE
    from app.modules.profiles.schemas import ProfileUpdateRequest

    _SEARCH_RESULTS_CACHE.clear()
    engine, session_maker = await _setup_db()
    _clear_rate_buckets()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "role_owner@example.com",
                    "password": "Password123!",
                    "confirm_password": "Password123!",
                    "full_name": "Role Owner",
                    "privacy_policy_accepted": True,
                },
            )
            assert reg.status_code == 201
            token = reg.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # 1. Default profile has NO target_role, NO location, and yoe == 0.0
            me_prof = await client.get("/api/v1/profiles/me", headers=headers)
            assert me_prof.status_code == 200
            assert me_prof.json()["data"]["target_role"] == ""
            assert me_prof.json()["data"]["location"] == ""
            assert me_prof.json()["data"]["yoe"] == 0.0

            # 2. Onboarding allows empty target_role & location without inventing Software Engineer
            onb = await client.post(
                "/api/v1/auth/onboarding/complete",
                headers=headers,
                json={"target_role": "", "yoe": 0, "location": "", "remote_pref": "REMOTE"},
            )
            assert onb.status_code == 200
            assert onb.json()["data"]["target_role"] is None
            assert onb.json()["data"]["location"] is None

            me_auth = await client.get("/api/v1/auth/me", headers=headers)
            assert me_auth.status_code == 200
            assert me_auth.json()["data"]["onboarding_completed"] is True

            # 3. Explore shows ALL seeded jobs when target_role is empty
            search_all = await client.get("/api/v1/jobs/search?page_size=50", headers=headers)
            assert search_all.status_code == 200
            search_data = search_all.json()["data"]
            assert search_data["target_roles"] == []
            assert search_data["total"] == len(SEED_JOBS)

            # 4. Saving roles in Profile filters Explore; temporary roles param only overrides current request
            saved_roles = await client.put(
                "/api/v1/profiles/me",
                headers=headers,
                json={"target_role": "Backend Engineer, Product Manager", "location": "Bengaluru, India"},
            )
            assert saved_roles.status_code == 200
            _SEARCH_RESULTS_CACHE.clear()

            temp_pm = await client.get(
                "/api/v1/jobs/search?page_size=50&roles=Product+Manager",
                headers=headers,
            )
            assert temp_pm.status_code == 200
            pm_data = temp_pm.json()["data"]
            assert pm_data["target_roles"] == ["Backend Engineer", "Product Manager"]
            assert pm_data["total"] >= 1
            assert all("product" in j["title"].lower() or "pm" in j["title"].lower() for j in pm_data["jobs"])

            # 5. Clearing target_role & location in Profile keeps them empty (no auto-readd) & restores all jobs
            cleared = await client.put(
                "/api/v1/profiles/me",
                headers=headers,
                json={"target_role": "", "location": ""},
            )
            assert cleared.status_code == 200
            assert cleared.json()["data"]["target_role"] == ""
            assert cleared.json()["data"]["location"] == ""

            _SEARCH_RESULTS_CACHE.clear()
            after_clear = await client.get("/api/v1/jobs/search?page_size=50", headers=headers)
            assert after_clear.status_code == 200
            assert after_clear.json()["data"]["target_roles"] == []
            assert after_clear.json()["data"]["total"] == len(SEED_JOBS)

        # 6. Lazy ProfileService.get_or_create_profile leaves target_role & location None
        async with session_maker() as db:
            lazy_user = User(
                user_id=uuid.uuid4(),
                email="lazy_user@example.com",
                password_hash="h",
                role="CANDIDATE",
                status="ACTIVE",
            )
            db.add(lazy_user)
            await db.commit()
            await db.refresh(lazy_user)
            prof = await ProfileService.get_or_create_profile(db, lazy_user)
            assert prof.target_role is None
            assert prof.location is None
            assert prof.yoe == 0.0

            # Direct update_profile clearing empty target_role stores None
            await ProfileService.update_profile(
                db, lazy_user, ProfileUpdateRequest(target_role="   ", location="  ")
            )
            await db.refresh(prof)
            assert prof.target_role is None
            assert prof.location is None
    finally:
        _clear_rate_buckets()
        _SEARCH_RESULTS_CACHE.clear()
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_strict_role_fit_readiness_gates_and_caps(monkeypatch):
    from app.modules.matching.service import JobMatch, MatchingService, compute_job_scores
    from app.modules.resumes.service import ResumeService

    monkeypatch.setattr("app.modules.matching.service.embedding_engine._load_model", lambda: False)

    sample_jd = (
        "Requirements: Bachelor's degree in Computer Science. 2+ years building FastAPI, Python, "
        "PostgreSQL, Docker, and Redis backend services in Bengaluru."
    )

    # 1. Empty resume + empty profile -> 0.0%
    empty_prof = Profile(target_role=None, location=None, yoe=0.0, skills=[], remote_pref="REMOTE")
    s0 = compute_job_scores("Backend Engineer", sample_jd, "Bengaluru, India", True, 0, empty_prof, None, use_neural=False)
    assert s0["job_match_score"] == 0.0
    assert s0["ats_score"] == 0.0

    # 2. No resume + skills present, missing target_role or location -> still 0.0%
    no_role_prof = Profile(target_role=None, location="Bengaluru, India", yoe=2.0, skills=["Python", "FastAPI"], remote_pref="REMOTE")
    s_no_role = compute_job_scores("Backend Engineer", sample_jd, "Bengaluru, India", True, 0, no_role_prof, None, use_neural=False)
    assert s_no_role["job_match_score"] == 0.0

    no_loc_prof = Profile(target_role="Backend Engineer", location="", yoe=2.0, skills=["Python", "FastAPI"], remote_pref="REMOTE")
    s_no_loc = compute_job_scores("Backend Engineer", sample_jd, "Bengaluru, India", True, 0, no_loc_prof, None, use_neural=False)
    assert s_no_loc["job_match_score"] == 0.0

    # 3. No resume, but full profile (skills + target_role + location) matching JD -> capped <= 25.0%
    full_prof = Profile(
        target_role="Backend Engineer",
        location="Bengaluru, India",
        yoe=3.0,
        skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Redis"],
        remote_pref="REMOTE",
    )
    s_cap = compute_job_scores("Backend Engineer", sample_jd, "Bengaluru, India", True, 2, full_prof, None, use_neural=False)
    assert 0.0 < s_cap["job_match_score"] <= 25.0
    assert s_cap["ats_score"] == 0.0

    # 4. Parsed resume with zero skill overlap -> capped <= 20.0%
    unrelated_prof = Profile(
        target_role="Backend Engineer",
        location="Bengaluru, India",
        yoe=3.0,
        skills=["Recruiting", "Payroll"],
        remote_pref="REMOTE",
    )
    unrelated_resume = Resume(
        raw_text="Executive recruiter experienced in campus hiring, payroll, and employee relations.",
        parsed_json={"skills": ["Recruiting", "Payroll"], "ats": {"ats_score": 82.0}},
    )
    s_zero_skill = compute_job_scores(
        "Backend Engineer", sample_jd, "Bengaluru, India", False, 2, unrelated_prof, unrelated_resume, use_neural=False
    )
    assert s_zero_skill["job_match_score"] <= 20.0

    # 5. Parsed resume with matching skills, but mismatched target_role -> capped <= 35.0%
    mismatched_role_prof = Profile(
        target_role="Chartered Accountant / Finance",
        location="Bengaluru, India",
        yoe=3.0,
        skills=["Python", "FastAPI"],
        remote_pref="REMOTE",
    )
    matching_resume = Resume(
        raw_text="Backend Engineer B.Tech CS 3 years Python FastAPI PostgreSQL Docker Redis Bengaluru.",
        parsed_json={"skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "Redis"], "ats": {"ats_score": 86.0}},
    )
    s_role_mismatch = compute_job_scores(
        "Backend Engineer", sample_jd, "Bengaluru, India", False, 2, mismatched_role_prof, matching_resume, use_neural=False
    )
    assert s_role_mismatch["job_match_score"] <= 35.0

    # 6. Parsed resume + missing target_role -> capped <= 55.0%
    s_missing_role = compute_job_scores(
        "Backend Engineer", sample_jd, "Bengaluru, India", False, 2, no_role_prof, matching_resume, use_neural=False
    )
    assert s_missing_role["job_match_score"] <= 55.0

    # 7. Parsed resume + full profile alignment -> strong Role Fit (>= 75.0%)
    s_strong = compute_job_scores(
        "Backend Engineer", sample_jd, "Bengaluru, India", False, 2, full_prof, matching_resume, use_neural=False
    )
    assert s_strong["job_match_score"] >= 75.0

    # 8. Deleting resume bumps profile.updated_at and invalidates cached JobMatch even if backup resume remains
    engine, session_maker = await _setup_db()
    try:
        async with session_maker() as db:
            u = User(user_id=uuid.uuid4(), email="cache_del@example.com", password_hash="h", role="CANDIDATE", status="ACTIVE")
            db.add(u)
            await db.flush()
            p = Profile(
                user_id=u.user_id,
                target_role="Backend Engineer",
                location="Bengaluru, India",
                yoe=3.0,
                skills=["Python", "FastAPI"],
                updated_at=datetime.utcnow() - timedelta(hours=2),
            )
            db.add(p)
            await db.flush()
            old_backup = Resume(
                resume_id=uuid.uuid4(),
                profile_id=p.profile_id,
                title="Backup",
                file_url="uploads/nonexistent_backup.pdf",
                raw_text="Excel accounting",
                parsed_json={"skills": ["Excel"], "ats": {"ats_score": 45.0}},
                is_primary=False,
                created_at=datetime.utcnow() - timedelta(hours=3),
            )
            prim = Resume(
                resume_id=uuid.uuid4(),
                profile_id=p.profile_id,
                title="Primary",
                file_url="uploads/nonexistent_primary.pdf",
                raw_text=matching_resume.raw_text,
                parsed_json=matching_resume.parsed_json,
                is_primary=True,
                created_at=datetime.utcnow() - timedelta(hours=2),
            )
            j = Job(
                job_id=uuid.uuid4(),
                title="Backend Engineer",
                company_name="CacheTestCo",
                description=sample_jd,
                location="Bengaluru, India",
                min_yoe=2,
                source_url="https://example.in/job",
                deduplication_hash=hashlib.md5(b"cache-del-job").hexdigest(),
                status="ACTIVE",
                posted_at=datetime.utcnow() - timedelta(hours=2),
                synced_at=datetime.utcnow() - timedelta(hours=2),
            )
            db.add_all([old_backup, prim, j])
            await db.flush()
            db.add(
                JobMatch(
                    user_id=u.user_id,
                    job_id=j.job_id,
                    job_match_score=92.0,
                    resume_match_score=85.0,
                    ats_score=86.0,
                    missing_skills=[],
                    calculated_at=datetime.utcnow() - timedelta(minutes=5),
                )
            )
            await db.commit()

            await ResumeService.delete_resume(db, u, str(prim.resume_id))
            recalculated = await MatchingService.calculate_for_job(db, u, str(j.job_id), force_recalculate=False)
            assert recalculated["from_cache"] is False
            assert recalculated["job_match_score"] < 92.0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_ats_collective_keywords_dsa_anomalies_and_profile_clear_skills_yoe():
    from app.modules.customizer.router import _merge_explicit_skills_into_scores
    from app.modules.matching.service import compute_job_scores
    from app.modules.resumes.service import extract_skills_from_text, skill_in_text

    # 1. Algorithms in resume/profile satisfies Data Structures (no false Missing ATS Keyword) and vice versa
    jd = (
        "Build distributed microservices with Python, SQL, HTML, CSS, OOP, CI/CD, "
        "Unit Testing, Monitoring, Generative AI, Strong Data Structures, Algorithms, and WebSockets."
    )
    resume_alg = Resume(
        raw_text=(
            "Backend engineer skilled in Python, PostgreSQL, HTML5, CSS3, OOPS, GitHub Actions, "
            "Pytest, Prometheus, GenAI, Algorithms, Microservice architecture, and WebSocket servers."
        ),
        parsed_json={"skills": ["Algorithms", "Python"], "ats": {"ats_score": 82.0}},
    )
    prof = Profile(
        target_role="Backend Engineer",
        location="Bengaluru, India",
        yoe=3.0,
        skills=["Algorithms", "PostgreSQL", "Pytest"],
        remote_pref="REMOTE",
    )
    scores = compute_job_scores(
        "Backend Engineer", jd, "Bengaluru, India", True, 2, prof, resume_alg, use_neural=False
    )
    missing_low = {s.lower() for s in scores["missing_skills"]}
    matched_low = {s.lower() for s in scores["matched_skills"]}
    assert "data structures" not in missing_low
    assert "sql" not in missing_low
    assert "html" not in missing_low
    assert "css" not in missing_low
    assert "oop" not in missing_low
    assert "unit testing" not in missing_low
    assert "monitoring" not in missing_low
    assert "microservices" not in missing_low
    assert "websockets" not in missing_low
    assert "data structures" in matched_low
    assert "algorithms" in matched_low

    # DSA phrasing also extracts and satisfies both Data Structures and Algorithms
    assert skill_in_text("Data Structures", "Strong problem solving in DSA and Python") is True
    assert skill_in_text("Algorithms", "Strong problem solving in DSA and Python") is True
    extracted_dsa = extract_skills_from_text("Skills: DSA, HTML5, CSS3, OOPS, Generative AI, greedy algorithm")
    extracted_low = {s.lower() for s in extracted_dsa}
    assert "data structures" in extracted_low
    assert "algorithms" in extracted_low
    assert "html" in extracted_low
    assert "css" in extracted_low
    assert "oop" in extracted_low
    assert "llm" in extracted_low

    # Customizer explicit skill merge respects collective DSA equivalence
    merged_matched, merged_missing = _merge_explicit_skills_into_scores(
        {"matched_skills": ["Algorithms"], "missing_skills": []},
        ["Data Structures", "Kubernetes"],
        ["Algorithms"],
        "Strong in Algorithms",
    )
    assert "Data Structures" in merged_matched
    assert "Data Structures" not in merged_missing
    assert "Kubernetes" in merged_missing

    # 2. Remove-all-skills & Work Experience YOE API flow works end-to-end
    engine, session_maker = await _setup_db()
    _clear_rate_buckets()
    prev_db = fastapi_app.dependency_overrides.get(get_db_session)

    async def override_db():
        async with session_maker() as db:
            yield db

    fastapi_app.dependency_overrides[get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "clear_skills_yoe@example.com",
                    "password": "Password123!",
                    "confirm_password": "Password123!",
                    "full_name": "Skill Yoe User",
                    "privacy_policy_accepted": True,
                },
            )
            assert reg.status_code == 201
            headers = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}

            add_res = await client.put(
                "/api/v1/profiles/me",
                headers=headers,
                json={"skills": ["Python", "SQL", "Algorithms"], "yoe": 3.5},
            )
            assert add_res.status_code == 200
            assert add_res.json()["data"]["skills"] == ["Python", "SQL", "Algorithms"]
            assert add_res.json()["data"]["yoe"] == 3.5

            clear_res = await client.put(
                "/api/v1/profiles/me",
                headers=headers,
                json={"skills": []},
            )
            assert clear_res.status_code == 200
            assert clear_res.json()["data"]["skills"] == []
            assert clear_res.json()["data"]["yoe"] == 3.5

            me_after = await client.get("/api/v1/profiles/me", headers=headers)
            assert me_after.status_code == 200
            assert me_after.json()["data"]["skills"] == []
            assert me_after.json()["data"]["yoe"] == 3.5
    finally:
        _clear_rate_buckets()
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()
