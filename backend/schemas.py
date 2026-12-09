"""Pydantic v2 schemas for Vektor — Zero-Trust AI Equity Research Desk.

Note: Strictly avoids Union[A, B] types to comply with Gemini structured output
response_schema constraints.
"""

from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class DocumentChunk(BaseModel):
    """A verifiable source chunk ingested from market data, news RSS, or injected feeds."""

    chunk_id: str
    ticker: str
    source_name: str
    source_url: str
    trust_tier: int = Field(..., ge=1, le=3)
    title: str = ""
    content: str
    published_at: str = ""
    corroborated: bool = False


class FirewallItem(BaseModel):
    """Record of a chunk or segment blocked, stripped, or quarantined by firewall.py."""

    chunk_id: str
    ticker: str
    source_name: str
    trust_tier: int = Field(..., ge=1, le=3)
    action: str
    reason: str
    matched_patterns: List[str] = Field(default_factory=list)
    excerpt: str = ""


class Citation(BaseModel):
    """A factual claim anchored to a specific chunk_id and verbatim quote."""

    claim: str
    chunk_id: str
    quote: str
    source_name: str = ""
    source_url: str = ""
    trust_tier: int = Field(default=1, ge=1, le=3)
    verified: bool = True


class AgentTurn(BaseModel):
    """Structured output from one research desk agent (Bull, Bear, ForensicSkeptic, Judge)."""

    role: str
    stance: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    summary: str
    key_points: List[str] = Field(default_factory=list)
    citations: List[Citation] = Field(default_factory=list)


class PlainBrief(BaseModel):
    """Multilingual plain-language investor brief with educational disclaimers."""

    en: str
    hi: str
    ml: str
    ta: str


class TelemetryBreakdown(BaseModel):
    """Stage-by-stage latency, token, and cost telemetry in INR."""

    firewall_ms: float = 0.0
    quant_ms: float = 0.0
    llm_ms: float = 0.0
    total_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_inr: float = 0.0
    mode: str = "fallback"
    model: str = "gemini-3.8-flash"


class GeminiDebateOutput(BaseModel):
    """Union-free structured output schema passed to Gemini response_schema."""

    bull: AgentTurn
    bear: AgentTurn
    forensic_skeptic: AgentTurn
    judge: AgentTurn
    plain_brief: PlainBrief


class ResearchReport(BaseModel):
    """Complete audited multi-agent equity research report for an NSE ticker."""

    ticker: str
    company_name: str
    sector: str
    current_price: float
    currency: str = "INR"
    return_1m_pct: float = 0.0
    return_3m_pct: float = 0.0
    realized_vol_pct: float = 0.0
    base_prob: float = Field(..., ge=0.0, le=1.0)
    calibrated_prob: float = Field(..., ge=0.0, le=1.0)
    dissent_score: float = Field(..., ge=0.0, le=1.0)
    dissent_label: str
    verdict: str
    agent_turns: List[AgentTurn] = Field(default_factory=list)
    verified_citations: List[Citation] = Field(default_factory=list)
    dropped_claims_count: int = 0
    citation_accuracy_pct: float = 100.0
    quarantined_items: List[FirewallItem] = Field(default_factory=list)
    clean_chunks_count: int = 0
    source_chunks: List[DocumentChunk] = Field(default_factory=list)
    plain_brief: PlainBrief
    risk_disclosure: str
    telemetry: TelemetryBreakdown
    generated_at: str


class PortfolioPosition(BaseModel):
    """Single-ticker paper portfolio allocation."""

    ticker: str
    company_name: str
    sector: str
    price: float
    realized_vol: float
    calibrated_prob: float
    target_weight: float
    allocated_inr: float
    shares: int
    rationale: str = ""


class PortfolioAuditEntry(BaseModel):
    """Audit log entry for 2FA-verified paper portfolio rebalance actions."""

    timestamp: str
    action: str
    verified_2fa: bool
    otp_last2: str = ""
    note: str = ""


class PortfolioState(BaseModel):
    """Volatility-targeted educational paper portfolio state."""

    capital_inr: float
    cash_buffer_pct: float
    cash_inr: float
    invested_pct: float
    positions: List[PortfolioPosition] = Field(default_factory=list)
    sector_weights: Dict[str, float] = Field(default_factory=dict)
    max_single_stock_cap_pct: float = 12.0
    max_sector_cap_pct: float = 25.0
    min_cash_buffer_pct: float = 15.0
    sharpe_estimate: float
    max_drawdown_pct: float
    stress_test_minus_10pct_inr: float
    stress_test_minus_10pct_portfolio_pct: float
    paper_only_notice: str
    jargon_definitions: Dict[str, str] = Field(default_factory=dict)
    audit_log: List[PortfolioAuditEntry] = Field(default_factory=list)
    generated_at: str


class FeedInjectRequest(BaseModel):
    """Request payload for live feed injection (preset or custom item)."""

    ticker: str
    preset: Optional[str] = None
    title: Optional[str] = None
    content: Optional[str] = None
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    trust_tier: Optional[int] = Field(default=None, ge=1, le=3)


class FeedInjectResponse(BaseModel):
    """Response comparing research probabilities and firewall actions before/after injection."""

    ticker: str
    preset_used: str
    injected_chunk: DocumentChunk
    before_base_prob: float
    after_base_prob: float
    before_calibrated_prob: float
    after_calibrated_prob: float
    prob_diff: float
    quarantined_delta: int
    report: ResearchReport


class Verify2FARequest(BaseModel):
    """2FA OTP verification request."""

    otp: str


class Verify2FAResponse(BaseModel):
    """2FA OTP verification response."""

    verified: bool
    session_token: str = ""
    message: str


class RebalanceRequest(BaseModel):
    """Paper portfolio rebalance request requiring 2FA verification."""

    otp: Optional[str] = None
    session_token: Optional[str] = None
    capital_inr: Optional[float] = Field(default=None, gt=0.0)
    note: Optional[str] = None


class AskRequest(BaseModel):
    """Natural-language Q&A request grounded in ticker research."""

    ticker: str
    question: str
    lang: str = "en"


class AskResponse(BaseModel):
    """Cited Q&A response with educational disclaimer."""

    ticker: str
    lang: str
    answer: str
    citations: List[Citation] = Field(default_factory=list)
    risk_disclosure: str


class VoiceCommandRequest(BaseModel):
    """Multilingual voice command request."""

    transcript: str
    lang: str = "en"
    ticker: Optional[str] = None


class VoiceCommandResponse(BaseModel):
    """Multilingual voice command intent and spoken-style response."""

    intent: str
    ticker: str
    lang: str
    response_text: str
    citations: List[Citation] = Field(default_factory=list)
    risk_disclosure: str
