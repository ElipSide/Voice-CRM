from __future__ import annotations

from datetime import datetime, time
from enum import Enum
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    JSON,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class CampaignStatus(str, Enum):
    draft = "draft"
    active = "active"
    paused = "paused"
    finished = "finished"
    cancelled = "cancelled"


class LeadStatus(str, Enum):
    new = "new"
    queued = "queued"
    in_progress = "in_progress"
    interested = "interested"
    hot = "hot"
    not_interested = "not_interested"
    callback_requested = "callback_requested"
    do_not_call = "do_not_call"
    dead = "dead"
    transferred_to_manager = "transferred_to_manager"
    invalid = "invalid"


class TaskStatus(str, Enum):
    created = "created"
    scheduled = "scheduled"
    queued = "queued"
    dispatching = "dispatching"
    sent_to_dialer = "sent_to_dialer"
    calling = "calling"
    completed = "completed"
    retry_scheduled = "retry_scheduled"
    failed = "failed"
    cancelled = "cancelled"
    paused = "paused"
    expired = "expired"


class AttemptStatus(str, Enum):
    started = "started"
    ringing = "ringing"
    answered = "answered"
    no_answer = "no_answer"
    busy = "busy"
    failed = "failed"
    rejected = "rejected"
    voicemail = "voicemail"
    short_call = "short_call"
    do_not_call = "do_not_call"


class Priority(str, Enum):
    low = "low"
    normal = "normal"
    high = "high"


class UserRole(str, Enum):
    admin = "admin"
    manager = "manager"
    operator = "operator"
    viewer = "viewer"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(50), default=UserRole.viewer.value)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Script(Base):
    __tablename__ = "scripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    version: Mapped[str] = mapped_column(String(50), default="v1")
    prompt_text: Mapped[str] = mapped_column(Text)
    variables_schema: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaigns: Mapped[list["Campaign"]] = relationship(back_populates="script")


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default=CampaignStatus.draft.value, index=True)
    script_id: Mapped[int | None] = mapped_column(ForeignKey("scripts.id"), nullable=True)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    calls_per_hour: Mapped[int] = mapped_column(Integer, default=60)
    max_concurrent_calls: Mapped[int] = mapped_column(Integer, default=3)
    start_time: Mapped[time] = mapped_column(Time, default=time(9, 0))
    end_time: Mapped[time] = mapped_column(Time, default=time(18, 0))
    timezone: Mapped[str] = mapped_column(String(100), default="Europe/Moscow")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Архив: группа скрыта из списков, но вся история сохранена.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    script: Mapped[Script | None] = relationship(back_populates="campaigns")
    leads: Mapped[list["Lead"]] = relationship(back_populates="campaign", cascade="all, delete-orphan")
    tasks: Mapped[list["CallTask"]] = relationship(back_populates="campaign", cascade="all, delete-orphan")


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (
        UniqueConstraint("campaign_id", "phone", name="uq_leads_campaign_phone"),
        Index("ix_leads_status_priority", "status", "priority"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)
    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str] = mapped_column(String(50), index=True)
    region: Mapped[str | None] = mapped_column(String(255), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    equipment_interest: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default=LeadStatus.new.value, index=True)
    priority: Mapped[str] = mapped_column(String(50), default=Priority.normal.value, index=True)
    assigned_manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    last_call_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_call_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    attempts_count: Mapped[int] = mapped_column(Integer, default=0)

    # Lead-level call/dialog rollup. Attempts and results are still stored in
    # call_attempts/call_results, but these fields keep the last dialog and
    # summary counters directly on the lead, so history is not tied only to
    # visible queue tasks.
    total_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    answered_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    no_answer_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    busy_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    voicemail_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    rejected_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    short_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    total_call_duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    last_call_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    last_call_duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_result_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_dialog_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_dialog_chat_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    last_call_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    call_stats_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaign: Mapped[Campaign] = relationship(back_populates="leads")
    tasks: Mapped[list["CallTask"]] = relationship(back_populates="lead", cascade="all, delete-orphan")
    attempts: Mapped[list["CallAttempt"]] = relationship(back_populates="lead", cascade="all, delete-orphan")
    results: Mapped[list["CallResult"]] = relationship(back_populates="lead", cascade="all, delete-orphan")


class CallTask(Base):
    __tablename__ = "call_tasks"
    __table_args__ = (
        Index("ix_call_tasks_status_scheduled", "status", "scheduled_at"),
        Index("ix_call_tasks_campaign_status", "campaign_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True)
    phone: Mapped[str] = mapped_column(String(50), index=True)
    objective: Mapped[str] = mapped_column(Text)
    # Персональный скрипт задачи: если задан, промпт берётся из него,
    # а не из скрипта группы обзвона.
    script_id: Mapped[int | None] = mapped_column(ForeignKey("scripts.id"), nullable=True)
    info: Mapped[str | None] = mapped_column(Text, nullable=True)
    info_vars: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default=TaskStatus.created.value, index=True)
    priority: Mapped[str] = mapped_column(String(50), default=Priority.normal.value, index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    queued_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    dialer_call_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_snapshot_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaign: Mapped[Campaign] = relationship(back_populates="tasks")
    lead: Mapped[Lead] = relationship(back_populates="tasks")
    script: Mapped[Script | None] = relationship()
    attempts: Mapped[list["CallAttempt"]] = relationship(back_populates="task")
    results: Mapped[list["CallResult"]] = relationship(back_populates="task")


class CallAttempt(Base):
    __tablename__ = "call_attempts"
    __table_args__ = (
        Index("ix_attempts_dialer_call", "dialer_call_id"),
        Index("ix_attempts_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("call_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True)
    dialer_call_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(50), default=AttemptStatus.started.value, index=True)
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    recording_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    recording_storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    chat_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    time_call_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_snapshot_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    task: Mapped[CallTask | None] = relationship(back_populates="attempts")
    lead: Mapped[Lead] = relationship(back_populates="attempts")
    result: Mapped["CallResult | None"] = relationship(back_populates="attempt", uselist=False)


class CallResult(Base):
    __tablename__ = "call_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("call_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("call_attempts.id"), unique=True, index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True)
    interest_level: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    equipment_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    budget: Mapped[str | None] = mapped_column(String(255), nullable=True)
    purchase_timeline: Mapped[str | None] = mapped_column(String(255), nullable=True)
    decision_maker_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    decision_maker_role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    objections_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    next_action: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    qualification_score: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    task: Mapped[CallTask | None] = relationship(back_populates="results")
    attempt: Mapped[CallAttempt] = relationship(back_populates="result")
    lead: Mapped[Lead] = relationship(back_populates="results")


class StopList(Base):
    __tablename__ = "stop_list"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    phone: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id"), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DialerNumber(Base):
    __tablename__ = "dialer_numbers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    phone: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    provider: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="active")
    calls_today: Mapped[int] = mapped_column(Integer, default=0)
    calls_per_hour: Mapped[int] = mapped_column(Integer, default=0)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    health_score: Mapped[int] = mapped_column(Integer, default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CampaignEvent(Base):
    __tablename__ = "campaign_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id"), nullable=True, index=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id"), nullable=True, index=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("call_tasks.id"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
