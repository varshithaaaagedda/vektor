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
  updatePerimeterState({
    calibratedProb: Number(report.calibrated_prob ?? 0.5),
    dissentScore: Number(report.dissent_score ?? 0),
  });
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
    const tone = neutralized ? 'rose' : (res.preset_used === 'real_shock' ? 'amber' : 'emerald');
    pulseSignalCore(tone);
    if (neutralized) {
      triggerPerimeterShockwave('rose');
    } else if (res.preset_used === 'real_shock') {
      triggerPerimeterShockwave('emerald');
    }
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
  pulseMode: 'emerald',
  spinBoost: 0,
  deflectBoost: 0,
  spawnShockwave: null,
};

function pulseSignalCore(tone = 'emerald') {
  if (typeof window.THREE === 'undefined' || !signalCoreState.spawnShockwave) return;
  const colorMap = {
    rose: 0xe11d48,
    amber: 0xd97706,
    emerald: 0x059669,
  };
  const hex = colorMap[tone] || colorMap.emerald;
  signalCoreState.pulseColor = new window.THREE.Color(hex);
  signalCoreState.pulseMode = tone;
  signalCoreState.pulseIntensity = 1.0;

  if (tone === 'rose') {
    signalCoreState.deflectBoost = 1.0;
    signalCoreState.spawnShockwave(hex);
  } else if (tone === 'amber') {
    signalCoreState.spinBoost = Math.max(signalCoreState.spinBoost, 0.08);
    signalCoreState.spawnShockwave(hex);
  }
}

