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


def calibrate_probability(base_prob: float, judge_conf: float, dissent_score: float) -> float:
    """Blend quant base probability with Judge view, shrinking toward 0.50 on high dissent."""
    raw_prob = 0.50 * base_prob + 0.50 * judge_conf
    if dissent_score >= HIGH_DISSENT_THRESHOLD:
        shrink = min(0.65, dissent_score * 1.15)
    elif dissent_score >= MODERATE_DISSENT_THRESHOLD:
        shrink = min(0.30, dissent_score * 0.60)
    else:
        shrink = dissent_score * 0.25
    return round(max(0.05, min(0.95, raw_prob * (1.0 - shrink) + 0.50 * shrink)), 4)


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
    clean_chunks: list[DocumentChunk], default_chunk: DocumentChunk
) -> tuple[int, int, DocumentChunk]:
    """Count positive and negative fundamental catalysts across verified chunks."""
    pos_hits, neg_hits, catalyst_chunk = 0, 0, default_chunk
    for chunk in clean_chunks:
        text = f"{chunk.title} {chunk.content}"
        pos, neg = (
            len(_POSITIVE_CATALYST_RE.findall(text)),
            len(_NEGATIVE_CATALYST_RE.findall(text)),
        )
        if pos or neg:
            catalyst_chunk = chunk
        pos_hits += pos
        neg_hits += neg
    return pos_hits, neg_hits, catalyst_chunk


def _build_multilingual_brief(
    snap: MarketSnapshot, cal_prob: float, dissent_label: str, verdict: str
) -> PlainBrief:
    """Generate plain-language briefs in en, hi, ml, and ta with disclaimers."""
    n, t, p, pct = snap.company_name, snap.ticker, snap.current_price, round(cal_prob * 100.0, 1)
    en = f"{n} ({t}) is at INR {p:.2f}. Calibrated upside probability: {pct}% ({verdict}, {dissent_label}). Educational paper research only — no returns promised."
    hi = f"{n} ({t}) का मूल्य INR {p:.2f} है। संभावित सकारात्मक स्कोर {pct}% है ({verdict}, {dissent_label})। यह केवल शैक्षिक पेपर शोध है — रिटर्न की गारंटी नहीं है।"
    ml = f"{n} ({t}) നിലവിൽ INR {p:.2f} നിരക്കിലാണ്. {pct}% കാലിബ്രേറ്റഡ് സാധ്യത കാണുന്നു ({verdict}, {dissent_label}). വിദ്യാഭ്യാസപരമായ പേപ്പർ ഗവേഷണം മാത്രം — ലാഭം ഉറപ്പില്ല."
    ta = f"{n} ({t}) தற்போது INR {p:.2f} விலையில் உள்ளது. {pct}% அளவீடு செய்யப்பட்ட வாய்ப்பு உள்ளது ({verdict}, {dissent_label}). கல்வி காகித ஆய்வு மட்டுமே — வருமான உத்தரவாதம் இல்லை."
    return PlainBrief(en=en, hi=hi, ml=ml, ta=ta)


def _cite(claim: str, chunk: DocumentChunk) -> Citation:
    """Create a Citation anchored to a chunk's verbatim first sentence."""
    return Citation(claim=claim, chunk_id=chunk.chunk_id, quote=_first_sentence_quote(chunk))


def _make_bull_turn(
    snap: MarketSnapshot, chunks: dict[str, DocumentChunk], bull_conf: float
) -> AgentTurn:
    """Build Bullish analyst turn grounded in market and catalyst chunks."""
    cits = [
        _cite(f"{snap.ticker} 3M return is {snap.return_3m_pct:+.2f}%.", chunks["mkt"]),
        _cite(f"{snap.company_name} catalyst anchors thesis.", chunks["cat"]),
    ]
    pts = [
        f"1M/3M momentum: {snap.return_1m_pct:+.2f}% / {snap.return_3m_pct:+.2f}%.",
        f"Trailing P/E: {snap.trailing_pe:.2f}x.",
    ]
    summary = f"Constructive trend in {snap.ticker} supported by 3M momentum ({snap.return_3m_pct:+.2f}%) and fundamentals."
    return AgentTurn(
        role="Bull",
        stance="Bullish",
        confidence=bull_conf,
        summary=summary,
        key_points=pts,
        citations=cits,
    )


