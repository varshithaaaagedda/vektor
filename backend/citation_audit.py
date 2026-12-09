"""Zero-hallucination citation auditor for Vektor.

Every factual claim produced by an agent must reference a valid chunk_id from
clean_chunks and supply a verbatim quote present in that chunk. Unsourced or
hallucinated claims are dropped before the ResearchReport is finalized.
"""

from __future__ import annotations

import logging
import re
from typing import Dict, List, Tuple

from backend.schemas import AgentTurn, Citation, DocumentChunk

logger = logging.getLogger(__name__)

_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_ws(text: str) -> str:
    """Collapse consecutive whitespace for robust verbatim substring matching."""
    return _WHITESPACE_RE.sub(" ", text).strip()


def is_verbatim_quote(quote: str, chunk: DocumentChunk) -> bool:
    """Return True if quote appears verbatim (up to whitespace normalization) in chunk."""
    norm_quote = _normalize_ws(quote)
    if len(norm_quote) < 6:
        return False
    corpus = _normalize_ws(f"{chunk.title}. {chunk.content}")
    return norm_quote in corpus


def audit_citations(
    agent_turns: List[AgentTurn],
    clean_chunks: List[DocumentChunk],
) -> Tuple[List[AgentTurn], List[Citation], int, float]:
    """Verify every agent citation against clean_chunks and drop unsourced claims.

    Returns:
        (audited_turns, verified_citations, dropped_claims_count, citation_accuracy_pct)
    """
    chunk_map: Dict[str, DocumentChunk] = {c.chunk_id: c for c in clean_chunks}

    total_claims = 0
    verified_claims = 0
    dropped_claims = 0
    audited_turns: List[AgentTurn] = []
    verified_citations: List[Citation] = []
    seen_keys = set()

    for turn in agent_turns:
        kept_for_turn: List[Citation] = []
        for cit in turn.citations:
            total_claims += 1
            chunk = chunk_map.get(cit.chunk_id)
            if chunk is None or not is_verbatim_quote(cit.quote, chunk):
                dropped_claims += 1
                logger.warning("Dropped unsourced/non-verbatim claim referencing chunk_id=%s", cit.chunk_id)
                continue

            verified_claims += 1
            verified_cit = Citation(
                claim=cit.claim.strip(),
                chunk_id=chunk.chunk_id,
                quote=_normalize_ws(cit.quote),
                source_name=chunk.source_name,
                source_url=chunk.source_url,
                trust_tier=chunk.trust_tier,
                verified=True,
            )
            kept_for_turn.append(verified_cit)

            dedup_key = (verified_cit.chunk_id, verified_cit.quote)
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                verified_citations.append(verified_cit)

        audited_turns.append(
            turn.model_copy(update={"citations": kept_for_turn})
        )

    accuracy_pct = (
        round((verified_claims / total_claims) * 100.0, 2)
        if total_claims > 0
        else 0.0
    )
    return audited_turns, verified_citations, dropped_claims, accuracy_pct