function initCursorSpotlight() {
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const spotlight = document.getElementById('cursor-spotlight');
  const cards = Array.from(document.querySelectorAll('.spotlight-card'));

  if (prefersReduced) return;

  if (spotlight) {
    let targetX = -9999;
    let targetY = -9999;
    let currentX = -9999;
    let currentY = -9999;
    let active = false;
    let rafId = 0;

    const tick = () => {
      if (active) {
        currentX += (targetX - currentX) * 0.16;
        currentY += (targetY - currentY) * 0.16;
        spotlight.style.transform = `translate3d(${(currentX - 280).toFixed(1)}px, ${(currentY - 280).toFixed(1)}px, 0)`;
      }
      rafId = window.requestAnimationFrame(tick);
    };

    window.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'touch') return;
      if (!active) {
        currentX = event.clientX;
        currentY = event.clientY;
        active = true;
        spotlight.style.opacity = '1';
      }
      targetX = event.clientX;
      targetY = event.clientY;
    }, { passive: true });

    document.addEventListener('mouseleave', () => {
      active = false;
      spotlight.style.opacity = '0';
    });

    rafId = window.requestAnimationFrame(tick);
    window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
  }

  cards.forEach((card) => {
    card.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'touch') return;
      const rect = card.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      card.style.setProperty('--mx', `${x.toFixed(1)}px`);
      card.style.setProperty('--my', `${y.toFixed(1)}px`);
      card.style.setProperty('--spotlight-opacity', '1');
    });

    card.addEventListener('pointerleave', () => {
      card.style.setProperty('--spotlight-opacity', '0');
    });
  });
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

  const size = 210;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(size, size, false);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  camera.position.z = 4.6;

  // Institutional studio lighting + interactive cursor PointLight
  const ambientLight = new THREE.AmbientLight(0xffffff, 1.15);
  scene.add(ambientLight);
  const keyLight = new THREE.DirectionalLight(0xe0f2fe, 0.9);
  keyLight.position.set(3, 4, 5);
  scene.add(keyLight);
  const cursorLight = new THREE.PointLight(0x34d399, 5.5, 14, 1.4);
  cursorLight.position.set(1.8, 1.6, 3.2);
  scene.add(cursorLight);

  const rootGroup = new THREE.Group();
  scene.add(rootGroup);

  const baseSlate = new THREE.Color(0x0f172a);
  const baseEmerald = new THREE.Color(0x059669);
  const baseLightEmerald = new THREE.Color(0x34d399);

  // 1. Faceted translucent emerald/slate inner crystal + crisp wireframe overlay
  const crystalGeo = new THREE.IcosahedronGeometry(0.84, 0);
  const crystalMat = new THREE.MeshPhysicalMaterial({
    color: 0x059669,
    emissive: 0x064e3b,
    emissiveIntensity: 0.18,
    roughness: 0.16,
    metalness: 0.18,
    transmission: 0.36,
    transparent: true,
    opacity: 0.86,
    clearcoat: 0.85,
    clearcoatRoughness: 0.12,
    flatShading: true,
  });
  const crystalMesh = new THREE.Mesh(crystalGeo, crystalMat);
  rootGroup.add(crystalMesh);

  const wireGeo = new THREE.IcosahedronGeometry(0.89, 0);
  const wireMat = new THREE.MeshBasicMaterial({
    color: 0x0f172a,
    wireframe: true,
    transparent: true,
    opacity: 0.52,
  });
  const wireMesh = new THREE.Mesh(wireGeo, wireMat);
  rootGroup.add(wireMesh);

  // 2. Two tilted, counter-rotating gyroscopic firewall rings
  const fwRingGeoA = new THREE.TorusGeometry(1.24, 0.024, 14, 64);
  const fwMatA = new THREE.MeshStandardMaterial({
    color: 0x0f172a,
    roughness: 0.25,
    metalness: 0.62,
  });
  const fwRingA = new THREE.Mesh(fwRingGeoA, fwMatA);
  fwRingA.rotation.set(Math.PI / 3.1, 0.35, 0);
  rootGroup.add(fwRingA);

  const fwRingGeoB = new THREE.TorusGeometry(1.42, 0.019, 14, 64);
  const fwMatB = new THREE.MeshStandardMaterial({
    color: 0x059669,
    roughness: 0.22,
    metalness: 0.58,
  });
  const fwRingB = new THREE.Mesh(fwRingGeoB, fwMatB);
  fwRingB.rotation.set(-Math.PI / 2.8, -0.42, 0.25);
  rootGroup.add(fwRingB);

  // 3. Four orbiting agent spheres (Bull, Bear, Skeptic, Judge) + faint orbital trails
  const agentSpecs = [
    { name: 'Bull', color: 0x059669, radius: 1.56, speed: 0.72, phase: 0.0, rotX: 0.48, rotZ: 0.18 },
    { name: 'Bear', color: 0xe11d48, radius: 1.56, speed: 0.64, phase: Math.PI * 0.55, rotX: -0.52, rotZ: 0.32 },
    { name: 'Skeptic', color: 0xd97706, radius: 1.66, speed: -0.58, phase: Math.PI * 1.1, rotX: 0.24, rotZ: -0.56 },
    { name: 'Judge', color: 0x0f172a, radius: 1.66, speed: 0.52, phase: Math.PI * 1.65, rotX: -0.3, rotZ: -0.42 },
  ];

  const agentGeo = new THREE.SphereGeometry(0.068, 16, 16);
  const agents = agentSpecs.map((spec) => {
    const orbitGroup = new THREE.Group();
    orbitGroup.rotation.set(spec.rotX, 0, spec.rotZ);

    const trailGeo = new THREE.TorusGeometry(spec.radius, 0.0055, 8, 64);
    const trailMat = new THREE.MeshBasicMaterial({
      color: spec.color,
      transparent: true,
      opacity: 0.16,
    });
    const trailMesh = new THREE.Mesh(trailGeo, trailMat);
    trailMesh.rotation.x = Math.PI / 2;
    orbitGroup.add(trailMesh);

    const sphereMat = new THREE.MeshStandardMaterial({
      color: spec.color,
      emissive: spec.color,
      emissiveIntensity: 0.25,
      roughness: 0.2,
      metalness: 0.35,
    });
    const sphereMesh = new THREE.Mesh(agentGeo, sphereMat);
    orbitGroup.add(sphereMesh);
    rootGroup.add(orbitGroup);

    return { spec, sphereMesh };
  });

  // Expanding shockwave ring pool
  const shockwaves = [];
  const spawnShockwave = (hex = 0x059669) => {
    const ringGeo = new THREE.RingGeometry(0.92, 1.0, 48);
    const ringMat = new THREE.MeshBasicMaterial({
      color: hex,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.82,
    });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = Math.PI * 0.12;
    rootGroup.add(ring);
    shockwaves.push({ mesh: ring, mat: ringMat, geo: ringGeo, age: 0 });
  };
  signalCoreState.spawnShockwave = spawnShockwave;

  let cursorNormX = 0.25;
  let cursorNormY = 0.25;
  const wrap = document.getElementById('signalCoreWrap');

  if (!prefersReduced) {
    window.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'touch') return;
      cursorNormX = (event.clientX / window.innerWidth - 0.5) * 2;
      cursorNormY = -(event.clientY / window.innerHeight - 0.5) * 2;
    }, { passive: true });
  }

  if (wrap) {
    wrap.addEventListener('click', () => {
      signalCoreState.spinBoost = 0.14;
      spawnShockwave(0x059669);
    });
  }

  const updateAgents = (t) => {
    agents.forEach(({ spec, sphereMesh }) => {
      const a = spec.phase + t * spec.speed;
      sphereMesh.position.set(Math.cos(a) * spec.radius, 0, Math.sin(a) * spec.radius);
    });
  };

  if (prefersReduced) {
    rootGroup.rotation.set(0.28, 0.45, 0);
    updateAgents(0.4);
    renderer.render(scene, camera);
    return;
  }

  let rafId = 0;
  const clock = new THREE.Clock();

  const animate = () => {
    rafId = window.requestAnimationFrame(animate);
    const t = clock.getElapsedTime();

    // Cursor PointLight tracking in 3D space
    const targetLx = cursorNormX * 3.6;
    const targetLy = cursorNormY * 3.2;
    cursorLight.position.x += (targetLx - cursorLight.position.x) * 0.12;
    cursorLight.position.y += (targetLy - cursorLight.position.y) * 0.12;

    // Spin + interactive boost
    const boost = signalCoreState.spinBoost;
    crystalMesh.rotation.y += 0.007 + boost;
    crystalMesh.rotation.x = Math.sin(t * 0.45) * 0.22 + cursorNormY * 0.15;
    wireMesh.rotation.copy(crystalMesh.rotation);
    signalCoreState.spinBoost = Math.max(0, boost * 0.94);

    // Counter-rotating gyroscopic firewall rings + defensive deflection pulse
    const deflect = signalCoreState.deflectBoost;
    fwRingA.rotation.z += 0.011 + deflect * 0.09;
    fwRingA.rotation.y += 0.005;
    fwRingB.rotation.z -= 0.013 + deflect * 0.11;
    fwRingB.rotation.x += 0.004;
    signalCoreState.deflectBoost = Math.max(0, deflect * 0.92);

    const ringScale = 1 + deflect * 0.14;
    fwRingA.scale.set(ringScale, ringScale, ringScale);
    fwRingB.scale.set(ringScale, ringScale, ringScale);

    updateAgents(t);

    // Update shockwaves
    for (let i = shockwaves.length - 1; i >= 0; i -= 1) {
      const sw = shockwaves[i];
      sw.age += 0.032;
      const scale = 1 + sw.age * 1.45;
      sw.mesh.scale.set(scale, scale, scale);
      sw.mat.opacity = Math.max(0, 0.82 * (1 - sw.age));
      if (sw.age >= 1) {
        rootGroup.remove(sw.mesh);
        sw.geo.dispose();
        sw.mat.dispose();
        shockwaves.splice(i, 1);
      }
    }

    // Color pulse feedback across crystal, firewall rings & cursor PointLight
    if (signalCoreState.pulseIntensity > 0 && signalCoreState.pulseColor) {
      const k = signalCoreState.pulseIntensity;
      const pulseCol = signalCoreState.pulseColor;
      if (signalCoreState.pulseMode === 'rose') {
        fwMatA.color.copy(baseSlate).lerp(pulseCol, k);
        fwMatB.color.copy(baseEmerald).lerp(pulseCol, k);
        fwMatA.emissive.copy(pulseCol).multiplyScalar(k * 0.65);
        fwMatB.emissive.copy(pulseCol).multiplyScalar(k * 0.65);
        cursorLight.color.copy(baseLightEmerald).lerp(pulseCol, k);
      } else {
        crystalMat.color.copy(baseEmerald).lerp(pulseCol, k * 0.7);
        fwMatB.color.copy(baseEmerald).lerp(pulseCol, k * 0.7);
        cursorLight.color.copy(baseLightEmerald).lerp(pulseCol, k * 0.8);
      }
      signalCoreState.pulseIntensity = Math.max(0, k - 0.022);
    } else {
      fwMatA.color.copy(baseSlate);
      fwMatB.color.copy(baseEmerald);
      fwMatA.emissive.setHex(0x000000);
      fwMatB.emissive.setHex(0x000000);
      crystalMat.color.copy(baseEmerald);
      cursorLight.color.copy(baseLightEmerald);
    }

    renderer.render(scene, camera);
  };

  animate();
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

