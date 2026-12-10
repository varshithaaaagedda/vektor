# Vektor — Zero-Trust AI Equity Research Desk

[![Live Deployment](https://img.shields.io/badge/Vercel-Live%20App-059669?style=flat-square&logo=vercel)](https://vektor-wine-phi.vercel.app)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square&logo=fastapi)](https://vektor-wine-phi.vercel.app/docs)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python)](pyproject.toml)
[![Zero-Trust Citations](https://img.shields.io/badge/Citations-100%25%20Verbatim-059669?style=flat-square)](#approach-and-logic)
[![WCAG 2.1 AA/AAA](https://img.shields.io/badge/Accessibility-WCAG%202.1%20AA%2FAAA-0F172A?style=flat-square)](#accessibility--inclusive-design)
[![Demo Video](https://img.shields.io/badge/Demo%20Video-3%3A03%20HD%20MP4-D98A4E?style=flat-square)](https://github.com/varshithaaaagedda/vektor/blob/main/outputs/vektor_demo.mp4)

**Live Deployment:** [https://vektor-wine-phi.vercel.app](https://vektor-wine-phi.vercel.app) · **OpenAPI Docs:** [https://vektor-wine-phi.vercel.app/docs](https://vektor-wine-phi.vercel.app/docs) · **Narrated Demo Video:** [`outputs/vektor_demo.mp4`](outputs/vektor_demo.mp4) ([Watch / Download](https://github.com/varshithaaaagedda/vektor/raw/main/outputs/vektor_demo.mp4))

> **SEBI & Educational Disclaimer:** Vektor is strictly for **educational research and paper portfolio simulation only**. It is **not** SEBI-registered investment advice, executes no live brokerage orders, and **never promises or guarantees returns**. Equity investing involves market and capital risk.

---

## Table of Contents

- [Demo Video Walkthrough](#demo-video-walkthrough)
- [Chosen Vertical](#chosen-vertical)
- [Approach and Logic](#approach-and-logic)
- [How the Solution Works](#how-the-solution-works)
- [Sample Live Outputs](#sample-live-outputs)
- [Assumptions Made](#assumptions-made)
- [Who Vektor Helps & Real-World Impact](#who-vektor-helps--real-world-impact)
- [Time & Memory Optimization](#time--memory-optimization)
- [Accessibility & Inclusive Design](#accessibility--inclusive-design)
- [API Reference](#api-reference)
- [Local Setup & Testing](#local-setup--testing)
- [Data Sources & AI Tools Disclosure](#data-sources--ai-tools-disclosure)

---

## Demo Video Walkthrough

- **Video File:** [`outputs/vektor_demo.mp4`](outputs/vektor_demo.mp4) (`1920x1080` HD H.264/AAC · `3:03` duration · `4.27 MB` with synced English voiceover)
- **Direct GitHub Link:** [Watch `vektor_demo.mp4` on GitHub](https://github.com/varshithaaaagedda/vektor/blob/main/outputs/vektor_demo.mp4) · [Raw Download](https://github.com/varshithaaaagedda/vektor/raw/main/outputs/vektor_demo.mp4)

| Timestamp | Scene Highlight |
| --- | --- |
| `0:00 – 0:25` | Top bar (`Live NSE Feed`, `RELIANCE.NS`, `2FA Guard · Paper Mode`), live stage telemetry & cost popover, and non-SEBI educational disclaimer |
| `0:25 – 0:52` | Hero Reliance Industries desk, interactive 3D Bull vs. Bear Arena, orbiting citation orbs, calibrated 4W forecast, dissent, Sharpe tooltip, and firewall shield |
| `0:52 – 1:24` | Multilingual brief switching (`EN` → `HI` → `ML` → `TA`), Web Speech `Listen` playback, and Markdown `Export Tear-Sheet` download |
| `1:24 – 1:43` | Clicking citation pills to inspect Trust Tiers and green-highlighted verbatim quotes inside the right-side `Verbatim Source Verification` drawer |
| `1:43 – 2:03` | Full `4-Agent Debate Court` walkthrough (`Bull`, `Bear`, `Forensic Skeptic`, `Judge`) |
| `2:03 – 2:31` | Live Market Shock Simulator (`Poisoned Doc: Injection` & `Fake Shock: Rumour`) locking threats inside the `3D Quarantine Containment Vault` (`Diff: 0.00%`) |
| `2:31 – 3:03` | `3D Paper Portfolio Ring` (`12%` stock / `25%` sector caps, `-10%` stress test), Step-Up 2FA rebalance audit (`482910`), and grounded `Ask Vektor` bar |

---

## Chosen Vertical

**Financial Research & Retail Investor Protection (FinTech — Indian NSE Equities).**

Vektor targets Indian retail investors, finance learners, and risk-conscious researchers analyzing bellwether NSE-listed equities (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`). Rather than acting as an unverified stock-tip chatbot, Vektor enforces zero-trust source verification, anti-manipulation screening, strict paper-portfolio risk caps, and multilingual accessibility (`en`, `hi`, `ml`, `ta`).

---

## Approach and Logic

1. **Zero-Trust Quarantine Firewall (`backend/firewall.py`):**
   - Screens every `DocumentChunk` prior to agent reasoning via pre-compiled regex rules.
   - Blocks and strips prompt-injection directives (`"ignore previous"`, `"system override"`, `"strong buy override"`, delimiter/role hijacks).
   - Quarantines uncorroborated **Tier-3** social/chat rumours alleging fraud, SEBI raids, or guaranteed returns unless corroborated by **Tier-1** exchange/fundamental records.
2. **Hybrid Quantitative Base-Rate + 4-Agent Adversarial Debate (`backend/quant_base.py`, `backend/agents.py`):**
   - Anchors every analysis with a deterministic quantitative prior (`base_prob` bounded in `[0.35, 0.65]`) derived from 1M/3M NSE momentum and annualized realized volatility.
   - Orchestrates **Bull**, **Bear**, **Forensic Skeptic**, and **Judge** agents using **Google Gemini 3.8 Flash** (`gemini-3.8-flash` with Union-free Pydantic `response_schema`) and a deterministic offline fallback.
   - Computes `dissent_score` and `dissent_label` (`Low`, `Moderate`, or `High Dissent`) from the Bull–Bear confidence spread, shrinking `calibrated_prob` toward `0.50` when dissent is high.
3. **100% Verbatim Citation Verification (`backend/citation_audit.py`):**
   - Every factual claim emitted by any agent must carry a valid `chunk_id` and an exact verbatim `quote` substring present inside the verified `clean_chunks`. Unsourced or fabricated claims are automatically dropped before the `ResearchReport` is finalized.
4. **Volatility-Targeted Paper Portfolio with Step-Up 2FA (`backend/portfolio.py`):**
   - Projects inverse-volatility conviction weights onto a capped simplex enforcing **12%** max single-stock weight, **25%** max sector weight, and **15%** minimum cash buffer, with Sharpe estimate, Max Drawdown, and **-10%** market stress testing.
   - Paper rebalance actions require SEBI-style Step-Up 2FA (`POST /api/verify-2fa` + `POST /api/portfolio/rebalance`) and write a bounded audit log.

---

## How the Solution Works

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

- **Live NSE `.NS` & RSS Data Pipeline (`backend/market_data.py`):** Fetches quotes, 3-month price history, annualized volatility, fundamentals, and news via `yfinance`, supplemented by Economic Times Markets and Mint Markets RSS feeds via `feedparser` and `httpx`, tagged by Trust Tiers (`1` = Exchange/Fundamentals, `2` = Verified News/RSS, `3` = Social/Unverified).
- **Live Judge Feed Shock Injection (`POST /api/feed/inject`):** Evaluators can inject 1-click presets (`real_shock`, `fake_shock`, `poisoned_doc`) or custom text, immediately re-running the firewall, agents, and citation audit and returning before/after probability diffs (`prob_diff`) and `quarantined_delta`.
- **Multilingual Plain-Language & Voice Synthesis (`en`, `hi`, `ml`, `ta`):** Translates thesis briefs, grounded Q&A (`POST /api/ask`), beginner jargon tooltips (`Sharpe`, `Max Drawdown`, `Position Cap`), Web Speech API voice commands (`POST /api/voice-command`), and `window.speechSynthesis` audio playback across English, Hindi, Malayalam, and Tamil.
- **Time & Memory Complexity:** Warm responses resolve in `<5ms` via a thread-safe $O(1)$ bounded `OrderedDict` LRU+TTL cache (`MAX_CACHE_ENTRIES = 64`, `CACHE_TTL_SECONDS = 60`).

---

## Sample Live Outputs

Representative outputs exported from [`outputs/forecasts.json`](outputs/forecasts.json) and [`outputs/portfolio.json`](outputs/portfolio.json) using live Yahoo Finance NSE `.NS` quotes and business RSS feeds:

### 4-Week Forecast Outputs

| Ticker | Sector | Last Price (INR) | 3M Return | 3M Ann. Vol | Quant Base | Calibrated Prob | Dissent Regime | Verdict (Paper Desk) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `RELIANCE.NS` | Energy | ₹1,324.90 | +3.59% | 31.29% | 0.5019 | 0.4622 | Low Dissent | Neutral / Hold Watch |
| `TCS.NS` | Technology | ₹2,693.00 | +22.61% | 33.31% | 0.5668 | 0.5609 | High Dissent | Neutral / Hold Watch |
| `HDFCBANK.NS` | Financial Services | ₹866.50 | +26.11% | 25.28% | 0.6090 | 0.5688 | High Dissent | Neutral / Hold Watch |
| `INFY.NS` | Technology | ₹1,252.80 | +23.82% | 33.10% | 0.5649 | 0.5752 | Moderate Dissent | Neutral / Hold Watch |
| `ICICIBANK.NS` | Financial Services | ₹1,665.30 | +19.88% | 27.61% | 0.5764 | 0.5702 | Moderate Dissent | Neutral / Hold Watch |

### Risk-Capped Paper Portfolio Outputs (`₹10,00,000` Simulated Capital)

| Ticker | Sector | Target Weight (12% Cap) | Allocated (INR) | Paper Shares | Sector Cap Status (25% Max) |
| --- | --- | ---: | ---: | ---: | --- |
| `RELIANCE.NS` | Energy | 8.13% | ₹81,300 | 61 | Energy: 8.13% (<= 25%) |
| `TCS.NS` | Technology | 11.20% | ₹1,12,000 | 41 | Technology: 22.98% (<= 25%) |
| `INFY.NS` | Technology | 11.78% | ₹1,17,800 | 94 | Technology: 22.98% (<= 25%) |
| `HDFCBANK.NS` | Financial Services | 12.00% | ₹1,20,000 | 138 | Financial Services: 24.00% (<= 25%) |
| `ICICIBANK.NS` | Financial Services | 12.00% | ₹1,20,000 | 72 | Financial Services: 24.00% (<= 25%) |
| **Cash Buffer** | **INR Reserve** | **44.89%** | **₹4,48,900** | — | **Min 15% Floor Satisfied** |

- **Portfolio Risk Telemetry:** Invested `55.11%` · Estimated Sharpe `0.06` · Max Drawdown `18.94%` · `-10%` Equity Stress Test Impact: `-₹55,110` (`-5.51%` portfolio).

---

## Assumptions Made

- **Educational & Paper-Trading-Only Scope:** All forecasts, calibrated probabilities, paper portfolio weights, Sharpe estimates, and `-10%` stress-test figures are simulated for educational research only; no real-money orders are executed and no returns are promised.
- **Live Data with Deterministic Offline Fallback:** The backend prioritizes live `yfinance` `.NS` and public RSS feeds; if external APIs time out or `GEMINI_API_KEY` is unset, deterministic offline market snapshots and citation-exact fallback agents ensure uninterrupted availability.
- **Portfolio Risk Caps:** Single-stock exposure is capped at **12%**, sector exposure at **25%**, minimum cash buffer at **15%**, and stress-testing models an instantaneous **-10%** equity market drawdown (with cash insulated).
- **Step-Up 2FA Demo OTP (`482910`):** `POST /api/verify-2fa` accepts any 6-digit numeric OTP or the documented demo code `482910` so evaluators can test 2FA-gated paper rebalance auditing without external SMS/authenticator provisioning.

---

## Who Vektor Helps & Real-World Impact

| Audience | Pain Point Today | How Vektor Helps |
| --- | --- | --- |
| **First-Time Indian Retail Investors** | Overwhelmed by financial jargon (`Sharpe`, `Max Drawdown`) and unverified Telegram/WhatsApp tips. | Plain-English briefs with clickable `?` jargon definitions, Verbatim Highlight Drawer, and automatic Tier-3 rumour quarantine. |
| **Regional-Language Investors (`HI`, `ML`, `TA`)** | Institutional equity research is overwhelmingly English-only. | Native Hindi (`हिन्दी`), Malayalam (`മലയാളം`), and Tamil (`தமிழ்`) briefs, Q&A, voice commands, and audio playback. |
| **Finance Students & Educators** | Difficult to practice institutional risk budgeting without live capital risk. | Interactive paper portfolio enforcing 12% stock / 25% sector / 15% cash caps, -10% stress tests, and Markdown tear-sheet exports. |
| **Risk-Conscious Researchers & Evaluators** | Standard LLM tools hallucinate stats or fall prey to hidden prompt injections. | Drops unsourced claims (`citation_audit.py`) and blocks hostile overrides (`firewall.py`) testable live via `POST /api/feed/inject`. |

---

## Time & Memory Optimization

| Optimization | Implementation (`backend/`) | Complexity / Bound | Measured Impact |
| --- | --- | --- | --- |
| **Bounded LRU+TTL Cache** | `LRUTTLCache` (`collections.OrderedDict` + `threading.RLock`) in `cache.py` | $O(1)$ lookup & eviction · `64` max entries · `60s` TTL | Warm `/api/research/{ticker}` calls resolve in **`<5ms`** with bounded serverless RAM. |
| **Pre-Compiled Regexes** | Module-level `re.compile(...)` across `firewall.py`, `services.py`, `market_data.py` | Zero per-request pattern compilation | Constant-time injection screening & HTML/XSS sanitization. |
| **Slotted Records & Bounded Queues** | `@dataclass(slots=True)` on `MarketSnapshot` · `deque(maxlen=64)` for feeds & audit logs | Fixed memory ceiling per ticker | Prevents unbounded memory growth across serverless invocations. |
| **Stage Telemetry & Costing** | `firewall_ms`, `quant_ms`, `llm_ms`, tokens & `cost_inr` in `agents.py` | ~`₹0.42` per live Gemini 3.8 Flash call (`0.00` fallback) | Transparent compute accounting & CDN delivery via `public/`. |

---

## Accessibility & Inclusive Design

Vektor meets **WCAG 2.1 AA/AAA** standards across [frontend/index.html](frontend/index.html), [frontend/styles.css](frontend/styles.css), and [frontend/app.js](frontend/app.js) (mirrored in `public/`):

- **Keyboard Navigation & Focus Trapping:** Keyboard-visible `<a href="#main-content" class="skip-link">Skip to main content</a>`, high-contrast `:focus-visible` outlines, full `Tab`/`Shift+Tab` focus trapping inside the **2FA OTP modal** and **Verbatim Citation drawer**, and `Escape` dismissal restoring focus.
- **Semantic Landmarks & ARIA:** Semantic `<header>`, `<nav>`, `<main>`, `<section>`, `<article>`, `<aside>`, and `<footer>`; sequential `<h1>`–`<h3>` headings; explicit `<label>`/`aria-label` associations; `role="tablist"`/`role="tab"`/`aria-selected`/`aria-controls` paired with `role="tabpanel"`; `aria-expanded` toggles; and `aria-live="polite"` announcements.
- **Dynamic Language & Reduced Motion:** Updates `<html lang="en|hi|ml|ta">` dynamically, honors `@media (prefers-reduced-motion: reduce)`, and maintains `>= 4.5:1` slate text contrast.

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

## Data Sources & AI Tools Disclosure

### Data Sources
- **NSE Equity Quotes, 3M History, Fundamentals & News:** Yahoo Finance via `yfinance` (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`).
- **Public Business News RSS Feeds:** Economic Times Markets RSS and Mint Markets RSS via `feedparser` and `httpx`.

### AI Tools Disclosure
- **Google Gemini 3.8 Flash (`gemini-3.8-flash`):** Multi-agent debate synthesis (`Bull`, `Bear`, `Forensic Skeptic`, `Judge`) and multilingual plain-language briefs via the `google-genai` SDK.
- **Antigravity IDE:** End-to-end backend modularization, bounded $O(1)$ LRU+TTL caching, zero-trust firewall & citation audit architecture, WCAG 2.1 AA/AAA split frontend UI, automated `ruff` + `pytest` verification, and Vercel deployment configuration.
