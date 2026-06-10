from datetime import datetime
from typing import Any
from pydantic import BaseModel


class ScriptCreate(BaseModel):
    name: str
    version: str = "v1"
    prompt_text: str
    variables_schema: dict[str, Any] | None = None
    status: str = "active"


class ScriptOut(BaseModel):
    id: int
    name: str
    version: str
    prompt_text: str
    variables_schema: dict | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