function initCardTilt() {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const cards = Array.from(document.querySelectorAll('.tilt-card'));
  const maxTilt = 5;

  cards.forEach((card) => {
    let targetX = 0;
    let targetY = 0;
    let currentX = 0;
    let currentY = 0;
    let rafId = 0;

    const tick = () => {
      currentX += (targetX - currentX) * 0.14;
      currentY += (targetY - currentY) * 0.14;
      if (Math.abs(currentX) > 0.01 || Math.abs(currentY) > 0.01 || Math.abs(targetX) > 0.01 || Math.abs(targetY) > 0.01) {
        card.style.transform = `perspective(1100px) rotateX(${currentX.toFixed(2)}deg) rotateY(${currentY.toFixed(2)}deg)`;
        rafId = window.requestAnimationFrame(tick);
      } else {
        card.style.transform = 'perspective(1100px) rotateX(0deg) rotateY(0deg)';
        rafId = 0;
      }
    };

    const ensureLoop = () => {
      if (!rafId) rafId = window.requestAnimationFrame(tick);
    };

    card.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'touch') return;
      const rect = card.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width - 0.5;
      const py = (event.clientY - rect.top) / rect.height - 0.5;
      targetX = -py * maxTilt * 2;
      targetY = px * maxTilt * 2;
      ensureLoop();
    });

    card.addEventListener('pointerleave', () => {
      targetX = 0;
      targetY = 0;
      ensureLoop();
    });
  });
}

