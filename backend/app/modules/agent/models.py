"""Growth & Outreach Hub Models (Outreach Logs, Career Roadmaps, & Agent Config)"""
import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text
from app.core.database import Base
from app.core.db_types import GUID, JSONType, StringArray


class AgentConfiguration(Base):
    __tablename__ = "agent_configurations"

    agent_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), unique=True, nullable=False, index=True)
    target_titles = Column(StringArray(), default=list)
    locations = Column(StringArray(), default=list)
    min_match_score = Column(Numeric(5, 2), default=80.0, nullable=False)
    run_frequency = Column(Enum("DAILY", "WEEKLY", name="agent_run_freq_enum"), default="DAILY", nullable=False)
    is_active = Column(Boolean, default=True, index=True)
    last_run_at = Column(DateTime, nullable=True, index=True)


class ReferrerContact(Base):
    __tablename__ = "referrer_contacts"

    contact_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    designation = Column(String(255), nullable=True)
    company = Column(String(255), nullable=False)
    category = Column(String(60), default="Employee", nullable=False)  # Employee | Alumni | Recruiter | Hiring Manager
    linkedin_url = Column(String(500), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class OutreachLog(Base):
    __tablename__ = "outreach_logs"

    log_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=False, index=True)
    contact_id = Column(GUID(), nullable=True, index=True)
    job_id = Column(GUID(), nullable=True, index=True)
    company = Column(String(255), nullable=False)
    role = Column(String(255), nullable=False)
    contact_name = Column(String(255), nullable=True)
    recipient_designation = Column(String(255), nullable=True)
    recipient_category = Column(String(60), default="Employee", nullable=True)
    recipient_linkedin = Column(String(500), nullable=True)
    message_type = Column(String(60), default="Referral DM", nullable=False)
    tone = Column(String(60), default="professional", nullable=False)
    variation = Column(String(40), default="Professional", nullable=True)
    follow_up_days = Column(Integer, default=5, nullable=True)
    message_body = Column(Text, nullable=False)
    status = Column(String(40), default="Sent", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CareerRoadmap(Base):
    __tablename__ = "career_roadmaps"

    roadmap_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), unique=True, nullable=False, index=True)
    duration_days = Column(Integer, default=30, nullable=False)
    target_role = Column(String(255), nullable=True)
    missing_skills = Column(JSONType(), default=list)
    phases = Column(JSONType(), default=list)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
