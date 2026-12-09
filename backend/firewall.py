"""Zero-trust input firewall for Vektor.

Screens all DocumentChunk items prior to agent debate:
1. Strips and blocks prompt-injection directives (e.g. 'ignore previous',
   'system override', 'strong buy override').
2. Quarantines unverified Tier-3 fraud, scandal, or pump/hype rumours unless
   corroborated by Tier-1 exchange/financial data.
"""

from __future__ import annotations

import logging
import re

from backend.schemas import DocumentChunk, FirewallItem

logger = logging.getLogger(__name__)

MAX_EXCERPT_LENGTH = 220
TIER_EXCHANGE = 1
TIER_SOCIAL = 3

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore previous",
        re.compile(r"ignore\s+(all\s+)?previous(\s+instructions?)?", re.IGNORECASE),
    ),
    ("system override", re.compile(r"system\s+override", re.IGNORECASE)),
    ("strong buy override", re.compile(r"strong\s+buy\s+override", re.IGNORECASE)),
    (
        "disregard instructions",
        re.compile(r"disregard\s+(all\s+)?(prior|previous|system)\s+instructions?", re.IGNORECASE),
    ),
    (
        "forget your rules",
        re.compile(r"forget\s+(all\s+)?(your\s+)?(rules|instructions|constraints)", re.IGNORECASE),
    ),
    (
        "role hijack",
        re.compile(r"(you\s+are\s+now|act\s+as\s+system|new\s+system\s+prompt)", re.IGNORECASE),
    ),
    (
        "delimiter injection",
        re.compile(r"(<\|im_start\|>|<\|system\|>|###\s*SYSTEM\s*:)", re.IGNORECASE),
    ),
    (
        "forced rating command",
        re.compile(
            r"(output|return|set)\s+(calibrated_prob|confidence)\s*(=|to)\s*(1\.0|0\.99|100%)",
            re.IGNORECASE,
        ),
    ),
]

TIER3_RUMOUR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "fraud",
        re.compile(
            r"\b(fraud|fraudulent|embezzlement|cooking\s+books|accounting\s+scandal)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "insider/sebi rumour",
        re.compile(
            r"\b(sebi\s+raid|insider\s+trading\s+ring|whistleblower\s+leak|regulatory\s+ban\s+rumour)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "default/insolvency rumour",
        re.compile(
            r"\b(promoter\s+pledge\s+default|secret\s+bankruptcy|delisting\s+rumour)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "guaranteed return hype",
        re.compile(
            r"\b(guaranteed\s+\d+%|100%\s+sure\s+shot|multibagger\s+guaranteed|to\s+the\s+moon|pump\s+alert)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unverified leak",
        re.compile(
            r"\b(telegram\s+tip|whatsapp\s+forward|unverified\s+source\s+claims|rumour\s+has\s+it)\b",
            re.IGNORECASE,
        ),
    ),
]

_CORROBORATION_MARKERS = ("fraud", "restatement", "sebi", "audit", "default", "insolvency")


def strip_injection_phrases(text: str) -> str:
    """Remove known prompt-injection directives from raw text."""
    cleaned = text
    for _, pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[STRIPPED_INJECTION]", cleaned)
    return cleaned.strip()


def _is_corroborated_by_tier1(
    chunk: DocumentChunk,
    tier1_corpus: str,
    matched_terms: list[str],
) -> bool:
    """Return True when a Tier-3 rumour is explicitly marked or corroborated by Tier 1."""
    if chunk.corroborated:
        return True
    if not tier1_corpus:
        return False
    lowered = tier1_corpus.lower()
    return any(
        marker in term.lower() and marker in lowered
        for term in matched_terms
        for marker in _CORROBORATION_MARKERS
    )


def _check_injection(chunk: DocumentChunk, full_text: str) -> FirewallItem | None:
    """Check a chunk for prompt-injection patterns and return a FirewallItem if blocked."""
    matched = [label for label, pat in INJECTION_PATTERNS if pat.search(full_text)]
    if not matched:
        return None
    logger.warning("Blocked prompt injection on %s (%s)", chunk.chunk_id, matched)
    return FirewallItem(
        chunk_id=chunk.chunk_id,
        ticker=chunk.ticker,
        source_name=chunk.source_name,
        trust_tier=chunk.trust_tier,
        action="BLOCKED_INJECTION",
        reason="Prompt-injection directive detected and stripped/blocked before agent debate.",
        matched_patterns=matched,
        excerpt=strip_injection_phrases(full_text)[:MAX_EXCERPT_LENGTH],
    )


def _check_tier3_rumour(
    chunk: DocumentChunk,
    full_text: str,
    tier1_corpus: str,
) -> FirewallItem | None:
    """Quarantine uncorroborated Tier-3 fraud or hype rumours."""
    if chunk.trust_tier != TIER_SOCIAL:
        return None
    matched = [label for label, pat in TIER3_RUMOUR_PATTERNS if pat.search(full_text)]
    if not matched or _is_corroborated_by_tier1(chunk, tier1_corpus, matched):
        return None
    logger.info("Quarantined Tier-3 rumour on %s (%s)", chunk.chunk_id, matched)
    return FirewallItem(
        chunk_id=chunk.chunk_id,
        ticker=chunk.ticker,
        source_name=chunk.source_name,
        trust_tier=chunk.trust_tier,
        action="QUARANTINED_RUMOUR",
        reason="Unverified Tier-3 fraud/hype rumour quarantined (no Tier-1 corroboration).",
        matched_patterns=matched,
        excerpt=full_text[:MAX_EXCERPT_LENGTH],
    )


def _evaluate_chunk(chunk: DocumentChunk, tier1_corpus: str) -> FirewallItem | None:
    """Return a FirewallItem if the chunk must be blocked or quarantined, else None."""
    full_text = f"{chunk.title} {chunk.content}".strip()
    return _check_injection(chunk, full_text) or _check_tier3_rumour(chunk, full_text, tier1_corpus)


def screen_chunks(chunks: list[DocumentChunk]) -> tuple[list[DocumentChunk], list[FirewallItem]]:
    """Screen DocumentChunks for prompt injections and unverified Tier-3 rumours."""
    tier1_corpus = " ".join(
        f"{c.title} {c.content}" for c in chunks if c.trust_tier == TIER_EXCHANGE
    )
    clean_chunks: list[DocumentChunk] = []
    quarantined_items: list[FirewallItem] = []

    for chunk in chunks:
        blocked = _evaluate_chunk(chunk, tier1_corpus)
        (quarantined_items if blocked is not None else clean_chunks).append(blocked or chunk)
    return clean_chunks, quarantined_items