const perimeterPatrolState = {
  calibratedProb: 0.52,
  dissentScore: 0.15,
  shockwaves: [],
  refreshBounds: null,
};

function updatePerimeterState({ calibratedProb, dissentScore }) {
  perimeterPatrolState.calibratedProb = Number.isFinite(calibratedProb) ? calibratedProb : 0.5;
  perimeterPatrolState.dissentScore = Number.isFinite(dissentScore) ? dissentScore : 0;
  if (typeof perimeterPatrolState.refreshBounds === 'function') {
    window.requestAnimationFrame(() => perimeterPatrolState.refreshBounds());
  }
}

function triggerPerimeterShockwave(tone = 'rose') {
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (prefersReduced || typeof window.THREE === 'undefined') return;
  perimeterPatrolState.shockwaves.push({
    progress: 0,
    colorHex: tone === 'rose' ? 0xe11d48 : 0x059669,
  });
}

function addFacetedPart(THREE, parent, geo, mat, edgeHex, edgeOpacity = 0.55) {
  const mesh = new THREE.Mesh(geo, mat);
  const edges = new THREE.EdgesGeometry(geo);
  const line = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({ color: edgeHex, transparent: true, opacity: edgeOpacity })
  );
  mesh.add(line);
  parent.add(mesh);
  return mesh;
}

function createBullSculpture(THREE) {
  const bull = new THREE.Group();
  const body = new THREE.Group();
  bull.add(body);

  const emeraldMat = new THREE.MeshStandardMaterial({
    color: 0x059669,
    emissive: 0x064e3b,
    emissiveIntensity: 0.28,
    roughness: 0.28,
    metalness: 0.32,
    flatShading: true,
  });
  const slateMat = new THREE.MeshStandardMaterial({
    color: 0x0f172a,
    roughness: 0.35,
    metalness: 0.45,
    flatShading: true,
  });
  const hornMat = new THREE.MeshStandardMaterial({
    color: 0x34d399,
    emissive: 0x059669,
    emissiveIntensity: 0.4,
    roughness: 0.2,
    metalness: 0.5,
    flatShading: true,
  });

  // Angular torso + raised shoulder hump facing +X
  const torso = addFacetedPart(THREE, body, new THREE.BoxGeometry(15, 8.5, 9), emeraldMat, 0x34d399, 0.55);
  torso.position.set(0, 7.5, 0);

  const hump = addFacetedPart(THREE, body, new THREE.DodecahedronGeometry(6.6, 0), emeraldMat, 0x6ee7b7, 0.65);
  hump.scale.set(1.05, 0.95, 0.88);
  hump.position.set(4.5, 9.8, 0);

  // Head + curved geometric horns (bobbing pivot)
  const headPivot = new THREE.Group();
  headPivot.position.set(8.8, 9.2, 0);
  body.add(headPivot);

  const head = addFacetedPart(THREE, headPivot, new THREE.BoxGeometry(6.4, 5.6, 6.2), emeraldMat, 0x6ee7b7, 0.65);
  head.position.set(2.2, -0.4, 0);
  head.rotation.z = -0.18;

  const snout = addFacetedPart(THREE, headPivot, new THREE.BoxGeometry(3.2, 3.2, 4.4), slateMat, 0x34d399, 0.4);
  snout.position.set(5.4, -1.4, 0);

  [-1, 1].forEach((side) => {
    const hornBase = addFacetedPart(THREE, headPivot, new THREE.ConeGeometry(1.3, 6.5, 5), hornMat, 0xa7f3d0, 0.7);
    hornBase.position.set(2.4, 3.2, side * 3.4);
    hornBase.rotation.set(side * -0.55, 0, -0.45);
  });

  // Stride legs
  const legGeo = new THREE.BoxGeometry(2.3, 6.2, 2.3);
  const legPositions = [
    [5.2, 5.4, 3.2],
    [5.2, 5.4, -3.2],
    [-5.4, 5.4, 3.2],
    [-5.4, 5.4, -3.2],
  ];
  const legs = legPositions.map(([lx, ly, lz], idx) => {
    const pivot = new THREE.Group();
    pivot.position.set(lx, ly, lz);
    const legMesh = addFacetedPart(THREE, pivot, legGeo, slateMat, 0x34d399, 0.45);
    legMesh.position.y = -2.8;
    body.add(pivot);
    return { pivot, phase: idx % 2 === 0 ? 0 : Math.PI };
  });

  // Glowing floor aura + PointLight illuminating border underneath
  const haloMat = new THREE.MeshBasicMaterial({
    color: 0x10b981,
    transparent: true,
    opacity: 0.28,
    side: THREE.DoubleSide,
  });
  const halo = new THREE.Mesh(new THREE.RingGeometry(4, 15, 24), haloMat);
  halo.rotation.x = -Math.PI / 2;
  halo.position.y = 0.5;
  bull.add(halo);

  const light = new THREE.PointLight(0x10b981, 3.2, 145, 1.4);
  light.position.set(0, 18, 0);
  bull.add(light);

  return { group: bull, body, headPivot, legs, light, haloMat, emeraldMat };
}

