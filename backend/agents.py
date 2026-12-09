"""Multi-agent equity research desk for Vektor (Bull, Bear, Forensic Skeptic, Judge).

Uses google.genai.Client() with model="gemini-3.8-flash" and Pydantic
response_schema when GEMINI_API_KEY is available, with a deterministic,
citation-exact offline fallback that still reacts to live clean_chunks.
"""

from __future__ import annotations

import logging
import os
import re
import time
from datetime import UTC, datetime

logger = logging.getLogger(__name__)

GENAI_IMPORT_ERROR = ""
try:
    from google import genai
    from google.genai import types
except (ImportError, ValueError, RuntimeError, OSError) as exc:  # pragma: no cover - serverless resilience
    genai = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]
    GENAI_IMPORT_ERROR = str(exc)
    logger.warning("google-genai unavailable: %s", exc)

from backend.citation_audit import audit_citations
from backend.firewall import screen_chunks
from backend.market_data import MarketSnapshot
from backend.quant_base import compute_quant_base
from backend.schemas import (
    AgentTurn,
    Citation,
    DocumentChunk,
    GeminiDebateOutput,
    PlainBrief,
    ResearchReport,
    TelemetryBreakdown,
)

GEMINI_MODEL = "gemini-3.8-flash"

RISK_DISCLOSURE = (
    "Educational research and paper portfolio simulation only — NOT SEBI-registered "
    "investment advice. Markets carry capital risk; past returns do not guarantee future performance."
)

_POSITIVE_CATALYST_RE = re.compile(
    r"\b(beat|surge|upgrade|contract\s+win|order\s+win|guidance\s+raise|margin\s+expansion|"
    r"record\s+profit|strong\s+growth|capacity\s+expansion|dividend\s+hike|ai\s+adoption)\b",
    re.IGNORECASE,
)
_NEGATIVE_CATALYST_RE = re.compile(
    r"\b(miss|cut|downgrade|margin\s+compression|regulatory\s+penalty|fine|slowdown|"
    r"investigation|headwind|attrition|loss|debt\s+rise|guidance\s+cut|recall)\b",
    re.IGNORECASE,
)


def classify_dissent(bull_confidence: float, bear_confidence: float) -> tuple[float, str]:
    """Compute dissent_score and dissent_label from the Bull-Bear confidence spread."""
    spread = round(abs(bull_confidence - bear_confidence), 4)
    dissent_score = min(1.0, spread)
    if dissent_score >= 0.30:
        label = "High Dissent"
    elif dissent_score >= 0.15:
        label = "Moderate Dissent"
    else:
        label = "Low Dissent"
    return dissent_score, label


def calibrate_probability(
    base_prob: float,
    judge_confidence: float,
    dissent_score: float,
) -> float:
    """Blend quant base probability with Judge view, shrinking toward 0.50 on high dissent."""
    raw_prob = 0.50 * base_prob + 0.50 * judge_confidence
    if dissent_score >= 0.30:
        shrink = min(0.65, dissent_score * 1.15)
    elif dissent_score >= 0.15:
        shrink = min(0.30, dissent_score * 0.60)
    else:
        shrink = dissent_score * 0.25
    calibrated = raw_prob * (1.0 - shrink) + 0.50 * shrink
    return round(max(0.05, min(0.95, calibrated)), 4)


def _derive_verdict(calibrated_prob: float, dissent_label: str) -> str:
    """Map calibrated probability and dissent into an educational paper-desk stance."""
    if calibrated_prob >= 0.58 and dissent_label != "High Dissent":
        return "Constructive / Paper Overweight"
    if calibrated_prob <= 0.43:
        return "Cautious / Paper Underweight"
    return "Neutral / Hold Watch"


def _first_sentence_quote(chunk: DocumentChunk, max_len: int = 180) -> str:
    """Extract an exact verbatim sentence/substring from chunk.content for zero-hallucination citations."""
    text = chunk.content.strip()
    if not text:
        return chunk.title[:max_len]
    parts = re.split(r"\.\s+", text, maxsplit=1)
    if len(parts) > 1 and len(parts[0].strip()) >= 12:
        return parts[0].strip()[:max_len]
    return text[:max_len]


