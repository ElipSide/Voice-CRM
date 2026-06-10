from typing import Any
from pydantic import BaseModel, Field


class DialerWebhook(BaseModel):
    event: str = Field(default="call.finished")
    external_task_id: str | int
    dialer_call_id: str | None = None
    lead_id: str | int | None = None
    phone: str | None = None
    status: str
    duration_sec: int | float | str | None = None
    time_call: int | float | str | None = None
    started_at: str | None = None
    ended_at: str | None = None
    recording_url: str | None = None
    transcript: str | None = None
    chat: list[dict[str, Any]] | None = None
    summary: str | None = None
    extracted: dict[str, Any] | None = None
    failure_reason: str | None = None



class DialerConversationResult(BaseModel):
    """Flexible payload for final conversation result from voice bot.

    Supported payloads:
      {"phone":"+79130900490","uuid":"","status":"no_answer"}
      {"phone":"+79130900490","uuid":"79130900490","status":"answered","text":"..."}
    """
    event: str = Field(default="conversation.finished")
    uuid: str | None = None
    phone: str | None = None
    dialer_call_id: str | None = None
    status: str | None = "answered"
    duration_sec: int | float | str | None = None
    time_call: int | float | str | None = None
    started_at: str | None = None
    ended_at: str | None = None
    recording_url: str | None = None
    transcript: str | None = None
    text: str | None = None
    conversation_text: str | None = None
    chat: list[dict[str, Any]] | None = None
    time_call: int | float | str | None = None
    record_text: str | None = None
    dialog_text: str | None = None
    summary: str | None = None
    extracted: dict[str, Any] | None = None
    failure_reason: str | None = None