function createBearSculpture(THREE) {
  const bear = new THREE.Group();
  const body = new THREE.Group();
  bear.add(body);

  const roseMat = new THREE.MeshStandardMaterial({
    color: 0xe11d48,
    emissive: 0x881337,
    emissiveIntensity: 0.26,
    roughness: 0.3,
    metalness: 0.3,
    flatShading: true,
  });
  const slateMat = new THREE.MeshStandardMaterial({
    color: 0x0f172a,
    emissive: 0x1e293b,
    emissiveIntensity: 0.15,
    roughness: 0.35,
    metalness: 0.48,
    flatShading: true,
  });

  // Broad-shouldered torso + low heavy stance facing +X
  const torso = addFacetedPart(THREE, body, new THREE.DodecahedronGeometry(8.2, 0), slateMat, 0xfb7185, 0.55);
  torso.scale.set(1.32, 0.85, 0.92);
  torso.position.set(-1.0, 6.8, 0);

  const shoulders = addFacetedPart(THREE, body, new THREE.DodecahedronGeometry(7.0, 0), roseMat, 0xfda4af, 0.6);
  shoulders.scale.set(0.98, 0.92, 0.96);
  shoulders.position.set(4.6, 7.8, 0);

  // Head + slate muzzle + rounded geometric ears
  const headPivot = new THREE.Group();
  headPivot.position.set(9.4, 7.6, 0);
  body.add(headPivot);

  const head = addFacetedPart(THREE, headPivot, new THREE.DodecahedronGeometry(4.8, 0), roseMat, 0xfda4af, 0.65);
  head.position.set(1.8, 0.2, 0);

  const muzzle = addFacetedPart(THREE, headPivot, new THREE.BoxGeometry(3.6, 3.0, 3.8), slateMat, 0xfb7185, 0.5);
  muzzle.position.set(4.8, -0.7, 0);

  [-1, 1].forEach((side) => {
    const ear = addFacetedPart(THREE, headPivot, new THREE.DodecahedronGeometry(1.55, 0), slateMat, 0xfda4af, 0.65);
    ear.position.set(0.5, 3.6, side * 3.1);
  });

  // Heavy prowling legs
  const legGeo = new THREE.BoxGeometry(2.9, 5.4, 2.9);
  const legPositions = [
    [5.4, 5.0, 3.6],
    [5.4, 5.0, -3.6],
    [-5.8, 5.0, 3.6],
    [-5.8, 5.0, -3.6],
  ];
  const legs = legPositions.map(([lx, ly, lz], idx) => {
    const pivot = new THREE.Group();
    pivot.position.set(lx, ly, lz);
    const legMesh = addFacetedPart(THREE, pivot, legGeo, slateMat, 0xfb7185, 0.45);
    legMesh.position.y = -2.4;
    body.add(pivot);
    return { pivot, phase: idx < 2 ? 0 : Math.PI * 0.7 };
  });

  const haloMat = new THREE.MeshBasicMaterial({
    color: 0xe11d48,
    transparent: true,
    opacity: 0.28,
    side: THREE.DoubleSide,
  });
  const halo = new THREE.Mesh(new THREE.RingGeometry(4, 15, 24), haloMat);
  halo.rotation.x = -Math.PI / 2;
  halo.position.y = 0.5;
  bear.add(halo);

  const light = new THREE.PointLight(0xe11d48, 3.2, 145, 1.4);
  light.position.set(0, 18, 0);
  bear.add(light);

  return { group: bear, body, headPivot, legs, light, haloMat, roseMat };
}

