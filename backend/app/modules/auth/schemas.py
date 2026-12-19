"""Auth Domain Pydantic Schemas / DTOs (Section 9.2)"""
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, TypeAdapter, field_validator, model_validator

from app.modules.profiles.schemas import normalize_and_validate_phone

_EMAIL_ADAPTER = TypeAdapter(EmailStr)
_INVALID_SEQUENTIAL_PHONES = {"0123456789", "1234567890"}


def validate_registration_phone(value: Optional[str]) -> Optional[str]:
    """Enforce strict 10-digit mobile number rules for account registration."""
    normalized = normalize_and_validate_phone(value)
    if not normalized:
        return normalized
    parts = normalized.split(" ", 1)
    dial_code = parts[0] if len(parts) == 2 else ""
    digits = parts[-1]
    if len(set(digits)) == 1 or digits in _INVALID_SEQUENTIAL_PHONES:
        raise ValueError("Please enter a valid mobile number (cannot be all identical or sequential digits).")
    if dial_code == "+91" and digits[0] not in "6789":
        raise ValueError("Indian mobile numbers (+91) must be 10 digits starting with 6, 7, 8, or 9.")
    if digits[0] == "0":
        raise ValueError("Mobile number cannot start with 0.")
    return normalized


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    privacy_policy_accepted: bool = False
    employer_discoverable: bool = False

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if not any(ch.isalpha() for ch in cleaned):
            raise ValueError("Full name must contain letters.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return validate_registration_phone(v)

    @field_validator("privacy_policy_accepted")
    @classmethod
    def validate_privacy_policy(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must agree to the Privacy Policy and Terms of Service.")
        return v

    @model_validator(mode="after")
    def validate_passwords_match(self) -> "UserRegisterRequest":
        if self.confirm_password is not None and self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str


class OtpSendRequest(BaseModel):
    channel: Literal["email", "phone"]
    identifier: str = Field(..., min_length=3, max_length=255)

    @model_validator(mode="after")
    def validate_identifier_for_channel(self) -> "OtpSendRequest":
        cleaned = self.identifier.strip()
        if self.channel == "email":
            self.identifier = str(_EMAIL_ADAPTER.validate_python(cleaned))
        else:
            self.identifier = validate_registration_phone(cleaned) or cleaned
        return self


class OtpVerifyLoginRequest(BaseModel):
    channel: Literal["email", "phone"]
    identifier: str = Field(..., min_length=3, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6)


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_passwords_match(self) -> "ResetPasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class OnboardingCompleteRequest(BaseModel):
    headline: Optional[str] = None
    target_role: str
    yoe: float = 0.0
    location: str
    remote_pref: str = "REMOTE"
    resume_id: Optional[str] = None
