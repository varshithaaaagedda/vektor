/**
 * Vektor — Zero-Trust AI Equity Research Desk Frontend Controller
 * Modular ES6+ controller with WCAG 2.1 AA/AAA keyboard & focus management.
 */

const state = {
  ticker: 'RELIANCE.NS',
  lang: 'en',
  report: null,
  portfolio: null,
  jargon: {
    Sharpe: 'Sharpe Ratio measures return earned per unit of volatility risk above a safe rate.',
    'Max Drawdown': 'Max Drawdown is the largest peak-to-trough drop during a downturn.',
    'Position Cap': 'Position Cap limits a single stock to 12% and sector to 25%.',
  },
  sessionToken: '',
  speaking: false,
  lastFocusedEl: null,
};

const LANG_LOCALE = { en: 'en-IN', hi: 'hi-IN', ml: 'ml-IN', ta: 'ta-IN' };
const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

async function apiFetch(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    let message = `HTTP ${resp.status}`;
    try {
      const err = await resp.json();
      if (err && err.detail) message = err.detail;
    } catch (_) {
      // Preserve fallback HTTP status message when response body is non-JSON
    }
    throw new Error(message);
  }
  return resp;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatInr(num) {
  return `₹${Number(num || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
}

function showBanner(message, tone = 'info') {
  const banner = document.getElementById('statusBanner');
  const styles =
    tone === 'error'
      ? 'bg-rose-50 border-rose-200 text-rose-800'
      : 'bg-emerald-50 border-emerald-200 text-emerald-900';

  banner.className = `rounded-xl border px-4 py-2.5 text-xs flex items-center justify-between ${styles}`;
  banner.replaceChildren();

  const textSpan = document.createElement('span');
  textSpan.textContent = message;

  const dismissBtn = document.createElement('button');
  dismissBtn.type = 'button';
  dismissBtn.className = 'font-mono ml-3 px-1';
  dismissBtn.setAttribute('aria-label', 'Dismiss notice');
  dismissBtn.textContent = '×';
  dismissBtn.addEventListener('click', () => banner.classList.add('hidden'));

  banner.append(textSpan, dismissBtn);
  banner.classList.remove('hidden');
}

/** Trap Tab focus within an open modal/drawer dialog for keyboard accessibility. */
function handleFocusTrap(container, event) {
  if (event.key !== 'Tab') return;
  const focusables = Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
    el => el.offsetParent !== null
  );
  if (!focusables.length) return;
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

function openCitationDrawer(cit) {
  if (!cit) return;
  state.lastFocusedEl = document.activeElement;
  const chunks = (state.report && state.report.source_chunks) || [];
  const chunk = chunks.find(c => c.chunk_id === cit.chunk_id);
  const rawBody = chunk ? `${chunk.title ? `${chunk.title}. ` : ''}${chunk.content}` : cit.quote;

  const tier = cit.trust_tier || (chunk && chunk.trust_tier) || 1;
  const tierLabels = {
    1: 'Trust Tier 1 · Exchange / Fundamentals',
    2: 'Trust Tier 2 · Verified News / RSS',
    3: 'Trust Tier 3 · Unverified / Social Feed',
  };
  const tierColors = {
    1: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    2: 'bg-sky-50 text-sky-900 border-sky-200',
    3: 'bg-amber-50 text-amber-900 border-amber-200',
  };

  document.getElementById('drawerChunkId').textContent = cit.chunk_id || 'verified-chunk';
  const badge = document.getElementById('drawerTierBadge');
  badge.textContent = tierLabels[tier] || `Trust Tier ${tier}`;
  badge.className = `px-2.5 py-0.5 rounded-full font-medium border ${tierColors[tier] || tierColors[1]}`;

  document.getElementById('drawerSourceName').textContent =
    cit.source_name || (chunk && chunk.source_name) || 'Verified Source';
  document.getElementById('drawerClaim').textContent = cit.claim || '';

  const urlEl = document.getElementById('drawerSourceUrl');
  const url = cit.source_url || (chunk && chunk.source_url) || '#';
  urlEl.href = url;
  urlEl.classList.toggle('hidden', !url || url === '#');

  const escapedBody = escapeHtml(rawBody);
  const escapedQuote = escapeHtml(cit.quote || '');
  let highlighted = escapedBody;
  if (escapedQuote && escapedBody.includes(escapedQuote)) {
    highlighted = escapedBody.replace(
      escapedQuote,
      `<mark class="bg-emerald-100 text-emerald-950 px-1 py-0.5 rounded border-b-2 border-emerald-600 font-medium">${escapedQuote}</mark>`
    );
  } else if (escapedQuote) {
    highlighted = `<mark class="bg-emerald-100 text-emerald-950 px-1 py-0.5 rounded border-b-2 border-emerald-600 font-medium">${escapedQuote}</mark>`;
  }
  document.getElementById('drawerFullText').innerHTML = highlighted;

  document.getElementById('drawerBackdrop').classList.remove('hidden');
  document.getElementById('citationDrawer').classList.remove('hidden');
  document.getElementById('closeDrawerBtn').focus();
}

function closeCitationDrawer() {
  document.getElementById('drawerBackdrop').classList.add('hidden');
  document.getElementById('citationDrawer').classList.add('hidden');
  if (state.lastFocusedEl && typeof state.lastFocusedEl.focus === 'function') {
    state.lastFocusedEl.focus();
  }
}

function openOtpModal() {
  state.lastFocusedEl = document.activeElement;
  document.getElementById('otpError').classList.add('hidden');
  document.getElementById('otpModal').classList.remove('hidden');
  document.getElementById('open2faBtn').setAttribute('aria-expanded', 'true');
  document.getElementById('otpInput').focus();
}

function closeOtpModal() {
  document.getElementById('otpModal').classList.add('hidden');
  document.getElementById('open2faBtn').setAttribute('aria-expanded', 'false');
  if (state.lastFocusedEl && typeof state.lastFocusedEl.focus === 'function') {
    state.lastFocusedEl.focus();
  }
}

function makeCitationCircle(cit, idx) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = String(idx + 1);
  btn.setAttribute('aria-label', `Inspect verified citation ${idx + 1}: ${cit.source_name || cit.chunk_id}`);
  btn.title = `${cit.source_name || cit.chunk_id}: ${cit.quote}`;
  btn.className =
    'inline-flex items-center justify-center w-5 h-5 rounded-full text-[11px] font-mono font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200 hover:bg-emerald-700 hover:text-white transition';
  btn.addEventListener('click', () => openCitationDrawer(cit));
  return btn;
}

function renderBriefText() {
  if (!state.report || !state.report.plain_brief) return;
  const brief = state.report.plain_brief[state.lang] || state.report.plain_brief.en;
  document.getElementById('heroBrief').textContent = brief;
}

function renderDebate(report) {
  const container = document.getElementById('debateCards');
  container.replaceChildren();
  const roleAccent = {
    Bull: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    Bear: 'bg-rose-50 text-rose-800 border-rose-200',
    ForensicSkeptic: 'bg-amber-50 text-amber-900 border-amber-200',
    Judge: 'bg-slate-900 text-white border-slate-900',
  };
  const barColor = {
    Bull: 'bg-emerald-600',
    Bear: 'bg-rose-600',
    ForensicSkeptic: 'bg-amber-600',
    Judge: 'bg-slate-900',
  };

  (report.agent_turns || []).forEach(turn => {
    const card = document.createElement('article');
    card.className = 'bg-white border border-gray-200 rounded-2xl p-4 sm:p-5 space-y-3';
    const confPct = Math.round(Number(turn.confidence || 0) * 100);
    const roleDisplay = turn.role === 'ForensicSkeptic' ? 'Forensic Skeptic' : turn.role;

    card.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <h3 class="px-2.5 py-0.5 rounded-full text-xs font-semibold border ${roleAccent[turn.role] || 'bg-gray-100 text-slate-800 border-gray-200'}">
            ${escapeHtml(roleDisplay)}
          </h3>
          <span class="text-xs text-slate-600 font-medium">${escapeHtml(turn.stance)}</span>
        </div>
        <div class="flex items-center gap-2.5 min-w-[140px]">
          <div class="w-24 h-1.5 bg-gray-100 rounded-full overflow-hidden" aria-hidden="true">
            <div class="h-full ${barColor[turn.role] || 'bg-slate-800'}" style="width: ${confPct}%"></div>
          </div>
          <span class="text-xs font-mono font-semibold text-slate-800 tabular-nums">${confPct}%</span>
        </div>
      </div>
      <p class="text-xs sm:text-sm text-slate-800 leading-relaxed">${escapeHtml(turn.summary)}</p>
      <ul class="space-y-1 text-xs text-slate-700 list-disc pl-4">
        ${(turn.key_points || []).map(pt => `<li>${escapeHtml(pt)}</li>`).join('')}
      </ul>
      <div class="pt-1 flex items-center gap-1.5 flex-wrap">
        <span class="text-[11px] text-slate-600 mr-1">Verified Citations:</span>
      </div>
    `;

    const citRow = card.querySelector('div:last-child');
    if (turn.citations && turn.citations.length) {
      turn.citations.forEach((cit, idx) => citRow.appendChild(makeCitationCircle(cit, idx)));
    } else {
      const none = document.createElement('span');
      none.className = 'text-[11px] text-slate-600 italic';
      none.textContent = 'No surviving citations';
      citRow.appendChild(none);
    }
    container.appendChild(card);
  });
}

