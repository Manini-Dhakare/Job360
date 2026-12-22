"""Auth Domain Pydantic Schemas / DTOs (Section 9.2)"""
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.modules.profiles.schemas import normalize_and_validate_phone


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    confirm_password: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    privacy_policy_accepted: bool = False
    employer_discoverable: bool = False

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_phone(v)

    @field_validator("privacy_policy_accepted")
    @classmethod
    def validate_privacy_policy(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must agree to the Privacy Policy and Terms of Service.")
        return v


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str


class OtpSendRequest(BaseModel):
    channel: Literal["email", "phone"]
    identifier: str = Field(..., min_length=3, max_length=255)


class OtpVerifyLoginRequest(BaseModel):
    channel: Literal["email", "phone"]
    identifier: str = Field(..., min_length=3, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6)


class ResetPasswordRequest(BaseModel):
    current_password: Optional[str] = Field(default=None, min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class OnboardingCompleteRequest(BaseModel):
    headline: Optional[str] = None
    target_role: Optional[str] = Field(default="", max_length=500)
    yoe: float = Field(default=0.0, ge=0.0, le=60.0)
    location: Optional[str] = Field(default="", max_length=500)
    remote_pref: str = "REMOTE"
    resume_id: Optional[str] = None