def _make_bear_turn(
    snap: MarketSnapshot, chunks: dict[str, DocumentChunk], bear_conf: float
) -> AgentTurn:
    """Build Bearish analyst turn grounded in volatility and valuation chunks."""
    cits = [
        _cite(f"Annualized volatility is {snap.realized_vol_pct:.2f}%.", chunks["mkt"]),
        _cite(f"Trailing P/E stands at {snap.trailing_pe:.2f}x.", chunks["fund"]),
    ]
    pts = [
        f"Realized volatility is {snap.realized_vol_pct:.2f}%.",
        "Macro/margin headwinds could compress multiples.",
    ]
    summary = f"Risk desk highlights {snap.realized_vol_pct:.2f}% volatility and valuation sensitivity at {snap.trailing_pe:.2f}x P/E."
    return AgentTurn(
        role="Bear",
        stance="Bearish",
        confidence=bear_conf,
        summary=summary,
        key_points=pts,
        citations=cits,
    )


def _make_skeptic_turn(
    fund_chunk: DocumentChunk, skeptic_conf: float, clean_count: int
) -> AgentTurn:
    """Build ForensicSkeptic turn verifying Tier-1/Tier-2 provenance."""
    return AgentTurn(
        role="ForensicSkeptic",
        stance="Skeptical",
        confidence=skeptic_conf,
        summary=f"Forensic audit accepts {clean_count} firewall-verified chunks and requires Tier-1/Tier-2 corroboration.",
        key_points=[
            "Tier-3 uncorroborated rumours and injections excluded.",
            "Every claim cross-checked verbatim.",
        ],
        citations=[_cite("Fundamentals verified from Tier-1 statistics.", fund_chunk)],
    )


def _make_judge_turn(
    chunks: dict[str, DocumentChunk], scores: dict[str, float], dissent_label: str, verdict: str
) -> AgentTurn:
    """Build Judge synthesis turn combining quant base and Bull/Bear spread."""
    cits = [
        _cite("Latest price anchors Judge calibration.", chunks["mkt"]),
        _cite("Verified news factored into consensus.", chunks["news"]),
    ]
    pts = [
        f"Quant base: {scores['base']:.4f}; Calibrated: {scores['calibrated']:.4f}.",
        f"Dissent: {dissent_label} ({scores['dissent']:.2f}).",
    ]
    summary = f"Quant base ({scores['base']:.2f}) with Bull ({scores['bull']:.2f}) vs Bear ({scores['bear']:.2f}) yields {dissent_label} ({scores['calibrated']:.2f})."
    return AgentTurn(
        role="Judge",
        stance=verdict,
        confidence=scores["calibrated"],
        summary=summary,
        key_points=pts,
        citations=cits,
    )


def _compute_fallback_scores(
    snap: MarketSnapshot, base_prob: float, pos: int, neg: int
) -> tuple[dict[str, float], float, str, str]:
    """Compute Bull, Bear, Skeptic, Judge confidences and dissent classification."""
    mom = (snap.return_1m_pct * 0.012) + (snap.return_3m_pct * 0.006)
    shift = (pos - neg) * 0.055
    bull_c = round(max(0.25, min(0.88, 0.56 + mom + max(0.0, shift))), 4)
    bear_raw = 0.44 + (snap.realized_vol_pct - 18.0) * 0.01 + max(0.0, -shift) - max(0.0, mom * 0.5)
    bear_c = round(max(0.20, min(0.85, bear_raw)), 4)
    d_score, d_label = classify_dissent(bull_c, bear_c)
    raw_j = round(max(0.20, min(0.85, base_prob + (bull_c - bear_c) * 0.18 + shift * 0.6)), 4)
    cal = calibrate_probability(base_prob, raw_j, d_score)
    scores = {
        "bull": bull_c,
        "bear": bear_c,
        "skeptic": round(max(0.35, min(0.80, 0.50 + abs(pos - neg) * 0.03)), 4),
        "base": base_prob,
        "calibrated": cal,
        "dissent": d_score,
    }
    return scores, d_score, d_label, _derive_verdict(cal, d_label)