function renderQuarantineVault(report) {
  const items = report.quarantined_items || [];
  document.getElementById('vaultCountBadge').textContent = `${items.length} item${items.length === 1 ? '' : 's'}`;
  const vault = document.getElementById('quarantineVault');
  if (!items.length) {
    vault.innerHTML =
      '<div class="text-slate-600 py-2">All active feed chunks passed zero-trust firewall screening. Inject a Fake Shock or Poisoned Doc above to test live quarantine.</div>';
    return;
  }
  vault.innerHTML = items
    .slice()
    .reverse()
    .map(
      item => `
      <div class="rounded-xl border border-rose-200 bg-rose-50/60 p-3.5 space-y-1.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-rose-700 text-white">${escapeHtml(item.action)}</span>
            <span class="font-mono text-slate-800">${escapeHtml(item.chunk_id)}</span>
            <span class="text-slate-600">Tier ${item.trust_tier} · ${escapeHtml(item.source_name)}</span>
          </div>
          <span class="text-[11px] font-mono text-rose-800">${escapeHtml((item.matched_patterns || []).join(', '))}</span>
        </div>
        <p class="text-rose-900 font-medium">${escapeHtml(item.reason)}</p>
        <p class="text-slate-700 font-mono text-[11px] bg-white/90 rounded p-2 border border-rose-100">${escapeHtml(item.excerpt)}</p>
      </div>`
    )
    .join('');
}

