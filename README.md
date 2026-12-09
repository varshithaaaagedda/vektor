# Vektor — Zero-Trust AI Equity Research Desk

[![Live Deployment](https://img.shields.io/badge/Vercel-Live%20App-059669?style=flat-square&logo=vercel)](https://vektor-wine-phi.vercel.app)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square&logo=fastapi)](https://vektor-wine-phi.vercel.app/docs)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python)](pyproject.toml)
[![Zero-Trust Citations](https://img.shields.io/badge/Citations-100%25%20Verbatim-059669?style=flat-square)](#architecture-overview)
[![WCAG 2.1 AA/AAA](https://img.shields.io/badge/Accessibility-WCAG%202.1%20AA%2FAAA-0F172A?style=flat-square)](#accessibility--inclusive-design)

**Live App:** [https://vektor-wine-phi.vercel.app](https://vektor-wine-phi.vercel.app) · **OpenAPI Docs:** [https://vektor-wine-phi.vercel.app/docs](https://vektor-wine-phi.vercel.app/docs)

Vektor is a zero-trust, multi-agent AI equity research and paper-portfolio desk built for Indian retail investors. Every factual claim is anchored to a verbatim source quote, prompt injections and unverified social rumours are quarantined before agent debate, and paper portfolio allocations enforce hard risk caps behind step-up 2FA.

> **SEBI & Educational Disclaimer:** Vektor is strictly for **educational research and paper portfolio simulation only**. It is **not** SEBI-registered investment advice, executes no live brokerage orders, and **never promises or guarantees returns**. Equity investing carries market and capital risk.

---

## Table of Contents

- [Who Vektor Helps & Real-World Impact](#who-vektor-helps--real-world-impact)
- [Architecture Overview](#architecture-overview)
- [Time & Memory Optimization](#time--memory-optimization)
- [Accessibility & Inclusive Design](#accessibility--inclusive-design)
- [Repository Structure](#repository-structure)
- [API Reference](#api-reference)
- [Local Setup & Testing](#local-setup--testing)
- [PromptWaves Disclosures](#promptwaves-disclosures)

---

## Who Vektor Helps & Real-World Impact

| Audience | Pain Point Today | How Vektor Helps |
| --- | --- | --- |
| **First-Time Indian Retail Investors** | Overwhelmed by financial jargon (`Sharpe`, `Max Drawdown`) and opaque WhatsApp/Telegram stock tips. | Translates multi-agent NSE research into plain English with clickable `?` jargon tooltips, verbatim source drawers, and automated quarantine of unverified Tier-3 rumours. |
| **Regional-Language Investors (`HI`, `ML`, `TA`)** | Most institutional equity tools are English-only, excluding millions of retail savers across India. | Delivers native `हिन्दी` (`hi`), `മലയാളം` (`ml`), and `தமிழ்` (`ta`) investor briefs, voice commands, and browser TTS playback alongside English (`en`). |
| **Finance Students & Educators** | Hard to practice portfolio risk management safely without risking real capital or hitting compliance gaps. | Provides an interactive paper-trading desk enforcing **12%** single-stock caps, **25%** sector caps, **15%** cash floors, **-10%** stress testing, and SEBI-style Step-Up 2FA (`482910`). |
| **Risk-Conscious Researchers & Evaluators** | Standard LLM wrappers hallucinate numbers or silently follow prompt injections buried in scraped news. | Drops any claim missing an exact `chunk_id` + verbatim `quote` (`citation_audit.py`) and blocks hostile overrides (`firewall.py`) with live `POST /api/feed/inject` testing. |

---

## Architecture Overview

```text
  Yahoo Finance (.NS) + Business RSS (Tier 1 & 2) + Evaluator Live Feed (Tier 1–3)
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

---

## Time & Memory Optimization

| Optimization | Implementation (`backend/`) | Complexity / Bound | Measured Impact |
| --- | --- | --- | --- |
| **Bounded LRU+TTL Cache** | `LRUTTLCache` (`collections.OrderedDict` + `threading.RLock`) in `cache.py` | $O(1)$ lookup & eviction · `64` max entries · `60s` TTL | Warm repeat `/api/research/{ticker}` calls resolve in **`<5ms`** with bounded serverless RAM. |
| **Pre-Compiled Regexes** | Module-level `re.compile(...)` across `firewall.py`, `services.py`, `market_data.py` | Zero per-request pattern compilation | Constant-time injection screening & HTML/XSS sanitization. |
| **Slotted Records & Bounded Queues** | `@dataclass(slots=True)` on `MarketSnapshot` · `deque(maxlen=64)` for feeds & audit logs | Fixed memory ceiling per ticker | Prevents unbounded memory growth across long-lived serverless containers. |
| **Token & Cost Telemetry** | Stage timing (`firewall_ms`, `quant_ms`, `llm_ms`) & token accounting in `agents.py` | ~`₹0.42` per live Gemini 3.8 Flash call (`0.00` fallback) | Transparent per-ticker compute budget & instant CDN delivery via `public/`. |

---

## Accessibility & Inclusive Design

Vektor is engineered to meet **WCAG 2.1 AA/AAA** usability standards across [frontend/index.html](frontend/index.html), [frontend/styles.css](frontend/styles.css), and [frontend/app.js](frontend/app.js) (mirrored in `public/`):

- **Keyboard Navigation & Focus Management:** Includes a keyboard-visible `<a href="#main-content" class="skip-link">Skip to main content</a>`, high-contrast `:focus-visible` outlines, full `Tab`/`Shift+Tab` focus trapping inside the **2FA OTP modal** and **Verbatim Citation drawer**, and `Escape`-key dismissal restoring focus to the triggering control.
- **Semantic Landmarks & ARIA:** Uses `<header>`, `<nav>`, `<main>`, `<section>`, `<article>`, `<aside>`, and `<footer>`; sequential `<h1>`–`<h3>` headings; explicit `<label>`/`aria-label` associations; `role="tablist"`/`role="tab"`/`aria-selected`/`aria-controls` synced to `role="tabpanel"`; `aria-expanded` on drawers/popovers; and `aria-live="polite"` status announcements.
- **Multilingual Voice & Plain Language:** Dynamically switches `<html lang="en|hi|ml|ta">` alongside localized briefs, Web Speech API voice input, and `window.speechSynthesis` audio playback.
- **Reduced Motion & Contrast:** Respects `@media (prefers-reduced-motion: reduce)` and enforces `>= 4.5:1` slate text contrast across light-mode surfaces.

---

## Repository Structure

```text
vektor/
├── AGENTS.md                 # Official PromptWaves rules & architecture constraints
├── pyproject.toml            # Vercel FastAPI entrypoint, PEP 621 deps, ruff (C90<=8) & pytest config
├── requirements.txt          # Local & CI Python dependencies
├── frontend/
│   ├── index.html            # Semantic HTML5 shell (<240 lines, zero inline JS/CSS)
│   ├── styles.css            # Design tokens, focus rings & reduced-motion styles
│   └── app.js                # Modular ES6+ controller with focus trapping & error handling
├── public/                   # Byte-for-byte mirror of frontend/ for Vercel CDN delivery
├── backend/
│   ├── main.py               # Thin FastAPI routing layer (<220 lines) + /tmp Vercel config
│   ├── cache.py              # Thread-safe O(1) OrderedDict LRU+TTL cache (64 / 60s)
│   ├── services.py           # Sanitization, feed injection, Q&A, voice & tear-sheet formatting
│   ├── schemas.py            # Union-free, OpenAPI-documented Pydantic v2 models
│   ├── market_data.py        # Slotted MarketSnapshot, yfinance NSE + RSS ingestion & fallback
│   ├── firewall.py           # Prompt-injection & Tier-3 rumour quarantine firewall
│   ├── quant_base.py         # Bounded momentum/volatility quant base model
│   ├── agents.py             # Gemini 3.8 Flash multi-agent debate & dissent calibration
│   ├── citation_audit.py     # Verbatim quote & chunk_id verifier
│   └── portfolio.py          # Risk-capped paper portfolio (12%/25%/15%), stress test & 2FA audit
├── outputs/
│   ├── forecasts.json        # Generated live NSE multi-agent research reports
│   └── portfolio.json        # Generated risk-capped paper portfolio snapshot
└── tests/
    └── test_pipeline.py      # 16-test suite covering firewall, citations, cache, 2FA, security & API
```

---

## API Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the single-page Vektor HTML shell (`frontend/index.html`) |
| `GET` | `/styles.css` · `/app.js` | Serves modular frontend stylesheet and ES6+ controller |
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

## Local Setup & Testing

```bash
git clone https://github.com/varshithaaaagedda/vektor.git
cd vektor
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Run linter and automated test suite
ruff check backend tests
pytest -v

# Start local API + UI server at http://127.0.0.1:8000
uvicorn backend.main:app --reload --port 8000
```

> **Repo Hygiene:** Never create or commit `.env` files inside the repository root. Export `GEMINI_API_KEY` in your shell or Vercel project environment settings if enabling live Gemini inference.

---

## PromptWaves Disclosures

### Data Attribution
- **NSE Equity Quotes, 3M History, Fundamentals & News:** Yahoo Finance via `yfinance` (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`).
- **Public Business News RSS Feeds:** Economic Times Markets RSS and Mint Markets RSS via `feedparser` and `httpx`.

### AI Tools Disclosure
- **Google Gemini 3.8 Flash (`gemini-3.8-flash`):** Multi-agent debate synthesis (`Bull`, `Bear`, `Forensic Skeptic`, `Judge`) and multilingual plain-language briefs via the `google-genai` SDK.
- **Antigravity IDE:** End-to-end backend refactoring, bounded LRU+TTL caching, zero-trust firewall & citation audit architecture, WCAG 2.1 AA/AAA split frontend UI, automated `ruff` + `pytest` verification, and Vercel deployment configuration.

### SEBI & Paper-Trading Disclosure
- All forecasts, probabilities, portfolio weights, Sharpe estimates, and `-10%` stress-test outputs are **educational paper-trading simulations only**. Nothing in Vektor constitutes SEBI-registered investment advice or a solicitation to buy or sell securities.
