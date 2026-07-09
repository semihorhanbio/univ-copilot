"""Single-shot RAG: retrieve passages, then one structured LLM answer."""

from __future__ import annotations

from pathlib import Path

from openai import OpenAI

from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import GroundedAnswer
from app.assistant.progress import report_progress
from app.config import settings
from app.retrieval.types import format_passages_for_agent

_INSTRUCTIONS_PATH = Path(__file__).with_name("instructions.md")
INSTRUCTIONS = _INSTRUCTIONS_PATH.read_text(encoding="utf-8")

_client: OpenAI | None = None


def _openai_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=settings.openai_api_key)
    return _client


def run_document_agent(query: str, deps: DocumentAgentDeps) -> GroundedAnswer:
    """Retrieve relevant chunks once, then generate a grounded answer in one LLM call."""
    deps.emit_status("searching", "Üniversite belgeleri aranıyor…")
    report_progress("rag retrieve start")

    passages = deps.retriever.search(
        query,
        top_k=settings.retrieval_top_k,
        candidate_k=settings.retrieval_candidate_k,
        include_neighbors=False,
        hybrid=False,
    )
    deps.registry.register_many(passages)
    report_progress(f"rag retrieve done passages={len(passages)}")

    if not passages:
        deps.emit_status("answering", "Yanıt hazırlanıyor…")
        return GroundedAnswer(
            answer=(
                "Bu soruya yanıt verecek yeterli belge bulunamadı. "
                "Lütfen soruyu farklı şekilde sorun veya konuyu daraltın."
            ),
            citations=[],
            insufficient_evidence=True,
        )

    deps.emit_status("answering", "Yanıt hazırlanıyor…")
    report_progress(f"rag answer start model={settings.openai_chat_model}")

    user_content = (
        f"Question:\n{query}\n\n"
        f"Retrieved passages:\n{format_passages_for_agent(passages)}"
    )
    response = _openai_client().chat.completions.parse(
        model=settings.openai_chat_model,
        temperature=settings.openai_agent_temperature,
        messages=[
            {"role": "system", "content": INSTRUCTIONS},
            {"role": "user", "content": user_content},
        ],
        response_format=GroundedAnswer,
    )
    parsed = response.choices[0].message.parsed
    if parsed is None:
        raise ValueError("Chat model returned no parsed GroundedAnswer.")

    usage = response.usage
    report_progress(
        "rag answer done "
        f"input_tokens={getattr(usage, 'prompt_tokens', None)} "
        f"output_tokens={getattr(usage, 'completion_tokens', None)}"
    )
    return parsed