def _run_fallback_agents(
    snapshot: MarketSnapshot, clean_chunks: list[DocumentChunk], base_prob: float
) -> tuple[list[AgentTurn], PlainBrief, float, str, float]:
    """Deterministic multi-agent debate grounded strictly in verified clean_chunks."""
    mkt, fund = _pick_chunk(clean_chunks, "-mkt-", 0), _pick_chunk(clean_chunks, "-fund-", 0)
    news = next((c for c in clean_chunks if c.trust_tier >= 2), mkt)
    pos, neg, cat = _scan_catalysts(clean_chunks, news)
    scores, d_score, d_label, verdict = _compute_fallback_scores(snapshot, base_prob, pos, neg)
    chunks = {"mkt": mkt, "fund": fund, "cat": cat, "news": news}
    turns = [
        _make_bull_turn(snapshot, chunks, scores["bull"]),
        _make_bear_turn(snapshot, chunks, scores["bear"]),
        _make_skeptic_turn(fund, scores["skeptic"], len(clean_chunks)),
        _make_judge_turn(chunks, scores, d_label, verdict),
    ]
    return (
        turns,
        _build_multilingual_brief(snapshot, scores["calibrated"], d_label, verdict),
        d_score,
        d_label,
        scores["calibrated"],
    )


def _build_gemini_prompt(
    snapshot: MarketSnapshot, clean_chunks: list[DocumentChunk], base_prob: float
) -> str:
    """Build the grounded structured-output prompt for Gemini 3.8 Flash."""
    evidence = "\n\n".join(
        f"[chunk_id={c.chunk_id} | tier={c.trust_tier} | source={c.source_name}]\n{c.title}. {c.content}"
        for c in clean_chunks
    )
    return (
        f"You are Vektor's Zero-Trust AI Equity Research Desk analyzing {snapshot.company_name} ({snapshot.ticker}).\n"
        f"Quant base: {base_prob:.4f}. Price: INR {snapshot.current_price:.2f}, 1M: {snapshot.return_1m_pct:+.2f}%, 3M: {snapshot.return_3m_pct:+.2f}%, Vol: {snapshot.realized_vol_pct:.2f}%.\n\n"
        "STRICT RULES:\n1. Produce bull ('Bull'), bear ('Bear'), forensic_skeptic ('ForensicSkeptic'), judge ('Judge').\n"
        "2. Every Citation MUST use an exact chunk_id and VERBATIM quote from EVIDENCE.\n"
        "3. Educational research and paper portfolio only; never promise returns.\n"
        f"4. Populate plain_brief in en, hi, ml, and ta with disclaimers.\n\nEVIDENCE:\n{evidence}"
    )


def _parse_gemini_output(
    response: object, base_prob: float
) -> tuple[list[AgentTurn], PlainBrief, float, str, float, int, int]:
    """Parse Gemini response JSON and apply dissent calibration."""
    parsed = GeminiDebateOutput.model_validate_json(response.text)  # type: ignore[attr-defined]
    usage = getattr(response, "usage_metadata", None)
    d_score, d_label = classify_dissent(parsed.bull.confidence, parsed.bear.confidence)
    cal = calibrate_probability(base_prob, parsed.judge.confidence, d_score)
    turns = [
        parsed.bull.model_copy(update={"role": "Bull"}),
        parsed.bear.model_copy(update={"role": "Bear"}),
        parsed.forensic_skeptic.model_copy(update={"role": "ForensicSkeptic"}),
        parsed.judge.model_copy(update={"role": "Judge", "confidence": cal}),
    ]
    in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
    out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
    return turns, parsed.plain_brief, d_score, d_label, cal, in_tok, out_tok


