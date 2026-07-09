"""LLM keyword extraction for Postgres full-text search."""

from __future__ import annotations

import re

from openai import OpenAI
from pydantic import BaseModel, Field

from app.config import settings
from app.retrieval.types import SearchFilters

_FILLER_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "bir",
        "bu",
        "by",
        "da",
        "de",
        "for",
        "from",
        "how",
        "in",
        "is",
        "mi",
        "mı",
        "mu",
        "mü",
        "nedir",
        "ne",
        "of",
        "on",
        "or",
        "the",
        "to",
        "ve",
        "what",
        "when",
        "where",
        "which",
        "who",
        "with",
    }
)

_LOW_VALUE_FTS_WORDS = frozenset(
    {
        "açıkla",
        "anlat",
        "change",
        "changed",
        "describe",
        "described",
        "describes",
        "hakkında",
        "nasıl",
        "nedir",
    }
)

_KNOWN_PHRASES = (
    "akademik takvim",
    "öğrenim ücreti",
    "genel not ortalaması",
    "bitirme projesi",
    "diploma eki",
)

_SYSTEM_PROMPT = """\
You extract search keywords for PostgreSQL full-text search over Turkish university \
policy and student-services documents.

Rules:
- Return 3 to 5 terms. When joined with spaces, the total word count must be 5 or fewer \
(PostgreSQL ANDs every word — extra words cause zero matches).
- Prefer concrete nouns from the query (burs, yurt, Erasmus, müfredat, sınav, GNO).
- Omit question filler (nedir, nasıl, hakkında, what, how, describe).
- Keep Turkish terms as written; do not translate them to English.
- When a category filter is provided, omit that category label from terms.
"""


class FtsKeywordExtraction(BaseModel):
    terms: list[str] = Field(
        min_length=1,
        description="3-5 search terms for full-text search",
    )


def _client() -> OpenAI:
    return OpenAI(api_key=settings.openai_api_key)


def _token_count(query: str) -> int:
    return len(query.split())


def _normalize_terms(terms: list[str]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for term in terms:
        cleaned = term.strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(cleaned)
    return normalized


def _phrases_in_query(query: str) -> list[str]:
    lowered = query.casefold()
    found: list[str] = []
    for phrase in _KNOWN_PHRASES:
        start = lowered.find(phrase)
        if start == -1:
            continue
        found.append(query[start : start + len(phrase)])
    return found


def _apply_word_budget(words: list[str]) -> list[str]:
    maximum = settings.retrieval_fts_keyword_max
    seen: set[str] = set()
    kept: list[str] = []
    for word in words:
        for part in word.split():
            key = part.casefold()
            if key in seen:
                continue
            if key in _FILLER_WORDS or key in _LOW_VALUE_FTS_WORDS:
                continue
            seen.add(key)
            kept.append(part)
            if len(kept) >= maximum:
                return kept
    return kept


def _merge_fts_words(query: str, llm_terms: list[str]) -> list[str]:
    phrases = _phrases_in_query(query)
    llm_words = _apply_word_budget(_flatten_term_list(llm_terms))
    candidates: list[str] = []
    candidates.extend(phrases)
    candidates.extend(llm_words)
    return _apply_word_budget(candidates)


def _flatten_term_list(terms: list[str]) -> list[str]:
    words: list[str] = []
    for term in terms:
        words.extend(term.split())
    return words


def _deterministic_fallback(query: str) -> str:
    tokens = re.findall(r"[A-Za-zÀ-ÿ0-9ÇĞİÖŞÜçğıöşü][A-Za-zÀ-ÿ0-9ÇĞİÖŞÜçğıöşü\-/]*", query)
    kept: list[str] = []
    for token in tokens:
        if token.casefold() in _FILLER_WORDS:
            continue
        if token.casefold() in _LOW_VALUE_FTS_WORDS:
            continue
        kept.append(token)
    words = _merge_fts_words(query, kept)
    if not words:
        return query.strip()
    return " ".join(words)


def _build_user_message(query: str, filters: SearchFilters | None) -> str:
    parts = [f"Query: {query}"]
    if filters is not None and filters.category is not None:
        parts.append(f"Category filter: {filters.category} (omit from terms)")
    return "\n".join(parts)


def extract_fts_keywords(
    query: str,
    *,
    filters: SearchFilters | None = None,
) -> str:
    """Return a space-joined keyword string for plainto_tsquery."""
    stripped = query.strip()
    if not stripped:
        return stripped

    if _token_count(stripped) <= settings.retrieval_fts_keyword_fast_path_tokens:
        return stripped

    try:
        response = _client().chat.completions.parse(
            model=settings.retrieval_fts_keyword_model,
            temperature=0,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_message(stripped, filters)},
            ],
            response_format=FtsKeywordExtraction,
        )
        parsed = response.choices[0].message.parsed
        if parsed is None:
            return _deterministic_fallback(stripped)

        words = _merge_fts_words(stripped, _normalize_terms(parsed.terms))
        if len(words) < settings.retrieval_fts_keyword_min:
            return _deterministic_fallback(stripped)
        return " ".join(words)
    except Exception:
        return _deterministic_fallback(stripped)