function createPerimeterTrail(THREE, colorHex, count = 28) {
  const positions = new Float32Array(count * 3);
  const colors = new Float32Array(count * 4);
  const baseColor = new THREE.Color(colorHex);
  for (let i = 0; i < count; i += 1) {
    const alpha = Math.pow(1 - i / (count - 1), 1.6) * 0.75;
    colors[i * 4] = baseColor.r;
    colors[i * 4 + 1] = baseColor.g;
    colors[i * 4 + 2] = baseColor.b;
    colors[i * 4 + 3] = alpha;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geo.setAttribute('color', new THREE.BufferAttribute(colors, 4));
  const mat = new THREE.LineBasicMaterial({
    vertexColors: true,
    transparent: true,
    opacity: 0.9,
  });
  const line = new THREE.Line(geo, mat);
  line.frustumCulled = false;
  return { line, geo, mat, history: [], count, baseColor };
}

function updatePerimeterTrail(trail, x, y, intensityScale = 1.0) {
  trail.history.unshift({ x, y });
  if (trail.history.length > trail.count) trail.history.pop();
  const posAttr = trail.geo.attributes.position;
  const colAttr = trail.geo.attributes.color;
  for (let i = 0; i < trail.count; i += 1) {
    const pt = trail.history[Math.min(i, trail.history.length - 1)] || { x, y };
    posAttr.setXYZ(i, pt.x, pt.y, 1);
    const fade = Math.pow(1 - i / (trail.count - 1), 1.55) * Math.min(1, 0.75 * intensityScale);
    colAttr.setXYZW(i, trail.baseColor.r, trail.baseColor.g, trail.baseColor.b, fade);
  }
  posAttr.needsUpdate = true;
  colAttr.needsUpdate = true;
}

function initPerimeterPatrol3D() {
  const canvas = document.getElementById('boundary-3d-canvas');
  const mainEl = document.getElementById('main-content');
  if (!canvas || !mainEl || typeof window.THREE === 'undefined') return;

  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const THREE = window.THREE;
  let renderer;

  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch {
    return;
  }

  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-400, 400, 300, -300, -400, 400);
  camera.position.z = 220;

  scene.add(new THREE.AmbientLight(0xffffff, 0.95));
  const topLight = new THREE.DirectionalLight(0xf8fafc, 0.65);
  topLight.position.set(120, 260, 280);
  scene.add(topLight);

  // Translucent perimeter rail illuminated by PointLights underneath creatures
  const trackGeo = new THREE.BufferGeometry();
  const trackMat = new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.16 });
  const trackLine = new THREE.LineLoop(trackGeo, trackMat);
  scene.add(trackLine);

  const glowStripMat = new THREE.MeshStandardMaterial({
    color: 0xe2e8f0,
    roughness: 0.35,
    metalness: 0.2,
    transparent: true,
    opacity: 0.25,
    side: THREE.DoubleSide,
  });
  const glowStrips = Array.from({ length: 4 }, () => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), glowStripMat);
    m.position.z = -1;
    scene.add(m);
    return m;
  });

  const bull = createBullSculpture(THREE);
  const bear = createBearSculpture(THREE);
  // Orient 3D models so side-profile (+X travel) faces forward nicely from isometric camera angle
  bull.group.rotation.x = 0.42;
  bear.group.rotation.x = 0.42;
  scene.add(bull.group);
  scene.add(bear.group);

  const bullTrail = createPerimeterTrail(THREE, 0x059669, 30);
  const bearTrail = createPerimeterTrail(THREE, 0xe11d48, 30);
  scene.add(bullTrail.line);
  scene.add(bearTrail.line);

  // Racing perimeter shockwave mesh
  const shockGeo = new THREE.BufferGeometry();
  const shockPositions = new Float32Array(26 * 3);
  const shockColors = new Float32Array(26 * 4);
  shockGeo.setAttribute('position', new THREE.BufferAttribute(shockPositions, 3));
  shockGeo.setAttribute('color', new THREE.BufferAttribute(shockColors, 4));
  const shockMat = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.95 });
  const shockLine = new THREE.Line(shockGeo, shockMat);
  shockLine.visible = false;
  shockLine.frustumCulled = false;
  scene.add(shockLine);

  const bounds = { left: -300, right: 300, top: 220, bottom: -220, width: 600, height: 440, perimeter: 2080 };

  const samplePerimeter = (u) => {
    const s = ((u % 1) + 1) % 1;
    const w = Math.max(100, bounds.width);
    const h = Math.max(100, bounds.height);
    const total = 2 * (w + h);
    let d = s * total;

    if (d <= w) {
      return { x: bounds.left + d, y: bounds.top, angle: 0 };
    }
    d -= w;
    if (d <= h) {
      return { x: bounds.right, y: bounds.top - d, angle: -Math.PI / 2 };
    }
    d -= h;
    if (d <= w) {
      return { x: bounds.right - d, y: bounds.bottom, angle: -Math.PI };
    }
    d -= w;
    return { x: bounds.left, y: bounds.bottom + d, angle: Math.PI / 2 };
  };

  const syncBounds = () => {
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 40 || rect.height < 40) return;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(rect.width, rect.height, false);

    camera.left = -rect.width / 2;
    camera.right = rect.width / 2;
    camera.top = rect.height / 2;
    camera.bottom = -rect.height / 2;
    camera.updateProjectionMatrix();

    const heroEl = document.querySelector('[aria-labelledby="heroCompany"]');
    const wsEl = document.querySelector('[aria-label="Research Workspace"]');
    const topEl = heroEl || mainEl;
    const botEl = wsEl || mainEl;
    const topRect = topEl.getBoundingClientRect();
    const botRect = botEl.getBoundingClientRect();

    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const outerPad = 14;
    const safeEdge = 16;

    const minX = -rect.width / 2 + safeEdge;
    const maxX = rect.width / 2 - safeEdge;
    const minY = -rect.height / 2 + safeEdge;
    const maxY = rect.height / 2 - safeEdge;

    bounds.left = Math.max(minX, topRect.left - cx - outerPad);
    bounds.right = Math.min(maxX, topRect.right - cx + outerPad);
    bounds.top = Math.min(maxY, cy - (topRect.top - outerPad));
    bounds.bottom = Math.max(minY, cy - (botRect.bottom + outerPad));
    bounds.width = Math.max(120, bounds.right - bounds.left);
    bounds.height = Math.max(120, bounds.top - bounds.bottom);

    const pts = [
      new THREE.Vector3(bounds.left, bounds.top, -1),
      new THREE.Vector3(bounds.right, bounds.top, -1),
      new THREE.Vector3(bounds.right, bounds.bottom, -1),
      new THREE.Vector3(bounds.left, bounds.bottom, -1),
    ];
    trackGeo.setFromPoints(pts);

    // Position the 4 subtle edge strips that catch each creature's PointLight glow
    const midX = (bounds.left + bounds.right) / 2;
    const midY = (bounds.top + bounds.bottom) / 2;
    glowStrips[0].scale.set(bounds.width, 4, 1);
    glowStrips[0].position.set(midX, bounds.top, -1);
    glowStrips[1].scale.set(4, bounds.height, 1);
    glowStrips[1].position.set(bounds.right, midY, -1);
    glowStrips[2].scale.set(bounds.width, 4, 1);
    glowStrips[2].position.set(midX, bounds.bottom, -1);
    glowStrips[3].scale.set(4, bounds.height, 1);
    glowStrips[3].position.set(bounds.left, midY, -1);
  };

  perimeterPatrolState.refreshBounds = syncBounds;
  syncBounds();

  if (typeof window.ResizeObserver !== 'undefined') {
    const ro = new window.ResizeObserver(() => syncBounds());
    ro.observe(mainEl);
  }
  window.addEventListener('resize', syncBounds, { passive: true });

  const lerpAngle = (cur, target, alpha) => {
    let diff = ((target - cur + Math.PI) % (Math.PI * 2)) - Math.PI;
    if (diff < -Math.PI) diff += Math.PI * 2;
    return cur + diff * alpha;
  };

  const animateAnimalGait = (animal, stridePhase, strideAmp, surgeScale) => {
    animal.legs.forEach(({ pivot, phase }) => {
      pivot.rotation.z = Math.sin(stridePhase + phase) * strideAmp;
    });
    animal.body.position.y = Math.abs(Math.sin(stridePhase)) * 1.4;
    animal.headPivot.rotation.z = Math.sin(stridePhase * 0.5) * 0.12;
    animal.group.scale.setScalar(surgeScale);
  };

  if (prefersReduced) {
    const pBull = samplePerimeter(0.0);
    const pBear = samplePerimeter(0.5);
    bull.group.position.set(pBull.x, pBull.y, 8);
    bull.group.rotation.z = pBull.angle;
    bear.group.position.set(pBear.x, pBear.y, 8);
    bear.group.rotation.z = pBear.angle;
    renderer.render(scene, camera);
    return;
  }

  let bullU = 0.0;
  let bearU = 0.5;
  let bullAngle = 0;
  let bearAngle = -Math.PI;
  let rafId = 0;
  const clock = new THREE.Clock();

  const animate = () => {
    rafId = window.requestAnimationFrame(animate);
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;

    const prob = perimeterPatrolState.calibratedProb;
    const dissent = perimeterPatrolState.dissentScore;
    const bullishSurge = prob > 0.55;
    const bearishSurge = prob <= 0.45 || dissent >= 0.25;

    const bullSpeed = bullishSurge ? 0.052 : bearishSurge ? 0.026 : 0.036;
    const bearSpeed = bearishSurge ? 0.052 : bullishSurge ? 0.026 : 0.036;

    bullU = (bullU + bullSpeed * dt) % 1;
    bearU = (bearU + bearSpeed * dt) % 1;

    const pBull = samplePerimeter(bullU);
    const pBear = samplePerimeter(bearU);

    bullAngle = lerpAngle(bullAngle, pBull.angle, 0.22);
    bearAngle = lerpAngle(bearAngle, pBear.angle, 0.22);

    bull.group.position.set(pBull.x, pBull.y, 10);
    bull.group.rotation.z = bullAngle;
    bear.group.position.set(pBear.x, pBear.y, 10);
    bear.group.rotation.z = bearAngle;

    const bullGlow = bullishSurge ? 1.55 : 0.9;
    const bearGlow = bearishSurge ? 1.55 : 0.9;
    bull.light.intensity = 2.8 * bullGlow;
    bear.light.intensity = 2.8 * bearGlow;
    bull.haloMat.opacity = Math.min(0.55, 0.26 * bullGlow);
    bear.haloMat.opacity = Math.min(0.55, 0.26 * bearGlow);
    bull.emeraldMat.emissiveIntensity = bullishSurge ? 0.48 : 0.24;
    bear.roseMat.emissiveIntensity = bearishSurge ? 0.48 : 0.24;

    animateAnimalGait(bull, t * (bullishSurge ? 10 : 7), 0.42, bullishSurge ? 1.1 : 1.0);
    animateAnimalGait(bear, t * (bearishSurge ? 9.5 : 6.5), 0.36, bearishSurge ? 1.1 : 1.0);

    updatePerimeterTrail(bullTrail, pBull.x, pBull.y, bullGlow);
    updatePerimeterTrail(bearTrail, pBear.x, pBear.y, bearGlow);

    // Racing crimson/emerald perimeter shockwave on live feed threat neutralization
    if (perimeterPatrolState.shockwaves.length > 0) {
      const sw = perimeterPatrolState.shockwaves[0];
      sw.progress += dt * 1.15;
      if (sw.progress >= 1.25) {
        perimeterPatrolState.shockwaves.shift();
        shockLine.visible = false;
      } else {
        shockLine.visible = true;
        const c = new THREE.Color(sw.colorHex);
        const fadeOut = sw.progress > 1 ? Math.max(0, 1 - (sw.progress - 1) * 4) : 1;
        const span = 0.22;
        for (let i = 0; i < 26; i += 1) {
          const frac = i / 25;
          const pt = samplePerimeter(sw.progress - frac * span);
          shockPositions[i * 3] = pt.x;
          shockPositions[i * 3 + 1] = pt.y;
          shockPositions[i * 3 + 2] = 6;
          const alpha = (1 - frac) * fadeOut;
          shockColors[i * 4] = c.r;
          shockColors[i * 4 + 1] = c.g;
          shockColors[i * 4 + 2] = c.b;
          shockColors[i * 4 + 3] = alpha;
        }
        shockGeo.attributes.position.needsUpdate = true;
        shockGeo.attributes.color.needsUpdate = true;
      }
    }

    renderer.render(scene, camera);
  };

  animate();
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

(async function init() {
  bindEventHandlers();
  initCursorSpotlight();
  initSignalCore3D();
  initPerimeterPatrol3D();
  initCardTilt();
  await loadCompanies();
  await Promise.all([loadResearch(state.ticker), loadPortfolio(), loadJargon(state.lang)]);
})();