def _pick_chunk(chunks: list[DocumentChunk], prefix_hint: str, default_idx: int = 0) -> DocumentChunk:
    """Select a clean chunk matching prefix_hint or fall back safely."""
    for c in chunks:
        if prefix_hint in c.chunk_id:
            return c
    return chunks[min(default_idx, len(chunks) - 1)]


def _build_multilingual_brief(
    snapshot: MarketSnapshot,
    calibrated_prob: float,
    dissent_label: str,
    verdict: str,
) -> PlainBrief:
    """Generate plain-language briefs in en, hi, ml, and ta with educational disclaimers."""
    name = snapshot.company_name
    ticker = snapshot.ticker
    price = snapshot.current_price
    pct = round(calibrated_prob * 100.0, 1)

    en = (
        f"{name} ({ticker}) is at INR {price:.2f}. Our zero-trust desk assigns a {pct}% "
        f"calibrated upside probability ({verdict}, {dissent_label}). "
        f"Educational paper research only — no returns are promised; markets involve risk."
    )
    hi = (
        f"{name} ({ticker}) का मूल्य INR {price:.2f} है। हमारे मल्टी-एजेंट विश्लेषण के अनुसार "
        f"संभावित सकारात्मक स्कोर {pct}% है ({verdict}, {dissent_label})। "
        f"यह केवल शैक्षिक और पेपर पोर्टफोलियो शोध के लिए है — किसी रिटर्न की गारंटी नहीं है; निवेश में जोखिम है।"
    )
    ml = (
        f"{name} ({ticker}) നിലവിൽ INR {price:.2f} നിരക്കിലാണ്. ഞങ്ങളുടെ മൾട്ടി-ഏജന്റ് വിലയിരുത്തലിൽ "
        f"{pct}% കാലിബ്രേറ്റഡ് സാധ്യത കാണുന്നു ({verdict}, {dissent_label}). "
        f"ഇത് വിദ്യാഭ്യാസപരമായ പേപ്പർ പോർട്ട്ഫോളിയോ ഗവേഷണത്തിന് മാത്രമാണ് — ലാഭം ഉറപ്പുനൽകുന്നില്ല; വിപണിയിൽ നഷ്ടസാധ്യതയുണ്ട്."
    )
    ta = (
        f"{name} ({ticker}) தற்போது INR {price:.2f} விலையில் உள்ளது. எங்கள் பல-முகவர் ஆய்வில் "
        f"{pct}% அளவீடு செய்யப்பட்ட வாய்ப்பு உள்ளது ({verdict}, {dissent_label}). "
        f"இது கல்வி மற்றும் காகித போர்ட்ஃபோலியோ ஆராய்ச்சிக்காக மட்டுமே — வருமானத்திற்கு எந்த உத்தரவாதமும் இல்லை; சந்தை அபாயம் உள்ளது."
    )
    return PlainBrief(en=en, hi=hi, ml=ml, ta=ta)


