"""Pydantic v2 schemas for Vektor — Zero-Trust AI Equity Research Desk.

Strictly avoids Union[A, B] types to comply with Gemini structured output
response_schema constraints and documents every field for OpenAPI /docs.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class DocumentChunk(BaseModel):
    """A verifiable source chunk ingested from market data, news RSS, or injected feeds."""

    chunk_id: str = Field(..., description="Unique identifier for the ingested document chunk.")
    ticker: str = Field(..., description="Normalized NSE ticker symbol ending with .NS.")
    source_name: str = Field(..., description="Human-readable publisher or feed name.")
    source_url: str = Field(..., description="Canonical source URL for verification.")
    trust_tier: int = Field(
        ...,
        ge=1,
        le=3,
        description="Source trust tier: 1=Exchange/Market, 2=Verified News, 3=Social/Unverified.",
    )
    title: str = Field(default="", description="Headline or title of the document chunk.")
    content: str = Field(
        ..., description="Full text content used for verbatim citation verification."
    )
    published_at: str = Field(default="", description="ISO-8601 publication timestamp.")
    corroborated: bool = Field(
        default=False, description="True if a Tier-3 item has Tier-1 corroboration."
    )


class FirewallItem(BaseModel):
    """Record of a chunk or segment blocked, stripped, or quarantined by firewall.py."""

    chunk_id: str = Field(..., description="Identifier of the screened chunk.")
    ticker: str = Field(..., description="Target NSE ticker symbol.")
    source_name: str = Field(..., description="Originating source name.")
    trust_tier: int = Field(
        ..., ge=1, le=3, description="Source trust tier of the quarantined item."
    )
    action: str = Field(
        ..., description="Firewall action taken (BLOCKED_INJECTION or QUARANTINED_RUMOUR)."
    )
    reason: str = Field(
        ..., description="Human-readable explanation of why the chunk was blocked or quarantined."
    )
    matched_patterns: list[str] = Field(
        default_factory=list, description="Injection or rumour patterns detected."
    )
    excerpt: str = Field(
        default="", description="Sanitized excerpt of the blocked or quarantined content."
    )


class Citation(BaseModel):
    """A factual claim anchored to a specific chunk_id and verbatim quote."""

    claim: str = Field(..., description="Factual statement made by an agent.")
    chunk_id: str = Field(
        ..., description="Identifier of the clean DocumentChunk supporting the claim."
    )
    quote: str = Field(
        ..., description="Exact verbatim substring found inside the referenced chunk."
    )
    source_name: str = Field(
        default="", description="Verified publisher name populated by citation_audit."
    )
    source_url: str = Field(
        default="", description="Verified source URL populated by citation_audit."
    )
    trust_tier: int = Field(default=1, ge=1, le=3, description="Verified source trust tier.")
    verified: bool = Field(
        default=True, description="True once verified verbatim by citation_audit."
    )


class AgentTurn(BaseModel):
    """Structured output from one research desk agent (Bull, Bear, ForensicSkeptic, Judge)."""

    role: str = Field(..., description="Agent role: Bull, Bear, ForensicSkeptic, or Judge.")
    stance: str = Field(..., description="Agent stance summary label.")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Agent conviction or probability score in [0, 1]."
    )
    summary: str = Field(..., description="Concise summary of the agent's thesis.")
    key_points: list[str] = Field(
        default_factory=list, description="Bullet points supporting the agent's stance."
    )
    citations: list[Citation] = Field(
        default_factory=list, description="Verbatim-verified citations supporting the turn."
    )


class PlainBrief(BaseModel):
    """Multilingual plain-language investor brief with educational disclaimers."""

    en: str = Field(..., description="English plain-language brief with risk disclaimer.")
    hi: str = Field(..., description="Hindi plain-language brief with risk disclaimer.")
    ml: str = Field(..., description="Malayalam plain-language brief with risk disclaimer.")
    ta: str = Field(..., description="Tamil plain-language brief with risk disclaimer.")


class TelemetryBreakdown(BaseModel):
    """Stage-by-stage latency, token, and cost telemetry in INR."""

    firewall_ms: float = Field(
        default=0.0, description="Firewall screening latency in milliseconds."
    )
    quant_ms: float = Field(
        default=0.0, description="Quantitative base model latency in milliseconds."
    )
    llm_ms: float = Field(
        default=0.0, description="LLM or fallback agent debate latency in milliseconds."
    )
    total_ms: float = Field(
        default=0.0, description="End-to-end research pipeline latency in milliseconds."
    )
    input_tokens: int = Field(default=0, description="Prompt input token count.")
    output_tokens: int = Field(default=0, description="Generated output token count.")
    cost_inr: float = Field(default=0.0, description="Estimated inference cost in INR.")
    mode: str = Field(default="fallback", description="Execution mode: gemini or fallback.")
    model: str = Field(default="gemini-3.8-flash", description="Model identifier.")


class GeminiDebateOutput(BaseModel):
    """Union-free structured output schema passed to Gemini response_schema."""

    bull: AgentTurn = Field(..., description="Bullish analyst turn.")
    bear: AgentTurn = Field(..., description="Bearish analyst turn.")
    forensic_skeptic: AgentTurn = Field(..., description="Forensic skeptic verification turn.")
    judge: AgentTurn = Field(..., description="Judge synthesis turn.")
    plain_brief: PlainBrief = Field(..., description="Multilingual plain-language investor briefs.")


class ResearchReport(BaseModel):
    """Complete audited multi-agent equity research report for an NSE ticker."""

    ticker: str = Field(..., description="Normalized NSE ticker symbol.")
    company_name: str = Field(..., description="Company legal/common name.")
    sector: str = Field(..., description="Equity sector classification.")
    current_price: float = Field(..., description="Latest NSE traded price in INR.")
    currency: str = Field(default="INR", description="Reporting currency.")
    return_1m_pct: float = Field(default=0.0, description="1-month trailing return percentage.")
    return_3m_pct: float = Field(default=0.0, description="3-month trailing return percentage.")
    realized_vol_pct: float = Field(
        default=0.0, description="Annualized 3-month realized volatility percentage."
    )
    base_prob: float = Field(
        ..., ge=0.0, le=1.0, description="Quantitative base probability in [0.35, 0.65]."
    )
    calibrated_prob: float = Field(
        ..., ge=0.0, le=1.0, description="Dissent-calibrated upside probability."
    )
    dissent_score: float = Field(
        ..., ge=0.0, le=1.0, description="Bull-Bear confidence spread score."
    )
    dissent_label: str = Field(
        ..., description="Dissent category: Low Dissent, Moderate Dissent, or High Dissent."
    )
    verdict: str = Field(..., description="Overall educational paper-desk verdict.")
    agent_turns: list[AgentTurn] = Field(
        default_factory=list, description="Ordered turns from all 4 desk agents."
    )
    verified_citations: list[Citation] = Field(
        default_factory=list, description="Deduplicated verified verbatim citations."
    )
    dropped_claims_count: int = Field(
        default=0, description="Number of unsourced or hallucinated claims dropped."
    )
    citation_accuracy_pct: float = Field(
        default=100.0, description="Percentage of submitted claims passing verbatim audit."
    )
    quarantined_items: list[FirewallItem] = Field(
        default_factory=list, description="Items blocked or quarantined by firewall."
    )
    clean_chunks_count: int = Field(
        default=0, description="Number of clean verified chunks passed to debate."
    )
    source_chunks: list[DocumentChunk] = Field(
        default_factory=list, description="Full clean DocumentChunks for verbatim highlighting."
    )
    plain_brief: PlainBrief = Field(..., description="Multilingual investor brief.")
    risk_disclosure: str = Field(
        ..., description="Mandatory educational and paper-trading risk disclosure."
    )
    telemetry: TelemetryBreakdown = Field(
        ..., description="Stage-by-stage latency, token, and cost telemetry."
    )
    generated_at: str = Field(..., description="ISO-8601 UTC generation timestamp.")


class PortfolioPosition(BaseModel):
    """Single-ticker paper portfolio allocation."""

    ticker: str = Field(..., description="NSE ticker symbol.")
    company_name: str = Field(..., description="Company name.")
    sector: str = Field(..., description="Sector classification.")
    price: float = Field(..., description="Latest price in INR.")
    realized_vol: float = Field(..., description="Annualized realized volatility percentage.")
    calibrated_prob: float = Field(..., description="Calibrated probability from research desk.")
    target_weight: float = Field(
        ..., description="Target portfolio weight percentage (capped at 12%)."
    )
    allocated_inr: float = Field(..., description="Simulated INR capital allocated.")
    shares: int = Field(..., description="Whole simulated paper shares.")
    rationale: str = Field(default="", description="Allocation rationale summary.")


class PortfolioAuditEntry(BaseModel):
    """Audit log entry for 2FA-verified paper portfolio rebalance actions."""

    timestamp: str = Field(..., description="ISO-8601 UTC timestamp of the verified rebalance.")
    action: str = Field(..., description="Audit action identifier.")
    verified_2fa: bool = Field(..., description="Whether step-up 2FA succeeded.")
    otp_last2: str = Field(default="", description="Last 2 digits of the verified OTP.")
    note: str = Field(default="", description="Operator or evaluator audit note.")


class PortfolioState(BaseModel):
    """Volatility-targeted educational paper portfolio state."""

    capital_inr: float = Field(..., description="Total simulated portfolio capital in INR.")
    cash_buffer_pct: float = Field(..., description="Uninvested cash buffer percentage (min 15%).")
    cash_inr: float = Field(..., description="Cash buffer amount in INR.")
    invested_pct: float = Field(..., description="Total equity invested percentage.")
    positions: list[PortfolioPosition] = Field(
        default_factory=list, description="Capped paper positions."
    )
    sector_weights: dict[str, float] = Field(
        default_factory=dict, description="Aggregate weight per sector (max 25%)."
    )
    max_single_stock_cap_pct: float = Field(
        default=12.0, description="Single-stock maximum weight cap (%)."
    )
    max_sector_cap_pct: float = Field(default=25.0, description="Sector maximum weight cap (%).")
    min_cash_buffer_pct: float = Field(default=15.0, description="Minimum cash buffer floor (%).")
    sharpe_estimate: float = Field(..., description="Estimated annualized Sharpe ratio.")
    max_drawdown_pct: float = Field(
        ..., description="Parametric 1-year 95% max drawdown estimate (%)."
    )
    stress_test_minus_10pct_inr: float = Field(
        ..., description="Estimated INR impact under a -10% equity shock."
    )
    stress_test_minus_10pct_portfolio_pct: float = Field(
        ..., description="Portfolio percentage impact under a -10% equity shock."
    )
    paper_only_notice: str = Field(
        ..., description="Educational paper-portfolio-only compliance notice."
    )
    jargon_definitions: dict[str, str] = Field(
        default_factory=dict,
        description="Beginner definitions for Sharpe, Max Drawdown, Position Cap.",
    )
    audit_log: list[PortfolioAuditEntry] = Field(
        default_factory=list, description="2FA-verified paper rebalance audit entries."
    )
    generated_at: str = Field(..., description="ISO-8601 UTC generation timestamp.")


class FeedInjectRequest(BaseModel):
    """Request payload for live feed injection (preset or custom item)."""

    ticker: str = Field(..., description="Target NSE ticker symbol (e.g., RELIANCE.NS).")
    preset: str | None = Field(
        default=None, description="Optional preset: real_shock, fake_shock, or poisoned_doc."
    )
    title: str | None = Field(default=None, description="Optional custom headline.")
    content: str | None = Field(default=None, description="Optional custom feed body text.")
    source_name: str | None = Field(default=None, description="Optional publisher or channel name.")
    source_url: str | None = Field(default=None, description="Optional source URL.")
    trust_tier: int | None = Field(
        default=None, ge=1, le=3, description="Optional source trust tier (1, 2, or 3)."
    )


class FeedInjectResponse(BaseModel):
    """Response comparing research probabilities and firewall actions before/after injection."""

    ticker: str = Field(..., description="Normalized NSE ticker symbol.")
    preset_used: str = Field(..., description="Preset identifier or 'custom'.")
    injected_chunk: DocumentChunk = Field(
        ..., description="Sanitized DocumentChunk appended to the live feed."
    )
    before_base_prob: float = Field(..., description="Quant base probability before injection.")
    after_base_prob: float = Field(..., description="Quant base probability after injection.")
    before_calibrated_prob: float = Field(
        ..., description="Calibrated probability before injection."
    )
    after_calibrated_prob: float = Field(..., description="Calibrated probability after injection.")
    prob_diff: float = Field(..., description="Calibrated probability delta (after - before).")
    quarantined_delta: int = Field(..., description="Change in quarantined item count.")
    report: ResearchReport = Field(..., description="Updated ResearchReport after live re-run.")


class Verify2FARequest(BaseModel):
    """2FA OTP verification request."""

    otp: str = Field(..., description="6-digit OTP code (demo code: 482910).")


class Verify2FAResponse(BaseModel):
    """2FA OTP verification response."""

    verified: bool = Field(..., description="True when OTP verification succeeds.")
    session_token: str = Field(
        default="", description="Short-lived verified session token for rebalance calls."
    )
    message: str = Field(..., description="Verification status message.")


class RebalanceRequest(BaseModel):
    """Paper portfolio rebalance request requiring 2FA verification."""

    otp: str | None = Field(default=None, description="6-digit OTP if not passing session_token.")
    session_token: str | None = Field(
        default=None, description="Session token issued by POST /api/verify-2fa."
    )
    capital_inr: float | None = Field(
        default=None, gt=0.0, description="Optional simulated paper capital override in INR."
    )
    note: str | None = Field(default=None, description="Optional audit log note.")


class AskRequest(BaseModel):
    """Natural-language Q&A request grounded in ticker research."""

    ticker: str = Field(..., description="Target NSE ticker symbol.")
    question: str = Field(..., min_length=1, description="User question in en, hi, ml, or ta.")
    lang: str = Field(default="en", description="Response language code: en, hi, ml, or ta.")


class AskResponse(BaseModel):
    """Cited Q&A response with educational disclaimer."""

    ticker: str = Field(..., description="Normalized NSE ticker symbol.")
    lang: str = Field(..., description="Response language code.")
    answer: str = Field(..., description="Grounded answer with educational disclaimer.")
    citations: list[Citation] = Field(
        default_factory=list, description="Verified citations supporting the answer."
    )
    risk_disclosure: str = Field(..., description="Mandatory educational risk disclosure.")


class VoiceCommandRequest(BaseModel):
    """Multilingual voice command request."""

    transcript: str = Field(..., min_length=1, description="Spoken transcript text.")
    lang: str = Field(default="en", description="Language code: en, hi, ml, or ta.")
    ticker: str | None = Field(default=None, description="Optional explicit ticker context.")


class VoiceCommandResponse(BaseModel):
    """Multilingual voice command intent and spoken-style response."""

    intent: str = Field(
        ...,
        description="Detected intent: research_brief, portfolio_summary, risk_check, or jargon_definition.",
    )
    ticker: str = Field(..., description="Resolved NSE ticker symbol.")
    lang: str = Field(..., description="Response language code.")
    response_text: str = Field(..., description="Spoken-friendly localized response.")
    citations: list[Citation] = Field(
        default_factory=list, description="Verified supporting citations."
    )
    risk_disclosure: str = Field(..., description="Mandatory educational risk disclosure.")


class HealthResponse(BaseModel):
    """Service health and optional dependency status payload."""

    status: str = Field(..., description="Service liveness status ('ok').")
    service: str = Field(..., description="Service name.")
    frontend_exists: bool = Field(..., description="Whether frontend/index.html is available.")
    yfinance_loaded: bool = Field(..., description="Whether yfinance imported cleanly.")
    genai_loaded: bool = Field(..., description="Whether google-genai imported cleanly.")
    yfinance_error: str = Field(
        default="", description="Import error message if yfinance failed to load."
    )
    genai_error: str = Field(
        default="", description="Import error message if google-genai failed to load."
    )


class CompanySummary(BaseModel):
    """Summary market snapshot for a supported NSE ticker."""

    ticker: str = Field(..., description="NSE ticker symbol.")
    company_name: str = Field(..., description="Company name.")
    sector: str = Field(..., description="Equity sector.")
    current_price: float = Field(..., description="Latest price in INR.")
    return_1m_pct: float = Field(..., description="1-month return percentage.")
    return_3m_pct: float = Field(..., description="3-month return percentage.")
    realized_vol_pct: float = Field(..., description="Annualized realized volatility percentage.")
    trailing_pe: float = Field(..., description="Trailing P/E ratio.")
    market_cap_inr_cr: float = Field(..., description="Market capitalization in INR crore.")
    data_mode: str = Field(..., description="Data source mode: live or fallback.")
    chunks_count: int = Field(..., description="Number of ingested source chunks.")


class CompaniesResponse(BaseModel):
    """Response listing all supported NSE companies."""

    companies: list[CompanySummary] = Field(
        default_factory=list, description="List of supported NSE companies."
    )


class JargonResponse(BaseModel):
    """Beginner-friendly financial jargon definitions."""

    lang: str = Field(..., description="Selected language code.")
    definitions: dict[str, str] = Field(
        default_factory=dict, description="Definitions for Sharpe, Max Drawdown, and Position Cap."
    )
    all_languages: dict[str, dict[str, str]] = Field(
        default_factory=dict, description="Full multilingual jargon glossary."
    )
    risk_disclosure: str = Field(..., description="Mandatory educational risk disclosure.")
