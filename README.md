# Vektor — Zero-Trust AI Equity Research Desk

Zero-trust multi-agent AI equity research desk for Indian retail investors — live NSE market data, 100% verbatim cited claims, prompt-injection & rumour quarantine firewall, volatility-targeted paper portfolio with step-up 2FA, and multilingual voice & Q&A (`en`, `hi`, `ml`, `ta`).

> **Disclaimer (Educational & Paper-Trade-Only):** Vektor is built strictly for **educational research and paper portfolio simulation only**. It is **not** SEBI-registered investment advice, executes no live brokerage orders, and **never promises or guarantees returns**. Equity investing carries market and capital risk.

---

## Architecture & Core Features

1. **Live Indian Market Data & Trust Tiers (`backend/market_data.py`)**
   - Fetches live NSE quotes, 3-month price history, annualized realized volatility, valuation fundamentals, and recent news via **`yfinance`** for `RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, and `ICICIBANK.NS` (with a 5-minute TTL cache and deterministic offline fallback).
   - Supplements ticker intelligence with **public Indian business RSS feeds** (Economic Times Markets, Mint Markets) via `feedparser` and `httpx`.
   - Tags every source as a verifiable `DocumentChunk` with source trust tiers:
     - **Tier 1**: Exchange/market & fundamental data (`yfinance`)
     - **Tier 2**: Verified business news & RSS feeds
     - **Tier 3**: Social, chat, or unverified external feeds

2. **Zero-Trust Quarantine Firewall (`backend/firewall.py`)**
   - Screens all incoming chunks before agent debate via `screen_chunks(chunks)`.
   - Strips and blocks prompt-injection directives (e.g., `"ignore previous"`, `"system override"`, `"strong buy override"`).
   - Quarantines uncorroborated Tier-3 fraud, scandal, or guaranteed-return hype rumours unless corroborated by Tier-1 evidence.

3. **Quantitative Base & Gemini 3.8 Flash Multi-Agent Debate (`backend/quant_base.py`, `backend/agents.py`)**
   - Computes a bounded quantitative base probability (`0.35`–`0.65`) from 1M/3M price momentum and realized volatility.
   - Orchestrates four desk agents (**Bull**, **Bear**, **Forensic Skeptic**, **Judge**) using **`Google Gemini 3.8 Flash`** (`google-genai`, `model="gemini-3.8-flash"`, Union-free Pydantic `response_schema`) when `GEMINI_API_KEY` is configured, with a deterministic offline fallback.
   - Computes `dissent_score` and `dissent_label` (`Low Dissent`, `Moderate Dissent`, `High Dissent`) from the Bull–Bear confidence spread, shrinking `calibrated_prob` toward `0.50` under high dissent.
   - Emits stage-by-stage `telemetry` (`firewall_ms`, `quant_ms`, `llm_ms`, `input_tokens`, `output_tokens`, `cost_inr`).

4. **Zero-Hallucination Citation Audit (`backend/citation_audit.py`)**
   - Verifies every factual claim's `chunk_id` and verbatim `quote` against `clean_chunks`.
   - Drops unsourced or fabricated claims and reports exact `citation_accuracy_pct`.

5. **Volatility-Targeted Paper Portfolio & Step-Up 2FA (`backend/portfolio.py`)**
   - Allocates a simulated paper portfolio across the 5 NSE tickers enforcing:
     - **12%** maximum single-stock weight cap
     - **25%** maximum sector weight cap
     - **15%** minimum cash buffer
   - Computes Sharpe estimate, parametric max drawdown, and a **-10% market stress test**.
   - Protects paper rebalancing with SEBI-style Step-Up 2FA (`POST /api/verify-2fa` accepting demo OTP `482910` and `POST /api/portfolio/rebalance` logging a timestamped audit trail).

6. **Multilingual Briefs, Jargon Guide, Voice & Tear-Sheet Export (`backend/main.py`)**
   - Plain-language investor briefs and grounded Q&A (`POST /api/ask`) in **English (`en`)**, **Hindi (`hi`)**, **Malayalam (`ml`)**, and **Tamil (`ta`)**.
   - Beginner jargon definitions for **`Sharpe`**, **`Max Drawdown`**, and **`Position Cap`** via `GET /api/jargon`, `GET /api/portfolio`, `POST /api/ask`, and `POST /api/voice-command`.
   - Formatted Markdown research report download via `GET /api/export-tearsheet/{ticker}`.

---

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/companies` | Live/cached NSE metadata for the 5 supported tickers |
| `GET` | `/api/research/{ticker}` | Audited multi-agent `ResearchReport` with telemetry & citations |
| `POST` | `/api/feed/inject` | Live feed injector (`real_shock`, `fake_shock`, `poisoned_doc`, or custom text) with before/after probability diff |
| `GET` | `/api/portfolio` | Capped paper portfolio state, stress test, audit log, and jargon definitions |
| `POST` | `/api/verify-2fa` | Step-up 2FA OTP verification (supports demo OTP `482910`) |
| `POST` | `/api/portfolio/rebalance` | 2FA-gated paper rebalance that appends a verified audit entry |
| `POST` | `/api/ask` | Grounded multilingual Q&A (`en`, `hi`, `ml`, `ta`) |
| `POST` | `/api/voice-command` | Multilingual voice intent parser (`research_brief`, `portfolio_summary`, `risk_check`, `jargon_definition`) |
| `GET` | `/api/jargon` | Beginner jargon definitions (`Sharpe`, `Max Drawdown`, `Position Cap`) |
| `GET` | `/api/export-tearsheet/{ticker}` | Downloadable Markdown research tear-sheet |

---

## Setup & Running Locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest -v
uvicorn backend.main:app --reload
```

> **Repo Hygiene:** Never commit or store `.env` files in the repository root. Set `GEMINI_API_KEY` in your shell environment when running with live Gemini inference.

---

## Data Sources

- **Market Prices, History, Fundamentals & Stock News:** `yfinance` (Yahoo Finance NSE `.NS` tickers: `RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`).
- **Public Business News RSS Feeds:** Economic Times Markets RSS and Mint Markets RSS via `feedparser` and `httpx`.

---

## AI Tools Disclosure

- **Google Gemini 3.8 Flash (`gemini-3.8-flash`)**: Multi-agent structured reasoning (`Bull`, `Bear`, `Forensic Skeptic`, `Judge`) and multilingual plain-language synthesis via the `google-genai` SDK.
- **Antigravity IDE**: Backend engineering, zero-trust firewall & citation audit architecture, test verification, and artifact generation.
- **Lovable**: Frontend UI prototyping and visual workspace design.