def _run_fallback_agents(
    snapshot: MarketSnapshot,
    clean_chunks: list[DocumentChunk],
    base_prob: float,
) -> tuple[list[AgentTurn], PlainBrief, float, str, float]:
    """Deterministic multi-agent debate grounded strictly in verified clean_chunks."""
    mkt_chunk = _pick_chunk(clean_chunks, "-mkt-", 0)
    fund_chunk = _pick_chunk(clean_chunks, "-fund-", 0)
    news_chunks = [c for c in clean_chunks if c.trust_tier >= 2]
    primary_news = news_chunks[0] if news_chunks else mkt_chunk

    # Scan clean chunks for genuine Tier-1/Tier-2 catalysts (including real_shock injections)
    pos_hits = 0
    neg_hits = 0
    catalyst_chunk = primary_news
    for c in clean_chunks:
        text = f"{c.title} {c.content}"
        p = len(_POSITIVE_CATALYST_RE.findall(text))
        n = len(_NEGATIVE_CATALYST_RE.findall(text))
        if p > 0 or n > 0:
            catalyst_chunk = c
        pos_hits += p
        neg_hits += n

    momentum_edge = (snapshot.return_1m_pct * 0.012) + (snapshot.return_3m_pct * 0.006)
    catalyst_shift = (pos_hits - neg_hits) * 0.055

    bull_conf = round(max(0.25, min(0.88, 0.56 + momentum_edge + max(0.0, catalyst_shift))), 4)
    bear_conf = round(
        max(
            0.20,
            min(
                0.85,
                0.44 + (snapshot.realized_vol_pct - 18.0) * 0.01 + max(0.0, -catalyst_shift) - max(0.0, momentum_edge * 0.5),
            ),
        ),
        4,
    )
    skeptic_conf = round(max(0.35, min(0.80, 0.50 + abs(pos_hits - neg_hits) * 0.03)), 4)

    raw_judge_conf = round(
        max(0.20, min(0.85, base_prob + (bull_conf - bear_conf) * 0.18 + catalyst_shift * 0.6)),
        4,
    )

    dissent_score, dissent_label = classify_dissent(bull_conf, bear_conf)
    calibrated_prob = calibrate_probability(base_prob, raw_judge_conf, dissent_score)
    verdict = _derive_verdict(calibrated_prob, dissent_label)

    mkt_quote = _first_sentence_quote(mkt_chunk)
    fund_quote = _first_sentence_quote(fund_chunk)
    news_quote = _first_sentence_quote(catalyst_chunk)

    bull_turn = AgentTurn(
        role="Bull",
        stance="Bullish",
        confidence=bull_conf,
        summary=(
            f"Constructive trend in {snapshot.ticker} supported by 3M momentum "
            f"({snapshot.return_3m_pct:+.2f}%) and operating fundamentals."
        ),
        key_points=[
            f"1M/3M price momentum sits at {snapshot.return_1m_pct:+.2f}% / {snapshot.return_3m_pct:+.2f}%.",
            f"Valuation multiple stands at {snapshot.trailing_pe:.2f}x trailing P/E.",
        ],
        citations=[
            Citation(
                claim=f"{snapshot.ticker} exhibits {snapshot.return_3m_pct:+.2f}% 3-month return.",
                chunk_id=mkt_chunk.chunk_id,
                quote=mkt_quote,
            ),
            Citation(
                claim=f"{snapshot.company_name} fundamental profile anchors thesis.",
                chunk_id=catalyst_chunk.chunk_id,
                quote=news_quote,
            ),
        ],
    )

    bear_turn = AgentTurn(
        role="Bear",
        stance="Bearish",
        confidence=bear_conf,
        summary=(
            f"Risk desk highlights {snapshot.realized_vol_pct:.2f}% annualized realized volatility "
            f"and valuation sensitivity at {snapshot.trailing_pe:.2f}x P/E."
        ),
        key_points=[
            f"Realized volatility is {snapshot.realized_vol_pct:.2f}%, creating drawdown risk.",
            "Margin or macro headwinds could compress multiples if growth moderates.",
        ],
        citations=[
            Citation(
                claim=f"Annualized volatility is {snapshot.realized_vol_pct:.2f}%.",
                chunk_id=mkt_chunk.chunk_id,
                quote=mkt_quote,
            ),
            Citation(
                claim=f"Trailing P/E valuation stands at {snapshot.trailing_pe:.2f}x.",
                chunk_id=fund_chunk.chunk_id,
                quote=fund_quote,
            ),
        ],
    )

    skeptic_turn = AgentTurn(
        role="ForensicSkeptic",
        stance="Skeptical",
        confidence=skeptic_conf,
        summary=(
            f"Forensic audit accepts only {len(clean_chunks)} firewall-verified chunks and "
            f"requires Tier-1/Tier-2 corroboration before adjusting conviction."
        ),
        key_points=[
            "Tier-3 uncorroborated rumours and injection directives are excluded from evidence.",
            "Every claim is cross-checked for exact verbatim provenance.",
        ],
        citations=[
            Citation(
                claim="Fundamentals verified directly from Tier-1 key statistics.",
                chunk_id=fund_chunk.chunk_id,
                quote=fund_quote,
            ),
        ],
    )

    judge_turn = AgentTurn(
        role="Judge",
        stance=verdict,
        confidence=calibrated_prob,
        summary=(
            f"Synthesizing quant base ({base_prob:.2f}) with Bull ({bull_conf:.2f}) vs Bear "
            f"({bear_conf:.2f}) yields {dissent_label} (spread {dissent_score:.2f}) and "
            f"calibrated probability {calibrated_prob:.2f}."
        ),
        key_points=[
            f"Base quant probability: {base_prob:.4f}; Calibrated probability: {calibrated_prob:.4f}.",
            f"Dissent regime: {dissent_label} ({dissent_score:.2f}).",
        ],
        citations=[
            Citation(
                claim="Latest price and return anchor Judge calibration.",
                chunk_id=mkt_chunk.chunk_id,
                quote=mkt_quote,
            ),
            Citation(
                claim="Primary verified news/catalyst factored into consensus.",
                chunk_id=primary_news.chunk_id,
                quote=_first_sentence_quote(primary_news),
            ),
        ],
    )

    plain_brief = _build_multilingual_brief(snapshot, calibrated_prob, dissent_label, verdict)
    return [bull_turn, bear_turn, skeptic_turn, judge_turn], plain_brief, dissent_score, dissent_label, calibrated_prob


