"""Auth Domain Router (Developer Squad 1)"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.config import settings
from app.core.database import get_db_session
from app.core.security import decode_token, get_current_user
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    OnboardingCompleteRequest,
    OtpSendRequest,
    OtpVerifyLoginRequest,
    ResetPasswordRequest,
    UserLoginRequest,
    UserRegisterRequest,
)
from app.modules.auth.service import AuthService
from app.modules.billing.service import BillingService
from app.modules.profiles.models import Profile

router = APIRouter()


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str | None = None) -> None:
    is_prod = settings.ENVIRONMENT.lower() == "production"
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=is_prod,
        max_age=60 * 15,
    )
    if refresh_token:
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            samesite="lax",
            secure=is_prod,
            max_age=60 * 60 * 24 * 7,
        )


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    """Register candidate user account and grant 5 free credits."""
    data = await AuthService.register_user(db, payload)
    _set_auth_cookies(response, data["access_token"], data["refresh_token"])
    from app.modules.lwd.service import notify_lwd_candidate_updated

    await notify_lwd_candidate_updated(db, data["user"]["user_id"])
    return standard_success_response(data)


@router.post("/login")
async def login(
    payload: UserLoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    """Authenticate user and issue JWT token pair."""
    data = await AuthService.authenticate_user(db, payload)
    _set_auth_cookies(response, data["access_token"], data["refresh_token"])
    return standard_success_response(data)


@router.post("/forgot-password/send-otp")
async def send_forgot_password_otp(
    payload: OtpSendRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Send a 6-digit one-time sign-in OTP via email or contact number."""
    data = await AuthService.send_login_otp(db, payload)
    return standard_success_response(data)


@router.post("/forgot-password/verify-otp")
async def verify_forgot_password_otp(
    payload: OtpVerifyLoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    """Verify OTP and sign the user in directly with JWT token pair."""
    data = await AuthService.verify_otp_and_login(db, payload)
    _set_auth_cookies(response, data["access_token"], data["refresh_token"])
    return standard_success_response(data)


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Update password for the authenticated user after OTP verification."""
    data = await AuthService.reset_password(db, current_user, payload)
    return standard_success_response(data)


@router.post("/refresh")
async def refresh_token(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    """Refresh JWT access token using HttpOnly cookie or optional request body fallback."""
    token = request.cookies.get("refresh_token")
    if not token:
        try:
            body = await request.json()
            if isinstance(body, dict):
                token = body.get("refresh_token")
        except Exception:
            token = None
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token.")
    data = await AuthService.refresh_access_token(db, token)
    _set_auth_cookies(response, data["access_token"], data.get("refresh_token"))
    return standard_success_response(data)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    """Revoke active tokens server-side (best effort) and clear auth cookies."""
    auth_header = request.headers.get("Authorization", "")
    token = (
        auth_header.split(" ", 1)[1].strip()
        if auth_header.lower().startswith("bearer ")
        else request.cookies.get("access_token")
    )
    user_id = None
    if token:
        try:
            user_id = decode_token(token, expected_type="access").get("sub")
        except HTTPException:
            user_id = None
    if not user_id:
        ref_tok = request.cookies.get("refresh_token")
        if ref_tok:
            try:
                user_id = decode_token(ref_tok, expected_type="refresh").get("sub")
            except HTTPException:
                user_id = None
    if user_id:
        await AuthService.revoke_user_tokens(db, user_id)

    is_prod = settings.ENVIRONMENT.lower() == "production"
    response.delete_cookie("access_token", httponly=True, samesite="lax", secure=is_prod)
    response.delete_cookie("refresh_token", httponly=True, samesite="lax", secure=is_prod)
    return standard_success_response({"logged_out": True})


@router.delete("/me")
async def delete_me(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Permanently delete the authenticated user's account and clear auth cookies."""
    result = await AuthService.delete_account(db, current_user)
    is_prod = settings.ENVIRONMENT.lower() == "production"
    response.delete_cookie("access_token", httponly=True, samesite="lax", secure=is_prod)
    response.delete_cookie("refresh_token", httponly=True, samesite="lax", secure=is_prod)
    return standard_success_response(result)


@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return authenticated user profile and onboarding status."""
    prof_res = await db.execute(select(Profile).where(Profile.user_id == current_user.user_id))
    profile = prof_res.scalar_one_or_none()
    credit = await BillingService.ensure_daily_free_credits(db, current_user.user_id)

    return standard_success_response(
        {
            "user_id": str(current_user.user_id),
            "student_reg_id": current_user.student_reg_id,
            "email": current_user.email,
            "role": current_user.role,
            "headline": profile.headline if profile else None,
            "target_role": profile.target_role if profile else None,
            "location": profile.location if profile else None,
            "yoe": float(profile.yoe) if profile and profile.yoe is not None else None,
            "remote_pref": profile.remote_pref if profile else "REMOTE",
            "onboarding_completed": bool(profile and profile.target_role),
            "credits": credit.balance,
            "lifetime_granted": credit.lifetime_granted,
            "lifetime_consumed": credit.lifetime_consumed,
        }
    )


@router.post("/onboarding/complete")
async def complete_onboarding(
    payload: OnboardingCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Finalize onboarding questionnaire and update candidate profile."""
    data = await AuthService.complete_onboarding(db, current_user, payload)
    return standard_success_response(data)
