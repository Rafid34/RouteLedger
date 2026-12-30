"""The deliberately small Chat Completions subset accepted in Phase 1."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=16_000)

    @field_validator("content")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value  # Keep whitespace in code or other formatted text.


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    model: Literal["auto"]
    messages: list[Message] = Field(min_length=1, max_length=32)
    max_completion_tokens: int = Field(default=128, ge=1, le=1024)
    stream: bool = False

    @field_validator("stream")
    @classmethod
    def only_non_streaming(cls, value: bool) -> bool:
        if value:
            raise ValueError("Streaming is not supported")
        return value

    @field_validator("messages")
    @classmethod
    def require_user(cls, messages: list[Message]) -> list[Message]:
        if not any(item.role == "user" for item in messages):
            raise ValueError("A user message is required")
        return messages
