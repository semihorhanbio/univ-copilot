"""Fail-closed structural citation validation against the turn registry."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.assistant.deps import TurnRegistry
from app.assistant.outputs import Citation, GroundedAnswer

_CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True, slots=True)
class ValidationResult:
    ok: bool
    error: str | None = None


def _citation_markers(text: str) -> set[int]:
    return {int(match.group(1)) for match in _CITATION_MARKER_RE.finditer(text)}


def _ordered_citation_markers(text: str) -> list[int]:
    ordered: list[int] = []
    seen: set[int] = set()
    for match in _CITATION_MARKER_RE.finditer(text):
        index = int(match.group(1))
        if index in seen:
            continue
        seen.add(index)
        ordered.append(index)
    return ordered


def _rewrite_citation_markers(text: str, old_to_new: dict[int, int]) -> str:
    def replace(match: re.Match[str]) -> str:
        old = int(match.group(1))
        new = old_to_new.get(old)
        if new is None:
            return ""
        return f"[{new}]"

    return _CITATION_MARKER_RE.sub(replace, text)


def prune_unreferenced_citations(answer: GroundedAnswer) -> GroundedAnswer:
    marker_indices = _citation_markers(answer.answer)
    if not marker_indices:
        return answer

    citations = [
        citation
        for citation in answer.citations
        if citation.citation_index in marker_indices
    ]
    if len(citations) == len(answer.citations):
        return answer

    return answer.model_copy(update={"citations": citations})


def repair_grounded_answer(
    answer: GroundedAnswer,
    registry: TurnRegistry,
) -> GroundedAnswer:
    """Fix common model citation mistakes before structural validation.

    Safe repairs only: drop unknown chunks, drop unused citations, renumber
    markers/indices to be contiguous, and resolve insufficient_evidence
    contradictions. Never invents citations or chunk IDs.
    """
    known_chunks = registry.passages_by_chunk_id
    cleaned: list[Citation] = []
    seen_indices: set[int] = set()
    for citation in answer.citations:
        if citation.chunk_id not in known_chunks:
            continue
        if citation.citation_index in seen_indices:
            continue
        seen_indices.add(citation.citation_index)
        cleaned.append(citation)

    by_index = {citation.citation_index: citation for citation in cleaned}
    ordered_markers = _ordered_citation_markers(answer.answer)

    if ordered_markers:
        kept = [
            by_index[index] for index in ordered_markers if index in by_index
        ]
        old_to_new = {
            citation.citation_index: new_index
            for new_index, citation in enumerate(kept, start=1)
        }
        new_citations = [
            citation.model_copy(update={"citation_index": new_index})
            for new_index, citation in enumerate(kept, start=1)
        ]
        new_answer_text = _rewrite_citation_markers(answer.answer, old_to_new)
    else:
        # No [n] markers: cannot safely attach leftover citations.
        new_citations = []
        new_answer_text = answer.answer

    insufficient = answer.insufficient_evidence
    if new_citations:
        # Valid cited evidence wins over a contradictory insufficient flag.
        insufficient = False
    elif insufficient:
        new_citations = []

    repaired = answer.model_copy(
        update={
            "answer": new_answer_text,
            "citations": new_citations,
            "insufficient_evidence": insufficient,
        }
    )
    if repaired == answer:
        return answer
    return repaired


class GroundingValidator:
    """Structural checks only — citations must reference retrieved chunks."""

    async def validate(
        self,
        answer: GroundedAnswer,
        registry: TurnRegistry,
    ) -> ValidationResult:
        if not answer.answer.strip():
            return ValidationResult(ok=False, error="Answer text is empty.")

        if answer.insufficient_evidence:
            if answer.citations:
                return ValidationResult(
                    ok=False,
                    error="insufficient_evidence answers must not include citations.",
                )
            return ValidationResult(ok=True)

        if not answer.citations:
            return ValidationResult(
                ok=False,
                error="Grounded answers must include at least one citation.",
            )

        if not registry.passages_by_chunk_id:
            return ValidationResult(
                ok=False,
                error="Citations present but no passages were retrieved this turn.",
            )

        indices = [citation.citation_index for citation in answer.citations]
        if len(indices) != len(set(indices)):
            return ValidationResult(ok=False, error="Duplicate citation_index values.")

        expected_indices = list(range(1, len(indices) + 1))
        if sorted(indices) != expected_indices:
            return ValidationResult(
                ok=False,
                error="citation_index values must be unique, 1-based, and contiguous.",
            )

        marker_indices = _citation_markers(answer.answer)
        if marker_indices != set(indices):
            return ValidationResult(
                ok=False,
                error="Answer [n] markers must match citation_index values exactly.",
            )

        for citation in answer.citations:
            if citation.chunk_id not in registry.passages_by_chunk_id:
                return ValidationResult(
                    ok=False,
                    error=(
                        f"Citation references chunk {citation.chunk_id} "
                        "that was not retrieved."
                    ),
                )

        return ValidationResult(ok=True)
