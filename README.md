# Vektor — Zero-Trust AI Equity Research Desk

**Live Deployment:** [https://vektor-wine-phi.vercel.app](https://vektor-wine-phi.vercel.app) · **API Docs:** [https://vektor-wine-phi.vercel.app/docs](https://vektor-wine-phi.vercel.app/docs)

Vektor is a zero-trust, multi-agent AI equity research and paper-portfolio desk built for Indian retail investors. Every market claim is anchored to a verbatim source quote, hostile prompt injections and unverified rumours are quarantined before agent debate, and paper portfolio weights enforce strict institutional risk caps behind step-up 2FA.

> **SEBI & Educational Disclaimer:** Vektor is strictly for **educational research and paper portfolio simulation only**. It is **not** SEBI-registered investment advice, executes no live brokerage orders, and **never promises or guarantees returns**. Equity investing involves market and capital risk.

---

## Architecture Overview

```text
  yfinance (.NS) + Business RSS (Tier 1 & 2) + Evaluator Live Feed (Tier 1-3)
                                  │
                                  ▼
                 [1] Zero-Trust Quarantine Firewall (firewall.py)
            Blocks prompt injections · Quarantines uncorroborated Tier-3 rumours
                                  │
                                  ▼
                 [2] Quantitative Base Model (quant_base.py)
              Deterministic 1M/3M momentum + volatility prior [0.35, 0.65]
                                  │
                                  ▼
                 [3] Multi-Agent Debate Desk (agents.py)
         Bull · Bear · Forensic Skeptic · Judge (Gemini 3.8 Flash / Offline Fallback)
              Dissent-calibrated probability + Stage telemetry (ms & INR cost)
                                  │
                                  ▼
                 [4] Zero-Hallucination Citation Audit (citation_audit.py)
        Verifies chunk_id + verbatim quote · Drops unsourced claims · 100% accuracy
                                  │
                                  ▼
                 [5] Volatility-Targeted Paper Portfolio (portfolio.py)
         12% stock cap · 25% sector cap · 15% cash floor · -10% stress test · Step-Up 2FA
```

### Core Capabilities
- **Live NSE Market Data & Source Trust Tiers:** Ingests live quotes, 3-month history, realized volatility, fundamentals, and news via `yfinance` (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`) plus public Indian business RSS feeds, tagged as **Tier 1** (exchange/fundamentals), **Tier 2** (verified business news), or **Tier 3** (social/unverified feeds).
- **Zero-Trust Quarantine Firewall & Live Feed Injector:** Strips/blocks prompt-injection payloads (`"ignore previous"`, `"system override"`, `"strong buy override"`) and quarantines unverified Tier-3 fraud/hype rumours. Evaluators can inject preset shocks (`real_shock`, `fake_shock`, `poisoned_doc`) or custom text via `POST /api/feed/inject` and inspect live before/after probability diffs.
- **Dissent-Aware Gemini 3.8 Flash Debate & Telemetry:** Orchestrates `Bull`, `Bear`, `Forensic Skeptic`, and `Judge` agents using `gemini-3.8-flash` (Union-free Pydantic `response_schema`, with deterministic offline fallback), computes `dissent_score` and `dissent_label` (`Low` / `Moderate` / `High Dissent`), shrinks conviction toward `0.50` on high dissent, and tracks `firewall_ms`, `quant_ms`, `llm_ms`, token counts, and `cost_inr`.
- **100% Verbatim Citation Verification:** Every factual claim must carry a valid `chunk_id` and exact verbatim `quote` verified against `clean_chunks`; unsourced claims are dropped automatically.
- **Paper Portfolio & Step-Up 2FA:** Volatility-targeted allocation enforcing a **12%** single-stock cap, **25%** sector cap, and **15%** minimum cash buffer, with Sharpe estimate, Max Drawdown, **-10% market stress test**, and SEBI-style 6-digit OTP verification (`482910` demo OTP) logging a timestamped audit trail.
- **Multilingual Briefs, Voice, Jargon Guide & Tear-Sheet Export:** Plain-language investor briefs, grounded Q&A, Web Speech voice commands, and beginner jargon definitions (`Sharpe`, `Max Drawdown`, `Position Cap`) in **English (`en`)**, **Hindi (`hi`)**, **Malayalam (`ml`)**, and **Tamil (`ta`)**, plus downloadable Markdown research tear-sheets.

---

## Repository Structure

```text
vektor/
├── AGENTS.md                 # Official PromptWaves rules & architecture constraints
├── pyproject.toml            # Vercel FastAPI entrypoint & PEP 621 dependencies
├── requirements.txt          # Local & CI Python dependencies
├── pytest.ini                # Pytest pythonpath & test discovery config
├── frontend/
│   └── index.html            # Single-page Tailwind + vanilla JS UI served at GET /
├── backend/
│   ├── main.py               # FastAPI app, CORS, Vercel /tmp config, and API routes
│   ├── schemas.py            # Union-free Pydantic v2 models
│   ├── market_data.py        # yfinance NSE + RSS ingestion with 5m TTL cache & fallback
│   ├── firewall.py           # Prompt-injection & Tier-3 rumour quarantine firewall
│   ├── quant_base.py         # Bounded momentum/volatility quant base model
│   ├── agents.py             # Gemini 3.8 Flash multi-agent debate & dissent calibration
│   ├── citation_audit.py     # Verbatim quote & chunk_id verifier
│   └── portfolio.py          # Risk-capped paper portfolio, stress test, jargon & 2FA audit
├── outputs/
│   ├── forecasts.json        # Generated live NSE multi-agent research reports
│   └── portfolio.json        # Generated risk-capped paper portfolio snapshot
└── tests/
    └── test_pipeline.py      # End-to-end firewall, citation, cap, 2FA & API test suite
```

---

## API Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the single-page Vektor web application (`frontend/index.html`) |
| `GET` | `/api/health` | Service liveness & dependency status check |
| `GET` | `/api/companies` | Live/cached NSE metadata for all 5 supported `.NS` tickers |
| `GET` | `/api/research/{ticker}` | Full audited `ResearchReport` with citations, source chunks & telemetry |
| `POST` | `/api/feed/inject` | Live feed injector (`real_shock`, `fake_shock`, `poisoned_doc`, or custom text) |
| `GET` | `/api/portfolio` | Volatility-targeted paper portfolio, stress test, jargon & audit log |
| `POST` | `/api/verify-2fa` | Step-up 2FA verification (accepts 6-digit OTP or demo code `482910`) |
| `POST` | `/api/portfolio/rebalance` | 2FA-gated paper rebalance that appends a verified audit log entry |
| `POST` | `/api/ask` | Grounded multilingual Q&A (`en`, `hi`, `ml`, `ta`) with citations |
| `POST` | `/api/voice-command` | Multilingual voice transcript intent parser & spoken response |
| `GET` | `/api/jargon` | Beginner-friendly definitions for `Sharpe`, `Max Drawdown`, and `Position Cap` |
| `GET` | `/api/export-tearsheet/{ticker}` | Downloads formatted Markdown research tear-sheet (`vektor-{ticker}-tearsheet.md`) |

---

## Quickstart & Testing

```bash
git clone https://github.com/varshithaaaagedda/vektor.git
cd vektor
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Run automated test suite
pytest -v

# Start local API + UI server at http://127.0.0.1:8000
uvicorn backend.main:app --reload --port 8000
```

> **Repo Hygiene:** Never create or commit `.env` files inside the repository root. Export `GEMINI_API_KEY` in your shell or Vercel project environment settings if enabling live Gemini inference.

---

## PromptWaves Disclosures

### Data Sources
- **NSE Equity Quotes, 3M History, Fundamentals & Stock News:** `yfinance` (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`).
- **Public Business RSS Feeds:** Economic Times Markets RSS and Mint Markets RSS via `feedparser` and `httpx`.

### AI Tools Disclosure
- **Google Gemini 3.8 Flash (`gemini-3.8-flash`):** Multi-agent debate synthesis (`Bull`, `Bear`, `Forensic Skeptic`, `Judge`) and multilingual plain-language briefs via the `google-genai` SDK.
- **Antigravity IDE:** End-to-end backend architecture, zero-trust firewall & citation audit implementation, single-page frontend UI, automated test verification, and Vercel deployment configuration.

### Regulatory & Paper-Trading Disclosure
- All forecasts, probabilities, portfolio weights, Sharpe estimates, and `-10%` stress-test outputs are **educational paper-trading simulations only**. Nothing in Vektor constitutes SEBI-registered financial advice or a solicitation to buy or sell securities.