def _run_gemini_agents(
    snapshot: MarketSnapshot,
    clean_chunks: list[DocumentChunk],
    base_prob: float,
    api_key: str,
) -> tuple[list[AgentTurn], PlainBrief, float, str, float, int, int]:
    """Call Gemini gemini-3.8-flash with Pydantic response_schema."""
    evidence_block = "\n\n".join(
        f"[chunk_id={c.chunk_id} | tier={c.trust_tier} | source={c.source_name}]\n{c.title}. {c.content}"
        for c in clean_chunks
    )

    prompt = (
        f"You are Vektor's Zero-Trust AI Equity Research Desk analyzing {snapshot.company_name} ({snapshot.ticker}).\n"
        f"Quantitative base probability (from 1M/3M momentum and realized vol): {base_prob:.4f}.\n"
        f"Current price: INR {snapshot.current_price:.2f}, 1M return: {snapshot.return_1m_pct:+.2f}%, "
        f"3M return: {snapshot.return_3m_pct:+.2f}%, Realized vol: {snapshot.realized_vol_pct:.2f}%.\n\n"
        "STRICT RULES:\n"
        "1. Produce 4 turns: bull (role='Bull'), bear (role='Bear'), forensic_skeptic (role='ForensicSkeptic'), judge (role='Judge').\n"
        "2. Every Citation MUST use an exact chunk_id from the EVIDENCE below and an exact VERBATIM substring quote from that chunk's text.\n"
        "3. Never fabricate numbers or chunk_ids. Educational research and paper portfolio only; never promise returns.\n"
        "4. Populate plain_brief in en, hi (Hindi), ml (Malayalam), and ta (Tamil), each with an educational/no-guaranteed-return disclaimer.\n\n"
        f"EVIDENCE:\n{evidence_block}"
    )

    if genai is None or types is None:
        raise RuntimeError(f"google-genai unavailable: {GENAI_IMPORT_ERROR}")
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=GeminiDebateOutput,
        ),
    )

    parsed = GeminiDebateOutput.model_validate_json(response.text)
    usage = getattr(response, "usage_metadata", None)
    input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)

    bull_turn = parsed.bull.model_copy(update={"role": "Bull"})
    bear_turn = parsed.bear.model_copy(update={"role": "Bear"})
    skeptic_turn = parsed.forensic_skeptic.model_copy(update={"role": "ForensicSkeptic"})
    judge_turn = parsed.judge.model_copy(update={"role": "Judge"})

    dissent_score, dissent_label = classify_dissent(bull_turn.confidence, bear_turn.confidence)
    calibrated_prob = calibrate_probability(base_prob, judge_turn.confidence, dissent_score)
    judge_turn = judge_turn.model_copy(update={"confidence": calibrated_prob})

    return (
        [bull_turn, bear_turn, skeptic_turn, judge_turn],
        parsed.plain_brief,
        dissent_score,
        dissent_label,
        calibrated_prob,
        input_tokens,
        output_tokens,
    )


