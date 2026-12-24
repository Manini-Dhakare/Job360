"""Admin Governance, Audit Logs & LWD Bridge Models"""
import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from app.core.database import Base
from app.core.db_types import GUID, JSONType


class AuditLog(Base):
    __tablename__ = "audit_logs"

    log_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=True, index=True)
    action = Column(String(100), nullable=False)
    resource = Column(String(100), nullable=False)
    details = Column(JSONType(), default=dict)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class LwdCompany(Base):
    __tablename__ = "lwd_companies"

    company_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, index=True)
    domain = Column(String(255), nullable=True)
    industry_vertical = Column(String(120), default="Technology", nullable=False)
    size_range = Column(String(60), default="50-200 employees", nullable=False)
    location = Column(String(150), default="Bengaluru", nullable=False)
    verification_status = Column(String(30), default="PENDING", nullable=False, index=True)
    verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class CandidatePrivacy(Base):
    __tablename__ = "candidate_privacy"

    user_id = Column(GUID(), ForeignKey("users.user_id"), primary_key=True)
    source = Column(String(20), default="job360", nullable=False)  # job360 | lwd | hybrid
    notice_period_days = Column(Integer, default=0, nullable=False)  # 0 = Immediate Joiner
    discoverable_by_employers = Column(Boolean, default=False, nullable=False)
    visibility_consent_given = Column(Boolean, default=False, nullable=False)
    allow_resume_view = Column(Boolean, default=True, nullable=False)
    allow_contact_unlock = Column(Boolean, default=False, nullable=False)
    opted_out_at = Column(DateTime, nullable=True)
    authorized_company_ids = Column(JSONType(), default=list, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class LwdSyncLog(Base):
    __tablename__ = "lwd_sync_logs"

    sync_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    mode = Column(String(20), default="LIVE", nullable=False)
    trigger_type = Column(String(30), default="MANUAL", nullable=False)
    status = Column(String(20), default="SUCCESS", nullable=False)
    fetched_count = Column(Integer, default=0, nullable=False)
    created_count = Column(Integer, default=0, nullable=False)
    updated_count = Column(Integer, default=0, nullable=False)
    duration_ms = Column(Integer, default=0, nullable=False)
    direction = Column(String(30), default="CANDIDATE_PUSH", nullable=False)
    error_summary = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