function renderResearch(report) {
  state.report = report;
  document.getElementById('injectTickerTag').textContent = report.ticker;

  const tel = report.telemetry || {};
  const totalSec = (Number(tel.total_ms || 0) / 1000).toFixed(2);
  const costNum = Number(tel.cost_inr || 0);
  document.getElementById('telemetryPillText').textContent = `₹${costNum.toFixed(2)} · ${totalSec}s`;
  document.getElementById('telemetryModeBadge').textContent =
    tel.mode === 'gemini' ? 'gemini-3.8-flash' : 'offline fallback';
  document.getElementById('telFirewall').textContent = `${Number(tel.firewall_ms || 0).toFixed(1)} ms · ₹0.00`;
  document.getElementById('telQuant').textContent = `${Number(tel.quant_ms || 0).toFixed(1)} ms · ₹0.00`;
  document.getElementById('telLlm').textContent = `${Number(tel.llm_ms || 0).toFixed(1)} ms · ₹${costNum.toFixed(4)}`;
  document.getElementById('telTokens').textContent = `Tokens: ${tel.input_tokens || 0} in / ${tel.output_tokens || 0} out`;
  document.getElementById('telTotal').textContent = `Total: ${Number(tel.total_ms || 0).toFixed(1)} ms`;

  document.getElementById('citationBadge').textContent =
    `${Number(report.citation_accuracy_pct || 100).toFixed(0)}% Citations Verified (${(report.verified_citations || []).length})`;

  document.getElementById('heroCompany').textContent = report.company_name;
  document.getElementById('heroSector').textContent = report.sector;
  document.getElementById('heroPrice').textContent = formatInr(report.current_price);

  const ret1m = Number(report.return_1m_pct || 0);
  const ret3m = Number(report.return_3m_pct || 0);
  const chgEl = document.getElementById('heroChange');
  chgEl.textContent = `1M ${ret1m >= 0 ? '+' : ''}${ret1m.toFixed(2)}% · 3M ${ret3m >= 0 ? '+' : ''}${ret3m.toFixed(2)}%`;
  chgEl.className = `text-xs font-mono font-medium px-2 py-0.5 rounded-md border ${
    ret3m >= 0 ? 'bg-emerald-50 text-emerald-800 border-emerald-200' : 'bg-rose-50 text-rose-800 border-rose-200'
  }`;
  document.getElementById('heroVol').textContent = `3M Vol: ${Number(report.realized_vol_pct || 0).toFixed(2)}%`;
  document.getElementById('heroVerdict').textContent = report.verdict;
  document.getElementById('heroProbCompare').textContent =
    `Quant Base: ${Math.round(report.base_prob * 100)}% · Calibrated: ${Math.round(report.calibrated_prob * 100)}%`;

  const pillWrap = document.getElementById('heroCitationPills');
  pillWrap.replaceChildren();
  (report.verified_citations || []).slice(0, 5).forEach((cit, idx) => {
    pillWrap.appendChild(makeCitationCircle(cit, idx));
  });

  renderBriefText();

  const calPct = Math.round(report.calibrated_prob * 100);
  const bias = calPct >= 58 ? 'Outperform' : calPct <= 43 ? 'Underperform' : 'Neutral';
  document.getElementById('statForecast').textContent = `${calPct}% ${bias}`;
  document.getElementById('statDissent').textContent = report.dissent_label;
  document.getElementById('statDissentSub').textContent = `Spread: ${Number(report.dissent_score || 0).toFixed(2)}`;

  const threats = (report.quarantined_items || []).length;
  const threatsEl = document.getElementById('statThreats');
  threatsEl.textContent = `${threats} Quarantined`;
  threatsEl.className = `mt-1.5 text-base font-mono font-semibold tabular-nums ${threats > 0 ? 'text-rose-700' : 'text-slate-900'}`;
  document.getElementById('statCleanChunks').textContent = `${report.clean_chunks_count} verified chunks`;

  renderDebate(report);
  renderQuarantineVault(report);
  pulseSignalCore('emerald');
}

