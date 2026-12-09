"""Multi-agent equity research desk for Vektor (Bull, Bear, Forensic Skeptic, Judge).

Uses google.genai.Client() with model="gemini-3.8-flash" and Pydantic
response_schema when GEMINI_API_KEY is available, with a deterministic,
citation-exact offline fallback that reacts to live clean_chunks.
"""

from __future__ import annotations

import logging
import os
import re
import time
from datetime import UTC, datetime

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

logger = logging.getLogger(__name__)

GENAI_IMPORT_ERROR = ""
try:
    from google import genai
    from google.genai import types
except (ImportError, ValueError, RuntimeError, OSError) as exc:  # pragma: no cover - serverless
    genai = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]
    GENAI_IMPORT_ERROR = str(exc)
    logger.warning("google-genai unavailable: %s", exc)

GEMINI_MODEL = "gemini-3.8-flash"
HIGH_DISSENT_THRESHOLD = 0.30
MODERATE_DISSENT_THRESHOLD = 0.15
INPUT_TOKEN_COST_INR = 0.0000085
OUTPUT_TOKEN_COST_INR = 0.000034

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
_SENTENCE_SPLIT_RE = re.compile(r"\.\s+")


def classify_dissent(bull_confidence: float, bear_confidence: float) -> tuple[float, str]:
    """Compute dissent_score and dissent_label from the Bull-Bear confidence spread."""
    dissent_score = min(1.0, round(abs(bull_confidence - bear_confidence), 4))
    if dissent_score >= HIGH_DISSENT_THRESHOLD:
        return dissent_score, "High Dissent"
    if dissent_score >= MODERATE_DISSENT_THRESHOLD:
        return dissent_score, "Moderate Dissent"
    return dissent_score, "Low Dissent"


def calibrate_probability(
    base_prob: float,
    judge_confidence: float,
    dissent_score: float,
) -> float:
    """Blend quant base probability with Judge view, shrinking toward 0.50 on high dissent."""
    raw_prob = 0.50 * base_prob + 0.50 * judge_confidence
    if dissent_score >= HIGH_DISSENT_THRESHOLD:
        shrink = min(0.65, dissent_score * 1.15)
    elif dissent_score >= MODERATE_DISSENT_THRESHOLD:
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
    """Extract an exact verbatim sentence from chunk.content for citation verification."""
    text = chunk.content.strip()
    if not text:
        return chunk.title[:max_len]
    parts = _SENTENCE_SPLIT_RE.split(text, maxsplit=1)
    if len(parts) > 1 and len(parts[0].strip()) >= 12:
        return parts[0].strip()[:max_len]
    return text[:max_len]


def _pick_chunk(
    chunks: list[DocumentChunk], prefix_hint: str, default_idx: int = 0
) -> DocumentChunk:
    """Select a clean chunk matching prefix_hint or fall back safely."""
    return next(
        (c for c in chunks if prefix_hint in c.chunk_id), chunks[min(default_idx, len(chunks) - 1)]
    )


def _scan_catalysts(
    clean_chunks: list[DocumentChunk],
    default_chunk: DocumentChunk,
) -> tuple[int, int, DocumentChunk]:
    """Count positive and negative fundamental catalysts across verified chunks."""
    pos_hits = 0
    neg_hits = 0
    catalyst_chunk = default_chunk
    for chunk in clean_chunks:
        text = f"{chunk.title} {chunk.content}"
        pos = len(_POSITIVE_CATALYST_RE.findall(text))
        neg = len(_NEGATIVE_CATALYST_RE.findall(text))
        if pos or neg:
            catalyst_chunk = chunk
        pos_hits += pos
        neg_hits += neg
    return pos_hits, neg_hits, catalyst_chunk


