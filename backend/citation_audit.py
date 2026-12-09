"""Zero-hallucination citation auditor for Vektor.

Every factual claim produced by an agent must reference a valid chunk_id from
clean_chunks and supply a verbatim quote present in that chunk. Unsourced or
hallucinated claims are dropped before the ResearchReport is finalized.
"""

from __future__ import annotations

import logging
import re

from backend.schemas import AgentTurn, Citation, DocumentChunk

logger = logging.getLogger(__name__)

MIN_QUOTE_LENGTH = 6
_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_ws(text: str) -> str:
    """Collapse consecutive whitespace for robust verbatim substring matching."""
    return _WHITESPACE_RE.sub(" ", text).strip()


def is_verbatim_quote(quote: str, chunk: DocumentChunk) -> bool:
    """Return True if quote appears verbatim (up to whitespace normalization) in chunk."""
    norm_quote = _normalize_ws(quote)
    if len(norm_quote) < MIN_QUOTE_LENGTH:
        return False
    corpus = _normalize_ws(f"{chunk.title}. {chunk.content}")
    return norm_quote in corpus


def _audit_turn_citations(
    turn: AgentTurn,
    chunk_map: dict[str, DocumentChunk],
) -> tuple[AgentTurn, list[Citation], int]:
    """Verify citations for a single AgentTurn and count dropped claims."""
    kept: list[Citation] = []
    dropped = 0
    for cit in turn.citations:
        chunk = chunk_map.get(cit.chunk_id)
        if chunk is None or not is_verbatim_quote(cit.quote, chunk):
            dropped += 1
            logger.warning("Dropped unsourced claim referencing chunk_id=%s", cit.chunk_id)
            continue
        kept.append(
            Citation(
                claim=cit.claim.strip(),
                chunk_id=chunk.chunk_id,
                quote=_normalize_ws(cit.quote),
                source_name=chunk.source_name,
                source_url=chunk.source_url,
                trust_tier=chunk.trust_tier,
                verified=True,
            )
        )
    return turn.model_copy(update={"citations": kept}), kept, dropped


def _collect_unique(
    kept: list[Citation],
    verified: list[Citation],
    seen: set[tuple[str, str]],
) -> None:
    """Append newly verified citations while preserving first-seen order."""
    for cit in kept:
        key = (cit.chunk_id, cit.quote)
        if key not in seen:
            seen.add(key)
            verified.append(cit)


def audit_citations(
    agent_turns: list[AgentTurn],
    clean_chunks: list[DocumentChunk],
) -> tuple[list[AgentTurn], list[Citation], int, float]:
    """Verify every agent citation against clean_chunks and drop unsourced claims."""
    chunk_map = {c.chunk_id: c for c in clean_chunks}
    audited_turns: list[AgentTurn] = []
    verified: list[Citation] = []
    seen: set[tuple[str, str]] = set()
    total_claims = 0
    dropped_claims = 0

    for turn in agent_turns:
        total_claims += len(turn.citations)
        audited_turn, kept, dropped = _audit_turn_citations(turn, chunk_map)
        dropped_claims += dropped
        audited_turns.append(audited_turn)
        _collect_unique(kept, verified, seen)

    accuracy_pct = (
        round(((total_claims - dropped_claims) / total_claims) * 100.0, 2) if total_claims else 0.0
    )
    return audited_turns, verified, dropped_claims, accuracy_pct
