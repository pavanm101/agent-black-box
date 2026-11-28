from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=80)
    user_id: str = Field(pattern="^(beta-user|free-user)$")
    message: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    session_id: str
    user_id: str
    message: str
    state: dict


class StateResponse(BaseModel):
    flags: dict
    events: list[dict]
    incident_summary: str | None