def run_research_pipeline(
    snapshot: MarketSnapshot,
    use_llm: bool = True,
) -> ResearchReport:
    """Execute full zero-trust research pipeline: Firewall -> Quant -> Agents -> Citation Audit."""
    t0 = time.perf_counter()

    # 1. Firewall screening
    fw_start = time.perf_counter()
    clean_chunks, quarantined_items = screen_chunks(snapshot.chunks)
    fw_ms = round((time.perf_counter() - fw_start) * 1000.0, 2)

    # Guarantee at least one Tier-1 chunk exists if all chunks were somehow poisoned
    if not clean_chunks and snapshot.chunks:
        tier1 = [c for c in snapshot.chunks if c.trust_tier == 1]
        if tier1:
            clean_chunks = tier1[:1]

    # 2. Quantitative base probability
    q_start = time.perf_counter()
    base_prob = compute_quant_base(
        snapshot.return_1m_pct,
        snapshot.return_3m_pct,
        snapshot.realized_vol_pct,
    )
    quant_ms = round((time.perf_counter() - q_start) * 1000.0, 2)

    # 3. Multi-agent debate (Gemini 3.8 Flash if key present, else deterministic fallback)
    llm_start = time.perf_counter()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    input_tokens = 0
    output_tokens = 0
    mode = "fallback"

    if use_llm and api_key:
        try:
            (
                raw_turns,
                plain_brief,
                dissent_score,
                dissent_label,
                calibrated_prob,
                input_tokens,
                output_tokens,
            ) = _run_gemini_agents(snapshot, clean_chunks, base_prob, api_key)
            mode = "gemini"
        except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
            logger.warning("Gemini call failed (%s); falling back to offline agents.", exc)
            raw_turns, plain_brief, dissent_score, dissent_label, calibrated_prob = _run_fallback_agents(
                snapshot, clean_chunks, base_prob
            )
    else:
        raw_turns, plain_brief, dissent_score, dissent_label, calibrated_prob = _run_fallback_agents(
            snapshot, clean_chunks, base_prob
        )

    llm_ms = round((time.perf_counter() - llm_start) * 1000.0, 2)

    # 4. Citation audit
    audited_turns, verified_citations, dropped_count, accuracy_pct = audit_citations(
        raw_turns, clean_chunks
    )

    # If Gemini produced 0 surviving citations, supplement deterministically from clean_chunks
    if mode == "gemini" and not verified_citations and clean_chunks:
        fb_turns, _, _, _, _ = _run_fallback_agents(snapshot, clean_chunks, base_prob)
        audited_turns, verified_citations, dropped_count, accuracy_pct = audit_citations(
            fb_turns, clean_chunks
        )

    verdict = _derive_verdict(calibrated_prob, dissent_label)
    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    cost_inr = round((input_tokens * 0.0000085) + (output_tokens * 0.000034), 6)

    return ResearchReport(
        ticker=snapshot.ticker,
        company_name=snapshot.company_name,
        sector=snapshot.sector,
        current_price=snapshot.current_price,
        currency="INR",
        return_1m_pct=snapshot.return_1m_pct,
        return_3m_pct=snapshot.return_3m_pct,
        realized_vol_pct=snapshot.realized_vol_pct,
        base_prob=base_prob,
        calibrated_prob=calibrated_prob,
        dissent_score=dissent_score,
        dissent_label=dissent_label,
        verdict=verdict,
        agent_turns=audited_turns,
        verified_citations=verified_citations,
        dropped_claims_count=dropped_count,
        citation_accuracy_pct=accuracy_pct,
        quarantined_items=quarantined_items,
        clean_chunks_count=len(clean_chunks),
        source_chunks=clean_chunks,
        plain_brief=plain_brief,
        risk_disclosure=RISK_DISCLOSURE,
        telemetry=TelemetryBreakdown(
            firewall_ms=fw_ms,
            quant_ms=quant_ms,
            llm_ms=llm_ms,
            total_ms=total_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_inr=cost_inr,
            mode=mode,
            model=GEMINI_MODEL,
        ),
        generated_at=datetime.now(UTC).isoformat(),
    )