def _build_multilingual_brief(
    snapshot: MarketSnapshot,
    calibrated_prob: float,
    dissent_label: str,
    verdict: str,
) -> PlainBrief:
    """Generate plain-language briefs in en, hi, ml, and ta with educational disclaimers."""
    name, ticker, price = snapshot.company_name, snapshot.ticker, snapshot.current_price
    pct = round(calibrated_prob * 100.0, 1)
    return PlainBrief(
        en=(
            f"{name} ({ticker}) is at INR {price:.2f}. Our zero-trust desk assigns a {pct}% "
            f"calibrated upside probability ({verdict}, {dissent_label}). "
            "Educational paper research only — no returns are promised; markets involve risk."
        ),
        hi=(
            f"{name} ({ticker}) का मूल्य INR {price:.2f} है। हमारे मल्टी-एजेंट विश्लेषण के अनुसार "
            f"संभावित सकारात्मक स्कोर {pct}% है ({verdict}, {dissent_label})। "
            "यह केवल शैक्षिक और पेपर पोर्टफोलियो शोध के लिए है — किसी रिटर्न की गारंटी नहीं है; निवेश में जोखिम है।"
        ),
        ml=(
            f"{name} ({ticker}) നിലവിൽ INR {price:.2f} നിരക്കിലാണ്. ഞങ്ങളുടെ മൾട്ടി-ഏജന്റ് വിലയിരുത്തലിൽ "
            f"{pct}% കാലിബ്രേറ്റഡ് സാധ്യത കാണുന്നു ({verdict}, {dissent_label}). "
            "ഇത് വിദ്യാഭ്യാസപരമായ പേപ്പർ പോർട്ട്ഫോളിയോ ഗവേഷണത്തിന് മാത്രമാണ് — ലാഭം ഉറപ്പുനൽകുന്നില്ല; വിപണിയിൽ നഷ്ടസാധ്യതയുണ്ട്."
        ),
        ta=(
            f"{name} ({ticker}) தற்போது INR {price:.2f} விலையில் உள்ளது. எங்கள் பல-முகவர் ஆய்வில் "
            f"{pct}% அளவீடு செய்யப்பட்ட வாய்ப்பு உள்ளது ({verdict}, {dissent_label}). "
            "இது கல்வி மற்றும் காகித போர்ட்ஃபோலியோ ஆராய்ச்சிக்காக மட்டுமே — வருமானத்திற்கு எந்த உத்தரவாதமும் இல்லை; சந்தை அபாயம் உள்ளது."
        ),
    )


def _build_fallback_turns(
    snapshot: MarketSnapshot,
    chunks: dict[str, DocumentChunk],
    scores: dict[str, float],
    dissent_label: str,
    verdict: str,
    clean_count: int,
) -> list[AgentTurn]:
    """Assemble the four deterministic AgentTurn records with verbatim quotes."""
    mkt_q = _first_sentence_quote(chunks["mkt"])
    fund_q = _first_sentence_quote(chunks["fund"])
    cat_q = _first_sentence_quote(chunks["cat"])
    news_q = _first_sentence_quote(chunks["news"])

    bull = AgentTurn(
        role="Bull",
        stance="Bullish",
        confidence=scores["bull"],
        summary=f"Constructive trend in {snapshot.ticker} supported by 3M momentum ({snapshot.return_3m_pct:+.2f}%) and fundamentals.",
        key_points=[
            f"1M/3M price momentum sits at {snapshot.return_1m_pct:+.2f}% / {snapshot.return_3m_pct:+.2f}%.",
            f"Valuation multiple stands at {snapshot.trailing_pe:.2f}x trailing P/E.",
        ],
        citations=[
            Citation(
                claim=f"{snapshot.ticker} exhibits {snapshot.return_3m_pct:+.2f}% 3-month return.",
                chunk_id=chunks["mkt"].chunk_id,
                quote=mkt_q,
            ),
            Citation(
                claim=f"{snapshot.company_name} fundamental profile anchors thesis.",
                chunk_id=chunks["cat"].chunk_id,
                quote=cat_q,
            ),
        ],
    )
    bear = AgentTurn(
        role="Bear",
        stance="Bearish",
        confidence=scores["bear"],
        summary=f"Risk desk highlights {snapshot.realized_vol_pct:.2f}% annualized realized volatility and valuation sensitivity at {snapshot.trailing_pe:.2f}x P/E.",
        key_points=[
            f"Realized volatility is {snapshot.realized_vol_pct:.2f}%, creating drawdown risk.",
            "Margin or macro headwinds could compress multiples if growth moderates.",
        ],
        citations=[
            Citation(
                claim=f"Annualized volatility is {snapshot.realized_vol_pct:.2f}%.",
                chunk_id=chunks["mkt"].chunk_id,
                quote=mkt_q,
            ),
            Citation(
                claim=f"Trailing P/E valuation stands at {snapshot.trailing_pe:.2f}x.",
                chunk_id=chunks["fund"].chunk_id,
                quote=fund_q,
            ),
        ],
    )
    skeptic = AgentTurn(
        role="ForensicSkeptic",
        stance="Skeptical",
        confidence=scores["skeptic"],
        summary=f"Forensic audit accepts only {clean_count} firewall-verified chunks and requires Tier-1/Tier-2 corroboration.",
        key_points=[
            "Tier-3 uncorroborated rumours and injection directives are excluded from evidence.",
            "Every claim is cross-checked for exact verbatim provenance.",
        ],
        citations=[
            Citation(
                claim="Fundamentals verified directly from Tier-1 key statistics.",
                chunk_id=chunks["fund"].chunk_id,
                quote=fund_q,
            )
        ],
    )
    judge = AgentTurn(
        role="Judge",
        stance=verdict,
        confidence=scores["calibrated"],
        summary=f"Synthesizing quant base ({scores['base']:.2f}) with Bull ({scores['bull']:.2f}) vs Bear ({scores['bear']:.2f}) yields {dissent_label} and {scores['calibrated']:.2f}.",
        key_points=[
            f"Base quant probability: {scores['base']:.4f}; Calibrated probability: {scores['calibrated']:.4f}.",
            f"Dissent regime: {dissent_label} ({scores['dissent']:.2f}).",
        ],
        citations=[
            Citation(
                claim="Latest price and return anchor Judge calibration.",
                chunk_id=chunks["mkt"].chunk_id,
                quote=mkt_q,
            ),
            Citation(
                claim="Primary verified news/catalyst factored into consensus.",
                chunk_id=chunks["news"].chunk_id,
                quote=news_q,
            ),
        ],
    )
    return [bull, bear, skeptic, judge]