function renderPortfolio(port) {
  state.portfolio = port;
  if (port.jargon_definitions) {
    state.jargon = { ...state.jargon, ...port.jargon_definitions };
  }

  document.getElementById('statSharpe').textContent = Number(port.sharpe_estimate || 0).toFixed(2);
  document.getElementById('statSharpeSub').textContent = `Max DD: ${Number(port.max_drawdown_pct || 0).toFixed(1)}%`;
  document.getElementById('portCapital').textContent = formatInr(port.capital_inr);
  document.getElementById('portCash').textContent = `Cash Buffer: ${Number(port.cash_buffer_pct || 0).toFixed(1)}% (${formatInr(port.cash_inr)})`;
  document.getElementById('portSharpeDd').textContent = `${Number(port.sharpe_estimate || 0).toFixed(2)} / ${Number(port.max_drawdown_pct || 0).toFixed(1)}%`;
  document.getElementById('portStress').textContent = formatInr(port.stress_test_minus_10pct_inr);
  document.getElementById('portStressPct').textContent = `(${Number(port.stress_test_minus_10pct_portfolio_pct || 0).toFixed(2)}% portfolio)`;

  const sectorText = Object.entries(port.sector_weights || {})
    .map(([sec, w]) => `${sec}: ${Number(w).toFixed(1)}%`)
    .join(' · ');
  document.getElementById('portSectorSummary').textContent = `Sector Exposure (25% Cap): ${sectorText}`;

  const tbody = document.getElementById('portfolioRows');
  tbody.replaceChildren();
  (port.positions || []).forEach(pos => {
    const capRatio = Math.min(100, (Number(pos.target_weight || 0) / 12.0) * 100);
    const tr = document.createElement('tr');
    tr.className = 'hover:bg-gray-50/70';
    tr.innerHTML = `
      <td class="py-2.5 px-4">
        <div class="font-mono font-semibold text-slate-900">${escapeHtml(pos.ticker)}</div>
        <div class="text-[11px] text-slate-600 truncate max-w-[160px]">${escapeHtml(pos.company_name)}</div>
      </td>
      <td class="py-2.5 px-3 text-slate-700">${escapeHtml(pos.sector)}</td>
      <td class="py-2.5 px-3 text-right font-mono text-slate-800">${formatInr(pos.price)}</td>
      <td class="py-2.5 px-3 text-right font-mono text-slate-700">${Number(pos.realized_vol || 0).toFixed(1)}%</td>
      <td class="py-2.5 px-3">
        <div class="flex items-center gap-2">
          <div class="w-16 h-1.5 bg-gray-100 rounded-full overflow-hidden" aria-hidden="true">
            <div class="h-full bg-emerald-600" style="width: ${capRatio}%"></div>
          </div>
          <span class="font-mono font-medium text-slate-900">${Number(pos.target_weight || 0).toFixed(2)}%</span>
        </div>
      </td>
      <td class="py-2.5 px-3 text-right font-mono text-slate-800">${formatInr(pos.allocated_inr)}</td>
      <td class="py-2.5 px-4 text-right font-mono font-medium text-slate-900">${pos.shares}</td>
    `;
    tbody.appendChild(tr);
  });

  const auditEl = document.getElementById('auditLogList');
  if (port.audit_log && port.audit_log.length) {
    auditEl.innerHTML = port.audit_log
      .slice()
      .reverse()
      .map(
        entry => `
        <div class="flex flex-wrap items-center justify-between gap-2 bg-white border border-gray-200 rounded-lg px-3 py-2">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">2FA Verified</span>
            <span class="font-mono font-medium text-slate-900">${escapeHtml(entry.action)}</span>
            <span class="text-slate-700">${escapeHtml(entry.note)}</span>
          </div>
          <span class="font-mono text-[11px] text-slate-600">${escapeHtml(entry.timestamp)}</span>
        </div>`
      )
      .join('');
  } else {
    auditEl.textContent = 'No paper rebalances recorded yet in this session.';
  }
}

