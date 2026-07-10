"""Coordinates one chat turn: retrieve+answer → validate → stream → persist."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator

from supabase import AsyncClient

from app.assistant.agent import repair_grounded_answer_with_llm, run_document_agent
from app.assistant.deps import DocumentAgentDeps, TurnRegistry
from app.assistant.outputs import GroundedAnswer
from app.auth.dependencies import CurrentUser
from app.chat.messages import text_from_parts
from app.chat.streaming import (
    stream_error,
    stream_grounded_turn_and_persist,
    stream_status,
)
from app.config import settings
from app.grounding.validator import (
    GroundingValidator,
    prune_unreferenced_citations,
    repair_grounded_answer,
)
from app.retrieval.retriever import DocumentRetriever
from app.schemas.chat import UIMessage

logger = logging.getLogger(__name__)


async def _yield_status_updates(
    status_queue: asyncio.Queue[tuple[str, str]],
    agent_task: asyncio.Task[GroundedAnswer],
) -> AsyncIterator[str]:
    while not agent_task.done():
        try:
            stage, message = await asyncio.wait_for(status_queue.get(), timeout=0.3)
        except TimeoutError:
            continue
        async for event in stream_status(stage, message):
            yield event

    while not status_queue.empty():
        stage, message = status_queue.get_nowait()
        async for event in stream_status(stage, message):
            yield event


def _structurally_repair(
    grounded: GroundedAnswer,
    registry: TurnRegistry,
    *,
    thread_id: uuid.UUID,
) -> GroundedAnswer:
    raw_grounded = grounded
    grounded = repair_grounded_answer(grounded, registry)
    grounded = prune_unreferenced_citations(grounded)
    if grounded != raw_grounded:
        logger.info(
            "Repaired grounded answer for thread %s "
            "(citations %s→%s, insufficient_evidence %s→%s)",
            thread_id,
            len(raw_grounded.citations),
            len(grounded.citations),
            raw_grounded.insufficient_evidence,
            grounded.insufficient_evidence,
        )
    return grounded


async def run_turn(
    *,
    client: AsyncClient,
    thread_id: uuid.UUID,
    user: CurrentUser,
    user_message: UIMessage,
    thread_title: str,
    retriever: DocumentRetriever,
) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    query = text_from_parts(user_message.parts).strip()
    if not query:
        async for event in stream_error("User message is empty."):
            yield event
        return

    async for event in stream_status("analyzing", "Sorunuz analiz ediliyor…"):
        yield event

    registry = TurnRegistry()
    status_queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()

    def on_status(stage: str, message: str) -> None:
        loop.call_soon_threadsafe(status_queue.put_nowait, (stage, message))

    deps = DocumentAgentDeps(
        retriever=retriever,
        registry=registry,
        thread_id=thread_id,
        user_id=user.id,
        on_status=on_status,
    )
    agent_task = asyncio.create_task(
        asyncio.to_thread(run_document_agent, query, deps)
    )

    async for event in _yield_status_updates(status_queue, agent_task):
        yield event

    try:
        grounded = await agent_task
    except Exception as exc:
        logger.exception("Document agent failed for thread %s", thread_id)
        async for event in stream_error(f"Asistan çalışması başarısız oldu: {exc}"):
            yield event
        return

    async for event in stream_status("verifying", "Alıntılar doğrulanıyor…"):
        yield event

    grounded = _structurally_repair(grounded, registry, thread_id=thread_id)
    validator = GroundingValidator()
    validation = await validator.validate(grounded, registry)

    repair_attempt = 0
    while (
        not validation.ok
        and repair_attempt < settings.openai_answer_repair_attempts
        and registry.passages_by_chunk_id
    ):
        logger.warning(
            "Grounding validation failed for thread %s: %s "
            "(citations=%s insufficient_evidence=%s registry=%s); "
            "attempting LLM repair %s/%s",
            thread_id,
            validation.error,
            len(grounded.citations),
            grounded.insufficient_evidence,
            len(registry.passages_by_chunk_id),
            repair_attempt + 1,
            settings.openai_answer_repair_attempts,
        )
        async for event in stream_status("verifying", "Alıntılar düzeltiliyor…"):
            yield event

        try:
            grounded = await asyncio.to_thread(
                repair_grounded_answer_with_llm,
                query=query,
                passages=list(registry.passages_by_chunk_id.values()),
                previous=grounded,
                validation_error=validation.error or "Unknown validation error.",
            )
        except Exception:
            logger.exception(
                "LLM grounding repair failed for thread %s", thread_id
            )
            break

        grounded = _structurally_repair(grounded, registry, thread_id=thread_id)
        validation = await validator.validate(grounded, registry)
        repair_attempt += 1

    if not validation.ok:
        logger.warning(
            "Grounding validation failed for thread %s: %s "
            "(citations=%s insufficient_evidence=%s registry=%s)",
            thread_id,
            validation.error,
            len(grounded.citations),
            grounded.insufficient_evidence,
            len(registry.passages_by_chunk_id),
        )

    if validation.ok:
        async for event in stream_status("streaming", "Yanıt hazırlanıyor…"):
            yield event

    async for event in stream_grounded_turn_and_persist(
        client=client,
        thread_id=thread_id,
        user_message=user_message,
        thread_title=thread_title,
        answer=grounded,
        registry=registry,
        validation=validation,
    ):
        yield event
