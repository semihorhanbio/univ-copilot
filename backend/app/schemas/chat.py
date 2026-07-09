"""Pydantic models for chat API request and response bodies."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TextPart(BaseModel):
    type: Literal["text"] = "text"
    text: str


class CitationPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    citation_index: int = Field(alias="citationIndex")
    chunk_id: uuid.UUID = Field(alias="chunkId")
    excerpt: str
    document_title: str = Field(alias="documentTitle")
    category: str
    published_at: date | None = Field(default=None, alias="publishedAt")
    section: str | None = None


class CitationPart(BaseModel):
    type: Literal["data-citation"] = "data-citation"
    id: str | None = None
    data: CitationPayload


class CitationContextChunk(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    chunk_id: uuid.UUID = Field(alias="chunkId")
    chunk_index: int = Field(alias="chunkIndex")
    role: Literal["previous", "anchor", "next"]
    text: str
    section: str | None = None


class CitationContextResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    anchor_chunk_id: uuid.UUID = Field(alias="anchorChunkId")
    document_id: uuid.UUID = Field(alias="documentId")
    title: str
    category: str
    institution: str
    published_at: date | None = Field(default=None, alias="publishedAt")
    source_path: str = Field(alias="sourcePath")
    chunks: list[CitationContextChunk]


class StatusPayload(BaseModel):
    stage: str
    message: str


class StatusPart(BaseModel):
    type: Literal["data-status"] = "data-status"
    data: StatusPayload


# Persisted / durable parts only. Status parts are ephemeral UI progress events
# that the AI SDK may keep in client history and resend on follow-up turns.
MessagePart = Annotated[TextPart | CitationPart, Field(discriminator="type")]


class UIMessage(BaseModel):
    id: str | None = None
    role: Literal["user", "assistant", "system"]
    parts: list[MessagePart]

    @model_validator(mode="before")
    @classmethod
    def drop_ephemeral_status_parts(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        raw_parts = data.get("parts")
        if not isinstance(raw_parts, list):
            return data
        return {
            **data,
            "parts": [
                part
                for part in raw_parts
                if not (isinstance(part, dict) and part.get("type") == "data-status")
            ],
        }


class CreateThreadRequest(BaseModel):
    title: str | None = None


class ThreadResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: uuid.UUID
    title: str
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class ThreadListResponse(BaseModel):
    threads: list[ThreadResponse]


class MessageHistoryResponse(BaseModel):
    messages: list[UIMessage]


class StreamRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    thread_id: uuid.UUID = Field(validation_alias="threadId")
    messages: list[UIMessage]


def thread_row_to_response(row: dict[str, Any]) -> ThreadResponse:
    return ThreadResponse(
        id=uuid.UUID(str(row["id"])),
        title=row["title"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