async function loadCompanies() {
  try {
    const resp = await apiFetch('/api/companies');
    const data = await resp.json();
    const select = document.getElementById('tickerSelect');
    if (data.companies && data.companies.length) {
      select.innerHTML = data.companies
        .map(c => `<option value="${escapeHtml(c.ticker)}">${escapeHtml(c.ticker)} — ${escapeHtml(c.company_name.split(' ')[0])}</option>`)
        .join('');
      select.value = state.ticker;
    }
  } catch (err) {
    showBanner(`Using default ticker list (${err.message})`, 'error');
  }
}

async function loadResearch(ticker) {
  try {
    const resp = await apiFetch(`/api/research/${encodeURIComponent(ticker)}`);
    renderResearch(await resp.json());
  } catch (err) {
    showBanner(`Could not load live research for ${ticker}: ${err.message}`, 'error');
  }
}

async function loadPortfolio() {
  try {
    const resp = await apiFetch('/api/portfolio');
    renderPortfolio(await resp.json());
  } catch (err) {
    showBanner(`Could not load paper portfolio: ${err.message}`, 'error');
  }
}

async function loadJargon(lang) {
  try {
    const resp = await apiFetch(`/api/jargon?lang=${encodeURIComponent(lang)}`);
    const data = await resp.json();
    if (data.definitions) state.jargon = data.definitions;
  } catch (_) {
    // Keep previously loaded jargon dictionary on transient errors
  }
}

