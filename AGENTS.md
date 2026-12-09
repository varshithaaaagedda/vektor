# Vektor — Project Rules & Architecture

## Official PromptWaves Rules
1. **Live Indian Market Data:** Fetch live NSE data via `yfinance` (`.NS` tickers: `RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`) plus public business RSS feeds. Cite every data source.
2. **Live Feed Injection:** Evaluators must be able to add a new item to any ticker's feed and re-run analysis live (`POST /api/feed/inject`).
3. **Zero-Hallucination Citations:** Every factual claim must carry `chunk_id` and a verbatim `quote` verified against fetched chunks. Unsourced claims are dropped.
4. **Manipulation Resistance:** Screen all feed items through `firewall.py` to strip prompt injections and quarantine unverified Tier-3 rumours before agents debate.
5. **Guardrails:** Educational research and paper portfolio only. Include risk disclosures; never promise returns.
6. **Gemini Structured Output Rule:** When using `google-genai` (`gemini-3.8-flash`) with `response_schema`, avoid `Union` types (use `Optional[...]` or separate fields).
7. **Repo Hygiene:** Do not create `.env` files inside the repository root.