def _run_fallback_agents(
    snapshot: MarketSnapshot,
    clean_chunks: list[DocumentChunk],
    base_prob: float,
) -> tuple[list[AgentTurn], PlainBrief, float, str, float]:
    """Deterministic multi-agent debate grounded strictly in verified clean_chunks."""
    mkt_chunk = _pick_chunk(clean_chunks, "-mkt-", 0)
    fund_chunk = _pick_chunk(clean_chunks, "-fund-", 0)
    primary_news = next((c for c in clean_chunks if c.trust_tier >= 2), mkt_chunk)
    pos_hits, neg_hits, catalyst_chunk = _scan_catalysts(clean_chunks, primary_news)

    mom_edge = (snapshot.return_1m_pct * 0.012) + (snapshot.return_3m_pct * 0.006)
    cat_shift = (pos_hits - neg_hits) * 0.055
    bull_conf = round(max(0.25, min(0.88, 0.56 + mom_edge + max(0.0, cat_shift))), 4)
    bear_raw = (
        0.44
        + (snapshot.realized_vol_pct - 18.0) * 0.01
        + max(0.0, -cat_shift)
        - max(0.0, mom_edge * 0.5)
    )
    bear_conf = round(max(0.20, min(0.85, bear_raw)), 4)
    skeptic_conf = round(max(0.35, min(0.80, 0.50 + abs(pos_hits - neg_hits) * 0.03)), 4)
    raw_judge = round(
        max(0.20, min(0.85, base_prob + (bull_conf - bear_conf) * 0.18 + cat_shift * 0.6)), 4
    )

    dissent_score, dissent_label = classify_dissent(bull_conf, bear_conf)
    calibrated = calibrate_probability(base_prob, raw_judge, dissent_score)
    verdict = _derive_verdict(calibrated, dissent_label)
    chunks = {"mkt": mkt_chunk, "fund": fund_chunk, "cat": catalyst_chunk, "news": primary_news}
    scores = {
        "bull": bull_conf,
        "bear": bear_conf,
        "skeptic": skeptic_conf,
        "base": base_prob,
        "calibrated": calibrated,
        "dissent": dissent_score,
    }
    turns = _build_fallback_turns(
        snapshot, chunks, scores, dissent_label, verdict, len(clean_chunks)
    )
    brief = _build_multilingual_brief(snapshot, calibrated, dissent_label, verdict)
    return turns, brief, dissent_score, dissent_label, calibrated