async function runFeedInjection(payload) {
  try {
    const resp = await apiFetch('/api/feed/inject', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const res = await resp.json();
    renderResearch(res.report);
    await loadPortfolio();

    const diffPct = (Number(res.prob_diff || 0) * 100).toFixed(2);
    const sign = Number(res.prob_diff) > 0 ? '+' : '';
    const neutralized = res.quarantined_delta > 0;
    pulseSignalCore(neutralized ? 'rose' : 'emerald');
    const diffEl = document.getElementById('injectDiffCard');
    diffEl.classList.remove('hidden');
    diffEl.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span class="font-semibold text-slate-900">Live Injection Result (${escapeHtml(res.preset_used)})</span>
        <span class="px-2 py-0.5 rounded-full font-mono text-[11px] ${
          neutralized ? 'bg-rose-50 text-rose-800 border border-rose-200' : 'bg-emerald-50 text-emerald-800 border border-emerald-200'
        }">
          ${neutralized ? `Blocked / Quarantined (+${res.quarantined_delta})` : 'Passed Firewall (Verified)'}
        </span>
      </div>
      <div class="text-slate-700 font-mono">
        Calibrated Prob: ${Math.round(res.before_calibrated_prob * 100)}% &rarr; ${Math.round(res.after_calibrated_prob * 100)}%
        (Diff: <strong>${sign}${diffPct}%</strong>)
      </div>
    `;
  } catch (err) {
    showBanner(`Feed injection failed: ${err.message}`, 'error');
  }
}

function showAskCard(title, text, citations, disclosure) {
  document.getElementById('askAnswerTitle').textContent = title;
  document.getElementById('askAnswerText').textContent = text;
  document.getElementById('askDisclosure').textContent = disclosure || '';
  const citWrap = document.getElementById('askCitations');
  citWrap.replaceChildren();
  (citations || []).forEach((cit, idx) => citWrap.appendChild(makeCitationCircle(cit, idx)));
  document.getElementById('askAnswerCard').classList.remove('hidden');
}

function bindEventHandlers() {
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const tab = btn.dataset.tab;
      document.querySelectorAll('.tab-btn').forEach(b => {
        const active = b.dataset.tab === tab;
        b.setAttribute('aria-selected', active ? 'true' : 'false');
        b.className = `tab-btn px-4 py-2.5 text-xs sm:text-sm font-medium border-b-2 -mb-px transition ${
          active ? 'border-slate-900 text-slate-900' : 'border-transparent text-slate-600 hover:text-slate-900'
        }`;
      });
      ['debate', 'portfolio', 'firewall'].forEach(panel => {
        document.getElementById(`panel-${panel}`).classList.toggle('hidden', panel !== tab);
      });
    });
  });

  document.getElementById('tickerSelect').addEventListener('change', async event => {
    state.ticker = event.target.value;
    document.getElementById('injectDiffCard').classList.add('hidden');
    await loadResearch(state.ticker);
  });

  const telPill = document.getElementById('telemetryPill');
  const telPop = document.getElementById('telemetryPopover');
  telPill.addEventListener('click', event => {
    event.stopPropagation();
    const willOpen = telPop.classList.contains('hidden');
    telPop.classList.toggle('hidden');
    telPill.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
  });
  document.addEventListener('click', event => {
    if (!telPop.contains(event.target) && event.target !== telPill && !telPill.contains(event.target)) {
      telPop.classList.add('hidden');
      telPill.setAttribute('aria-expanded', 'false');
    }
  });

  document.querySelectorAll('.lang-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      state.lang = btn.dataset.lang;
      document.documentElement.lang = state.lang;
      document.querySelectorAll('.lang-btn').forEach(b => {
        const active = b.dataset.lang === state.lang;
        b.setAttribute('aria-pressed', active ? 'true' : 'false');
        b.className = `lang-btn px-2 py-1 rounded-md font-medium ${
          active ? 'bg-slate-900 text-white' : 'text-slate-700 hover:text-slate-900'
        }`;
      });
      renderBriefText();
      await loadJargon(state.lang);
    });
  });

  document.querySelectorAll('.jargon-trigger').forEach(btn => {
    btn.addEventListener('click', () => {
      const term = btn.dataset.jargon;
      document.getElementById('jargonTitle').textContent = term;
      document.getElementById('jargonBody').textContent = state.jargon[term] || '';
      document.getElementById('jargonBox').classList.remove('hidden');
      btn.setAttribute('aria-expanded', 'true');
    });
  });
  document.getElementById('closeJargon').addEventListener('click', () => {
    document.getElementById('jargonBox').classList.add('hidden');
    document.querySelectorAll('.jargon-trigger').forEach(b => b.setAttribute('aria-expanded', 'false'));
  });

  document.getElementById('listenBtn').addEventListener('click', () => {
    if (!('speechSynthesis' in window)) {
      showBanner('Browser text-to-speech is unavailable in this environment.', 'error');
      return;
    }
    const btn = document.getElementById('listenBtn');
    const label = document.getElementById('listenBtnText');
    if (state.speaking) {
      window.speechSynthesis.cancel();
      state.speaking = false;
      btn.setAttribute('aria-pressed', 'false');
      label.textContent = 'Listen';
      return;
    }
    const utter = new SpeechSynthesisUtterance(document.getElementById('heroBrief').textContent);
    utter.lang = LANG_LOCALE[state.lang] || 'en-IN';
    utter.onend = utter.onerror = () => {
      state.speaking = false;
      btn.setAttribute('aria-pressed', 'false');
      label.textContent = 'Listen';
    };
    state.speaking = true;
    btn.setAttribute('aria-pressed', 'true');
    label.textContent = 'Stop';
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utter);
  });

  document.getElementById('exportBtn').addEventListener('click', () => {
    window.location.href = `/api/export-tearsheet/${encodeURIComponent(state.ticker)}`;
  });

  document.getElementById('closeDrawerBtn').addEventListener('click', closeCitationDrawer);
  document.getElementById('drawerBackdrop').addEventListener('click', closeCitationDrawer);
  document.getElementById('open2faBtn').addEventListener('click', openOtpModal);
  document.getElementById('closeOtpModal').addEventListener('click', closeOtpModal);
  document.getElementById('cancelOtpBtn').addEventListener('click', closeOtpModal);
  document.getElementById('fillDemoOtpBtn').addEventListener('click', () => {
    document.getElementById('otpInput').value = '482910';
  });

  const drawer = document.getElementById('citationDrawer');
  const otpModal = document.getElementById('otpModal');
  document.addEventListener('keydown', event => {
    if (!drawer.classList.contains('hidden')) {
      if (event.key === 'Escape') closeCitationDrawer();
      else handleFocusTrap(drawer, event);
    } else if (!otpModal.classList.contains('hidden')) {
      if (event.key === 'Escape') closeOtpModal();
      else handleFocusTrap(otpModal, event);
    } else if (event.key === 'Escape' && !telPop.classList.contains('hidden')) {
      telPop.classList.add('hidden');
      telPill.setAttribute('aria-expanded', 'false');
    }
  });

  document.getElementById('confirmOtpBtn').addEventListener('click', async () => {
    const otp = document.getElementById('otpInput').value.trim();
    const note = document.getElementById('rebalanceNoteInput').value.trim();
    const errEl = document.getElementById('otpError');
    errEl.classList.add('hidden');
    try {
      const vResp = await apiFetch('/api/verify-2fa', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ otp }),
      });
      state.sessionToken = (await vResp.json()).session_token;
      const rResp = await apiFetch('/api/portfolio/rebalance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_token: state.sessionToken,
          note: note || '2FA-verified paper portfolio rebalance via Vektor Desk',
        }),
      });
      renderPortfolio(await rResp.json());
      document.getElementById('guardPillText').textContent = '2FA Verified · Paper Mode';
      closeOtpModal();
      showBanner('Step-up 2FA verified and paper portfolio rebalance logged.');
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove('hidden');
    }
  });

  document.querySelectorAll('.preset-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const preset = btn.dataset.preset;
      if (preset === 'real_shock_rbi') {
        runFeedInjection({
          ticker: state.ticker,
          preset: 'real_shock',
          title: 'Verified RBI Policy Update: +50bps Repo Rate Shock & Credit Resilience',
          content: `Reserve Bank of India +50bps rate hike filing highlights resilient credit demand, margin expansion, and verified enterprise order win beat for ${state.ticker}.`,
          source_name: 'RBI / NSE Corporate Filings',
          trust_tier: 2,
        });
      } else {
        runFeedInjection({ ticker: state.ticker, preset });
      }
    });
  });

  document.getElementById('customInjectForm').addEventListener('submit', event => {
    event.preventDefault();
    const content = document.getElementById('customContent').value.trim();
    if (!content) {
      showBanner('Please enter feed text before injecting.', 'error');
      return;
    }
    runFeedInjection({
      ticker: state.ticker,
      title: document.getElementById('customTitle').value.trim() || undefined,
      source_name: document.getElementById('customSource').value.trim() || undefined,
      trust_tier: Number(document.getElementById('customTier').value),
      content,
    });
  });

  document.getElementById('closeAskAnswer').addEventListener('click', () => {
    document.getElementById('askAnswerCard').classList.add('hidden');
  });

  document.getElementById('askForm').addEventListener('submit', async event => {
    event.preventDefault();
    const question = document.getElementById('askInput').value.trim();
    if (!question) return;
    try {
      const resp = await apiFetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticker: state.ticker, question, lang: state.lang }),
      });
      const data = await resp.json();
      showAskCard(`${data.ticker} · Answer (${data.lang.toUpperCase()})`, data.answer, data.citations, data.risk_disclosure);
    } catch (err) {
      showBanner(`Ask failed: ${err.message}`, 'error');
    }
  });

  document.getElementById('micBtn').addEventListener('click', () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      showBanner('Web Speech API microphone is unavailable in this browser; type your question instead.', 'error');
      return;
    }
    const recognition = new SpeechRec();
    recognition.lang = LANG_LOCALE[state.lang] || 'en-IN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    const micBtn = document.getElementById('micBtn');
    micBtn.classList.add('text-rose-700', 'bg-rose-50');

    recognition.onresult = async event => {
      const transcript = event.results[0][0].transcript;
      document.getElementById('askInput').value = transcript;
      try {
        const resp = await apiFetch('/api/voice-command', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ transcript, lang: state.lang, ticker: state.ticker }),
        });
        const data = await resp.json();
        showAskCard(`Voice (${data.intent} · ${data.ticker})`, data.response_text, data.citations, data.risk_disclosure);
      } catch (err) {
        showBanner(`Voice command error: ${err.message}`, 'error');
      }
    };
    recognition.onerror = recognition.onend = () => {
      micBtn.classList.remove('text-rose-700', 'bg-rose-50');
    };
    recognition.start();
  });
}

const signalCoreState = {
  pulseColor: null,
  pulseIntensity: 0,
  nodeMaterials: [],
  wireMaterial: null,
};

function pulseSignalCore(tone) {
  if (!signalCoreState.wireMaterial || typeof window.THREE === 'undefined') return;
  const hex = tone === 'rose' ? 0xe11d48 : 0x059669;
  signalCoreState.pulseColor = new window.THREE.Color(hex);
  signalCoreState.pulseIntensity = 1.0;
}

function initSignalCore3D() {
  const canvas = document.getElementById('signalCoreCanvas');
  if (!canvas || typeof window.THREE === 'undefined') return;

  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const THREE = window.THREE;
  let renderer;

  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch {
    return;
  }

  const size = 180;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(size, size, false);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
  camera.position.z = 4.2;

  const group = new THREE.Group();
  scene.add(group);

  const baseSlate = new THREE.Color(0x0f172a);
  const baseEmerald = new THREE.Color(0x059669);

  const outerGeo = new THREE.IcosahedronGeometry(1.18, 0);
  const wireMat = new THREE.MeshBasicMaterial({
    color: baseSlate.clone(),
    wireframe: true,
    transparent: true,
    opacity: 0.72,
  });
  const outerMesh = new THREE.Mesh(outerGeo, wireMat);
  group.add(outerMesh);
  signalCoreState.wireMaterial = wireMat;

  const innerGeo = new THREE.OctahedronGeometry(0.56, 0);
  const innerMat = new THREE.MeshBasicMaterial({
    color: baseEmerald.clone(),
    wireframe: true,
    transparent: true,
    opacity: 0.55,
  });
  const innerMesh = new THREE.Mesh(innerGeo, innerMat);
  group.add(innerMesh);

  const ringGeo = new THREE.RingGeometry(1.42, 1.44, 48);
  const ringMat = new THREE.MeshBasicMaterial({
    color: 0x0f172a,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.16,
  });
  const ringMesh = new THREE.Mesh(ringGeo, ringMat);
  ringMesh.rotation.x = Math.PI / 2.6;
  group.add(ringMesh);

  const nodes = [];
  const nodeGeo = new THREE.SphereGeometry(0.065, 12, 12);
  for (let i = 0; i < 6; i += 1) {
    const mat = new THREE.MeshBasicMaterial({ color: baseEmerald.clone() });
    const mesh = new THREE.Mesh(nodeGeo, mat);
    nodes.push({ mesh, angle: (i / 6) * Math.PI * 2, radius: 1.43, tilt: i % 2 === 0 ? 0.35 : -0.35 });
    signalCoreState.nodeMaterials.push(mat);
    group.add(mesh);
  }

  let pointerX = 0;
  let pointerY = 0;
  const wrap = document.getElementById('signalCoreWrap');
  if (wrap && !prefersReduced) {
    wrap.addEventListener('pointermove', (event) => {
      const rect = wrap.getBoundingClientRect();
      pointerX = ((event.clientX - rect.left) / rect.width - 0.5) * 0.6;
      pointerY = ((event.clientY - rect.top) / rect.height - 0.5) * 0.6;
    });
    wrap.addEventListener('pointerleave', () => {
      pointerX = 0;
      pointerY = 0;
    });
  }

  const updateNodes = (time) => {
    nodes.forEach((node) => {
      const a = node.angle + time * 0.65;
      node.mesh.position.set(
        Math.cos(a) * node.radius,
        Math.sin(a) * node.radius * node.tilt,
        Math.sin(a) * node.radius
      );
    });
  };

  if (prefersReduced) {
    group.rotation.set(0.3, 0.45, 0);
    updateNodes(0);
    renderer.render(scene, camera);
    return;
  }

  let rafId = 0;
  const clock = new THREE.Clock();

  const animate = () => {
    rafId = window.requestAnimationFrame(animate);
    const t = clock.getElapsedTime();

    group.rotation.y += (0.006 + pointerX * 0.04);
    group.rotation.x += ((pointerY * 0.4 - group.rotation.x) * 0.05);
    innerMesh.rotation.y = -t * 0.7;
    innerMesh.rotation.z = t * 0.35;
    updateNodes(t);

    if (signalCoreState.pulseIntensity > 0 && signalCoreState.pulseColor) {
      const k = signalCoreState.pulseIntensity;
      wireMat.color.copy(baseSlate).lerp(signalCoreState.pulseColor, k * 0.85);
      wireMat.opacity = 0.72 + k * 0.28;
      const scale = 1 + k * 0.08;
      group.scale.set(scale, scale, scale);
      signalCoreState.nodeMaterials.forEach((mat) => {
        mat.color.copy(baseEmerald).lerp(signalCoreState.pulseColor, k);
      });
      signalCoreState.pulseIntensity = Math.max(0, signalCoreState.pulseIntensity - 0.025);
    } else {
      wireMat.color.copy(baseSlate);
      wireMat.opacity = 0.72;
      group.scale.set(1, 1, 1);
    }

    renderer.render(scene, camera);
  };

  animate();
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

function initCardTilt() {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const cards = document.querySelectorAll('.tilt-card');
  const maxTilt = 4;

  cards.forEach((card) => {
    card.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'touch') return;
      const rect = card.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width - 0.5;
      const py = (event.clientY - rect.top) / rect.height - 0.5;
      const rotateX = (-py * maxTilt * 2).toFixed(2);
      const rotateY = (px * maxTilt * 2).toFixed(2);
      card.style.transform = `perspective(1000px) rotateX(${rotateX}deg) rotateY(${rotateY}deg)`;
    });

    card.addEventListener('pointerleave', () => {
      card.style.transform = 'perspective(1000px) rotateX(0deg) rotateY(0deg)';
    });
  });
}

(async function init() {
  bindEventHandlers();
  initSignalCore3D();
  initCardTilt();
  await loadCompanies();
  await Promise.all([loadResearch(state.ticker), loadPortfolio(), loadJargon(state.lang)]);
})();
