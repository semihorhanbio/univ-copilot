"""Simple markdown chunking for university documents."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import tiktoken

CHUNK_MAX_TOKENS = 512

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
_tokenizer = tiktoken.get_encoding("cl100k_base")


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    chunk_index: int
    text: str
    section: str | None
    token_count: int
    chunk_metadata: dict[str, Any]


def count_tokens(text: str) -> int:
    return len(_tokenizer.encode(text, allowed_special=set(), disallowed_special=()))


def _split_oversized(text: str, *, max_tokens: int) -> list[str]:
    if count_tokens(text) <= max_tokens:
        return [text]

    paragraphs = re.split(r"\n\s*\n", text)
    parts: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            parts.append("\n\n".join(current).strip())
            current.clear()

    for paragraph in paragraphs:
        candidate = paragraph.strip()
        if not candidate:
            continue
        trial = "\n\n".join([*current, candidate]) if current else candidate
        if current and count_tokens(trial) > max_tokens:
            flush()
            if count_tokens(candidate) > max_tokens:
                parts.extend(_split_by_lines(candidate, max_tokens=max_tokens))
            else:
                current.append(candidate)
        else:
            current.append(candidate)
    flush()
    return [part for part in parts if part]


def _split_by_lines(text: str, *, max_tokens: int) -> list[str]:
    lines = text.splitlines()
    parts: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            parts.append("\n".join(current).strip())
            current.clear()

    for line in lines:
        trial = "\n".join([*current, line]) if current else line
        if current and count_tokens(trial) > max_tokens:
            flush()
            current.append(line)
        else:
            current.append(line)
    flush()
    return [part for part in parts if part]


def _iter_sections(markdown: str) -> list[tuple[str | None, str]]:
    lines = markdown.splitlines()
    sections: list[tuple[str | None, list[str]]] = []
    current_heading: str | None = None
    current_lines: list[str] = []
    saw_h1 = False

    def flush() -> None:
        nonlocal current_lines
        body = "\n".join(current_lines).strip()
        if body:
            sections.append((current_heading, body))
        current_lines = []

    for line in lines:
        match = _HEADING_RE.match(line.strip())
        if match:
            level = len(match.group(1))
            heading = match.group(2).strip()
            if level == 1 and not saw_h1:
                saw_h1 = True
                current_lines.append(line)
                continue
            if level in {2, 3}:
                flush()
                current_heading = heading
                current_lines = [line]
                continue
        current_lines.append(line)

    flush()
    return [(heading, body) for heading, body in sections]


def chunk_markdown(
    markdown: str,
    document_metadata: dict[str, Any],
    *,
    max_tokens: int = CHUNK_MAX_TOKENS,
    max_chunks: int | None = None,
) -> list[ChunkRecord]:
    records: list[ChunkRecord] = []
    title = document_metadata.get("title")

    for section_heading, section_text in _iter_sections(markdown):
        pieces = _split_oversized(section_text, max_tokens=max_tokens)
        for piece in pieces:
            if max_chunks is not None and len(records) >= max_chunks:
                return records
            section = section_heading or title
            prefix = ""
            if section_heading and not piece.lstrip().startswith("#"):
                prefix = f"## {section_heading}\n\n"
            text = f"{prefix}{piece}".strip()
            records.append(
                ChunkRecord(
                    chunk_index=len(records),
                    text=text,
                    section=section,
                    token_count=count_tokens(text),
                    chunk_metadata={
                        "slug": document_metadata.get("slug"),
                        "title": document_metadata.get("title"),
                        "category": document_metadata.get("category"),
                        "institution": document_metadata.get("institution"),
                        "document_number": document_metadata.get("document_number"),
                        "published_at": document_metadata.get("published_at"),
                        "source_path": document_metadata.get("source_path"),
                        "chunk_kind": "markdown",
                    },
                )
            )
    return records