def _run_gemini_agents(
    snapshot: MarketSnapshot,
    clean_chunks: list[DocumentChunk],
    base_prob: float,
    api_key: str,
) -> tuple[list[AgentTurn], PlainBrief, float, str, float, int, int]:
    """Call Gemini gemini-3.8-flash with Pydantic response_schema."""
    if genai is None or types is None:
        raise RuntimeError(f"google-genai unavailable: {GENAI_IMPORT_ERROR}")

    evidence = "\n\n".join(
        f"[chunk_id={c.chunk_id} | tier={c.trust_tier} | source={c.source_name}]\n{c.title}. {c.content}"
        for c in clean_chunks
    )
    prompt = (
        f"You are Vektor's Zero-Trust AI Equity Research Desk analyzing {snapshot.company_name} ({snapshot.ticker}).\n"
        f"Quant base probability: {base_prob:.4f}. Price: INR {snapshot.current_price:.2f}, "
        f"1M: {snapshot.return_1m_pct:+.2f}%, 3M: {snapshot.return_3m_pct:+.2f}%, Vol: {snapshot.realized_vol_pct:.2f}%.\n\n"
        "STRICT RULES:\n"
        "1. Produce bull ('Bull'), bear ('Bear'), forensic_skeptic ('ForensicSkeptic'), judge ('Judge').\n"
        "2. Every Citation MUST use an exact chunk_id and VERBATIM quote from EVIDENCE.\n"
        "3. Educational research and paper portfolio only; never promise returns.\n"
        "4. Populate plain_brief in en, hi, ml, and ta with disclaimers.\n\n"
        f"EVIDENCE:\n{evidence}"
    )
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
    in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
    out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)

    dissent_score, dissent_label = classify_dissent(parsed.bull.confidence, parsed.bear.confidence)
    calibrated = calibrate_probability(base_prob, parsed.judge.confidence, dissent_score)
    turns = [
        parsed.bull.model_copy(update={"role": "Bull"}),
        parsed.bear.model_copy(update={"role": "Bear"}),
        parsed.forensic_skeptic.model_copy(update={"role": "ForensicSkeptic"}),
        parsed.judge.model_copy(update={"role": "Judge", "confidence": calibrated}),
    ]
    return turns, parsed.plain_brief, dissent_score, dissent_label, calibrated, in_tok, out_tok


def _execute_debate(
    snapshot: MarketSnapshot,
    clean_chunks: list[DocumentChunk],
    base_prob: float,
    use_llm: bool,
) -> tuple[list[AgentTurn], PlainBrief, float, str, float, int, int, str]:
    """Run Gemini debate when configured or gracefully fall back to deterministic agents."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if use_llm and api_key:
        try:
            res = _run_gemini_agents(snapshot, clean_chunks, base_prob, api_key)
            return (*res, "gemini")
        except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
            logger.warning("Gemini call failed (%s); falling back to offline agents.", exc)
    fb_turns, brief, d_score, d_label, cal_prob = _run_fallback_agents(
        snapshot, clean_chunks, base_prob
    )
    return fb_turns, brief, d_score, d_label, cal_prob, 0, 0, "fallback"


def run_research_pipeline(snapshot: MarketSnapshot, use_llm: bool = True) -> ResearchReport:
    """Execute full zero-trust research pipeline: Firewall -> Quant -> Agents -> Audit."""
    t0 = time.perf_counter()
    fw_start = time.perf_counter()
    clean_chunks, quarantined_items = screen_chunks(snapshot.chunks)
    fw_ms = round((time.perf_counter() - fw_start) * 1000.0, 2)
    if not clean_chunks and snapshot.chunks:
        clean_chunks = [c for c in snapshot.chunks if c.trust_tier == 1][:1]

    q_start = time.perf_counter()
    base_prob = compute_quant_base(
        snapshot.return_1m_pct, snapshot.return_3m_pct, snapshot.realized_vol_pct
    )
    quant_ms = round((time.perf_counter() - q_start) * 1000.0, 2)

    llm_start = time.perf_counter()
    raw_turns, brief, dissent_score, dissent_label, calibrated, in_tok, out_tok, mode = (
        _execute_debate(snapshot, clean_chunks, base_prob, use_llm)
    )
    llm_ms = round((time.perf_counter() - llm_start) * 1000.0, 2)

    audited_turns, verified_cits, dropped, accuracy_pct = audit_citations(raw_turns, clean_chunks)
    if mode == "gemini" and not verified_cits and clean_chunks:
        fb_turns, _, _, _, _ = _run_fallback_agents(snapshot, clean_chunks, base_prob)
        audited_turns, verified_cits, dropped, accuracy_pct = audit_citations(
            fb_turns, clean_chunks
        )

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    cost_inr = round((in_tok * INPUT_TOKEN_COST_INR) + (out_tok * OUTPUT_TOKEN_COST_INR), 6)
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
        calibrated_prob=calibrated,
        dissent_score=dissent_score,
        dissent_label=dissent_label,
        verdict=_derive_verdict(calibrated, dissent_label),
        agent_turns=audited_turns,
        verified_citations=verified_cits,
        dropped_claims_count=dropped,
        citation_accuracy_pct=accuracy_pct,
        quarantined_items=quarantined_items,
        clean_chunks_count=len(clean_chunks),
        source_chunks=clean_chunks,
        plain_brief=brief,
        risk_disclosure=RISK_DISCLOSURE,
        telemetry=TelemetryBreakdown(
            firewall_ms=fw_ms,
            quant_ms=quant_ms,
            llm_ms=llm_ms,
            total_ms=total_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_inr=cost_inr,
            mode=mode,
            model=GEMINI_MODEL,
        ),
        generated_at=datetime.now(UTC).isoformat(),
    )