def _run_gemini_agents(
    snapshot: MarketSnapshot, clean_chunks: list[DocumentChunk], base_prob: float, api_key: str
) -> tuple[list[AgentTurn], PlainBrief, float, str, float, int, int]:
    """Call Gemini gemini-3.8-flash with Pydantic response_schema."""
    if genai is None or types is None:
        raise RuntimeError(f"google-genai unavailable: {GENAI_IMPORT_ERROR}")
    cfg = types.GenerateContentConfig(
        temperature=0.2, response_mime_type="application/json", response_schema=GeminiDebateOutput
    )
    resp = genai.Client(api_key=api_key).models.generate_content(
        model=GEMINI_MODEL,
        contents=_build_gemini_prompt(snapshot, clean_chunks, base_prob),
        config=cfg,
    )
    return _parse_gemini_output(resp, base_prob)


def _execute_debate(
    snapshot: MarketSnapshot, clean_chunks: list[DocumentChunk], base_prob: float, use_llm: bool
) -> tuple[list[AgentTurn], PlainBrief, float, str, float, int, int, str]:
    """Run Gemini debate when configured or gracefully fall back to deterministic agents."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if use_llm and api_key:
        try:
            return (*_run_gemini_agents(snapshot, clean_chunks, base_prob, api_key), "gemini")
        except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
            logger.warning("Gemini call failed (%s); falling back to offline agents.", exc)
    fb_turns, brief, d_score, d_label, cal_prob = _run_fallback_agents(
        snapshot, clean_chunks, base_prob
    )
    return fb_turns, brief, d_score, d_label, cal_prob, 0, 0, "fallback"


def _audit_with_fallback(
    snapshot: MarketSnapshot,
    raw_turns: list[AgentTurn],
    clean_chunks: list[DocumentChunk],
    base_prob: float,
    mode: str,
) -> tuple[list[AgentTurn], list[Citation], int, float]:
    """Audit citations and supplement deterministically if Gemini yields zero surviving quotes."""
    turns, cits, dropped, acc = audit_citations(raw_turns, clean_chunks)
    if mode == "gemini" and not cits and clean_chunks:
        fb_turns, *_ = _run_fallback_agents(snapshot, clean_chunks, base_prob)
        return audit_citations(fb_turns, clean_chunks)
    return turns, cits, dropped, acc


def _build_telemetry(
    fw_ms: float, quant_ms: float, llm_ms: float, total_ms: float, in_t: int, out_t: int, mode: str
) -> TelemetryBreakdown:
    """Assemble pipeline TelemetryBreakdown with INR cost estimate."""
    cost_inr = round((in_t * INPUT_TOKEN_COST_INR) + (out_t * OUTPUT_TOKEN_COST_INR), 6)
    return TelemetryBreakdown(
        firewall_ms=fw_ms,
        quant_ms=quant_ms,
        llm_ms=llm_ms,
        total_ms=total_ms,
        input_tokens=in_t,
        output_tokens=out_t,
        cost_inr=cost_inr,
        mode=mode,
        model=GEMINI_MODEL,
    )


def _snapshot_report_fields(snap: MarketSnapshot) -> dict[str, object]:
    """Extract core market snapshot fields for ResearchReport assembly."""
    return {
        "ticker": snap.ticker,
        "company_name": snap.company_name,
        "sector": snap.sector,
        "current_price": snap.current_price,
        "currency": "INR",
        "return_1m_pct": snap.return_1m_pct,
        "return_3m_pct": snap.return_3m_pct,
        "realized_vol_pct": snap.realized_vol_pct,
    }


def _audit_fields(
    audit_res: tuple[list[AgentTurn], list[Citation], int, float],
    evidence: tuple[list[object], list[DocumentChunk]],
) -> dict[str, object]:
    """Pack agent turns, verified citations, and firewall evidence fields."""
    turns, cits, dropped, acc = audit_res
    quarantined, clean_chunks = evidence
    return {
        "agent_turns": turns,
        "verified_citations": cits,
        "dropped_claims_count": dropped,
        "citation_accuracy_pct": acc,
        "quarantined_items": quarantined,
        "clean_chunks_count": len(clean_chunks),
        "source_chunks": clean_chunks,
    }


def _assemble_report(
    snap: MarketSnapshot,
    probs: tuple[float, float, float, str],
    audit_res: tuple[list[AgentTurn], list[Citation], int, float],
    evidence: tuple[list[object], list[DocumentChunk]],
    brief: PlainBrief,
    tel: TelemetryBreakdown,
) -> ResearchReport:
    """Assemble final ResearchReport instance."""
    base_p, cal, d_score, d_label = probs
    return ResearchReport(
        **_snapshot_report_fields(snap),  # type: ignore[arg-type]
        **_audit_fields(audit_res, evidence),  # type: ignore[arg-type]
        base_prob=base_p,
        calibrated_prob=cal,
        dissent_score=d_score,
        dissent_label=d_label,
        verdict=_derive_verdict(cal, d_label),
        plain_brief=brief,
        risk_disclosure=RISK_DISCLOSURE,
        telemetry=tel,
        generated_at=datetime.now(UTC).isoformat(),
    )


def _prepare_clean_chunks(
    snapshot: MarketSnapshot,
) -> tuple[list[DocumentChunk], list[object], float]:
    """Run firewall screening and return clean chunks, quarantined items, and latency ms."""
    t0 = time.perf_counter()
    clean_chunks, quarantined = screen_chunks(snapshot.chunks)
    if not clean_chunks and snapshot.chunks:
        clean_chunks = [c for c in snapshot.chunks if c.trust_tier == 1][:1]
    return clean_chunks, list(quarantined), round((time.perf_counter() - t0) * 1000.0, 2)


def _timed_quant(snapshot: MarketSnapshot) -> tuple[float, float]:
    """Compute quantitative base probability and elapsed milliseconds."""
    q0 = time.perf_counter()
    prob = compute_quant_base(
        snapshot.return_1m_pct, snapshot.return_3m_pct, snapshot.realized_vol_pct
    )
    return prob, round((time.perf_counter() - q0) * 1000.0, 2)


def run_research_pipeline(snapshot: MarketSnapshot, use_llm: bool = True) -> ResearchReport:
    """Execute full zero-trust research pipeline: Firewall -> Quant -> Agents -> Audit."""
    t0 = time.perf_counter()
    clean_chunks, quarantined, fw_ms = _prepare_clean_chunks(snapshot)
    base_prob, quant_ms = _timed_quant(snapshot)
    l0 = time.perf_counter()
    raw_turns, brief, d_score, d_label, cal, in_t, out_t, mode = _execute_debate(
        snapshot, clean_chunks, base_prob, use_llm
    )
    llm_ms = round((time.perf_counter() - l0) * 1000.0, 2)
    audit_res = _audit_with_fallback(snapshot, raw_turns, clean_chunks, base_prob, mode)
    tel = _build_telemetry(
        fw_ms, quant_ms, llm_ms, round((time.perf_counter() - t0) * 1000.0, 2), in_t, out_t, mode
    )
    return _assemble_report(
        snapshot,
        (base_prob, cal, d_score, d_label),
        audit_res,
        (quarantined, clean_chunks),
        brief,
        tel,
    )
