# Research pipeline: retrieve → answer → validate

POC path for answering questions from university document chunks. One vector search, one LLM call, then structural citation checks before stream/persist.

Retrieval settings live in [`../retrieval/README.md`](../retrieval/README.md).

## Full pipeline

`run_document_agent` embeds the query, runs vector search (`hybrid=False`, no neighbors), registers passages in `TurnRegistry`, and asks the chat model for a structured `GroundedAnswer` with the passages in the prompt. `GroundingValidator` then checks the answer/citation contract and that every `chunk_id` was retrieved this turn.

```mermaid
flowchart TD
    Q[User question] --> RET[DocumentRetriever vector search]
    RET --> REG[TurnRegistry]
    RET --> LLM[Single OpenAI structured call]
    REG --> LLM
    LLM --> GA[GroundedAnswer]
    GA --> VAL[GroundingValidator structural]
    REG --> VAL
    VAL -->|ok| OUT[Stream / persist]
    VAL -->|fail| ERR[Fail-closed error]
```

## Structured output

`GroundedAnswer` (`outputs.py`):

- `answer` — plain text with `[1]`, `[2]`, … markers
- `citations` — `{citation_index, chunk_id, excerpt}` per cited claim
- `insufficient_evidence` — when the corpus cannot support an answer (empty citations)

## Grounding

Structural only (no LLM judge, no retry loop):

1. Non-empty answer
2. Insufficient-evidence contract
3. Citation indices unique, 1-based, contiguous
4. `[n]` markers match `citation_index` values
5. Each `chunk_id` is in `TurnRegistry`

## Module map

| Path | Responsibility |
| --- | --- |
| `agent.py` | Retrieve + single-shot answer |
| `deps.py` | `DocumentAgentDeps`, `TurnRegistry` |
| `outputs.py` | `GroundedAnswer`, `Citation` |
| `instructions.md` | System prompt / product contract |
| `../retrieval/` | Search implementation |
| `../grounding/validator.py` | Structural citation validation |
| `../chat/orchestrator.py` | Answer → validate → stream → persist |

`tools.py` is unused in the POC path (kept for a possible later agent mode).
